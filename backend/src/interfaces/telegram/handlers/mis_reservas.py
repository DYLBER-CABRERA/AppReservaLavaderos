"""Mis reservas (SPEC-006) y modificar o cancelar (SPEC-004) del CLIENTE. Solo DTOs <-> mensajes.

Menu (Proximas / Historial) -> lista de 5 por pagina (el backend pagina en SQL y acota la pagina) -> detalle.
El rol cliente, la membresia dueña y el lavadero los exige cada caso de uso (`ListarMisReservas`,
`ObtenerMiReserva`); aqui solo se pasa el contexto resuelto. Callbacks: `mr:menu`, `mr:prox:<n>`,
`mr:hist:a:<n>` (todas), `mr:hist:r:<n>` (solo realizadas) y `mr:d:<id>`; todos <= 64 bytes. El id de la
reserva solo viaja en `callback_data`, nunca en el texto. Un fallo del backend ofrece Reintentar con el
mismo callback.

SPEC-004: el detalle de una reserva `confirmada` ofrece "Modificar fecha" (`mr:mod:<id>` -> fecha `mr:md:` ->
hora `mr:h:HHMM` -> resumen "antes -> despues" -> `mr:mok:<id>:<AAAAMMDDHHMM>`)
y "Cancelar esta reserva" (`mr:cx:<id>` ->
`mr:cok:<id>`). El estado de la modificacion vive en `user_data["mr_mod"]` y se conserva tras confirmar
para que un segundo toque llegue al backend (que responde "ya estaba ..."). Las reglas (plazo, estado, cupo,
ventana) las decide el backend; aqui solo se traducen sus errores. Tras un cambio real (no en "ya estaba ...")
se pide el aviso al cliente a `NotificacionesApi` (SPEC-005, AC-004-19), de mejor esfuerzo.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, time, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from telegram import Update
from telegram.ext import CallbackQueryHandler, ContextTypes

from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.avisos import pedir_aviso
from src.interfaces.telegram.errores import mensaje_de_error
from src.interfaces.telegram.handlers import navegacion
from src.interfaces.telegram.handlers.comun import ejecutar, resolver_contexto
from src.modules.configuracion.application import ConfiguracionApi
from src.modules.identidad_acceso.application import IdentidadApi
from src.modules.notificaciones.application import NotificacionesApi
from src.modules.reservas.application import (
    ConsultarFranjasModificarCmd,
    EstadoReserva,
    FueraDeHorario,
    FueraDeVentana,
    InicioEnElPasado,
    InicioNoAlineado,
    ModificarReservaCmd,
    ReservasApi,
    SinCambios,
    SinCupo,
    VistaReservas,
)
from src.shared.clock import Clock, RelojSistema
from src.shared.contexto import Contexto, Rol
from src.shared.errores import ErrorDominio, NoEncontrado
from src.shared.paginacion import paginar

log = logging.getLogger(__name__)
Ctx = ContextTypes.DEFAULT_TYPE

FLUJO = "mr_flujo"
MOD = "mr_mod"  # SPEC-004: estado de la modificacion en curso
TAM_FECHAS = 7
TAM_HORAS = 12
_UUID_RE = "[0-9a-fA-F-]{36}"
LISTA_DEFECTO = f"{teclados.CB_MR_HIST}a:0"
_TITULOS = {
    VistaReservas.PROXIMAS: "Próximas reservas",
    VistaReservas.HISTORIAL: "Historial de reservas",
    VistaReservas.REALIZADAS: "Servicios realizados",
}
_FILTROS = {VistaReservas.PROXIMAS: None, VistaReservas.HISTORIAL: "a", VistaReservas.REALIZADAS: "r"}
_VACIOS = {
    VistaReservas.PROXIMAS: mensajes.MR_SIN_PROXIMAS,
    VistaReservas.HISTORIAL: mensajes.MR_SIN_RESERVAS,
    VistaReservas.REALIZADAS: mensajes.MR_SIN_REALIZADAS,
}


def crear_handlers_mis_reservas(
    identidad: IdentidadApi, reservas: ReservasApi, configuracion: ConfiguracionApi | None = None,
    reloj: Clock | None = None, notificaciones: NotificacionesApi | None = None,
) -> list[Any]:
    reloj = reloj or RelojSistema()

    async def responder(update: Update, texto: str, teclado: Any = None) -> None:
        if update.effective_message is not None:
            await update.effective_message.reply_text(texto, reply_markup=teclado)

    async def ack(update: Update) -> None:
        if update.callback_query is not None:
            await update.callback_query.answer()

    def dato(update: Update, prefijo: str) -> str:
        return update.callback_query.data.removeprefix(prefijo)  # type: ignore[union-attr]

    async def error(update: Update, exc: Exception, reintento: str) -> None:
        """Mensaje claro sin trazas; un fallo del backend ofrece Reintentar (AC-006-13)."""
        texto = mensaje_de_error(exc)
        teclado = None if isinstance(exc, ErrorDominio) else teclados.reintentar(reintento)
        await responder(update, texto, teclado)

    def lista_actual(context: Ctx) -> str:
        return str((context.user_data.get(FLUJO) or {}).get("lista", LISTA_DEFECTO))  # type: ignore[union-attr]

    # ------------------------------------------------------------------ menu
    async def mostrar_menu(update: Update, context: Ctx) -> None:
        navegacion.pantalla(context, "mr:menu")
        await responder(update, mensajes.MR_MENU, teclados.mr_menu())

    async def menu(update: Update, context: Ctx) -> None:
        await ack(update)
        navegacion.abrir_pantalla(update, context)  # un flujo viejo no debe interceptar Cancelar ni texto
        try:  # AC-006-09: el menu tambien exige rol cliente (mismo mensaje que las listas)
            ctx = await resolver_contexto(identidad, update, context)
            await ejecutar(identidad.autorizacion.exigir, ctx, Rol.CLIENTE)
        except Exception as exc:
            await error(update, exc, teclados.CB_MR_MENU)
            return
        await mostrar_menu(update, context)

    # ------------------------------------------------------------------ lista
    async def mostrar_lista(update: Update, context: Ctx, vista: VistaReservas, pagina: int) -> None:
        filtro = _FILTROS[vista]
        prefijo = teclados.CB_MR_PROX if filtro is None else f"{teclados.CB_MR_HIST}{filtro}:"
        reintento = f"{prefijo}{pagina}"
        try:
            ctx = await resolver_contexto(identidad, update, context)
            res = await ejecutar(
                reservas.listar_mis_reservas, ctx, vista, pagina, mensajes.MR_TAMANO_PAGINA
            )
        except Exception as exc:
            await error(update, exc, reintento)
            return
        actual = f"{prefijo}{res.pagina}"  # el backend acota la pagina fuera de rango (AC-006-01)
        navegacion.pantalla(context, actual)
        context.user_data[FLUJO] = {"lista": actual}  # type: ignore[index]
        if not res.items:
            await responder(update, _VACIOS[vista], teclados.mr_vacia(filtro))
            return
        lineas = [
            mensajes.mr_linea(
                res.pagina * mensajes.MR_TAMANO_PAGINA + i + 1,
                r.inicio.astimezone(ZoneInfo(r.zona_horaria)), r.servicio_nombre, r.tipo_vehiculo_nombre,
                r.estado, r.precio,
            )
            for i, r in enumerate(res.items)
        ]
        etiquetas = [
            (str(r.id), f"{res.pagina * mensajes.MR_TAMANO_PAGINA + i + 1}. "
             f"{r.inicio.astimezone(ZoneInfo(r.zona_horaria)):%d/%m %H:%M} {r.servicio_nombre}")
            for i, r in enumerate(res.items)
        ]
        await responder(
            update,
            mensajes.mr_lista(_TITULOS[vista], lineas, res.pagina, res.total_paginas),
            teclados.mr_lista(etiquetas, prefijo, res.pagina, res.hay_anterior, res.hay_siguiente, filtro),
        )

    async def proximas(update: Update, context: Ctx) -> None:
        await ack(update)
        pagina = _entero(dato(update, teclados.CB_MR_PROX))
        await mostrar_lista(update, context, VistaReservas.PROXIMAS, pagina)

    async def historial(update: Update, context: Ctx) -> None:
        await ack(update)
        filtro, _, pagina = dato(update, teclados.CB_MR_HIST).partition(":")
        vista = VistaReservas.REALIZADAS if filtro == "r" else VistaReservas.HISTORIAL
        await mostrar_lista(update, context, vista, _entero(pagina))

    # ------------------------------------------------------------------ detalle
    async def mostrar_detalle(update: Update, context: Ctx, rid: UUID, lista: str) -> None:
        try:
            ctx = await resolver_contexto(identidad, update, context)
            r = await ejecutar(reservas.obtener_mi_reserva, ctx, rid)
        except NoEncontrado:  # ajena o inexistente: no se revela cual (AC-006-08); se vuelve a la lista
            await responder(update, errores.NO_ENCONTRADO)
            await ir_a_lista(update, context, lista)
            return
        except Exception as exc:
            await error(update, exc, f"{teclados.CB_MR_DET}{rid}")
            return
        zona = ZoneInfo(r.zona_horaria)
        navegacion.pantalla(context, f"mr:det|{lista}|{rid}")
        await responder(
            update,
            mensajes.mr_detalle(
                r.servicio_nombre, r.tipo_vehiculo_nombre, r.inicio.astimezone(zona), r.fin.astimezone(zona),
                r.duracion_minutos, r.precio, r.estado, r.observaciones,
            ),
            # SPEC-004 / DEC-062: las acciones solo en `confirmada`; el backend decide igualmente
            teclados.mr_detalle(lista, str(r.id), r.estado == EstadoReserva.CONFIRMADA.value),
        )

    async def detalle(update: Update, context: Ctx) -> None:
        await ack(update)
        try:
            rid = UUID(dato(update, teclados.CB_MR_DET))
        except ValueError:
            await responder(update, errores.NO_ENCONTRADO)
            return
        await mostrar_detalle(update, context, rid, lista_actual(context))

    # ================================================================== SPEC-004: modificar y cancelar
    async def contexto_cliente(update: Update, context: Ctx) -> Contexto:
        """El caso de uso de autorizacion exige rol cliente y membresia activa en el lavadero."""
        ctx = await resolver_contexto(identidad, update, context)
        await ejecutar(identidad.autorizacion.exigir, ctx, Rol.CLIENTE)
        return ctx

    async def aviso(update: Update, texto: str) -> None:
        """Responde el boton con una alerta (paso ya no vigente): ningun boton queda mudo."""
        if update.callback_query is not None:
            await update.callback_query.answer(texto, show_alert=True)

    def estado_mod(context: Ctx) -> dict[str, Any] | None:
        return context.user_data.get(MOD)  # type: ignore[union-attr]

    def local(dt: datetime, zona: str) -> datetime:
        return dt.astimezone(ZoneInfo(zona))

    def id_de(update: Update, prefijo: str) -> UUID | None:
        try:
            return UUID(dato(update, prefijo))
        except ValueError:
            return None

    async def terminar_mod(update: Update, context: Ctx, texto: str) -> None:
        context.user_data.pop(MOD, None)  # type: ignore[union-attr]
        navegacion.pantalla(context, "mr:fin")
        await responder(update, texto, teclados.mr_fin())

    async def reserva_ajena(update: Update, context: Ctx, lista: str) -> None:
        """Inexistente o ajena: misma respuesta, se vuelve a la lista (BR-01, P0-07)."""
        context.user_data.pop(MOD, None)  # type: ignore[union-attr]
        await responder(update, errores.NO_ENCONTRADO)
        await ir_a_lista(update, context, lista)

    # ------------------------------------------------------------------ modificar: entrada y fecha
    async def mod_iniciar(update: Update, context: Ctx) -> None:
        rid = id_de(update, teclados.CB_MR_MOD)
        if rid is None or configuracion is None:
            await aviso(update, mensajes.MR_NO_VIGENTE)
            return
        await ack(update)
        lista = lista_actual(context)
        try:
            ctx = await contexto_cliente(update, context)
            r = await ejecutar(reservas.obtener_mi_reserva, ctx, rid)
        except NoEncontrado:
            await reserva_ajena(update, context, lista)
            return
        except Exception as exc:
            await error(update, exc, f"{teclados.CB_MR_MOD}{rid}")
            return
        zona = r.zona_horaria
        context.user_data[MOD] = {  # type: ignore[index]
            "rid": str(rid), "lista": lista, "zona": zona, "servicio": r.servicio_nombre,
            "actual": local(r.inicio, zona).isoformat(),
        }
        # Cancelar en cualquier paso aborta sin cambios y vuelve al detalle de la reserva
        navegacion.iniciar_flujo(context, mensajes.CANCELADO_SIN_CAMBIOS, f"mr:det|{lista}|{rid}")
        await paso_mod_fecha(update, context, 0)

    async def paso_mod_fecha(update: Update, context: Ctx, pagina: int) -> None:
        st = estado_mod(context)
        if st is None or configuracion is None:
            await aviso(update, mensajes.MR_NO_VIGENTE)
            return
        try:
            ctx = await contexto_cliente(update, context)
            cfg = await ejecutar(configuracion.lectura.consultar, ctx.lavadero_id)
        except Exception as exc:
            await error(update, exc, f"{teclados.CB_MR_MFECHA_PAG}{pagina}")
            return
        ahora = reloj.ahora().astimezone(ZoneInfo(cfg.zona_horaria))
        desde = (ahora + timedelta(hours=cfg.reglas.min_anticipacion_horas)).date()
        hasta = (ahora + timedelta(days=cfg.reglas.max_anticipacion_dias)).date()
        dias: list[date] = []
        d = desde
        while d <= hasta:  # solo dias con atencion dentro de la ventana
            if any(t.apertura is not None for t in cfg.horario.tramos_del_dia(d.weekday())):
                dias.append(d)
            d += timedelta(days=1)
        st["zona"] = cfg.zona_horaria
        st.pop("fecha", None)
        st.pop("inicio", None)
        if not dias:
            await responder(update, mensajes.MR_MOD_SIN_FECHAS, teclados.cancelar())
            return
        pg = paginar(dias, pagina, TAM_FECHAS)
        await responder(
            update,
            mensajes.rv_pagina(
                mensajes.mr_mod_elegir_fecha(st["servicio"], datetime.fromisoformat(st["actual"])),
                pg.pagina, pg.total_paginas,
            ),
            teclados.rv_lista(
                [(mensajes.rv_fecha_corta(x), f"{teclados.CB_MR_MFECHA}{x.isoformat()}") for x in pg.items],
                2, teclados.CB_MR_MFECHA_PAG, pg.pagina, pg.hay_anterior, pg.hay_siguiente,
            ),
        )

    async def mod_fechas_pagina(update: Update, context: Ctx) -> None:
        if estado_mod(context) is None:
            await aviso(update, mensajes.MR_NO_VIGENTE)
            return
        await ack(update)
        await paso_mod_fecha(update, context, _entero(dato(update, teclados.CB_MR_MFECHA_PAG)))

    async def mod_fecha_elegida(update: Update, context: Ctx) -> None:
        st = estado_mod(context)
        try:
            fecha: date | None = date.fromisoformat(dato(update, teclados.CB_MR_MFECHA))
        except ValueError:
            fecha = None
        if st is None or fecha is None:
            await aviso(update, mensajes.MR_NO_VIGENTE)
            return
        await ack(update)
        st["fecha"] = fecha.isoformat()
        st.pop("inicio", None)
        await paso_mod_hora(update, context, 0)

    # ------------------------------------------------------------------ modificar: hora
    async def paso_mod_hora(update: Update, context: Ctx, pagina: int) -> None:
        st = estado_mod(context)
        if st is None or "fecha" not in st:
            await aviso(update, mensajes.MR_NO_VIGENTE)
            return
        fecha = date.fromisoformat(st["fecha"])
        try:
            ctx = await contexto_cliente(update, context)
            dto = await ejecutar(
                reservas.consultar_franjas_para_modificar,
                ConsultarFranjasModificarCmd(UUID(st["rid"]), fecha), ctx,
            )
        except Exception as exc:
            await error_mod(update, context, exc, f"{teclados.CB_MR_MFECHA}{fecha.isoformat()}")
            return
        st["zona"] = dto.zona_horaria
        if not dto.inicios:
            await responder(update, mensajes.rv_sin_franjas(fecha))
            await paso_mod_fecha(update, context, 0)
            return
        horas = [local(i, dto.zona_horaria) for i in dto.inicios]
        pg = paginar(horas, pagina, TAM_HORAS)
        await responder(
            update,
            mensajes.rv_pagina(
                mensajes.rv_elegir_hora(fecha, dto.servicio_nombre), pg.pagina, pg.total_paginas
            ),
            teclados.rv_lista(
                [(mensajes.rv_hora(h), f"{teclados.CB_MR_HORA}{h:%H%M}") for h in pg.items],
                3, teclados.CB_MR_HORA_PAG, pg.pagina, pg.hay_anterior, pg.hay_siguiente,
            ),
        )

    async def mod_horas_pagina(update: Update, context: Ctx) -> None:
        st = estado_mod(context)
        if st is None or "fecha" not in st:
            await aviso(update, mensajes.MR_NO_VIGENTE)
            return
        await ack(update)
        await paso_mod_hora(update, context, _entero(dato(update, teclados.CB_MR_HORA_PAG)))

    async def mod_hora_elegida(update: Update, context: Ctx) -> None:
        st = estado_mod(context)
        texto = dato(update, teclados.CB_MR_HORA)
        try:
            hora = time(int(texto[:2]), int(texto[2:]))
            inicio = datetime.combine(
                date.fromisoformat(st["fecha"]), hora, tzinfo=ZoneInfo(st["zona"])  # type: ignore[index]
            )
        except (ValueError, KeyError, TypeError):
            await aviso(update, mensajes.MR_NO_VIGENTE)
            return
        await ack(update)
        await paso_mod_resumen(update, context, inicio)

    # ------------------------------------------------------------------ modificar: resumen (BR-08)
    async def paso_mod_resumen(update: Update, context: Ctx, inicio: datetime) -> None:
        st = estado_mod(context)
        if st is None:
            await aviso(update, mensajes.MR_NO_VIGENTE)
            return
        try:
            ctx = await contexto_cliente(update, context)
            res = await ejecutar(
                reservas.preparar_modificacion, ModificarReservaCmd(UUID(st["rid"]), inicio), ctx
            )
        except Exception as exc:
            await error_mod(update, context, exc, f"{teclados.CB_MR_HORA}{inicio:%H%M}")
            return
        r = res.reserva
        st["inicio"] = inicio.isoformat()
        st.pop("alts", None)
        await responder(
            update,
            mensajes.mr_mod_resumen(
                r.servicio_nombre, r.tipo_vehiculo_nombre, local(r.inicio, r.zona_horaria),
                local(res.inicio_nuevo, r.zona_horaria), r.precio,
            ),
            teclados.mr_mod_confirmar(st["rid"], inicio),
        )

    async def mod_alternativa(update: Update, context: Ctx) -> None:
        st = estado_mod(context)
        try:
            inicio = datetime.fromisoformat(
                st["alts"][int(dato(update, teclados.CB_MR_ALT))]  # type: ignore[index]
            )
        except (KeyError, IndexError, ValueError, TypeError):
            await aviso(update, mensajes.MR_NO_VIGENTE)
            return
        await ack(update)
        await paso_mod_resumen(update, context, inicio)

    # ------------------------------------------------------------------ modificar: confirmar
    async def mod_confirmar(update: Update, context: Ctx) -> None:
        st = estado_mod(context)
        texto_id, _, token = dato(update, teclados.CB_MR_MOK).partition(":")
        try:
            rid: UUID | None = UUID(texto_id)
        except ValueError:
            rid = None
        # el boton solo actua si lleva la hora vigente; uno viejo no llama al backend
        vigente = (
            st is not None and rid is not None and st.get("rid") == str(rid) and "inicio" in st
            and token == f"{datetime.fromisoformat(st['inicio']):%Y%m%d%H%M}"
        )
        if not vigente or st is None or rid is None:
            await aviso(update, mensajes.MR_NO_VIGENTE)
            return
        await ack(update)
        try:
            ctx = await contexto_cliente(update, context)
            res = await ejecutar(
                reservas.confirmar_modificacion,
                ModificarReservaCmd(rid, datetime.fromisoformat(st["inicio"])), ctx,
            )
        except Exception as exc:
            reintento = teclados.mr_mok_callback(str(rid), datetime.fromisoformat(st["inicio"]))
            await error_mod(update, context, exc, reintento)
            return
        r = res.reserva
        # El estado se conserva: un segundo toque llega al backend y responde "ya estaba modificada".
        navegacion.pantalla(context, "mr:fin")
        await responder(
            update,
            mensajes.mr_mod_hecha(
                r.servicio_nombre, local(r.inicio, r.zona_horaria), local(r.fin, r.zona_horaria),
                res.ya_modificada,
            ),
            teclados.mr_fin(),
        )
        if not res.ya_modificada:  # SPEC-005: aviso de cambio solo si hubo cambio real (AC-004-19)
            await pedir_aviso(None if notificaciones is None else notificaciones.al_modificar, ctx, r.id)

    async def error_mod(update: Update, context: Ctx, exc: Exception, reintento: str) -> None:
        """Traduce el error del caso de uso y vuelve al paso adecuado; un fallo tecnico ofrece Reintentar."""
        st = estado_mod(context) or {}
        if isinstance(exc, SinCupo):
            alts = [local(a, st.get("zona", "UTC")) for a in exc.alternativas]
            st["alts"] = [a.isoformat() for a in alts]
            if not alts:
                await responder(
                    update, mensajes.RV_SIN_CUPO_SIN_ALTERNATIVAS, teclados.mr_mod_alternativas([])
                )
                return
            await responder(
                update, mensajes.RV_SIN_CUPO_ALTERNATIVAS,
                teclados.mr_mod_alternativas([mensajes.rv_hora(a) for a in alts]),
            )
        elif isinstance(exc, (InicioEnElPasado, FueraDeVentana)):
            await responder(update, mensaje_de_error(exc))
            await paso_mod_fecha(update, context, 0)
        elif isinstance(exc, (InicioNoAlineado, FueraDeHorario, SinCambios)):
            await responder(update, mensaje_de_error(exc))
            await paso_mod_hora(update, context, 0)
        elif isinstance(exc, NoEncontrado):
            await reserva_ajena(update, context, str(st.get("lista", LISTA_DEFECTO)))
        elif isinstance(exc, ErrorDominio) and exc.codigo != "error_guardado":
            await terminar_mod(update, context, mensaje_de_error(exc))
        else:  # fallo tecnico (ErrorGuardado u otro): la reserva original queda intacta (AC-004-17)
            if not isinstance(exc, ErrorDominio):
                log.error("fallo al modificar: %s", type(exc).__name__)
            await responder(update, mensajes.MR_MOD_ERROR_GUARDADO, teclados.reintentar(reintento))

    # ------------------------------------------------------------------ cancelar reserva
    async def cx_pedir(update: Update, context: Ctx) -> None:
        await ack(update)
        rid = id_de(update, teclados.CB_MR_CX)
        lista = lista_actual(context)
        if rid is None:
            await responder(update, errores.NO_ENCONTRADO)
            return
        try:
            ctx = await contexto_cliente(update, context)
            r = await ejecutar(reservas.preparar_cancelacion, rid, ctx)
        except NoEncontrado:
            await reserva_ajena(update, context, lista)
            return
        except ErrorDominio as exc:  # no confirmada, fuera de plazo...: se explica
            await responder(update, mensaje_de_error(exc), teclados.mr_fin())
            return
        except Exception as exc:
            await error(update, exc, f"{teclados.CB_MR_CX}{rid}")
            return
        navegacion.iniciar_flujo(context, mensajes.CANCELADO_SIN_CAMBIOS, f"mr:det|{lista}|{rid}")
        await responder(
            update,
            mensajes.mr_cx_resumen(
                r.servicio_nombre, r.tipo_vehiculo_nombre, local(r.inicio, r.zona_horaria), r.precio
            ),
            teclados.mr_cx_confirmar(str(rid)),
        )

    async def cx_confirmar(update: Update, context: Ctx) -> None:
        await ack(update)
        rid = id_de(update, teclados.CB_MR_COK)
        lista = lista_actual(context)
        if rid is None:
            await responder(update, errores.NO_ENCONTRADO)
            return
        reintento = teclados.reintentar(f"{teclados.CB_MR_COK}{rid}")
        try:
            ctx = await contexto_cliente(update, context)
            res = await ejecutar(reservas.confirmar_cancelacion, rid, ctx)
        except NoEncontrado:
            await reserva_ajena(update, context, lista)
            return
        except ErrorDominio as exc:
            if exc.codigo == "error_guardado":  # AC-004-17: la reserva queda intacta
                await responder(update, mensajes.MR_CX_ERROR_GUARDADO, reintento)
            else:
                await responder(update, mensaje_de_error(exc), teclados.mr_fin())
            return
        except Exception as exc:
            log.error("fallo al cancelar reserva: %s", type(exc).__name__)
            await responder(update, mensajes.MR_CX_ERROR_GUARDADO, reintento)
            return
        r = res.reserva
        context.user_data.pop(MOD, None)  # type: ignore[union-attr]
        navegacion.pantalla(context, "mr:fin")
        await responder(
            update,
            mensajes.mr_cx_hecha(r.servicio_nombre, local(r.inicio, r.zona_horaria), res.ya_cancelada),
            teclados.mr_fin(),
        )
        if not res.ya_cancelada:  # SPEC-005: aviso de cancelacion solo si hubo cambio real (AC-004-19)
            await pedir_aviso(None if notificaciones is None else notificaciones.al_cancelar, ctx, r.id)

    # ------------------------------------------------------------------ Cancelar: destino de cada pantalla
    async def ir_a_lista(update: Update, context: Ctx, destino: str) -> None:
        if destino.startswith(teclados.CB_MR_PROX):
            pagina = _entero(destino.removeprefix(teclados.CB_MR_PROX))
            await mostrar_lista(update, context, VistaReservas.PROXIMAS, pagina)
            return
        filtro, _, pagina = destino.removeprefix(teclados.CB_MR_HIST).partition(":")
        vista = VistaReservas.REALIZADAS if filtro == "r" else VistaReservas.HISTORIAL
        await mostrar_lista(update, context, vista, _entero(pagina))

    async def volver_a(update: Update, context: Ctx, destino: str) -> None:
        if destino.startswith("mr:det|"):  # abortar modificar o cancelar: de nuevo el detalle
            _, lista, rid = destino.split("|")
            await mostrar_detalle(update, context, UUID(rid), lista)
        elif destino.startswith((teclados.CB_MR_PROX, teclados.CB_MR_HIST)):
            await ir_a_lista(update, context, destino)
        else:  # mr:menu y cualquier otro
            await mostrar_menu(update, context)

    navegacion.registrar_principal(identidad)
    navegacion.registrar(("mr",), volver_a)

    def cb(fn: Any, patron: str) -> CallbackQueryHandler:
        # Todo boton descarta los flujos de texto pendientes de otras conversaciones (BUG-012-02)
        return CallbackQueryHandler(navegacion.entrada(None, fn), pattern=patron)

    return [
        cb(menu, f"^{teclados.CB_MR_MENU}$"),
        cb(proximas, f"^{teclados.CB_MR_PROX}\\d{{1,6}}$"),
        cb(historial, f"^{teclados.CB_MR_HIST}[ar]:\\d{{1,6}}$"),
        cb(detalle, f"^{teclados.CB_MR_DET}{_UUID_RE}$"),
        cb(mod_iniciar, f"^{teclados.CB_MR_MOD}{_UUID_RE}$"),
        cb(mod_fechas_pagina, f"^{teclados.CB_MR_MFECHA_PAG}\\d{{1,6}}$"),
        cb(mod_fecha_elegida, f"^{teclados.CB_MR_MFECHA}\\d{{4}}-\\d{{2}}-\\d{{2}}$"),
        cb(mod_horas_pagina, f"^{teclados.CB_MR_HORA_PAG}\\d{{1,6}}$"),
        cb(mod_hora_elegida, f"^{teclados.CB_MR_HORA}\\d{{4}}$"),
        cb(mod_alternativa, f"^{teclados.CB_MR_ALT}\\d{{1,2}}$"),
        cb(mod_confirmar, f"^{teclados.CB_MR_MOK}{_UUID_RE}:\d{{12}}$"),
        cb(cx_pedir, f"^{teclados.CB_MR_CX}{_UUID_RE}$"),
        cb(cx_confirmar, f"^{teclados.CB_MR_COK}{_UUID_RE}$"),
    ]


def _entero(texto: str) -> int:
    try:
        return max(int(texto), 0)
    except ValueError:
        return 0
