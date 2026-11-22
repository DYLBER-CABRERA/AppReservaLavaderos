"""Menu de administrador: Horarios y puestos (SPEC-012). Solo DTOs <-> mensajes, sin reglas de negocio.

Tres entradas: Puestos (flujo propio, `hp:*`), Horario de atencion (flujo de SPEC-009, `cfg:horario`, sin
duplicar su logica, DEC-046) y Duracion de servicios (atajo a la lista de servicios de SPEC-010, donde se
edita con `EditarServicio`, DEC-042).

Puestos: se valida al instante con `validar_puestos` (1 a 50, solo digitos), se consulta el sobrecupo con el
nuevo valor SOLO si se reduce (la interfaz orquesta `reservas` y `configuracion`, DEC-045), se muestra el
resumen con la advertencia (tope de 10 franjas, DEC-044) y se guarda al confirmar; tras guardar se vuelve a
mostrar el sobrecupo. El administrador y el lavadero los verifica cada caso de uso.
"""
from __future__ import annotations

import logging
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
from src.modules.configuracion.application import (
    ConfiguracionApi,
    ConfiguracionDto,
    ConfigurarPuestosCmd,
    PuestosInvalidos,
    validar_puestos,
)
from src.modules.identidad_acceso.application import IdentidadApi
from src.modules.reservas.application import ReservasApi
from src.shared.contexto import Contexto
from src.shared.errores import ErrorDominio

log = logging.getLogger(__name__)
Ctx = ContextTypes.DEFAULT_TYPE

FLUJO = "hp_flujo"
P_VALOR, P_CONF = range(2)


def crear_handlers_horarios_puestos(
    identidad: IdentidadApi, configuracion: ConfiguracionApi, reservas: ReservasApi
) -> list[Any]:
    async def responder(update: Update, texto: str, teclado: Any = None) -> None:
        if update.effective_message is not None:
            await update.effective_message.reply_text(texto, reply_markup=teclado)

    async def ack(update: Update) -> None:
        if update.callback_query is not None:
            await update.callback_query.answer()

    def flujo(context: Ctx) -> dict[str, Any]:
        return context.user_data.setdefault(FLUJO, {})  # type: ignore[union-attr]

    def terminar(context: Ctx) -> int:
        context.user_data.pop(FLUJO, None)  # type: ignore[union-attr]
        return ConversationHandler.END

    async def falla(update: Update, context: Ctx, exc: Exception) -> int:
        await responder(update, mensaje_de_error(exc))
        return terminar(context)

    async def vencido(update: Update, context: Ctx) -> int:
        await responder(update, mensajes.HP_SESION_PERDIDA)
        return terminar(context)

    async def leer(update: Update, context: Ctx) -> tuple[Contexto, ConfiguracionDto]:
        """Configuracion vigente; el caso de uso exige administrador y lavadero del contexto."""
        ctx = await resolver_contexto(identidad, update, context)
        cfg = await ejecutar(configuracion.ver_configuracion, ctx)
        return ctx, cfg

    def aviso_de(sobrecupo: Any, guardado: bool) -> str:
        return mensajes.hp_sobrecupo(
            [(f.inicio, f.activas) for f in sobrecupo.franjas], sobrecupo.puestos_nuevos, guardado
        )

    # ------------------------------------------------------------------ menu
    async def menu_sin_ack(update: Update, context: Ctx) -> int:
        try:
            _, cfg = await leer(update, context)
        except Exception as exc:
            return await falla(update, context, exc)
        context.user_data[FLUJO] = {}  # type: ignore[index]
        navegacion.pantalla(context, "hp:menu")
        await responder(update, mensajes.hp_menu(cfg.puestos), teclados.menu_horarios_puestos())
        return ConversationHandler.END  # los botones del menu son puntos de entrada

    async def menu(update: Update, context: Ctx) -> int:
        await ack(update)
        return await menu_sin_ack(update, context)

    async def cancelar(update: Update, context: Ctx) -> int:
        await ack(update)
        await navegacion.cancelar(update, context)  # un nivel arriba (P11-11)
        return terminar(context)

    async def volver_a(update: Update, context: Ctx, destino: str) -> None:
        """Dibuja de nuevo el menu (destino de Cancelar)."""
        await menu_sin_ack(update, context)

    navegacion.registrar_principal(identidad)
    navegacion.registrar(("hp",), volver_a)

    # ------------------------------------------------------------------ puestos: pedir el valor
    async def puestos_inicio(update: Update, context: Ctx) -> int:
        await ack(update)
        try:
            _, cfg = await leer(update, context)
        except Exception as exc:
            return await falla(update, context, exc)
        context.user_data[FLUJO] = {"actual": cfg.puestos}  # type: ignore[index]
        navegacion.iniciar_flujo(context, mensajes.CANCELADO_SIN_CAMBIOS, "hp:menu")
        await responder(update, mensajes.hp_pedir_puestos(cfg.puestos), teclados.cancelar())
        return P_VALOR

    async def puestos_valor(update: Update, context: Ctx) -> int:
        f = flujo(context)
        if "actual" not in f:
            return await vencido(update, context)
        try:
            nuevo = validar_puestos(update.effective_message.text or "")  # type: ignore[union-attr]
        except PuestosInvalidos as exc:  # validacion inmediata: se vuelve a pedir ESTE paso
            f.pop("nuevo", None)
            await responder(
                update, mensajes.hp_reintentar_puestos(mensaje_de_error(exc)), teclados.cancelar()
            )
            return P_VALOR
        try:
            ctx, cfg = await leer(update, context)
            actual = cfg.puestos
            aviso = ""
            if nuevo < actual:  # solo al reducir hay que advertir (BR-23)
                sobrecupo = await ejecutar(reservas.consultar_sobrecupo, ctx, nuevo)
                aviso = aviso_de(sobrecupo, guardado=False)
        except Exception as exc:
            return await falla(update, context, exc)
        f["actual"], f["nuevo"] = actual, nuevo
        await responder(update, mensajes.hp_resumen(actual, nuevo, aviso), teclados.hp_guardar())
        return P_CONF

    # ------------------------------------------------------------------ puestos: confirmar
    async def puestos_confirmar(update: Update, context: Ctx) -> int:
        await ack(update)
        f = flujo(context)
        if "nuevo" not in f:
            return await vencido(update, context)
        try:
            ctx = await resolver_contexto(identidad, update, context)
            res = await ejecutar(configuracion.configurar_puestos, ConfigurarPuestosCmd(f["nuevo"]), ctx)
        except PuestosInvalidos as exc:  # no deberia ocurrir: el paso ya se valido
            f.pop("nuevo", None)
            await responder(
                update, mensajes.hp_reintentar_puestos(mensaje_de_error(exc)), teclados.cancelar()
            )
            return P_VALOR
        except ErrorDominio as exc:
            if exc.codigo == "error_guardado":  # valor anterior intacto; el reintento no repide el dato
                await responder(update, mensajes.HP_ERROR_GUARDADO, teclados.hp_guardar())
                return P_CONF
            return await falla(update, context, exc)
        except Exception as exc:
            log.error("fallo al guardar puestos: %s", type(exc).__name__)
            await responder(update, mensajes.HP_ERROR_GUARDADO, teclados.hp_guardar())
            return P_CONF
        aviso = ""
        if res.reducido:  # BR-23: se advierte de nuevo tras guardar; no se cancela nada
            try:
                sobrecupo = await ejecutar(reservas.consultar_sobrecupo, ctx, res.puestos)
                aviso = aviso_de(sobrecupo, guardado=True)
            except Exception as exc:
                log.error("fallo al consultar sobrecupo: %s", type(exc).__name__)
                aviso = "No pudimos revisar las franjas en sobrecupo. Las reservas existentes no se tocaron."
        terminar(context)
        navegacion.pantalla(context, "hp:menu")
        await responder(
            update,
            mensajes.hp_guardado(res.puestos, res.anterior, res.cambio, aviso),
            teclados.menu_horarios_puestos(),
        )
        return ConversationHandler.END

    def cb(fn: Any, patron: str) -> CallbackQueryHandler:
        return CallbackQueryHandler(navegacion.entrada("hp", fn), pattern=patron)  # descarta otros flujos

    acciones = [cb(menu, f"^{teclados.CB_HP_MENU}$"), cb(puestos_inicio, f"^{teclados.CB_HP_PUESTOS}$")]
    conv = ConversationHandler(
        name="hp",
        entry_points=acciones,
        states={
            P_VALOR: [MessageHandler(filters.TEXT & ~filters.COMMAND, puestos_valor)],
            P_CONF: [cb(puestos_confirmar, f"^{teclados.CB_HP_OK}$")],
        },
        fallbacks=[
            cb(cancelar, f"^{teclados.CB_CANCELAR}$"),
            CommandHandler("cancelar", cancelar),
            *acciones,
        ],
    )
    return [conv]
