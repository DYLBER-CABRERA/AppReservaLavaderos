"""Aplicacion de Telegram (long polling, ADR-005). Los casos de uso se inyectan desde bootstrap."""
from __future__ import annotations

import logging

from telegram import BotCommand, Update
from telegram.ext import Application, ApplicationBuilder, ContextTypes

from src.interfaces.telegram import mensajes
from src.interfaces.telegram.handlers.admin import crear_handlers_admin
from src.interfaces.telegram.handlers.comun import crear_handlers
from src.interfaces.telegram.handlers.demo import CambiarRolDemoFn, comandos_demo, registrar_demo
from src.interfaces.telegram.handlers.empleados import crear_handlers_empleados
from src.modules.configuracion.application import ConfiguracionApi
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


def comandos_menu(cambiar_rol_demo: CambiarRolDemoFn | None = None) -> list[BotCommand]:
    """Comandos del menu del bot; /demo_rol solo aparece con el modo demo compuesto."""
    base = [BotCommand("start", "Iniciar"), BotCommand("miid", "Ver mi ID de Telegram")]
    return base + comandos_demo(cambiar_rol_demo)


def crear_aplicacion(
    token: str,
    identidad: IdentidadApi,
    cambiar_rol_demo: CambiarRolDemoFn | None = None,
    configuracion: ConfiguracionApi | None = None,
) -> Application:
    comandos = comandos_menu(cambiar_rol_demo)

    async def publicar_comandos(application: Application) -> None:
        await application.bot.set_my_commands(comandos)

    app = ApplicationBuilder().token(token).post_init(publicar_comandos).build()
    for h in crear_handlers(identidad):
        app.add_handler(h)
    if configuracion is not None:
        for h in crear_handlers_admin(identidad, configuracion):
            app.add_handler(h)
    if getattr(identidad, "vincular_empleado", None) is not None:  # SPEC-013 (ausente en algunas pruebas)
        for h in crear_handlers_empleados(identidad):
            app.add_handler(h)
    registrar_demo(app, cambiar_rol_demo)
    app.add_error_handler(manejar_error)
    return app


def ejecutar_polling(
    token: str,
    identidad: IdentidadApi,
    cambiar_rol_demo: CambiarRolDemoFn | None = None,
    configuracion: ConfiguracionApi | None = None,
) -> None:
    app = crear_aplicacion(token, identidad, cambiar_rol_demo, configuracion)
    app.run_polling(allowed_updates=Update.ALL_TYPES)
