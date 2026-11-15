"""Aplicacion de Telegram (long polling, ADR-005). Los casos de uso se inyectan desde bootstrap."""
from __future__ import annotations

import logging

from telegram import Update
from telegram.ext import Application, ApplicationBuilder, ContextTypes

from src.interfaces.telegram import mensajes
from src.interfaces.telegram.handlers.comun import crear_handlers
from src.modules.identidad_acceso.application import IdentidadApi

log = logging.getLogger(__name__)


async def manejar_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Errores no previstos (p. ej. BD caida): mensaje generico y log sin datos personales ni traza."""
    log.error("error no controlado: %s", type(context.error).__name__)
    if isinstance(update, Update) and update.effective_message is not None:
        try:
            await update.effective_message.reply_text(mensajes.SERVICIO_NO_DISPONIBLE)
        except Exception as exc:
            log.error("no se pudo avisar al usuario: %s", type(exc).__name__)


def crear_aplicacion(token: str, identidad: IdentidadApi) -> Application:
    app = ApplicationBuilder().token(token).build()
    for h in crear_handlers(identidad):
        app.add_handler(h)
    app.add_error_handler(manejar_error)
    return app


def ejecutar_polling(token: str, identidad: IdentidadApi) -> None:
    crear_aplicacion(token, identidad).run_polling(allowed_updates=Update.ALL_TYPES)
