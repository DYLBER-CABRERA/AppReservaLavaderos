"""Menu de administrador: Empleados (SPEC-013). Solo DTOs <-> mensajes; las reglas viven en el backend.

Listar (paginado, BR-21), vincular (ID numerico + nombre opcional, con confirmacion) y desactivar
(boton por empleado, con confirmacion). Cada paso verifica rol y lavadero en el caso de uso.
Los botones de listado tambien son puntos de entrada: tras reiniciar el bot siguen funcionando.
"""
from __future__ import annotations

import logging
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
from src.interfaces.telegram.handlers import navegacion
from src.interfaces.telegram.handlers.comun import ejecutar, resolver_contexto
from src.modules.identidad_acceso.application import (
    DesactivarEmpleadoCmd,
    IdentidadApi,
    VincularEmpleadoCmd,
)
from src.modules.identidad_acceso.domain.modelo import normalizar_nombre, parsear_telegram_id
from src.shared.contexto import Contexto
from src.shared.errores import ErrorDominio

log = logging.getLogger(__name__)
Ctx = ContextTypes.DEFAULT_TYPE

FLUJO = "emp_flujo"
TAMANO_PAGINA = 10

(MENU, LISTA, PEDIR_ID, PEDIR_NOMBRE, CONF_VIN, CONF_DES) = range(6)


def crear_handlers_empleados(identidad: IdentidadApi) -> list[Any]:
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
        """Error que cierra el flujo."""
        await responder(update, mensaje_de_error(exc))
        return terminar(context)

    async def vencido(update: Update, context: Ctx) -> int:
        await responder(update, mensajes.EMP_SESION_PERDIDA)
        return terminar(context)

    async def ctx_admin(update: Update, context: Ctx) -> Contexto:
        return await resolver_contexto(identidad, update, context)

    # ------------------------------------------------------------------ menu y listado
    async def menu(update: Update, context: Ctx) -> int:
        await ack(update)
        return await menu_sin_ack(update, context)

    async def menu_sin_ack(update: Update, context: Ctx) -> int:
        try:
            ctx = await ctx_admin(update, context)
            await ejecutar(identidad.listar_empleados, ctx, 0, 1)  # el caso de uso exige administrador
        except Exception as exc:
            return await falla(update, context, exc)
        context.user_data[FLUJO] = {}  # type: ignore[index]
        navegacion.pantalla(context, "emp:menu")
        await responder(update, mensajes.EMP_MENU, teclados.menu_empleados())
        return MENU

    async def mostrar_lista(update: Update, context: Ctx, pagina: int) -> int:
        try:
            ctx = await ctx_admin(update, context)
            res = await ejecutar(identidad.listar_empleados, ctx, pagina, TAMANO_PAGINA)
        except Exception as exc:
            return await falla(update, context, exc)
        f = flujo(context)
        f["nombres"] = {str(e.usuario_id): e.nombre for e in res.items}
        if not res.items:
            navegacion.pantalla(context, "emp:menu")
            await responder(update, mensajes.EMP_SIN_EMPLEADOS, teclados.menu_empleados())
            return MENU
        navegacion.pantalla(context, f"emp:pg:{res.pagina}")
        base = res.pagina * TAMANO_PAGINA
        lineas = [
            mensajes.emp_linea(base + i + 1, e.nombre, e.telegram_id, e.activo)
            for i, e in enumerate(res.items)
        ]
        activos = [(str(e.usuario_id), e.nombre) for e in res.items if e.activo]
        await responder(
            update,
            mensajes.emp_lista(lineas, res.pagina, res.total_paginas, res.total_items),
            teclados.lista_empleados(activos, res.pagina, res.hay_anterior, res.hay_siguiente),
        )
        return LISTA

    async def lista_inicial(update: Update, context: Ctx) -> int:
        await ack(update)
        return await mostrar_lista(update, context, 0)

    async def lista_pagina(update: Update, context: Ctx) -> int:
        await ack(update)
        try:
            pagina = int(update.callback_query.data.removeprefix(teclados.CB_EMP_PAG))  # type: ignore[union-attr]
        except ValueError:
            return await vencido(update, context)
        return await mostrar_lista(update, context, max(pagina, 0))

    async def cancelar(update: Update, context: Ctx) -> int:
        await ack(update)
        await navegacion.cancelar(update, context)  # un nivel arriba (P11-11)
        return terminar(context)

    async def volver_a(update: Update, context: Ctx, destino: str) -> None:
        """Dibuja de nuevo el menu o la lista de empleados (destino de Cancelar)."""
        if destino == "emp:menu":
            await menu_sin_ack(update, context)
            return
        try:
            pagina = int(destino.removeprefix("emp:pg:")) if destino.startswith("emp:pg:") else 0
        except ValueError:
            pagina = 0
        await mostrar_lista(update, context, pagina)

    navegacion.registrar_principal(identidad)
    navegacion.registrar(("emp",), volver_a)

    # ------------------------------------------------------------------ vincular
    async def vincular_inicio(update: Update, context: Ctx) -> int:
        await ack(update)
        try:
            ctx = await ctx_admin(update, context)
            await ejecutar(identidad.listar_empleados, ctx, 0, 1)
        except Exception as exc:
            return await falla(update, context, exc)
        context.user_data[FLUJO] = {}  # type: ignore[index]
        navegacion.iniciar_flujo(
            context, mensajes.EMP_CANCELADO, navegacion.origen_o(context, ("emp:menu", "emp:pg:"), "emp:menu")
        )
        await responder(update, mensajes.EMP_PEDIR_ID, teclados.cancelar())
        return PEDIR_ID

    async def recibir_id(update: Update, context: Ctx) -> int:
        texto = (update.effective_message.text or "").strip()  # type: ignore[union-attr]
        try:  # misma regla que usa vincular_empleado (identidad_acceso)
            parsear_telegram_id(texto)
        except ErrorDominio:
            flujo(context).pop("telegram_id", None)  # no se guarda el valor invalido
            await responder(update, mensajes.EMP_ID_INVALIDO, teclados.cancelar())
            return PEDIR_ID
        flujo(context)["telegram_id"] = texto
        await responder(update, mensajes.EMP_PEDIR_NOMBRE, teclados.omitir_nombre())
        return PEDIR_NOMBRE

    async def confirmar_vincular(update: Update, context: Ctx, nombre: str | None) -> int:
        f = flujo(context)
        if "telegram_id" not in f:
            return await vencido(update, context)
        f["nombre"] = nombre
        await responder(
            update, mensajes.emp_confirmar_vincular(f["telegram_id"], nombre), teclados.confirmar_vincular()
        )
        return CONF_VIN

    async def nombre_texto(update: Update, context: Ctx) -> int:
        texto = (update.effective_message.text or "").strip()  # type: ignore[union-attr]
        if texto:
            try:  # misma regla que usa vincular_empleado (largo, caracteres)
                normalizar_nombre(texto)
            except ErrorDominio as exc:
                flujo(context).pop("nombre", None)
                await responder(
                    update, f"{mensaje_de_error(exc)}\n{mensajes.EMP_PEDIR_NOMBRE}", teclados.omitir_nombre()
                )
                return PEDIR_NOMBRE
        return await confirmar_vincular(update, context, texto or None)

    async def nombre_omitido(update: Update, context: Ctx) -> int:
        await ack(update)
        return await confirmar_vincular(update, context, None)

    async def guardar_vinculo(update: Update, context: Ctx) -> int:
        await ack(update)
        f = flujo(context)
        if "telegram_id" not in f:
            return await vencido(update, context)
        try:
            ctx = await ctx_admin(update, context)
            res = await ejecutar(
                identidad.vincular_empleado, VincularEmpleadoCmd(f["telegram_id"], f.get("nombre")), ctx
            )
        except ErrorDominio as exc:
            if exc.codigo == "validacion":  # ID o nombre invalido: se vuelve a pedir
                es_id = "ID" in exc.mensaje
                pedir = mensajes.EMP_PEDIR_ID if es_id else mensajes.EMP_PEDIR_NOMBRE
                await responder(
                    update,
                    f"{mensaje_de_error(exc)}\n{pedir}",
                    teclados.cancelar() if es_id else teclados.omitir_nombre(),
                )
                return PEDIR_ID if es_id else PEDIR_NOMBRE
            if exc.codigo in ("empleado_ya_vinculado", "vinculacion_no_permitida"):
                await responder(update, mensaje_de_error(exc), teclados.menu_empleados())
                context.user_data[FLUJO] = {}  # type: ignore[index]
                navegacion.pantalla(context, "emp:menu")
                return MENU
            return await falla(update, context, exc)
        except Exception as exc:  # falla temporal: reintentar desde la misma confirmacion
            log.error("fallo al vincular empleado: %s", type(exc).__name__)
            await responder(update, mensajes.EMP_ERROR_GUARDADO, teclados.confirmar_vincular())
            return CONF_VIN
        await responder(
            update, mensajes.emp_vinculado(res.accion, res.empleado.nombre), teclados.menu_empleados()
        )
        context.user_data[FLUJO] = {}  # type: ignore[index]
        navegacion.pantalla(context, "emp:menu")
        return MENU

    # ------------------------------------------------------------------ desactivar
    async def desactivar_pedir(update: Update, context: Ctx) -> int:
        await ack(update)
        try:
            uid = UUID(update.callback_query.data.removeprefix(teclados.CB_EMP_DESACT))  # type: ignore[union-attr]
        except ValueError:
            return await vencido(update, context)
        f = flujo(context)
        navegacion.iniciar_flujo(
            context, mensajes.EMP_CANCELADO, navegacion.origen_o(context, ("emp:pg:",), "emp:pg:0")
        )
        f["desactivar_id"] = str(uid)
        nombre = f.get("nombres", {}).get(str(uid), "este empleado")
        f["desactivar_nombre"] = nombre
        await responder(update, mensajes.emp_confirmar_desactivar(nombre), teclados.confirmar_desactivar())
        return CONF_DES

    async def desactivar_confirmado(update: Update, context: Ctx) -> int:
        await ack(update)
        f = flujo(context)
        if "desactivar_id" not in f:
            return await vencido(update, context)
        try:
            ctx = await ctx_admin(update, context)
            res = await ejecutar(
                identidad.desactivar_empleado, DesactivarEmpleadoCmd(UUID(f["desactivar_id"])), ctx
            )
        except ErrorDominio as exc:
            return await falla(update, context, exc)
        except Exception as exc:
            log.error("fallo al desactivar empleado: %s", type(exc).__name__)
            await responder(update, mensajes.EMP_ERROR_GUARDADO, teclados.confirmar_desactivar())
            return CONF_DES
        await responder(update, mensajes.emp_desactivado(res.nombre), teclados.menu_empleados())
        context.user_data[FLUJO] = {}  # type: ignore[index]
        navegacion.pantalla(context, "emp:menu")
        return MENU

    def cb(fn: Any, patron: str) -> CallbackQueryHandler:
        return CallbackQueryHandler(navegacion.entrada("emp", fn), pattern=patron)  # descarta otros flujos

    texto = filters.TEXT & ~filters.COMMAND
    # Acciones disponibles desde cualquier pantalla del flujo (y como entrada tras un reinicio del bot).
    acciones = [
        cb(lista_inicial, f"^{teclados.CB_EMP_LISTA}$"),
        cb(lista_pagina, f"^{teclados.CB_EMP_PAG}\\d{{1,6}}$"),
        cb(vincular_inicio, f"^{teclados.CB_EMP_VINCULAR}$"),
        cb(desactivar_pedir, f"^{teclados.CB_EMP_DESACT}[0-9a-fA-F-]{{36}}$"),
    ]
    conv = ConversationHandler(
        name="emp",
        entry_points=[cb(menu, f"^{teclados.CB_EMP_MENU}$"), *acciones],
        states={
            MENU: acciones,
            LISTA: acciones,
            PEDIR_ID: [MessageHandler(texto, recibir_id)],
            PEDIR_NOMBRE: [
                cb(nombre_omitido, f"^{teclados.CB_EMP_SIN_NOMBRE}$"),
                MessageHandler(texto, nombre_texto),
            ],
            CONF_VIN: [cb(guardar_vinculo, f"^{teclados.CB_EMP_OK_VIN}$")],
            CONF_DES: [cb(desactivar_confirmado, f"^{teclados.CB_EMP_OK_DES}$")],
        },
        fallbacks=[
            cb(cancelar, f"^{teclados.CB_CANCELAR}$"),
            CommandHandler("cancelar", cancelar),
            cb(menu, f"^{teclados.CB_EMP_MENU}$"),
            *acciones,
        ],
    )
    return [conv]
