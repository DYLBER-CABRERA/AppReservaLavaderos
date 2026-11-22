"""Navegacion de Cancelar en los flujos del administrador (P11-11).

Cancelar sube UN nivel:
- en un paso de entrada o confirmacion de un flujo: se aborta sin guardar y se vuelve a la pantalla desde
  la que se inicio (`aborta=True`, destino = pantalla de origen);
- en un menu, lista o detalle: se sube a su pantalla padre (`aborta=False`, destino = padre);
- sin estado en memoria (reinicio del bot): menu principal del rol del usuario.

Todos los flujos comparten el callback `cancelar`; el destino vive en `user_data` (clave NAV) y lo fija
cada pantalla al mostrarse. Una "pantalla" se identifica con el mismo `callback_data` que la abre
(p. ej. `srv:lista`, `srv:ver:<id>`, `tar:tp:0:<id>`), asi cada modulo sabe volver a dibujarla.
Aqui no hay logica de negocio: solo a donde lleva Cancelar.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from telegram import Update
from telegram.ext import CallbackQueryHandler, CommandHandler, ContextTypes

from src.interfaces.telegram import mensajes, teclados
from src.interfaces.telegram.errores import mensaje_de_error
from src.interfaces.telegram.handlers.comun import resolver_contexto
from src.modules.identidad_acceso.application import IdentidadApi

Ctx = ContextTypes.DEFAULT_TYPE
Renderizador = Callable[[Update, Any, str], Awaitable[None]]

NAV = "nav_cancelar"
PRINCIPAL = "principal"
# Datos en memoria de cada flujo del administrador; Cancelar los descarta todos (un texto posterior
# a un flujo cancelado cae en "pantalla no vigente" en vez de seguir un paso viejo).
FLUJOS = ("cfg_flujo", "emp_flujo", "srv_flujo", "cat_flujo", "hp_flujo")

_RENDER: dict[str, Renderizador] = {}


def registrar(prefijos: tuple[str, ...], fn: Renderizador) -> None:
    """Cada modulo registra como volver a dibujar sus pantallas (por prefijo del id de pantalla)."""
    for p in prefijos:
        _RENDER[p] = fn


def pantalla(context: Any, actual: str) -> None:
    """Se muestra un menu, lista o detalle: Cancelar sube a su padre."""
    context.user_data[NAV] = {"actual": actual, "aborta": False}


def descartar_flujos(context: Any) -> None:
    """Olvida los flujos en curso (incluido el de reservar): al abrir otra funcionalidad del cliente un paso
    viejo no debe interceptar Cancelar."""
    for clave in (*FLUJOS, "rv_flujo"):
        context.user_data.pop(clave, None)


def iniciar_flujo(context: Any, texto: str, origen: str) -> None:
    """Empieza un flujo de entrada/confirmacion: Cancelar lo aborta y vuelve a `origen`."""
    context.user_data[NAV] = {"actual": origen, "aborta": True, "texto": texto}


def origen_o(context: Any, validos: tuple[str, ...], defecto: str) -> str:
    """Pantalla actual si empieza por alguno de `validos`; si no, `defecto`."""
    nav = context.user_data.get(NAV) or {}
    actual = str(nav.get("actual", ""))
    return actual if actual.startswith(validos) else defecto


def padre(actual: str) -> str:
    """Pantalla a la que sube Cancelar desde un menu, lista o detalle."""
    if actual in ("srv:menu", "tar:menu") or actual.startswith(("tip:lista", "tip:pg:", "tar:sp:")):
        return "cat:menu"
    if actual.startswith(("srv:lista", "srv:pg:")):
        return "srv:menu"
    if actual.startswith("srv:ver:"):
        return "srv:lista"
    if actual.startswith("tip:ver:"):
        return "tip:lista"
    if actual.startswith(("tar:tp:", "tar:s:")):
        return "tar:menu"
    if actual.startswith(("emp:lista", "emp:pg:")):
        return "emp:menu"
    if actual.startswith("tf:sv|"):  # servicio -> lista de servicios (misma pagina)
        return f"tf:l:{actual.split('|')[1]}"
    if actual.startswith("tf:rs|"):  # precio del par -> servicio
        return actual.replace("tf:rs|", "tf:sv|", 1)
    if actual.startswith(("mr:prox:", "mr:hist:")):
        return "mr:menu"
    if actual.startswith("mr:det|"):  # detalle -> la lista de la que vino
        return actual.split("|")[1]
    return PRINCIPAL  # cfg:menu, emp:menu, cat:menu y cualquier otra


async def _responder(update: Update, texto: str, teclado: Any = None) -> None:
    if update.effective_message is not None:
        await update.effective_message.reply_text(texto, reply_markup=teclado)


async def ir_a(update: Update, context: Any, destino: str) -> None:
    fn = _RENDER.get(destino.split(":")[0]) if destino != PRINCIPAL else _RENDER.get(PRINCIPAL)
    if fn is None:
        fn = _RENDER.get(PRINCIPAL)
        destino = PRINCIPAL
    if fn is None:  # sin ningun modulo registrado: no hay a donde ir
        return
    await fn(update, context, destino)


async def cancelar(update: Update, context: Any) -> None:
    """Cancelar un nivel (no hace ack: lo hace quien llama). Aborta el flujo en curso sin guardar nada."""
    nav = context.user_data.get(NAV) or {}
    for clave in FLUJOS:
        context.user_data.pop(clave, None)
    context.user_data.pop(NAV, None)
    actual = nav.get("actual")
    if not actual:  # estado perdido: menu principal
        destino = PRINCIPAL
    elif nav.get("aborta"):
        await _responder(update, str(nav.get("texto") or mensajes.CANCELADO_SIN_CAMBIOS))
        destino = str(actual)
    else:
        destino = padre(str(actual))
    await ir_a(update, context, destino)


def registrar_principal(identidad: IdentidadApi) -> None:
    """Menu principal segun el rol (resuelto por el caso de uso, nunca asumido)."""

    async def principal(update: Update, context: Any, destino: str) -> None:
        try:
            ctx = await resolver_contexto(identidad, update, context)
        except Exception as exc:
            await _responder(update, mensaje_de_error(exc))
            return
        pantalla(context, PRINCIPAL)
        await _responder(update, mensajes.MENU_PRINCIPAL, teclados.menu_por_rol(ctx.rol))

    _RENDER[PRINCIPAL] = principal


def crear_handlers_navegacion(identidad: IdentidadApi) -> list[Any]:
    """Cancelar fuera de cualquier conversacion (estado perdido tras reiniciar): se registra al final."""
    registrar_principal(identidad)

    async def boton(update: Update, context: Ctx) -> None:
        if update.callback_query is not None:
            await update.callback_query.answer()
        await cancelar(update, context)

    async def comando(update: Update, context: Ctx) -> None:
        await cancelar(update, context)

    return [
        CallbackQueryHandler(boton, pattern=f"^{teclados.CB_CANCELAR}$"),
        CommandHandler("cancelar", comando),
    ]
