"""Ver disponibilidad (SPEC-002): consulta informativa del CLIENTE. Solo DTOs <-> mensajes.

Servicio activo (`dp:menu`, `dp:sp:<pag>`) -> fecha de la ventana de reservar (`dp:f:<servicio_id>:<pag>`)
-> inicios libres del dia en lineas de 6 horas (`dp:d:<servicio_id>:AAAA-MM-DD`) con "Actualizar", "Otra
fecha" y "Reservar este servicio" (abre el flujo de SPEC-003 desde el principio, DEC-096). La disponibilidad
depende del servicio y no del tipo de vehiculo: no se pide tipo ni tarifa (DEC-094). Sin cupo ese dia se
sugieren hasta 5 fechas con cupo (`sugerir_fechas_con_cupo`) como botones; sin ninguna, "No hay disponibilidad
en los proximos N dias" sin botones de fecha (AC-002-02, AC-002-03).

Sin estado en memoria (DEC-093): el servicio y la fecha viajan en cada boton; no hay paso de texto, asi que no
hay conversacion, pero todos los botones pasan por el descarte central de flujos. Cancelar sube un nivel:
horas -> fechas -> servicios -> menu del cliente. Rol cliente, lavadero y servicio los exigen los casos de uso
(`consultar_disponibilidad`, `sugerir_fechas_con_cupo`) y `autorizacion.exigir` en las lecturas del catalogo.
"""
from __future__ import annotations

import logging
import re
from datetime import date, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from telegram import Update
from telegram.ext import CallbackQueryHandler, ContextTypes

from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.errores import mensaje_de_error
from src.interfaces.telegram.handlers import navegacion
from src.interfaces.telegram.handlers.comun import ejecutar, resolver_contexto
from src.modules.catalogo.application import CatalogoApi
from src.modules.configuracion.application import ConfiguracionApi
from src.modules.identidad_acceso.application import IdentidadApi
from src.modules.reservas.application import FueraDeHorario, FueraDeVentana, ReservasApi, ServicioInactivo
from src.shared.clock import Clock, RelojSistema
from src.shared.contexto import Contexto, Rol
from src.shared.errores import ErrorDominio, NoEncontrado
from src.shared.paginacion import LIMITE_TELEGRAM, paginar

log = logging.getLogger(__name__)
Ctx = ContextTypes.DEFAULT_TYPE

TAM_SERVICIOS = 8
TAM_FECHAS = 7
_UUID_RE = "[0-9a-fA-F-]{36}"
_FECHAS = re.compile(rf"^({_UUID_RE}):(\d{{1,6}})$")
_DIA = re.compile(rf"^({_UUID_RE}):(\d{{4}}-\d{{2}}-\d{{2}})$")


def crear_handlers_disponibilidad(
    identidad: IdentidadApi, catalogo: CatalogoApi, configuracion: ConfiguracionApi, reservas: ReservasApi,
    reloj: Clock | None = None,
) -> list[Any]:
    reloj = reloj or RelojSistema()

    async def responder(update: Update, texto: str, teclado: Any = None) -> None:
        if update.effective_message is not None:
            if len(texto) > LIMITE_TELEGRAM:  # BR-21: red de seguridad (como maximo 48 horas por dia)
                texto = texto[: LIMITE_TELEGRAM - 1] + "…"
            await update.effective_message.reply_text(texto, reply_markup=teclado)

    async def ack(update: Update, texto: str | None = None) -> None:
        if update.callback_query is not None:
            await update.callback_query.answer(texto, show_alert=texto is not None)

    def dato(update: Update, prefijo: str) -> str:
        return update.callback_query.data.removeprefix(prefijo)  # type: ignore[union-attr]

    async def error(update: Update, exc: Exception, reintento: str) -> None:
        """Permiso o perfil: mensaje claro. Fallo tecnico: mensaje sin trazas y Reintentar (AC-002-13)."""
        if isinstance(exc, ErrorDominio) and exc.codigo != "error_guardado":
            await responder(update, mensaje_de_error(exc))
            return
        if not isinstance(exc, ErrorDominio):
            log.error("fallo al consultar disponibilidad: %s", type(exc).__name__)
        await responder(update, mensajes.DP_ERROR, teclados.reintentar(reintento))

    async def contexto_cliente(update: Update, context: Ctx) -> Contexto:
        ctx = await resolver_contexto(identidad, update, context)
        await ejecutar(identidad.autorizacion.exigir, ctx, Rol.CLIENTE)  # AC-002-10
        return ctx

    # ------------------------------------------------------------------ servicios
    async def mostrar_servicios(update: Update, context: Ctx, pagina: int) -> None:
        try:
            ctx = await contexto_cliente(update, context)
            servicios = await ejecutar(catalogo.lectura.servicios_activos, ctx.lavadero_id)
        except Exception as exc:
            await error(update, exc, f"{teclados.CB_DP_SPAG}{pagina}")
            return
        pg = paginar(servicios, pagina, TAM_SERVICIOS)
        navegacion.pantalla(context, f"{teclados.CB_DP_SPAG}{pg.pagina}")
        if not servicios:
            await responder(update, mensajes.DP_SIN_SERVICIOS, teclados.volver())
            return
        base = pg.pagina * TAM_SERVICIOS
        lineas = [
            mensajes.dp_servicio_linea(base + i + 1, s.nombre, s.duracion_min) for i, s in enumerate(pg.items)
        ]
        await responder(
            update,
            mensajes.rv_pagina(
                "\n".join([mensajes.DP_ELEGIR_SERVICIO, *lineas]), pg.pagina, pg.total_paginas
            ),
            teclados.rv_lista(
                [(s.nombre[:40], teclados.dp_fechas_callback(str(s.id))) for s in pg.items], 1,
                teclados.CB_DP_SPAG, pg.pagina, pg.hay_anterior, pg.hay_siguiente,
            ),
        )

    async def menu(update: Update, context: Ctx) -> None:
        await ack(update)
        await mostrar_servicios(update, context, 0)

    async def servicios_pagina(update: Update, context: Ctx) -> None:
        await ack(update)
        await mostrar_servicios(update, context, _entero(dato(update, teclados.CB_DP_SPAG)))

    async def servicio_no_disponible(update: Update, context: Ctx, exc: Exception) -> None:
        """Inexistente o de otro lavadero: "no encontrado"; inactivo: "ya no esta disponible" (AC-002-09).
        En ambos casos se vuelve a la lista vigente."""
        texto = errores.NO_ENCONTRADO if isinstance(exc, NoEncontrado) else mensajes.RV_SERVICIO_INACTIVO
        await responder(update, texto)
        await mostrar_servicios(update, context, 0)

    # ------------------------------------------------------------------ fechas
    async def mostrar_fechas(update: Update, context: Ctx, sid: UUID, pagina: int) -> None:
        try:
            ctx = await contexto_cliente(update, context)
            s = await ejecutar(catalogo.lectura.servicio, ctx.lavadero_id, sid)
            if s.lavadero_id != ctx.lavadero_id:  # P0-07: misma respuesta que un id inexistente
                raise NoEncontrado("Servicio no encontrado")
            if not s.activo:
                raise ServicioInactivo("El servicio ya no esta disponible")
            cfg = await ejecutar(configuracion.lectura.consultar, ctx.lavadero_id)
        except (NoEncontrado, ServicioInactivo) as exc:
            await servicio_no_disponible(update, context, exc)
            return
        except Exception as exc:
            await error(update, exc, teclados.dp_fechas_callback(str(sid), pagina))
            return
        # Dias con atencion dentro de la ventana de reservar, en la zona del lavadero (como en SPEC-003,
        # P03-31); el backend valida igualmente la fecha elegida (FueraDeVentana / FueraDeHorario).
        ahora = reloj.ahora().astimezone(ZoneInfo(cfg.zona_horaria))
        desde = (ahora + timedelta(hours=cfg.reglas.min_anticipacion_horas)).date()
        hasta = (ahora + timedelta(days=cfg.reglas.max_anticipacion_dias)).date()
        candidatos = [desde + timedelta(days=i) for i in range((hasta - desde).days + 1)]
        horario = cfg.horario
        dias = [
            d for d in candidatos if any(t.apertura is not None for t in horario.tramos_del_dia(d.weekday()))
        ]
        pg = paginar(dias, pagina, TAM_FECHAS)
        navegacion.pantalla(context, teclados.dp_fechas_callback(str(sid), pg.pagina))
        if not dias:
            await responder(update, mensajes.RV_SIN_FECHAS, teclados.cancelar())
            return
        await responder(
            update,
            mensajes.rv_pagina(
                mensajes.dp_elegir_fecha(s.nombre, s.duracion_min), pg.pagina, pg.total_paginas
            ),
            teclados.rv_lista(
                [(mensajes.rv_fecha_corta(d), teclados.dp_dia_callback(str(sid), d)) for d in pg.items], 2,
                f"{teclados.CB_DP_FECHAS}{sid}:", pg.pagina, pg.hay_anterior, pg.hay_siguiente,
            ),
        )

    async def fechas(update: Update, context: Ctx) -> None:
        m = _FECHAS.match(dato(update, teclados.CB_DP_FECHAS))
        if m is None:
            await ack(update, mensajes.DP_NO_VIGENTE)
            return
        await ack(update)
        await mostrar_fechas(update, context, UUID(m.group(1)), _entero(m.group(2)))

    # ------------------------------------------------------------------ horas libres de un dia
    async def mostrar_dia(update: Update, context: Ctx, sid: UUID, fecha: date) -> None:
        reintento = teclados.dp_dia_callback(str(sid), fecha)
        try:
            ctx = await resolver_contexto(identidad, update, context)
            dto = await ejecutar(reservas.consultar_disponibilidad, ctx, sid, fecha)  # lee la base (DEC-097)
            sug = await ejecutar(reservas.sugerir_fechas_con_cupo, ctx, sid, fecha) if dto.sin_cupo else None
        except (NoEncontrado, ServicioInactivo) as exc:
            await servicio_no_disponible(update, context, exc)
            return
        except (FueraDeVentana, FueraDeHorario) as exc:  # boton viejo: la fecha ya no se ofrece (AC-002-06)
            texto = mensajes.DP_DIA_SIN_ATENCION if isinstance(exc, FueraDeHorario) else mensaje_de_error(exc)
            await responder(update, texto)
            await mostrar_fechas(update, context, sid, 0)
            return
        except Exception as exc:
            await error(update, exc, reintento)
            return
        navegacion.pantalla(context, reintento)
        if sug is None:
            horas = [mensajes.rv_hora(i.astimezone(ZoneInfo(dto.zona_horaria))) for i in dto.inicios]
            await responder(
                update, mensajes.dp_horas(dto.servicio_nombre, fecha, dto.duracion_minutos, horas),
                teclados.dp_horas(str(sid), fecha),
            )
        elif sug.sin_disponibilidad:  # AC-002-03: sin botones de fecha
            await responder(
                update, mensajes.dp_sin_disponibilidad(dto.servicio_nombre, fecha, sug.dias_ventana),
                teclados.dp_sin_disponibilidad(str(sid), fecha),
            )
        else:  # AC-002-02: hasta 5 otras fechas con cupo, como botones que abren esa fecha
            await responder(
                update, mensajes.dp_sin_cupo(dto.servicio_nombre, fecha),
                teclados.dp_sugerencias(str(sid), [(mensajes.rv_fecha_corta(f), f) for f in sug.fechas]),
            )

    async def dia(update: Update, context: Ctx) -> None:
        m = _DIA.match(dato(update, teclados.CB_DP_DIA))
        try:
            fecha = date.fromisoformat(m.group(2)) if m else None
        except ValueError:
            fecha = None
        if m is None or fecha is None:  # fecha inexistente en un boton forjado
            await ack(update, mensajes.DP_NO_VIGENTE)
            return
        await ack(update)
        await mostrar_dia(update, context, UUID(m.group(1)), fecha)

    # ------------------------------------------------------------------ Cancelar: destino de cada pantalla
    async def volver_a(update: Update, context: Ctx, destino: str) -> None:
        resto = destino.removeprefix(teclados.CB_DP_FECHAS)
        m = _FECHAS.match(resto) if destino.startswith(teclados.CB_DP_FECHAS) else None
        if m is not None:
            await mostrar_fechas(update, context, UUID(m.group(1)), _entero(m.group(2)))
        else:  # dp:menu, dp:sp:<n> y cualquier otro
            await mostrar_servicios(update, context, 0)

    navegacion.registrar_principal(identidad)
    navegacion.registrar(("dp",), volver_a)

    def cb(fn: Any, patron: str) -> CallbackQueryHandler:
        # Todo boton descarta los flujos de texto pendientes de otras conversaciones (BUG-012-02)
        return CallbackQueryHandler(navegacion.entrada(None, fn), pattern=patron)

    return [
        cb(menu, f"^{teclados.CB_DP_MENU}$"),
        cb(servicios_pagina, f"^{teclados.CB_DP_SPAG}\\d{{1,6}}$"),
        cb(fechas, f"^{teclados.CB_DP_FECHAS}{_UUID_RE}:\\d{{1,6}}$"),
        cb(dia, f"^{teclados.CB_DP_DIA}{_UUID_RE}:\\d{{4}}-\\d{{2}}-\\d{{2}}$"),
    ]


def _entero(texto: str) -> int:
    try:
        return max(int(texto), 0)
    except ValueError:
        return 0
