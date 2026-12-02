"""Comando /demo_rol (herramienta de demostracion, fuera de las SPEC; ver docs/DEMO.md).

Solo existe si el caso de uso esta compuesto (DEMO_MODE=true). Sin logica de negocio:
pasa el telegram_id de quien escribe y traduce el resultado a mensajes.
"""
from __future__ import annotations

from collections.abc import Callable

from telegram import BotCommand, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

from src.interfaces.telegram import mensajes, teclados
from src.modules.identidad_acceso.application.demo import CambioRolDemoDto
from src.modules.identidad_acceso.domain.errores_demo import (
    LavaderoDemoNoConfigurado,
    ModoDemoDesactivado,
    RolInvalido,
    SinMembresiaDemo,
)
from src.shared.errores import ErrorDominio

CambiarRolDemoFn = Callable[[int, str], CambioRolDemoDto]

USO = (
    "Uso: /demo_rol <cliente|empleado|administrador>\n"
    "Cambia tu rol en el lavadero de demostración."
)

_MENSAJES_ERROR: dict[type[ErrorDominio], str] = {
    ModoDemoDesactivado: "El modo demo no está activo.",
    LavaderoDemoNoConfigurado: "El modo demo no está configurado. Avisa al responsable.",
    RolInvalido: "Rol no válido.\n" + USO,
    SinMembresiaDemo: "No tienes perfil activo en el lavadero demo. Primero abre /start con su enlace.",
}


def mensaje_error_demo(error: ErrorDominio) -> str:
    for tipo, texto in _MENSAJES_ERROR.items():
        if isinstance(error, tipo):
            return texto
    return "No pude cambiar el rol. Intenta de nuevo."


def crear_handler_demo(cambiar_rol_demo: CambiarRolDemoFn) -> CommandHandler:
    async def demo_rol(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if update.effective_user is None or update.message is None:
            return
        args = context.args or []
        if not args:  # sin argumento: botones por rol
            await update.message.reply_text(mensajes.DEMO_ELEGIR_ROL, reply_markup=teclados.demo_roles())
            return
        if len(args) != 1:
            await update.message.reply_text(USO)
            return
        try:
            cambio = cambiar_rol_demo(update.effective_user.id, args[0])
        except ErrorDominio as e:
            await update.message.reply_text(mensaje_error_demo(e))
            return
        await update.message.reply_text(mensajes.demo_rol_cambiado(cambio.rol_anterior, cambio.rol_nuevo))

    return CommandHandler("demo_rol", demo_rol)


def crear_handler_demo_boton(cambiar_rol_demo: CambiarRolDemoFn | None) -> CallbackQueryHandler:
    """Botones dm:<rol>. Con el modo apagado (None) solo avisa; no cambia nada."""

    async def boton(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        if query is None:
            return
        if update.effective_user is None or cambiar_rol_demo is None:
            await query.answer(mensajes.DEMO_NO_ACTIVO, show_alert=True)
            return
        rol = (query.data or "")[len(teclados.CB_DEMO):]
        try:
            cambio = cambiar_rol_demo(update.effective_user.id, rol)
        except ErrorDominio as e:
            await query.answer()
            texto = mensajes.DEMO_BOTON_VIEJO if isinstance(e, RolInvalido) else mensaje_error_demo(e)
            await query.edit_message_text(texto)
            return
        await query.answer()
        await query.edit_message_text(mensajes.demo_rol_cambiado(cambio.rol_anterior, cambio.rol_nuevo))

    return CallbackQueryHandler(boton, pattern=f"^{teclados.CB_DEMO}")


def registrar_demo(application: Application, cambiar_rol_demo: CambiarRolDemoFn | None) -> bool:
    """Registra /demo_rol solo si el modo demo esta compuesto. Devuelve si se registro.

    Con el modo apagado el comando no existe, pero un boton viejo dm:* recibe un aviso.
    """
    application.add_handler(crear_handler_demo_boton(cambiar_rol_demo))
    if cambiar_rol_demo is None:
        return False
    application.add_handler(crear_handler_demo(cambiar_rol_demo))
    return True


def comandos_demo(cambiar_rol_demo: CambiarRolDemoFn | None) -> list[BotCommand]:
    """Comandos a anadir al menu del bot y a /ayuda; vacio con el modo apagado."""
    if cambiar_rol_demo is None:
        return []
    return [BotCommand("demo_rol", "Demo: cambiar mi rol")]
