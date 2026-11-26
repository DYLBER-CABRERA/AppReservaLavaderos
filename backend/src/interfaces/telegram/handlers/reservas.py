"""Reservar turno (SPEC-003): flujo del CLIENTE. Solo DTOs <-> mensajes, sin reglas de negocio.

Pasos: tipo de vehiculo -> servicio -> fecha -> hora -> observaciones -> resumen -> confirmar.
Las reglas (ventana de anticipacion, horario, cupo, tarifa, idempotencia, aislamiento por lavadero) viven
en `reservas`; aqui cada paso se valida al instante solo en lo que es de forma (observaciones <= 300).
El estado del flujo vive en `user_data["rv_flujo"]`. El token de idempotencia lo genera `preparar_reserva`
al mostrar el resumen y se reutiliza al repetir el toque en Confirmar. Cancelar sube un nivel.
SPEC-005: tras una reserva nueva (no en "ya estaba registrada") se pide el aviso de confirmacion a
`NotificacionesApi`, despues de responder y sin que un fallo afecte a la reserva (DEC-079, AC-005-16).
Los ids solo viajan en `callback_data` (<= 64 bytes), nunca en el texto.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from telegram import Update
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from src.interfaces.telegram import mensajes, teclados
from src.interfaces.telegram.avisos import pedir_aviso
from src.interfaces.telegram.errores import mensaje_de_error
from src.interfaces.telegram.handlers import navegacion
from src.interfaces.telegram.handlers.comun import ejecutar, resolver_contexto
from src.modules.catalogo.application import CatalogoApi, ServicioDto
from src.modules.configuracion.application import ConfiguracionApi
from src.modules.identidad_acceso.application import IdentidadApi
from src.modules.notificaciones.application import NotificacionesApi
from src.modules.reservas.application import (
    OBSERVACIONES_MAX,
    ConfirmarReservaCmd,
    ConsultarFranjasCmd,
    FueraDeHorario,
    FueraDeVentana,
    InicioEnElPasado,
    InicioNoAlineado,
    ObservacionesInvalidas,
    PrepararReservaCmd,
    ReservasApi,
    ServicioInactivo,
    SinCupo,
    SinTarifa,
    SolicitudInvalida,
    TipoVehiculoInactivo,
)
from src.shared.clock import Clock, RelojSistema
from src.shared.contexto import Contexto, Rol
from src.shared.errores import ErrorDominio, NoEncontrado
from src.shared.paginacion import LIMITE_TELEGRAM, paginar

log = logging.getLogger(__name__)
Ctx = ContextTypes.DEFAULT_TYPE

FLUJO = "rv_flujo"
PASO, OBS = range(2)  # OBS espera texto; en los demas pasos solo botones
TAM_TIPOS = 8
TAM_SERVICIOS = 8
TAM_FECHAS = 7
TAM_HORAS = 12
_UUID_RE = "[0-9a-fA-F-]{36}"

# Que datos del flujo se descartan al (re)mostrar cada paso (todo lo posterior a esa eleccion).
_DESCARTAR = {
    "tipo": ("tipo", "srv", "fecha", "inicio", "obs", "resumen", "alts"),
    "srv": ("srv", "fecha", "inicio", "obs", "resumen", "alts"),
    "fecha": ("fecha", "inicio", "obs", "resumen", "alts"),
    "hora": ("inicio", "obs", "resumen", "alts"),
    "obs": ("obs", "resumen", "alts"),
}
# A donde sube Cancelar desde cada paso (el primero y el final salen al menu del cliente).
_PADRE = {"srv": "tipo", "fecha": "srv", "hora": "fecha", "obs": "hora", "res": "obs", "alt": "hora"}


def crear_handlers_reservas(
    identidad: IdentidadApi,
    catalogo: CatalogoApi,
    configuracion: ConfiguracionApi,
    reservas: ReservasApi,
    reloj: Clock | None = None,
    notificaciones: NotificacionesApi | None = None,
) -> list[Any]:
    reloj = reloj or RelojSistema()

    async def responder(update: Update, texto: str, teclado: Any = None) -> None:
        if update.effective_message is not None:
            if len(texto) > LIMITE_TELEGRAM:  # BR-21: red de seguridad; las listas ya van paginadas
                texto = texto[: LIMITE_TELEGRAM - 1] + "…"
            await update.effective_message.reply_text(texto, reply_markup=teclado)

    async def ack(update: Update) -> None:
        if update.callback_query is not None:
            await update.callback_query.answer()

    def flujo(context: Ctx) -> dict[str, Any]:
        return context.user_data.setdefault(FLUJO, {})  # type: ignore[union-attr]

    def entrar_en(context: Ctx, paso: str) -> dict[str, Any]:
        f = flujo(context)
        for clave in _DESCARTAR.get(paso, ()):
            f.pop(clave, None)
        f["paso"] = paso
        navegacion.pantalla(context, f"rv:{paso}")
        return f

    def terminar(context: Ctx) -> int:
        context.user_data.pop(FLUJO, None)  # type: ignore[union-attr]
        return ConversationHandler.END

    async def falla(update: Update, context: Ctx, exc: Exception) -> int:
        await responder(update, mensaje_de_error(exc))
        return terminar(context)

    async def expirado(update: Update, context: Ctx) -> int:
        """Estado perdido (reinicio del bot o user_data vacio): avisa y vuelve al menu del cliente."""
        terminar(context)
        await responder(update, mensajes.RV_SESION_EXPIRADA)
        await navegacion.ir_a(update, context, navegacion.PRINCIPAL)
        return ConversationHandler.END

    navegacion.registrar_principal(identidad)

    async def contexto_cliente(update: Update, context: Ctx) -> Contexto:
        """El caso de uso de autorizacion exige rol cliente y membresia activa en el lavadero."""
        ctx = await resolver_contexto(identidad, update, context)
        await ejecutar(identidad.autorizacion.exigir, ctx, Rol.CLIENTE)
        return ctx

    def dato_del_boton(update: Update, prefijo: str) -> str:
        return update.callback_query.data.removeprefix(prefijo)  # type: ignore[union-attr]

    def entero_del_boton(update: Update, prefijo: str) -> int:
        try:
            return max(int(dato_del_boton(update, prefijo)), 0)
        except ValueError:
            return 0

    def local(dt: datetime, zona: str) -> datetime:
        return dt.astimezone(ZoneInfo(zona))

    # ------------------------------------------------------------------ lecturas de catalogo
    def _servicios_del_tipo(lavadero_id: UUID, tipo_id: UUID) -> list[tuple[ServicioDto, Decimal]]:
        """Servicios activos con tarifa para el tipo (BR-24: el par sin tarifa no se ofrece)."""
        lectura = catalogo.lectura
        pares = []
        for s in lectura.servicios_activos(lavadero_id):
            tarifa = lectura.tarifa(lavadero_id, s.id, tipo_id)
            if tarifa.precio is not None:
                pares.append((s, tarifa.precio))
        return pares

    # ------------------------------------------------------------------ paso 1: tipo de vehiculo
    async def paso_tipo(update: Update, context: Ctx, pagina: int = 0) -> int:
        try:
            ctx = await contexto_cliente(update, context)
            tipos = await ejecutar(catalogo.lectura.tipos_activos, ctx.lavadero_id)
        except Exception as exc:
            return await falla(update, context, exc)
        if pagina == 0:
            entrar_en(context, "tipo")
        else:
            flujo(context)["paso"] = "tipo"
        if not tipos:
            await responder(update, mensajes.RV_SIN_TIPOS, teclados.cancelar())
            return PASO
        pg = paginar(tipos, pagina, TAM_TIPOS)
        await responder(
            update,
            mensajes.rv_pagina(mensajes.RV_ELEGIR_TIPO, pg.pagina, pg.total_paginas),
            teclados.rv_lista(
                [(t.nombre[:40], f"{teclados.CB_RV_TIPO}{t.id}") for t in pg.items], 1,
                teclados.CB_RV_TIPO_PAG, pg.pagina, pg.hay_anterior, pg.hay_siguiente,
            ),
        )
        return PASO

    async def iniciar(update: Update, context: Ctx) -> int:
        await ack(update)
        context.user_data.pop(FLUJO, None)  # type: ignore[union-attr]
        return await paso_tipo(update, context)

    async def tipos_pagina(update: Update, context: Ctx) -> int:
        await ack(update)
        if FLUJO not in context.user_data:  # type: ignore[operator]
            return await expirado(update, context)
        return await paso_tipo(update, context, entero_del_boton(update, teclados.CB_RV_TIPO_PAG))

    async def tipo_elegido(update: Update, context: Ctx) -> int:
        await ack(update)
        try:
            tid = UUID(dato_del_boton(update, teclados.CB_RV_TIPO))
        except ValueError:
            return await expirado(update, context)
        if FLUJO not in context.user_data:  # type: ignore[operator]
            return await expirado(update, context)
        try:
            ctx = await contexto_cliente(update, context)
            tipos = await ejecutar(catalogo.lectura.tipos_activos, ctx.lavadero_id)
        except Exception as exc:
            return await falla(update, context, exc)
        tipo = next((t for t in tipos if t.id == tid), None)
        if tipo is None:  # ajeno, inexistente o desactivado: se vuelve a ofrecer la lista vigente
            await responder(update, mensajes.RV_TIPO_INACTIVO)
            return await paso_tipo(update, context)
        f = entrar_en(context, "srv")
        f["tipo"] = {"id": str(tipo.id), "nombre": tipo.nombre}
        return await paso_servicio(update, context)

    # ------------------------------------------------------------------ paso 2: servicio
    async def paso_servicio(update: Update, context: Ctx, pagina: int = 0) -> int:
        f = flujo(context)
        if "tipo" not in f:
            return await expirado(update, context)
        try:
            ctx = await contexto_cliente(update, context)
            pares = await ejecutar(_servicios_del_tipo, ctx.lavadero_id, UUID(f["tipo"]["id"]))
        except Exception as exc:
            return await falla(update, context, exc)
        f["paso"] = "srv"
        navegacion.pantalla(context, "rv:srv")
        if not pares:
            await responder(update, mensajes.rv_sin_servicios(f["tipo"]["nombre"]), teclados.cancelar())
            return PASO
        pg = paginar(pares, pagina, TAM_SERVICIOS)
        base = pg.pagina * TAM_SERVICIOS
        lineas = [
            mensajes.rv_servicio_linea(base + i + 1, s.nombre, precio, s.duracion_min)
            for i, (s, precio) in enumerate(pg.items)
        ]
        await responder(
            update,
            mensajes.rv_pagina(
                mensajes.rv_elegir_servicio(f["tipo"]["nombre"], lineas), pg.pagina, pg.total_paginas
            ),
            teclados.rv_lista(
                [
                    (f"{s.nombre[:25]} - {mensajes.formato_precio(precio)}", f"{teclados.CB_RV_SERV}{s.id}")
                    for s, precio in pg.items
                ],
                1, teclados.CB_RV_SERV_PAG, pg.pagina, pg.hay_anterior, pg.hay_siguiente,
            ),
        )
        return PASO

    async def servicios_pagina(update: Update, context: Ctx) -> int:
        await ack(update)
        return await paso_servicio(update, context, entero_del_boton(update, teclados.CB_RV_SERV_PAG))

    async def servicio_elegido(update: Update, context: Ctx) -> int:
        await ack(update)
        f = flujo(context)
        try:
            sid = UUID(dato_del_boton(update, teclados.CB_RV_SERV))
        except ValueError:
            return await expirado(update, context)
        if "tipo" not in f:
            return await expirado(update, context)
        try:
            ctx = await contexto_cliente(update, context)
            pares = await ejecutar(_servicios_del_tipo, ctx.lavadero_id, UUID(f["tipo"]["id"]))
        except Exception as exc:
            return await falla(update, context, exc)
        elegido = next(((s, p) for s, p in pares if s.id == sid), None)
        if elegido is None:
            await responder(update, mensajes.RV_SERVICIO_INACTIVO)
            return await paso_servicio(update, context)
        s, precio = elegido
        tipo = f["tipo"]
        f = entrar_en(context, "fecha")
        f["tipo"] = tipo
        f["srv"] = {"id": str(s.id), "nombre": s.nombre, "duracion": s.duracion_min, "precio": int(precio)}
        return await paso_fecha(update, context)

    # ------------------------------------------------------------------ paso 3: fecha
    async def paso_fecha(update: Update, context: Ctx, pagina: int = 0) -> int:
        f = flujo(context)
        if "srv" not in f:
            return await expirado(update, context)
        try:
            ctx = await contexto_cliente(update, context)
            cfg = await ejecutar(configuracion.lectura.consultar, ctx.lavadero_id)
            ahora = reloj.ahora().astimezone(ZoneInfo(cfg.zona_horaria))
        except Exception as exc:
            return await falla(update, context, exc)
        desde = (ahora + timedelta(hours=cfg.reglas.min_anticipacion_horas)).date()
        hasta = (ahora + timedelta(days=cfg.reglas.max_anticipacion_dias)).date()
        dias: list[date] = []
        d = desde
        while d <= hasta:  # solo dias con atencion dentro de la ventana
            if any(t.apertura is not None for t in cfg.horario.tramos_del_dia(d.weekday())):
                dias.append(d)
            d += timedelta(days=1)
        f["zona"] = cfg.zona_horaria
        f["paso"] = "fecha"
        navegacion.pantalla(context, "rv:fecha")
        if not dias:
            await responder(update, mensajes.RV_SIN_FECHAS, teclados.cancelar())
            return PASO
        pg = paginar(dias, pagina, TAM_FECHAS)
        await responder(
            update,
            mensajes.rv_pagina(
                mensajes.rv_elegir_fecha(f["tipo"]["nombre"], f["srv"]["nombre"]), pg.pagina, pg.total_paginas
            ),
            teclados.rv_lista(
                [(mensajes.rv_fecha_corta(x), f"{teclados.CB_RV_FECHA}{x.isoformat()}") for x in pg.items],
                2, teclados.CB_RV_FECHA_PAG, pg.pagina, pg.hay_anterior, pg.hay_siguiente,
            ),
        )
        return PASO

    async def fechas_pagina(update: Update, context: Ctx) -> int:
        await ack(update)
        return await paso_fecha(update, context, entero_del_boton(update, teclados.CB_RV_FECHA_PAG))

    async def fecha_elegida(update: Update, context: Ctx) -> int:
        await ack(update)
        f = flujo(context)
        try:
            fecha = date.fromisoformat(dato_del_boton(update, teclados.CB_RV_FECHA))
        except ValueError:
            return await expirado(update, context)
        if "srv" not in f:
            return await expirado(update, context)
        f = entrar_en(context, "hora")
        f["fecha"] = fecha.isoformat()
        return await paso_hora(update, context)

    # ------------------------------------------------------------------ paso 4: hora
    async def paso_hora(update: Update, context: Ctx, pagina: int = 0) -> int:
        f = flujo(context)
        if "fecha" not in f or "srv" not in f:
            return await expirado(update, context)
        fecha = date.fromisoformat(f["fecha"])
        try:
            ctx = await contexto_cliente(update, context)
            dto = await ejecutar(
                reservas.consultar_franjas_libres,
                ConsultarFranjasCmd(UUID(f["srv"]["id"]), UUID(f["tipo"]["id"]), fecha),
                ctx,
            )
        except ErrorDominio as exc:
            return await error_reserva(update, context, exc)
        except Exception as exc:
            return await falla(update, context, exc)
        f["zona"] = dto.zona_horaria
        f["paso"] = "hora"
        navegacion.pantalla(context, "rv:hora")
        if not dto.inicios:
            await responder(update, mensajes.rv_sin_franjas(fecha))
            return await paso_fecha(update, context)
        horas = [local(i, dto.zona_horaria) for i in dto.inicios]
        pg = paginar(horas, pagina, TAM_HORAS)
        await responder(
            update,
            mensajes.rv_pagina(
                mensajes.rv_elegir_hora(fecha, dto.servicio_nombre), pg.pagina, pg.total_paginas
            ),
            teclados.rv_lista(
                [(mensajes.rv_hora(h), f"{teclados.CB_RV_HORA}{h:%H%M}") for h in pg.items],
                3, teclados.CB_RV_HORA_PAG, pg.pagina, pg.hay_anterior, pg.hay_siguiente,
            ),
        )
        return PASO

    async def horas_pagina(update: Update, context: Ctx) -> int:
        await ack(update)
        return await paso_hora(update, context, entero_del_boton(update, teclados.CB_RV_HORA_PAG))

    async def otra_hora(update: Update, context: Ctx) -> int:
        await ack(update)
        entrar_en(context, "hora")
        return await paso_hora(update, context)

    async def hora_elegida(update: Update, context: Ctx) -> int:
        await ack(update)
        f = flujo(context)
        texto = dato_del_boton(update, teclados.CB_RV_HORA)
        if "fecha" not in f or "zona" not in f:
            return await expirado(update, context)
        try:
            hora = time(int(texto[:2]), int(texto[2:]))
            inicio = datetime.combine(date.fromisoformat(f["fecha"]), hora, tzinfo=ZoneInfo(f["zona"]))
        except ValueError:
            return await expirado(update, context)
        f = entrar_en(context, "obs")
        f["inicio"] = inicio.isoformat()
        return await paso_obs(update, context)

    # ------------------------------------------------------------------ paso 5: observaciones
    async def paso_obs(update: Update, context: Ctx, aviso: str | None = None) -> int:
        f = flujo(context)
        if "inicio" not in f:
            return await expirado(update, context)
        f["paso"] = "obs"
        navegacion.pantalla(context, "rv:obs")
        texto = mensajes.RV_OBSERVACIONES if aviso is None else f"{aviso}\n{mensajes.RV_OBSERVACIONES}"
        await responder(update, texto, teclados.rv_omitir())
        return OBS

    async def obs_recibida(update: Update, context: Ctx) -> int:
        f = flujo(context)
        if "inicio" not in f or f.get("paso") != "obs":
            return await expirado(update, context)
        texto = (update.effective_message.text or "").strip()  # type: ignore[union-attr]
        if len(texto) > OBSERVACIONES_MAX:  # validacion inmediata: se repregunta el mismo paso
            return await paso_obs(update, context, mensajes.RV_OBSERVACIONES_LARGA)
        f["obs"] = texto or None
        return await paso_resumen(update, context)

    async def omitir(update: Update, context: Ctx) -> int:
        await ack(update)
        f = flujo(context)
        if "inicio" not in f:
            return await expirado(update, context)
        f["obs"] = None
        return await paso_resumen(update, context)

    # ------------------------------------------------------------------ paso 6: resumen (BR-08)
    async def paso_resumen(update: Update, context: Ctx) -> int:
        f = flujo(context)
        if "inicio" not in f or "srv" not in f:
            return await expirado(update, context)
        try:
            ctx = await contexto_cliente(update, context)
            r = await ejecutar(
                reservas.preparar_reserva,
                PrepararReservaCmd(
                    UUID(f["srv"]["id"]), UUID(f["tipo"]["id"]), datetime.fromisoformat(f["inicio"]),
                    f.get("obs"),
                ),
                ctx,
            )
        except ErrorDominio as exc:
            return await error_reserva(update, context, exc)
        except Exception as exc:
            return await falla(update, context, exc)
        ini = local(r.inicio, r.zona_horaria)
        f["resumen"] = {
            "token": r.token, "sid": str(r.servicio_id), "tid": str(r.tipo_vehiculo_id),
            "inicio": r.inicio.isoformat(), "obs": r.observaciones,
        }
        f["paso"] = "res"
        navegacion.pantalla(context, "rv:res")
        datos = mensajes.rv_datos(
            r.tipo_vehiculo_nombre, r.servicio_nombre, ini.date(), mensajes.rv_hora(ini), r.precio,
            r.duracion_minutos, r.observaciones,
        )
        await responder(update, mensajes.rv_resumen(datos), teclados.rv_confirmar(r.token))
        return PASO

    # ------------------------------------------------------------------ paso 7: confirmar
    async def confirmar(update: Update, context: Ctx) -> int:
        await ack(update)
        token = dato_del_boton(update, teclados.CB_RV_OK)
        f = context.user_data.get(FLUJO) or {}  # type: ignore[union-attr]
        r = f.get("resumen")
        if not r or r.get("token") != token:
            return await expirado(update, context)
        try:
            ctx = await contexto_cliente(update, context)
            res = await ejecutar(
                reservas.confirmar_reserva,
                ConfirmarReservaCmd(
                    token, UUID(r["sid"]), UUID(r["tid"]), datetime.fromisoformat(r["inicio"]), r["obs"]
                ),
                ctx,
            )
        except ErrorDominio as exc:
            return await error_reserva(update, context, exc)
        except Exception as exc:
            log.error("fallo al confirmar reserva: %s", type(exc).__name__)
            await responder(update, mensajes.RV_ERROR_GUARDADO, teclados.rv_confirmar(token))
            return PASO
        v = res.reserva
        ini = local(v.inicio, v.zona_horaria)
        datos = mensajes.rv_datos(
            v.tipo_vehiculo_nombre, v.servicio_nombre, ini.date(), mensajes.rv_hora(ini), v.precio,
            v.duracion_minutos, v.observaciones,
        )
        # El estado se conserva: un segundo toque en Confirmar reusa el mismo token ("ya estaba registrada").
        f["paso"] = "fin"
        navegacion.pantalla(context, "rv:fin")
        await responder(update, mensajes.rv_confirmada(datos, res.ya_registrada), teclados.rv_fin())
        if not res.ya_registrada:  # SPEC-005: aviso de confirmacion solo de una reserva nueva (AC-005-01)
            await pedir_aviso(None if notificaciones is None else notificaciones.al_confirmar, ctx, v.id)
        return PASO

    async def terminar_y_menu(update: Update, context: Ctx) -> int:
        await ack(update)
        terminar(context)
        await navegacion.ir_a(update, context, navegacion.PRINCIPAL)
        return ConversationHandler.END

    # ------------------------------------------------------------------ errores de dominio por tipo
    async def error_reserva(update: Update, context: Ctx, exc: ErrorDominio) -> int:
        """Mensaje claro por tipo de error y regreso al paso adecuado."""
        f = flujo(context)
        if isinstance(exc, SinCupo):
            return await sin_cupo(update, context, exc)
        if isinstance(exc, (InicioEnElPasado, FueraDeVentana)):
            await responder(update, mensaje_de_error(exc))
            entrar_en(context, "fecha")
            return await paso_fecha(update, context)
        if isinstance(exc, (InicioNoAlineado, FueraDeHorario)):
            await responder(update, mensaje_de_error(exc))
            entrar_en(context, "hora")
            return await paso_hora(update, context)
        if isinstance(exc, ObservacionesInvalidas):
            entrar_en(context, "obs")
            f["inicio"] = f.get("inicio") or (f.get("resumen") or {}).get("inicio")
            return await paso_obs(update, context, mensaje_de_error(exc))
        if isinstance(
            exc, (ServicioInactivo, TipoVehiculoInactivo, SinTarifa, NoEncontrado, SolicitudInvalida)
        ):
            await responder(update, mensaje_de_error(exc))
            context.user_data.pop(FLUJO, None)  # type: ignore[union-attr]
            return await paso_tipo(update, context)
        if exc.codigo == "error_guardado":
            token = (f.get("resumen") or {}).get("token")
            teclado = teclados.rv_confirmar(token) if token else teclados.cancelar()
            await responder(update, mensajes.RV_ERROR_GUARDADO, teclado)
            return PASO
        return await falla(update, context, exc)

    async def sin_cupo(update: Update, context: Ctx, exc: SinCupo) -> int:
        f = flujo(context)
        zona = f.get("zona", "UTC")
        alternativas = [local(a, zona) for a in exc.alternativas]
        f["paso"] = "alt"
        navegacion.pantalla(context, "rv:alt")
        f["alts"] = [a.isoformat() for a in alternativas]
        if not alternativas:
            await responder(update, mensajes.RV_SIN_CUPO_SIN_ALTERNATIVAS, teclados.rv_alternativas([]))
            return PASO
        await responder(
            update, mensajes.RV_SIN_CUPO_ALTERNATIVAS,
            teclados.rv_alternativas([mensajes.rv_hora(a) for a in alternativas]),
        )
        return PASO

    async def alternativa_elegida(update: Update, context: Ctx) -> int:
        await ack(update)
        f = flujo(context)
        try:
            inicio = f["alts"][int(dato_del_boton(update, teclados.CB_RV_ALT))]
        except (KeyError, IndexError, ValueError):
            return await expirado(update, context)
        f["inicio"] = inicio  # reinicia desde el resumen con las mismas observaciones
        f.pop("resumen", None)
        f.pop("alts", None)
        return await paso_resumen(update, context)

    # ------------------------------------------------------------------ cancelar: sube un nivel
    async def cancelar(update: Update, context: Ctx) -> int:
        await ack(update)
        f = context.user_data.get(FLUJO) or {}  # type: ignore[union-attr]
        paso = f.get("paso")
        destino = _PADRE.get(str(paso))
        if destino is None:  # primer paso, final o estado perdido: se sale al menu del cliente
            terminar(context)
            if paso == "tipo":
                await responder(update, mensajes.RV_CANCELADO)
            await navegacion.cancelar(update, context)
            return ConversationHandler.END
        if destino == "tipo":
            context.user_data.pop(FLUJO, None)  # type: ignore[union-attr]
            return await paso_tipo(update, context)
        entrar_en(context, destino)
        if destino == "srv":
            return await paso_servicio(update, context)
        if destino == "fecha":
            return await paso_fecha(update, context)
        if destino == "hora":
            return await paso_hora(update, context)
        return await paso_obs(update, context)

    def cb(fn: Any, patron: str) -> CallbackQueryHandler:
        return CallbackQueryHandler(navegacion.entrada("rv", fn), pattern=patron)  # descarta otros flujos

    acciones = [
        cb(iniciar, f"^{teclados.CB_RV_MENU}$"),
        cb(tipos_pagina, f"^{teclados.CB_RV_TIPO_PAG}\\d{{1,6}}$"),
        cb(tipo_elegido, f"^{teclados.CB_RV_TIPO}{_UUID_RE}$"),
        cb(servicios_pagina, f"^{teclados.CB_RV_SERV_PAG}\\d{{1,6}}$"),
        cb(servicio_elegido, f"^{teclados.CB_RV_SERV}{_UUID_RE}$"),
        cb(fechas_pagina, f"^{teclados.CB_RV_FECHA_PAG}\\d{{1,6}}$"),
        cb(fecha_elegida, f"^{teclados.CB_RV_FECHA}\\d{{4}}-\\d{{2}}-\\d{{2}}$"),
        cb(horas_pagina, f"^{teclados.CB_RV_HORA_PAG}\\d{{1,6}}$"),
        cb(hora_elegida, f"^{teclados.CB_RV_HORA}\\d{{4}}$"),
        cb(omitir, f"^{teclados.CB_RV_OMITIR}$"),
        cb(confirmar, f"^{teclados.CB_RV_OK}[0-9a-fA-F]{{32}}$"),
        cb(alternativa_elegida, f"^{teclados.CB_RV_ALT}\\d{{1,2}}$"),
        cb(otra_hora, f"^{teclados.CB_RV_OTRA}$"),
        cb(terminar_y_menu, f"^{teclados.CB_RV_FIN}$"),
    ]
    conv = ConversationHandler(
        name="rv",
        entry_points=acciones,
        states={
            PASO: acciones,
            OBS: [MessageHandler(filters.TEXT & ~filters.COMMAND, obs_recibida), *acciones],
        },
        fallbacks=[cb(cancelar, f"^{teclados.CB_CANCELAR}$"), CommandHandler("cancelar", cancelar)],
    )
    return [conv]
