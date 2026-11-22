"""Menu de administrador: Servicios (SPEC-010). Solo DTOs <-> mensajes; las reglas viven en catalogo.

Listar (paginado, BR-21), crear, editar, activar y desactivar (con confirmacion; DEC-016). Cada paso de
texto se valida al instante con las mismas funciones del backend y, si es invalido, se vuelve a pedir
ESE paso. Los ids internos solo viajan en `callback_data`, nunca en los textos. Los botones de listado y
detalle tambien son puntos de entrada: tras reiniciar el bot siguen funcionando.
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
from src.modules.catalogo.application import (
    CatalogoApi,
    CrearServicioCmd,
    EditarServicioCmd,
    ServicioDto,
    normalizar_descripcion,
    normalizar_nombre,
    validar_duracion,
)
from src.modules.identidad_acceso.application import IdentidadApi
from src.shared.contexto import Contexto
from src.shared.errores import ErrorDominio

log = logging.getLogger(__name__)
Ctx = ContextTypes.DEFAULT_TYPE

FLUJO = "srv_flujo"
TAMANO_PAGINA = 10
_UUID_RE = "[0-9a-fA-F-]{36}"

(
    MENU, LISTA, DETALLE, C_NOMBRE, C_DURACION, C_DESC, C_CONF,
    E_CAMPO, E_VALOR, E_CONF, CONF_ACT, CONF_DES,
) = range(12)


def crear_handlers_servicios(identidad: IdentidadApi, catalogo: CatalogoApi) -> list[Any]:
    async def responder(update: Update, texto: str, teclado: Any = None) -> None:
        if update.effective_message is not None:
            await update.effective_message.reply_text(texto, reply_markup=teclado)

    async def ack(update: Update) -> None:
        if update.callback_query is not None:
            await update.callback_query.answer()

    def flujo(context: Ctx) -> dict[str, Any]:
        return context.user_data.setdefault(FLUJO, {})  # type: ignore[union-attr]

    def reiniciar(context: Ctx) -> None:
        context.user_data[FLUJO] = {}  # type: ignore[index]

    def terminar(context: Ctx) -> int:
        context.user_data.pop(FLUJO, None)  # type: ignore[union-attr]
        return ConversationHandler.END

    async def falla(update: Update, context: Ctx, exc: Exception) -> int:
        """Error que cierra el flujo."""
        await responder(update, mensaje_de_error(exc))
        return terminar(context)

    async def vencido(update: Update, context: Ctx) -> int:
        await responder(update, mensajes.SRV_SESION_PERDIDA)
        return terminar(context)

    async def ctx_admin(update: Update, context: Ctx) -> Contexto:
        return await resolver_contexto(identidad, update, context)

    def id_del_boton(update: Update, prefijo: str) -> UUID | None:
        try:
            return UUID(update.callback_query.data.removeprefix(prefijo))  # type: ignore[union-attr]
        except (ValueError, AttributeError):
            return None

    # ------------------------------------------------------------------ menu y listado
    async def menu(update: Update, context: Ctx) -> int:
        await ack(update)
        return await menu_sin_ack(update, context)

    async def menu_sin_ack(update: Update, context: Ctx) -> int:
        try:
            ctx = await ctx_admin(update, context)
            await ejecutar(catalogo.listar_servicios, ctx, 0, 1)  # el caso de uso exige administrador
        except Exception as exc:
            return await falla(update, context, exc)
        reiniciar(context)
        navegacion.pantalla(context, "srv:menu")
        await responder(update, mensajes.SRV_MENU, teclados.menu_servicios())
        return MENU

    async def mostrar_lista(update: Update, context: Ctx, pagina: int) -> int:
        try:
            ctx = await ctx_admin(update, context)
            res = await ejecutar(catalogo.listar_servicios, ctx, pagina, TAMANO_PAGINA)
        except Exception as exc:
            return await falla(update, context, exc)
        if not res.items:
            navegacion.pantalla(context, "srv:menu")
            await responder(update, mensajes.SRV_SIN_SERVICIOS, teclados.menu_servicios())
            return MENU
        navegacion.pantalla(context, f"srv:pg:{res.pagina}")
        base = res.pagina * TAMANO_PAGINA
        lineas = [
            mensajes.srv_linea(base + i + 1, s.nombre, s.duracion_min, s.activo)
            for i, s in enumerate(res.items)
        ]
        await responder(
            update,
            mensajes.srv_lista(lineas, res.pagina, res.total_paginas, res.total_items),
            teclados.lista_servicios(
                [(str(s.id), s.nombre) for s in res.items], res.pagina, res.hay_anterior, res.hay_siguiente
            ),
        )
        return LISTA

    async def lista_inicial(update: Update, context: Ctx) -> int:
        await ack(update)
        return await mostrar_lista(update, context, 0)

    async def lista_pagina(update: Update, context: Ctx) -> int:
        await ack(update)
        try:
            pagina = int(update.callback_query.data.removeprefix(teclados.CB_SRV_PAG))  # type: ignore[union-attr]
        except ValueError:
            return await vencido(update, context)
        return await mostrar_lista(update, context, max(pagina, 0))

    async def cancelar(update: Update, context: Ctx) -> int:
        await ack(update)
        await navegacion.cancelar(update, context)  # un nivel arriba (P11-11)
        return terminar(context)

    async def volver_a(update: Update, context: Ctx, destino: str) -> None:
        """Dibuja de nuevo el menu, la lista o el detalle de servicios (destino de Cancelar)."""
        if destino == "srv:menu":
            await menu_sin_ack(update, context)
        elif destino.startswith("srv:ver:"):
            try:
                sid = UUID(destino.removeprefix("srv:ver:"))
            except ValueError:
                await menu_sin_ack(update, context)
                return
            await mostrar_detalle(update, context, sid)
        else:
            try:
                pagina = int(destino.removeprefix("srv:pg:")) if destino.startswith("srv:pg:") else 0
            except ValueError:
                pagina = 0
            await mostrar_lista(update, context, pagina)

    navegacion.registrar_principal(identidad)
    navegacion.registrar(("srv",), volver_a)

    async def cargar(update: Update, context: Ctx, prefijo: str) -> ServicioDto | None:
        """Lee el servicio del boton con el caso de uso (rol y lavadero verificados alli)."""
        sid = id_del_boton(update, prefijo)
        if sid is None:
            await vencido(update, context)
            return None
        return await cargar_id(update, context, sid)

    async def cargar_id(update: Update, context: Ctx, sid: UUID) -> ServicioDto | None:
        try:
            ctx = await ctx_admin(update, context)
            s = await ejecutar(catalogo.ver_servicio, sid, ctx)
        except Exception as exc:
            await falla(update, context, exc)
            return None
        reiniciar(context)
        flujo(context)["servicio"] = {
            "id": str(s.id), "nombre": s.nombre, "duracion": s.duracion_min,
            "descripcion": s.descripcion, "activo": s.activo,
        }
        return s

    async def detalle(update: Update, context: Ctx) -> int:
        await ack(update)
        sid = id_del_boton(update, teclados.CB_SRV_VER)
        if sid is None:
            return await vencido(update, context)
        return await mostrar_detalle(update, context, sid)

    async def mostrar_detalle(update: Update, context: Ctx, sid: UUID) -> int:
        s = await cargar_id(update, context, sid)
        if s is None:
            return ConversationHandler.END
        navegacion.pantalla(context, f"srv:ver:{s.id}")
        await responder(
            update,
            mensajes.srv_detalle(s.nombre, s.duracion_min, s.descripcion, s.activo),
            teclados.detalle_servicio(str(s.id), s.activo),
        )
        return DETALLE

    # ------------------------------------------------------------------ crear
    async def crear_inicio(update: Update, context: Ctx) -> int:
        await ack(update)
        try:
            ctx = await ctx_admin(update, context)
            await ejecutar(catalogo.listar_servicios, ctx, 0, 1)
        except Exception as exc:
            return await falla(update, context, exc)
        reiniciar(context)
        navegacion.iniciar_flujo(
            context, mensajes.SRV_CANCELADO, navegacion.origen_o(context, ("srv:menu", "srv:pg:"), "srv:menu")
        )
        await responder(update, mensajes.SRV_PEDIR_NOMBRE, teclados.cancelar())
        return C_NOMBRE

    async def crear_nombre(update: Update, context: Ctx) -> int:
        texto = update.effective_message.text or ""  # type: ignore[union-attr]
        try:
            nombre = normalizar_nombre(texto)
        except ErrorDominio as exc:
            flujo(context).pop("nombre", None)  # no se guarda el valor invalido
            await responder(
                update, mensajes.srv_reintentar(mensaje_de_error(exc), mensajes.SRV_PEDIR_NOMBRE),
                teclados.cancelar(),
            )
            return C_NOMBRE
        flujo(context)["nombre"] = nombre
        await responder(update, mensajes.SRV_PEDIR_DURACION, teclados.cancelar())
        return C_DURACION

    async def crear_duracion(update: Update, context: Ctx) -> int:
        f = flujo(context)
        if "nombre" not in f:
            return await vencido(update, context)
        try:
            duracion = validar_duracion(update.effective_message.text or "")  # type: ignore[union-attr]
        except ErrorDominio as exc:
            f.pop("duracion", None)
            await responder(
                update, mensajes.srv_reintentar(mensaje_de_error(exc), mensajes.SRV_PEDIR_DURACION),
                teclados.cancelar(),
            )
            return C_DURACION
        f["duracion"] = duracion
        await responder(update, mensajes.SRV_PEDIR_DESCRIPCION, teclados.sin_descripcion())
        return C_DESC

    async def confirmar_crear(update: Update, context: Ctx, descripcion: str | None) -> int:
        f = flujo(context)
        if "nombre" not in f or "duracion" not in f:
            return await vencido(update, context)
        f["descripcion"] = descripcion
        await responder(
            update,
            mensajes.srv_confirmar_crear(f["nombre"], f["duracion"], descripcion),
            teclados.confirmar_servicio(teclados.CB_SRV_OK_CREAR, "Crear servicio"),
        )
        return C_CONF

    async def crear_descripcion(update: Update, context: Ctx) -> int:
        texto = update.effective_message.text or ""  # type: ignore[union-attr]
        try:
            desc = normalizar_descripcion(texto)
        except ErrorDominio as exc:
            flujo(context).pop("descripcion", None)
            await responder(
                update, mensajes.srv_reintentar(mensaje_de_error(exc), mensajes.SRV_PEDIR_DESCRIPCION),
                teclados.sin_descripcion(),
            )
            return C_DESC
        return await confirmar_crear(update, context, desc)

    async def crear_sin_descripcion(update: Update, context: Ctx) -> int:
        await ack(update)
        return await confirmar_crear(update, context, None)

    async def guardar_creacion(update: Update, context: Ctx) -> int:
        await ack(update)
        f = flujo(context)
        if "nombre" not in f or "duracion" not in f:
            return await vencido(update, context)
        reintento = teclados.confirmar_servicio(teclados.CB_SRV_OK_CREAR, "Crear servicio")
        try:
            ctx = await ctx_admin(update, context)
            s = await ejecutar(
                catalogo.crear_servicio,
                CrearServicioCmd(f["nombre"], f["duracion"], f.get("descripcion")),
                ctx,
            )
        except ErrorDominio as exc:
            if exc.codigo == "servicio_invalido":  # no deberia ocurrir: cada paso ya se valido
                reiniciar(context)
                await responder(
                    update,
                    mensajes.srv_reintentar(mensaje_de_error(exc), mensajes.SRV_PEDIR_NOMBRE),
                    teclados.cancelar(),
                )
                return C_NOMBRE
            if exc.codigo == "error_guardado":
                await responder(update, mensajes.SRV_ERROR_GUARDADO, reintento)
                return C_CONF
            return await falla(update, context, exc)
        except Exception as exc:  # falla temporal: reintentar desde la misma confirmacion
            log.error("fallo al crear servicio: %s", type(exc).__name__)
            await responder(update, mensajes.SRV_ERROR_GUARDADO, reintento)
            return C_CONF
        await responder(update, mensajes.srv_creado(s.nombre), teclados.menu_servicios())
        reiniciar(context)
        navegacion.pantalla(context, "srv:menu")
        return MENU

    # ------------------------------------------------------------------ editar
    async def editar_inicio(update: Update, context: Ctx) -> int:
        await ack(update)
        s = await cargar(update, context, teclados.CB_SRV_EDITAR)
        if s is None:
            return ConversationHandler.END
        navegacion.iniciar_flujo(context, mensajes.SRV_CANCELADO, f"srv:ver:{s.id}")
        await responder(update, mensajes.SRV_ELEGIR_CAMPO, teclados.elegir_campo_servicio())
        return E_CAMPO

    async def editar_campo(update: Update, context: Ctx) -> int:
        await ack(update)
        f = flujo(context)
        campo = update.callback_query.data.removeprefix(teclados.CB_SRV_CAMPO)  # type: ignore[union-attr]
        if "servicio" not in f or campo not in mensajes.CAMPOS_SERVICIO:
            return await vencido(update, context)
        f["campo"] = campo
        f.pop("nuevo", None)
        await responder(update, mensajes.srv_pedir_campo(campo), teclados.cancelar())
        return E_VALOR

    def vigente(s: dict[str, Any], campo: str) -> str:
        if campo == "n":
            return str(s["nombre"])
        if campo == "d":
            return f"{s['duracion']} min"
        return str(s["descripcion"] or "sin descripcion")

    async def editar_valor(update: Update, context: Ctx) -> int:
        f = flujo(context)
        if "servicio" not in f or "campo" not in f:
            return await vencido(update, context)
        campo = f["campo"]
        texto = update.effective_message.text or ""  # type: ignore[union-attr]
        try:
            if campo == "n":
                nuevo: Any = normalizar_nombre(texto)
            elif campo == "d":
                nuevo = validar_duracion(texto)
            elif texto.strip() == mensajes.SRV_BORRAR_DESCRIPCION:  # "-" borra la descripcion
                nuevo = None
            else:
                nuevo = normalizar_descripcion(texto)
        except ErrorDominio as exc:
            f.pop("nuevo", None)
            await responder(
                update, mensajes.srv_reintentar(mensaje_de_error(exc), mensajes.srv_pedir_campo(campo)),
                teclados.cancelar(),
            )
            return E_VALOR
        f["nuevo"] = nuevo
        if campo == "d":
            despues = f"{nuevo} min"
        else:
            despues = "sin descripcion" if nuevo is None else str(nuevo)
        await responder(
            update,
            mensajes.srv_confirmar_editar(
                mensajes.CAMPOS_SERVICIO[campo], vigente(f["servicio"], campo), despues
            ),
            teclados.confirmar_servicio(teclados.CB_SRV_OK_EDITAR, "Guardar cambio"),
        )
        return E_CONF

    async def guardar_edicion(update: Update, context: Ctx) -> int:
        await ack(update)
        f = flujo(context)
        if "servicio" not in f or "campo" not in f or "nuevo" not in f:
            return await vencido(update, context)
        s, campo = f["servicio"], f["campo"]
        # P10-07: el comando reemplaza los tres campos; se envian los vigentes de los que no cambian.
        nombre, duracion, desc = s["nombre"], s["duracion"], s["descripcion"]
        if campo == "n":
            nombre = f["nuevo"]
        elif campo == "d":
            duracion = f["nuevo"]
        else:
            desc = f["nuevo"]
        reintento = teclados.confirmar_servicio(teclados.CB_SRV_OK_EDITAR, "Guardar cambio")
        try:
            ctx = await ctx_admin(update, context)
            res = await ejecutar(
                catalogo.editar_servicio, EditarServicioCmd(UUID(s["id"]), nombre, duracion, desc), ctx
            )
        except ErrorDominio as exc:
            if exc.codigo == "servicio_invalido":
                f.pop("nuevo", None)
                await responder(
                    update,
                    mensajes.srv_reintentar(mensaje_de_error(exc), mensajes.srv_pedir_campo(campo)),
                    teclados.cancelar(),
                )
                return E_VALOR
            if exc.codigo == "error_guardado":
                await responder(update, mensajes.SRV_ERROR_GUARDADO, reintento)
                return E_CONF
            return await falla(update, context, exc)
        except Exception as exc:
            log.error("fallo al editar servicio: %s", type(exc).__name__)
            await responder(update, mensajes.SRV_ERROR_GUARDADO, reintento)
            return E_CONF
        await responder(update, mensajes.srv_editado(res.nombre), teclados.menu_servicios())
        reiniciar(context)
        navegacion.pantalla(context, "srv:menu")
        return MENU

    # ------------------------------------------------------------------ activar / desactivar
    async def activar_pedir(update: Update, context: Ctx) -> int:
        await ack(update)
        s = await cargar(update, context, teclados.CB_SRV_ACTIVAR)
        if s is None:
            return ConversationHandler.END
        navegacion.iniciar_flujo(context, mensajes.SRV_CANCELADO, f"srv:ver:{s.id}")
        await responder(
            update, mensajes.srv_confirmar_activar(s.nombre),
            teclados.confirmar_servicio(teclados.CB_SRV_OK_ACT, "Activar"),
        )
        return CONF_ACT

    async def desactivar_pedir(update: Update, context: Ctx) -> int:
        await ack(update)
        s = await cargar(update, context, teclados.CB_SRV_DESACTIVAR)
        if s is None:
            return ConversationHandler.END
        navegacion.iniciar_flujo(context, mensajes.SRV_CANCELADO, f"srv:ver:{s.id}")
        await responder(
            update, mensajes.srv_confirmar_desactivar(s.nombre),  # aviso DEC-016
            teclados.confirmar_servicio(teclados.CB_SRV_OK_DES, "Desactivar"),
        )
        return CONF_DES

    async def cambiar_estado(update: Update, context: Ctx, activar: bool) -> int:
        await ack(update)
        f = flujo(context)
        if "servicio" not in f:
            return await vencido(update, context)
        caso = catalogo.activar_servicio if activar else catalogo.desactivar_servicio
        estado = CONF_ACT if activar else CONF_DES
        reintento = teclados.confirmar_servicio(
            teclados.CB_SRV_OK_ACT if activar else teclados.CB_SRV_OK_DES,
            "Activar" if activar else "Desactivar",
        )
        try:
            ctx = await ctx_admin(update, context)
            res = await ejecutar(caso, UUID(f["servicio"]["id"]), ctx)
        except ErrorDominio as exc:
            if exc.codigo == "error_guardado":
                await responder(update, mensajes.SRV_ERROR_GUARDADO, reintento)
                return estado
            return await falla(update, context, exc)
        except Exception as exc:
            log.error("fallo al cambiar estado de servicio: %s", type(exc).__name__)
            await responder(update, mensajes.SRV_ERROR_GUARDADO, reintento)
            return estado
        texto = mensajes.srv_activado(res.nombre) if activar else mensajes.srv_desactivado(res.nombre)
        await responder(update, texto, teclados.menu_servicios())
        reiniciar(context)
        navegacion.pantalla(context, "srv:menu")
        return MENU

    async def activar_confirmado(update: Update, context: Ctx) -> int:
        return await cambiar_estado(update, context, True)

    async def desactivar_confirmado(update: Update, context: Ctx) -> int:
        return await cambiar_estado(update, context, False)

    def cb(fn: Any, patron: str) -> CallbackQueryHandler:
        return CallbackQueryHandler(navegacion.entrada("srv", fn), pattern=patron)  # descarta otros flujos

    texto = filters.TEXT & ~filters.COMMAND
    # Acciones disponibles desde cualquier pantalla del flujo (y como entrada tras un reinicio del bot).
    acciones = [
        cb(lista_inicial, f"^{teclados.CB_SRV_LISTA}$"),
        cb(lista_pagina, f"^{teclados.CB_SRV_PAG}\\d{{1,6}}$"),
        cb(crear_inicio, f"^{teclados.CB_SRV_NUEVO}$"),
        cb(detalle, f"^{teclados.CB_SRV_VER}{_UUID_RE}$"),
        cb(editar_inicio, f"^{teclados.CB_SRV_EDITAR}{_UUID_RE}$"),
        cb(activar_pedir, f"^{teclados.CB_SRV_ACTIVAR}{_UUID_RE}$"),
        cb(desactivar_pedir, f"^{teclados.CB_SRV_DESACTIVAR}{_UUID_RE}$"),
    ]
    conv = ConversationHandler(
        name="srv",
        entry_points=[cb(menu, f"^{teclados.CB_SRV_MENU}$"), *acciones],
        states={
            MENU: acciones,
            LISTA: acciones,
            DETALLE: acciones,
            C_NOMBRE: [MessageHandler(texto, crear_nombre)],
            C_DURACION: [MessageHandler(texto, crear_duracion)],
            C_DESC: [
                cb(crear_sin_descripcion, f"^{teclados.CB_SRV_SIN_DESC}$"),
                MessageHandler(texto, crear_descripcion),
            ],
            C_CONF: [cb(guardar_creacion, f"^{teclados.CB_SRV_OK_CREAR}$")],
            E_CAMPO: [cb(editar_campo, f"^{teclados.CB_SRV_CAMPO}[ndp]$")],
            E_VALOR: [MessageHandler(texto, editar_valor)],
            E_CONF: [cb(guardar_edicion, f"^{teclados.CB_SRV_OK_EDITAR}$")],
            CONF_ACT: [cb(activar_confirmado, f"^{teclados.CB_SRV_OK_ACT}$")],
            CONF_DES: [cb(desactivar_confirmado, f"^{teclados.CB_SRV_OK_DES}$")],
        },
        fallbacks=[
            cb(cancelar, f"^{teclados.CB_CANCELAR}$"),
            CommandHandler("cancelar", cancelar),
            cb(menu, f"^{teclados.CB_SRV_MENU}$"),
            *acciones,
        ],
    )
    return [conv]
