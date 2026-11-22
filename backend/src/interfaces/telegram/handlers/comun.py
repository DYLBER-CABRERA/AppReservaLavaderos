"""Handlers comunes: /start, registro por nombre, /miid y menu por rol (SPEC-015)."""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from typing import Any
from uuid import UUID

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
from src.modules.identidad_acceso.application import (
    EstadoInicio,
    IdentidadApi,
    IniciarBotCmd,
    RegistrarClienteCmd,
)
from src.shared.contexto import Contexto
from src.shared.errores import ErrorDominio

log = logging.getLogger(__name__)

NOMBRE = 0
LAVADERO_ACTIVO = "lavadero_activo"  # lo guarda /start con enlace explicito
_PENDIENTE = "lavadero_pendiente"

Ctx = ContextTypes.DEFAULT_TYPE


async def ejecutar[T](fn: Callable[..., T], *args: Any) -> T:
    """Unico puente sincrono -> asincrono: los casos de uso corren en un hilo."""
    return await asyncio.to_thread(fn, *args)


async def _responder(update: Update, texto: str, teclado: Any = None) -> None:
    if update.effective_message is not None:
        await update.effective_message.reply_text(texto, reply_markup=teclado)


async def resolver_contexto(identidad: IdentidadApi, update: Update, context: Any) -> Contexto:
    """Contexto del usuario: lavadero de `user_data` o, si falta (p. ej. tras reiniciar el bot), su unica
    membresia activa (DEC-020). Con varias, `iniciar_bot` falla y se le pide /start <id>.
    El rol lo valida el caso de uso."""
    user = update.effective_user
    assert user is not None
    guardado = context.user_data.get(LAVADERO_ACTIVO)
    if guardado:
        lavadero_id = UUID(str(guardado))
    else:
        res = await ejecutar(identidad.iniciar_bot, IniciarBotCmd(user.id, None))
        lavadero_id = res.lavadero_id
    return await ejecutar(identidad.resolver_contexto, user.id, lavadero_id)


def crear_handlers(api: IdentidadApi) -> list[Any]:
    async def start(update: Update, context: Ctx) -> int:
        user = update.effective_user
        if user is None:
            return ConversationHandler.END
        from src.interfaces.telegram.handlers import navegacion  # import local: navegacion usa este modulo

        navegacion.abrir_pantalla(update, context)  # /start abre otro flujo: se descartan los flujos de texto
        context.user_data.pop(_PENDIENTE, None)  # type: ignore[union-attr]
        payload = " ".join(context.args).strip() if context.args else None
        try:
            res = await ejecutar(api.iniciar_bot, IniciarBotCmd(user.id, payload or None))
        except ErrorDominio as exc:
            await _responder(update, mensaje_de_error(exc))
            return ConversationHandler.END
        if res.estado == EstadoInicio.REQUIERE_NOMBRE:
            context.user_data[_PENDIENTE] = str(res.lavadero_id)  # type: ignore[index]
            await _responder(update, mensajes.PEDIR_NOMBRE, teclados.cancelar())
            return NOMBRE
        assert res.rol is not None
        if payload:  # enlace explicito: el menu de administrador opera sobre este lavadero
            context.user_data["lavadero_activo"] = str(res.lavadero_id)  # type: ignore[index]
        await _responder(update, mensajes.bienvenida(res.nombre, res.rol), teclados.menu_por_rol(res.rol))
        return ConversationHandler.END

    async def recibir_nombre(update: Update, context: Ctx) -> int:
        user = update.effective_user
        texto = update.effective_message.text if update.effective_message else None
        pendiente = context.user_data.get(_PENDIENTE)  # type: ignore[union-attr]
        if user is None or not pendiente:
            await _responder(update, mensajes.SIN_ENLACE)
            return ConversationHandler.END
        try:
            perfil = await ejecutar(
                api.registrar_cliente, RegistrarClienteCmd(user.id, UUID(pendiente), texto or "")
            )
        except ErrorDominio as exc:
            if exc.codigo == "validacion":  # nombre invalido: se vuelve a pedir
                await _responder(update, mensaje_de_error(exc), teclados.cancelar())
                return NOMBRE
            context.user_data.pop(_PENDIENTE, None)  # type: ignore[union-attr]
            await _responder(update, mensaje_de_error(exc))
            return ConversationHandler.END
        except Exception as exc:  # backend caido: permitir reintentar (flujo de excepcion HU-C09)
            log.error("fallo al registrar: %s", type(exc).__name__)
            await _responder(update, mensajes.REINTENTAR_NOMBRE, teclados.cancelar())
            return NOMBRE
        context.user_data.pop(_PENDIENTE, None)  # type: ignore[union-attr]
        await _responder(
            update,
            mensajes.bienvenida(perfil.nombre, perfil.rol, nuevo=perfil.creado),
            teclados.menu_por_rol(perfil.rol),
        )
        return ConversationHandler.END

    async def nombre_no_texto(update: Update, context: Ctx) -> int:
        await _responder(update, mensajes.NOMBRE_NO_TEXTO, teclados.cancelar())
        return NOMBRE

    async def cancelar(update: Update, context: Ctx) -> int:
        context.user_data.pop(_PENDIENTE, None)  # type: ignore[union-attr]
        if update.callback_query is not None:
            await update.callback_query.answer()
        await _responder(update, mensajes.CANCELADO)
        return ConversationHandler.END

    async def miid(update: Update, context: Ctx) -> None:
        user = update.effective_user
        if user is None:
            return
        tid = await ejecutar(api.obtener_mi_id, user.id)
        await _responder(update, mensajes.mi_id(tid))

    async def proximamente(update: Update, context: Ctx) -> None:
        if update.callback_query is not None:
            await update.callback_query.answer(mensajes.PROXIMAMENTE, show_alert=True)

    registro = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            NOMBRE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, recibir_nombre),
                MessageHandler(~filters.COMMAND, nombre_no_texto),
            ]
        },
        fallbacks=[
            CommandHandler("start", start),
            CommandHandler("cancelar", cancelar),
            CallbackQueryHandler(cancelar, pattern=f"^{teclados.CB_CANCELAR}$"),
        ],
    )
    return [
        registro,
        CommandHandler("miid", miid),
        CallbackQueryHandler(proximamente, pattern=f"^{teclados.CB_PROX}"),
    ]
