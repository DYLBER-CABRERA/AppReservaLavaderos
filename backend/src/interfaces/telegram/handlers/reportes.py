"""Reportes del administrador (SPEC-014). Solo DTOs <-> mensajes: el calculo vive en `consultas`.

"Reportes" -> elegir periodo: "Hoy", "Ultimos 7 dias", "Ultimos 30 dias", "Este mes" (`rp:p:<opcion>`, el
periodo lo calcula `periodo_rapido` con la fecha local del lavadero) o "Rango de fechas" (`rp:rango`, paso de
texto `dd/mm/aaaa dd/mm/aaaa` validado al instante con `parsear_periodo`, que repregunta con el motivo) ->
Resumen (`rp:r:AAAAMMDD:AAAAMMDD:<pagina>`): la pagina 1 trae las cuatro secciones y las siguientes el conteo
por dia; el periodo viaja en el boton (DEC-092), asi Anterior/Siguiente y "Actualizar" (que relee la base,
AC-014-14) no dependen del estado en memoria. Ningun mensaje supera 4096 caracteres (BR-21).

El rol administrador lo exige cada caso de uso (`periodo_rapido`, `generar_reporte`; al abrir el menu y el
paso de texto, `autorizacion.exigir`). Cancelar sube un nivel: reporte -> periodo -> menu principal; en el
paso de texto aborta sin generar nada. El paso de texto es la conversacion `rp` (estado en
`user_data["rp_flujo"]`), registrada en `navegacion.CONVERSACIONES`.
"""
from __future__ import annotations

import logging
import re
from datetime import date
from typing import Any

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
from src.interfaces.telegram.errores import mensaje_de_error
from src.interfaces.telegram.handlers import navegacion
from src.interfaces.telegram.handlers.comun import ejecutar, resolver_contexto
from src.modules.consultas.application import ConsultasApi, OpcionPeriodo, PeriodoInvalido, parsear_periodo
from src.modules.identidad_acceso.application import IdentidadApi
from src.shared.contexto import Rol
from src.shared.errores import ErrorDominio
from src.shared.paginacion import LIMITE_TELEGRAM

log = logging.getLogger(__name__)
Ctx = ContextTypes.DEFAULT_TYPE

FLUJO = "rp_flujo"
RANGO = 0
_VER = re.compile(r"^(\d{8}):(\d{8}):(\d{1,6})$")
_FALLOS_TECNICOS = ("error_reporte", "error_guardado")


def _fecha(texto: str) -> date | None:
    try:
        return date(int(texto[:4]), int(texto[4:6]), int(texto[6:]))
    except ValueError:
        return None


def crear_handlers_reportes(identidad: IdentidadApi, consultas: ConsultasApi) -> list[Any]:
    async def responder(update: Update, texto: str, teclado: Any = None) -> None:
        if update.effective_message is not None:
            if len(texto) > LIMITE_TELEGRAM:  # BR-21: red de seguridad; el reporte ya va paginado
                texto = texto[: LIMITE_TELEGRAM - 1] + "…"
            await update.effective_message.reply_text(texto, reply_markup=teclado)

    async def ack(update: Update, texto: str | None = None) -> None:
        if update.callback_query is not None:
            await update.callback_query.answer(texto, show_alert=texto is not None)

    def dato(update: Update, prefijo: str) -> str:
        return update.callback_query.data.removeprefix(prefijo)  # type: ignore[union-attr]

    async def error(update: Update, exc: Exception, reintento: str) -> None:
        """Errores de permiso: mensaje claro. Fallo tecnico: Reintentar y ningun dato parcial (AC-014-16)."""
        if isinstance(exc, ErrorDominio) and exc.codigo not in _FALLOS_TECNICOS:
            await responder(update, mensaje_de_error(exc))
            return
        if not isinstance(exc, ErrorDominio):
            log.error("fallo al generar el reporte: %s", type(exc).__name__)
        await responder(update, mensajes.RP_ERROR, teclados.reintentar(reintento))

    # ------------------------------------------------------------------ elegir periodo
    async def mostrar_menu(update: Update, context: Ctx) -> None:
        try:
            ctx = await resolver_contexto(identidad, update, context)
            await ejecutar(identidad.autorizacion.exigir, ctx, Rol.ADMINISTRADOR)  # AC-014-12
        except Exception as exc:
            await error(update, exc, teclados.CB_RP_MENU)
            return
        navegacion.pantalla(context, teclados.CB_RP_MENU)
        await responder(update, mensajes.RP_MENU, teclados.rp_menu())

    async def menu(update: Update, context: Ctx) -> int:
        await ack(update)
        context.user_data.pop(FLUJO, None)  # type: ignore[union-attr]
        await mostrar_menu(update, context)
        return ConversationHandler.END

    async def periodo(update: Update, context: Ctx) -> int:
        try:
            opcion = OpcionPeriodo(dato(update, teclados.CB_RP_PERIODO))
        except ValueError:
            await ack(update, mensajes.RP_NO_VIGENTE)
            return ConversationHandler.END
        await ack(update)
        context.user_data.pop(FLUJO, None)  # type: ignore[union-attr]
        try:
            ctx = await resolver_contexto(identidad, update, context)
            p = await ejecutar(consultas.periodo_rapido, ctx, opcion)  # fecha local del lavadero (AC-014-15)
        except Exception as exc:
            await error(update, exc, f"{teclados.CB_RP_PERIODO}{opcion.value}")
            return ConversationHandler.END
        await mostrar_reporte(update, context, p.desde, p.hasta, 0)
        return ConversationHandler.END

    # ------------------------------------------------------------------ rango de fechas (texto)
    async def rango(update: Update, context: Ctx) -> int:
        await ack(update)
        try:
            ctx = await resolver_contexto(identidad, update, context)
            await ejecutar(identidad.autorizacion.exigir, ctx, Rol.ADMINISTRADOR)
        except Exception as exc:
            await error(update, exc, teclados.CB_RP_RANGO)
            return ConversationHandler.END
        context.user_data[FLUJO] = {"paso": "rango"}  # type: ignore[index]
        navegacion.iniciar_flujo(context, mensajes.RP_CANCELADO, teclados.CB_RP_MENU)  # Cancelar -> periodo
        await responder(update, mensajes.RP_PEDIR_RANGO, teclados.cancelar())
        return RANGO

    async def rango_recibido(update: Update, context: Ctx) -> int:
        if FLUJO not in context.user_data:  # type: ignore[operator]
            await responder(update, mensajes.RP_NO_VIGENTE)
            return ConversationHandler.END
        texto = (update.effective_message.text or "") if update.effective_message else ""
        try:
            desde, hasta = parsear_periodo(texto)
        except PeriodoInvalido as exc:  # validacion inmediata: motivo y se repregunta (AC-014-02, AC-014-04)
            await responder(update, mensajes.rp_periodo_invalido(exc.mensaje), teclados.cancelar())
            return RANGO
        context.user_data.pop(FLUJO, None)  # type: ignore[union-attr]
        await mostrar_reporte(update, context, desde, hasta, 0)
        return ConversationHandler.END

    # ------------------------------------------------------------------ reporte paginado
    async def mostrar_reporte(update: Update, context: Ctx, desde: date, hasta: date, pagina: int) -> None:
        reintento = teclados.rp_ver_callback(desde, hasta, pagina)
        try:
            ctx = await resolver_contexto(identidad, update, context)
            rep = await ejecutar(consultas.generar_reporte, ctx, desde, hasta)  # lectura en vivo (AC-014-14)
        except PeriodoInvalido as exc:  # p. ej. un boton forjado con mas de 366 dias: no se genera nada
            motivo = mensajes.rp_periodo_invalido(exc.mensaje).split("\n")[0]
            await responder(update, motivo, teclados.rp_menu())
            navegacion.pantalla(context, teclados.CB_RP_MENU)
            return
        except Exception as exc:
            await error(update, exc, reintento)
            return
        paginas = mensajes.rp_paginas(rep)
        n = min(max(pagina, 0), len(paginas) - 1)
        navegacion.pantalla(context, teclados.rp_ver_callback(desde, hasta, n))
        await responder(
            update,
            mensajes.rv_pagina(paginas[n], n, len(paginas)),
            teclados.rp_reporte(desde, hasta, n, len(paginas)),
        )

    async def ver(update: Update, context: Ctx) -> int:
        m = _VER.match(dato(update, teclados.CB_RP_VER))
        desde = _fecha(m.group(1)) if m else None
        hasta = _fecha(m.group(2)) if m else None
        if m is None or desde is None or hasta is None:  # fecha inexistente en un boton forjado
            await ack(update, mensajes.RP_NO_VIGENTE)
            return ConversationHandler.END
        await ack(update)
        context.user_data.pop(FLUJO, None)  # type: ignore[union-attr]
        await mostrar_reporte(update, context, desde, hasta, int(m.group(3)))
        return ConversationHandler.END

    # ------------------------------------------------------------------ Cancelar: destino de cada pantalla
    async def volver_a(update: Update, context: Ctx, destino: str) -> None:
        es_reporte = destino.startswith(teclados.CB_RP_VER)
        m = _VER.match(destino.removeprefix(teclados.CB_RP_VER)) if es_reporte else None
        desde = _fecha(m.group(1)) if m else None
        hasta = _fecha(m.group(2)) if m else None
        if m is not None and desde is not None and hasta is not None:
            await mostrar_reporte(update, context, desde, hasta, int(m.group(3)))
        else:  # rp:menu y cualquier otro
            await mostrar_menu(update, context)

    navegacion.registrar_principal(identidad)
    navegacion.registrar(("rp",), volver_a)

    async def cancelar(update: Update, context: Ctx) -> int:
        await ack(update)
        await navegacion.cancelar(update, context)
        return ConversationHandler.END

    def cb(fn: Any, patron: str) -> CallbackQueryHandler:
        return CallbackQueryHandler(navegacion.entrada("rp", fn), pattern=patron)

    acciones = [
        cb(menu, f"^{teclados.CB_RP_MENU}$"),
        cb(periodo, f"^{teclados.CB_RP_PERIODO}[a-z0-9]{{1,4}}$"),
        cb(rango, f"^{teclados.CB_RP_RANGO}$"),
        cb(ver, f"^{teclados.CB_RP_VER}\\d{{8}}:\\d{{8}}:\\d{{1,6}}$"),
    ]
    conv = ConversationHandler(
        name="rp",
        entry_points=acciones,
        states={RANGO: [MessageHandler(filters.TEXT & ~filters.COMMAND, rango_recibido), *acciones]},
        fallbacks=[cb(cancelar, f"^{teclados.CB_CANCELAR}$"), CommandHandler("cancelar", cancelar)],
    )
    return [conv]
