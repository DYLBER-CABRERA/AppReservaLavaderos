"""Menu de administrador: Tipos de vehiculo y Tarifas (SPEC-011). Solo DTOs <-> mensajes.

Las reglas (nombre del tipo, precio, autorizacion, aislamiento por lavadero) viven en `catalogo`; aqui
cada paso de texto se valida al instante con `normalizar_nombre_tipo` y `validar_precio` y, si es
invalido, se avisa el motivo y se vuelve a pedir ESE paso. Los ids solo viajan en `callback_data`.
Una sola conversacion cubre tipos y tarifas para que navegar entre pantallas reinicie su estado.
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
    CrearTipoVehiculoCmd,
    DefinirTarifaCmd,
    EditarTipoVehiculoCmd,
    TipoVehiculoDto,
    normalizar_nombre_tipo,
    validar_precio,
)
from src.modules.identidad_acceso.application import IdentidadApi
from src.shared.contexto import Contexto
from src.shared.errores import ErrorDominio

log = logging.getLogger(__name__)
Ctx = ContextTypes.DEFAULT_TYPE

FLUJO = "cat_flujo"
TAMANO_PAGINA = 10
_UUID_RE = "[0-9a-fA-F-]{36}"

(
    MENU, LISTA, DETALLE, C_NOMBRE, C_CONF, E_VALOR, E_CONF, CONF_ACT, CONF_DES,
    R_SERVICIOS, R_TIPOS, R_PRECIO, R_CONF,
) = range(13)


def crear_handlers_tipos_tarifas(identidad: IdentidadApi, catalogo: CatalogoApi) -> list[Any]:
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
        await responder(update, mensaje_de_error(exc))
        return terminar(context)

    async def vencido(update: Update, context: Ctx) -> int:
        await responder(update, mensajes.CAT_SESION_PERDIDA)
        return terminar(context)

    async def ctx_admin(update: Update, context: Ctx) -> Contexto:
        return await resolver_contexto(identidad, update, context)

    def dato_del_boton(update: Update, prefijo: str) -> str:
        return update.callback_query.data.removeprefix(prefijo)  # type: ignore[union-attr]

    def id_del_boton(update: Update, prefijo: str) -> UUID | None:
        try:
            return UUID(dato_del_boton(update, prefijo))
        except (ValueError, AttributeError):
            return None

    async def exigir_admin(update: Update, context: Ctx) -> Contexto | None:
        """El caso de uso exige administrador y lavadero; el borde solo pasa el contexto resuelto."""
        try:
            ctx = await ctx_admin(update, context)
            await ejecutar(catalogo.listar_tipos, ctx, 0, 1)
        except Exception as exc:
            await falla(update, context, exc)
            return None
        return ctx

    # ------------------------------------------------------------------ menu intermedio
    async def menu(update: Update, context: Ctx) -> int:
        await ack(update)
        return await menu_sin_ack(update, context)

    async def menu_sin_ack(update: Update, context: Ctx) -> int:
        if await exigir_admin(update, context) is None:
            return ConversationHandler.END
        reiniciar(context)
        navegacion.pantalla(context, "cat:menu")
        await responder(update, mensajes.CAT_MENU, teclados.menu_catalogo())
        return ConversationHandler.END  # los botones del menu son puntos de entrada

    async def cancelar(update: Update, context: Ctx) -> int:
        await ack(update)
        await navegacion.cancelar(update, context)  # un nivel arriba (P11-11)
        return terminar(context)

    async def volver_a(update: Update, context: Ctx, destino: str) -> None:
        """Dibuja de nuevo el menu, lista o detalle de tipos y tarifas (destino de Cancelar)."""
        partes = destino.split(":")
        try:
            if destino == "cat:menu":
                await menu_sin_ack(update, context)
            elif partes[:2] == ["tip", "ver"]:
                await mostrar_detalle(update, context, UUID(partes[2]))
            elif partes[:2] == ["tip", "pg"]:
                await mostrar_lista(update, context, int(partes[2]))
            elif destino == "tar:menu":
                await mostrar_servicios(update, context, 0)
            elif partes[:2] == ["tar", "sp"]:
                await mostrar_servicios(update, context, int(partes[2]))
            elif partes[:2] == ["tar", "tp"]:
                await mostrar_tipos(update, context, UUID(partes[3]), int(partes[2]))
            elif partes[:2] == ["tar", "s"]:
                await mostrar_tipos(update, context, UUID(partes[2]), 0)
            else:  # tip:lista y cualquier otro
                await mostrar_lista(update, context, 0)
        except (ValueError, IndexError):
            await menu_sin_ack(update, context)

    navegacion.registrar_principal(identidad)
    navegacion.registrar(("cat", "tip", "tar"), volver_a)

    # ------------------------------------------------------------------ tipos: lista y detalle
    async def mostrar_lista(update: Update, context: Ctx, pagina: int) -> int:
        try:
            ctx = await ctx_admin(update, context)
            res = await ejecutar(catalogo.listar_tipos, ctx, pagina, TAMANO_PAGINA)
        except Exception as exc:
            return await falla(update, context, exc)
        reiniciar(context)
        if not res.items:
            navegacion.pantalla(context, "tip:lista")
            await responder(update, mensajes.TIP_SIN_TIPOS, teclados.menu_tipos())
            return MENU
        navegacion.pantalla(context, f"tip:pg:{res.pagina}")
        base = res.pagina * TAMANO_PAGINA
        lineas = [mensajes.tip_linea(base + i + 1, t.nombre, t.activo) for i, t in enumerate(res.items)]
        await responder(
            update,
            mensajes.tip_lista(lineas, res.pagina, res.total_paginas, res.total_items),
            teclados.lista_tipos(
                [(str(t.id), t.nombre, t.activo) for t in res.items],
                res.pagina, res.hay_anterior, res.hay_siguiente,
            ),
        )
        return LISTA

    async def lista_inicial(update: Update, context: Ctx) -> int:
        await ack(update)
        return await mostrar_lista(update, context, 0)

    async def lista_pagina(update: Update, context: Ctx) -> int:
        await ack(update)
        try:
            pagina = int(dato_del_boton(update, teclados.CB_TIP_PAG))
        except ValueError:
            return await vencido(update, context)
        return await mostrar_lista(update, context, max(pagina, 0))

    async def cargar_tipo(update: Update, context: Ctx, prefijo: str) -> TipoVehiculoDto | None:
        tid = id_del_boton(update, prefijo)
        if tid is None:
            await vencido(update, context)
            return None
        return await cargar_tipo_id(update, context, tid)

    async def cargar_tipo_id(update: Update, context: Ctx, tid: UUID) -> TipoVehiculoDto | None:
        try:
            ctx = await ctx_admin(update, context)
            t = await ejecutar(catalogo.ver_tipo, tid, ctx)
        except Exception as exc:
            await falla(update, context, exc)
            return None
        reiniciar(context)
        flujo(context)["tipo"] = {"id": str(t.id), "nombre": t.nombre, "activo": t.activo}
        return t

    async def detalle(update: Update, context: Ctx) -> int:
        await ack(update)
        tid = id_del_boton(update, teclados.CB_TIP_VER)
        if tid is None:
            return await vencido(update, context)
        return await mostrar_detalle(update, context, tid)

    async def mostrar_detalle(update: Update, context: Ctx, tid: UUID) -> int:
        t = await cargar_tipo_id(update, context, tid)
        if t is None:
            return ConversationHandler.END
        navegacion.pantalla(context, f"tip:ver:{t.id}")
        await responder(
            update, mensajes.tip_detalle(t.nombre, t.activo), teclados.detalle_tipo(str(t.id), t.activo)
        )
        return DETALLE

    # ------------------------------------------------------------------ tipos: crear
    async def crear_inicio(update: Update, context: Ctx) -> int:
        await ack(update)
        if await exigir_admin(update, context) is None:
            return ConversationHandler.END
        reiniciar(context)
        origen = navegacion.origen_o(context, ("tip:lista", "tip:pg:"), "tip:lista")
        navegacion.iniciar_flujo(context, mensajes.CAT_CANCELADO, origen)
        await responder(update, mensajes.TIP_PEDIR_NOMBRE, teclados.cancelar())
        return C_NOMBRE

    async def crear_nombre(update: Update, context: Ctx) -> int:
        try:
            nombre = normalizar_nombre_tipo(update.effective_message.text or "")  # type: ignore[union-attr]
        except ErrorDominio as exc:
            flujo(context).pop("nombre", None)
            await responder(
                update, mensajes.con_motivo(mensaje_de_error(exc), mensajes.TIP_PEDIR_NOMBRE),
                teclados.cancelar(),
            )
            return C_NOMBRE
        flujo(context)["nombre"] = nombre
        await responder(
            update, mensajes.tip_confirmar_crear(nombre),
            teclados.confirmar_servicio(teclados.CB_TIP_OK_CREAR, "Crear tipo"),
        )
        return C_CONF

    async def guardar_creacion(update: Update, context: Ctx) -> int:
        await ack(update)
        f = flujo(context)
        if "nombre" not in f:
            return await vencido(update, context)
        reintento = teclados.confirmar_servicio(teclados.CB_TIP_OK_CREAR, "Crear tipo")
        try:
            ctx = await ctx_admin(update, context)
            t = await ejecutar(catalogo.crear_tipo, CrearTipoVehiculoCmd(f["nombre"]), ctx)
        except ErrorDominio as exc:
            if exc.codigo == "tipo_vehiculo_invalido":  # no deberia ocurrir: el paso ya se valido
                reiniciar(context)
                await responder(
                    update, mensajes.con_motivo(mensaje_de_error(exc), mensajes.TIP_PEDIR_NOMBRE),
                    teclados.cancelar(),
                )
                return C_NOMBRE
            if exc.codigo == "error_guardado":
                await responder(update, mensajes.CAT_ERROR_GUARDADO, reintento)
                return C_CONF
            return await falla(update, context, exc)
        except Exception as exc:
            log.error("fallo al crear tipo de vehiculo: %s", type(exc).__name__)
            await responder(update, mensajes.CAT_ERROR_GUARDADO, reintento)
            return C_CONF
        await responder(update, mensajes.tip_creado(t.nombre), teclados.menu_tipos())
        reiniciar(context)
        navegacion.pantalla(context, "tip:lista")
        return MENU

    # ------------------------------------------------------------------ tipos: editar nombre
    async def editar_inicio(update: Update, context: Ctx) -> int:
        await ack(update)
        t = await cargar_tipo(update, context, teclados.CB_TIP_EDITAR)
        if t is None:
            return ConversationHandler.END
        navegacion.iniciar_flujo(context, mensajes.CAT_CANCELADO, f"tip:ver:{t.id}")
        await responder(update, mensajes.TIP_PEDIR_NOMBRE_EDIT, teclados.cancelar())
        return E_VALOR

    async def editar_valor(update: Update, context: Ctx) -> int:
        f = flujo(context)
        if "tipo" not in f:
            return await vencido(update, context)
        try:
            nuevo = normalizar_nombre_tipo(update.effective_message.text or "")  # type: ignore[union-attr]
        except ErrorDominio as exc:
            f.pop("nuevo", None)
            await responder(
                update, mensajes.con_motivo(mensaje_de_error(exc), mensajes.TIP_PEDIR_NOMBRE_EDIT),
                teclados.cancelar(),
            )
            return E_VALOR
        f["nuevo"] = nuevo
        await responder(
            update, mensajes.tip_confirmar_editar(f["tipo"]["nombre"], nuevo),
            teclados.confirmar_servicio(teclados.CB_TIP_OK_EDITAR, "Guardar cambio"),
        )
        return E_CONF

    async def guardar_edicion(update: Update, context: Ctx) -> int:
        await ack(update)
        f = flujo(context)
        if "tipo" not in f or "nuevo" not in f:
            return await vencido(update, context)
        reintento = teclados.confirmar_servicio(teclados.CB_TIP_OK_EDITAR, "Guardar cambio")
        try:
            ctx = await ctx_admin(update, context)
            t = await ejecutar(
                catalogo.editar_tipo, EditarTipoVehiculoCmd(UUID(f["tipo"]["id"]), f["nuevo"]), ctx
            )
        except ErrorDominio as exc:
            if exc.codigo == "tipo_vehiculo_invalido":
                f.pop("nuevo", None)
                await responder(
                    update, mensajes.con_motivo(mensaje_de_error(exc), mensajes.TIP_PEDIR_NOMBRE_EDIT),
                    teclados.cancelar(),
                )
                return E_VALOR
            if exc.codigo == "error_guardado":
                await responder(update, mensajes.CAT_ERROR_GUARDADO, reintento)
                return E_CONF
            return await falla(update, context, exc)
        except Exception as exc:
            log.error("fallo al editar tipo de vehiculo: %s", type(exc).__name__)
            await responder(update, mensajes.CAT_ERROR_GUARDADO, reintento)
            return E_CONF
        await responder(update, mensajes.tip_editado(t.nombre), teclados.menu_tipos())
        reiniciar(context)
        navegacion.pantalla(context, "tip:lista")
        return MENU

    # ------------------------------------------------------------------ tipos: activar / desactivar
    async def activar_pedir(update: Update, context: Ctx) -> int:
        await ack(update)
        t = await cargar_tipo(update, context, teclados.CB_TIP_ACTIVAR)
        if t is None:
            return ConversationHandler.END
        navegacion.iniciar_flujo(context, mensajes.CAT_CANCELADO, f"tip:ver:{t.id}")
        await responder(
            update, mensajes.tip_confirmar_activar(t.nombre),
            teclados.confirmar_servicio(teclados.CB_TIP_OK_ACT, "Activar"),
        )
        return CONF_ACT

    async def desactivar_pedir(update: Update, context: Ctx) -> int:
        await ack(update)
        t = await cargar_tipo(update, context, teclados.CB_TIP_DESACTIVAR)
        if t is None:
            return ConversationHandler.END
        navegacion.iniciar_flujo(context, mensajes.CAT_CANCELADO, f"tip:ver:{t.id}")
        await responder(  # P11-04: texto fijo, sin contar reservas
            update, mensajes.tip_confirmar_desactivar(t.nombre),
            teclados.confirmar_servicio(teclados.CB_TIP_OK_DES, "Desactivar"),
        )
        return CONF_DES

    async def cambiar_estado(update: Update, context: Ctx, activar: bool) -> int:
        await ack(update)
        f = flujo(context)
        if "tipo" not in f:
            return await vencido(update, context)
        caso = catalogo.activar_tipo if activar else catalogo.desactivar_tipo
        estado = CONF_ACT if activar else CONF_DES
        reintento = teclados.confirmar_servicio(
            teclados.CB_TIP_OK_ACT if activar else teclados.CB_TIP_OK_DES,
            "Activar" if activar else "Desactivar",
        )
        try:
            ctx = await ctx_admin(update, context)
            res = await ejecutar(caso, UUID(f["tipo"]["id"]), ctx)
        except ErrorDominio as exc:
            if exc.codigo == "error_guardado":
                await responder(update, mensajes.CAT_ERROR_GUARDADO, reintento)
                return estado
            return await falla(update, context, exc)
        except Exception as exc:
            log.error("fallo al cambiar estado de tipo de vehiculo: %s", type(exc).__name__)
            await responder(update, mensajes.CAT_ERROR_GUARDADO, reintento)
            return estado
        texto = mensajes.tip_activado(res.nombre) if activar else mensajes.tip_desactivado(res.nombre)
        await responder(update, texto, teclados.menu_tipos())
        reiniciar(context)
        navegacion.pantalla(context, "tip:lista")
        return MENU

    async def activar_confirmado(update: Update, context: Ctx) -> int:
        return await cambiar_estado(update, context, True)

    async def desactivar_confirmado(update: Update, context: Ctx) -> int:
        return await cambiar_estado(update, context, False)

    # ------------------------------------------------------------------ tarifas: elegir servicio
    async def mostrar_servicios(update: Update, context: Ctx, pagina: int) -> int:
        try:
            ctx = await ctx_admin(update, context)
            res = await ejecutar(catalogo.listar_servicios, ctx, pagina, TAMANO_PAGINA)
        except Exception as exc:
            return await falla(update, context, exc)
        reiniciar(context)
        if not res.items:
            navegacion.pantalla(context, "cat:menu")
            await responder(update, mensajes.TAR_SIN_SERVICIOS, teclados.menu_catalogo())
            return ConversationHandler.END
        navegacion.pantalla(context, f"tar:sp:{res.pagina}")
        base = res.pagina * TAMANO_PAGINA
        lineas = [
            mensajes.tar_servicio_linea(base + i + 1, s.nombre, s.activo) for i, s in enumerate(res.items)
        ]
        await responder(
            update,
            mensajes.tar_servicios_lista(lineas, res.pagina, res.total_paginas, res.total_items),
            teclados.lista_servicios_tarifa(
                [(str(s.id), s.nombre, s.activo) for s in res.items],
                res.pagina, res.hay_anterior, res.hay_siguiente,
            ),
        )
        return R_SERVICIOS

    async def tarifas_inicio(update: Update, context: Ctx) -> int:
        await ack(update)
        return await mostrar_servicios(update, context, 0)

    async def servicios_pagina(update: Update, context: Ctx) -> int:
        await ack(update)
        try:
            pagina = int(dato_del_boton(update, teclados.CB_TAR_SPAG))
        except ValueError:
            return await vencido(update, context)
        return await mostrar_servicios(update, context, max(pagina, 0))

    # ------------------------------------------------------------------ tarifas: tipos del servicio
    def _servicio_y_tarifas(sid: UUID, ctx: Contexto, pagina: int):  # type: ignore[no-untyped-def]
        """Un solo salto a hilo para las dos lecturas de la pantalla (BUG-011-01); mismas reglas y filtros."""
        return (
            catalogo.ver_servicio(sid, ctx),
            catalogo.consultar_tarifas_servicio(sid, ctx, pagina, TAMANO_PAGINA),
        )

    async def mostrar_tipos(update: Update, context: Ctx, sid: UUID, pagina: int) -> int:
        try:
            ctx = await ctx_admin(update, context)
            s, res = await ejecutar(_servicio_y_tarifas, sid, ctx, pagina)
        except Exception as exc:
            return await falla(update, context, exc)
        reiniciar(context)
        flujo(context)["tar"] = {"sid": str(s.id), "snombre": s.nombre, "sactivo": s.activo}
        navegacion.pantalla(context, f"tar:tp:{res.pagina}:{s.id}")
        if not res.items:
            await responder(update, mensajes.TAR_SIN_TIPOS, teclados.menu_tipos())
            return MENU
        base = res.pagina * TAMANO_PAGINA
        lineas = [
            mensajes.tar_tipo_linea(base + i + 1, f.tipo.nombre, f.tipo.activo, f.precio)
            for i, f in enumerate(res.items)
        ]
        await responder(
            update,
            mensajes.tar_tipos_lista(
                s.nombre, lineas, res.pagina, res.total_paginas, res.total_items, s.activo
            ),
            teclados.lista_tipos_tarifa(
                str(s.id),
                [
                    (
                        str(f.tipo.id), f.tipo.nombre, f.tipo.activo,
                        "Sin tarifa" if f.precio is None else mensajes.formato_precio(f.precio),
                    )
                    for f in res.items
                ],
                res.pagina, res.hay_anterior, res.hay_siguiente,
            ),
        )
        return R_TIPOS

    async def servicio_elegido(update: Update, context: Ctx) -> int:
        await ack(update)
        sid = id_del_boton(update, teclados.CB_TAR_SERV)
        if sid is None:
            return await vencido(update, context)
        return await mostrar_tipos(update, context, sid, 0)

    async def tipos_pagina(update: Update, context: Ctx) -> int:
        await ack(update)
        pagina_txt, _, sid_txt = dato_del_boton(update, teclados.CB_TAR_TPAG).partition(":")
        try:
            pagina, sid = int(pagina_txt), UUID(sid_txt)
        except ValueError:
            return await vencido(update, context)
        return await mostrar_tipos(update, context, sid, max(pagina, 0))

    # ------------------------------------------------------------------ tarifas: precio
    async def precio_actual(ctx: Contexto, sid: UUID, tid: UUID) -> int | None:
        """Recorre las paginas de la consulta del backend hasta hallar el tipo (su precio o None)."""
        pagina = 0
        while True:
            res = await ejecutar(catalogo.consultar_tarifas_servicio, sid, ctx, pagina, TAMANO_PAGINA)
            for fila in res.items:
                if fila.tipo.id == tid:
                    return None if fila.precio is None else int(fila.precio)
            if not res.hay_siguiente:
                return None
            pagina += 1

    async def tipo_elegido(update: Update, context: Ctx) -> int:
        await ack(update)
        f = flujo(context)
        tid = id_del_boton(update, teclados.CB_TAR_TIPO)
        if tid is None or "tar" not in f:
            return await vencido(update, context)
        sid = UUID(f["tar"]["sid"])
        try:
            ctx = await ctx_admin(update, context)
            t = await ejecutar(catalogo.ver_tipo, tid, ctx)  # ajeno o inexistente: "no encontrado"
            actual = await precio_actual(ctx, sid, tid)
        except Exception as exc:
            return await falla(update, context, exc)
        f["tar"].update({"tid": str(t.id), "tnombre": t.nombre, "actual": actual})
        f["tar"].pop("precio", None)
        origen = navegacion.origen_o(context, ("tar:tp:",), "")
        if not origen.endswith(f":{sid}"):
            origen = f"tar:tp:0:{sid}"
        navegacion.iniciar_flujo(context, mensajes.CAT_CANCELADO, origen)
        await responder(
            update, mensajes.tar_pedir_precio(f["tar"]["snombre"], t.nombre, actual), teclados.cancelar()
        )
        return R_PRECIO

    async def precio_recibido(update: Update, context: Ctx) -> int:
        f = flujo(context)
        if "tid" not in f.get("tar", {}):
            return await vencido(update, context)
        try:
            precio = int(validar_precio(update.effective_message.text or ""))  # type: ignore[union-attr]
        except ErrorDominio as exc:
            f["tar"].pop("precio", None)
            await responder(
                update, mensajes.con_motivo(mensaje_de_error(exc), mensajes.TAR_PEDIR_PRECIO),
                teclados.cancelar(),
            )
            return R_PRECIO
        t = f["tar"]
        t["precio"] = precio
        await responder(
            update, mensajes.tar_confirmar(t["snombre"], t["tnombre"], t["actual"], precio),
            teclados.confirmar_servicio(teclados.CB_TAR_OK, "Guardar tarifa"),
        )
        return R_CONF

    async def guardar_tarifa(update: Update, context: Ctx) -> int:
        await ack(update)
        f = flujo(context)
        t = f.get("tar", {})
        if "tid" not in t or "precio" not in t:
            return await vencido(update, context)
        reintento = teclados.confirmar_servicio(teclados.CB_TAR_OK, "Guardar tarifa")
        try:
            ctx = await ctx_admin(update, context)
            res = await ejecutar(
                catalogo.definir_tarifa,
                DefinirTarifaCmd(UUID(t["sid"]), UUID(t["tid"]), t["precio"]),
                ctx,
            )
        except ErrorDominio as exc:
            if exc.codigo == "precio_invalido":
                t.pop("precio", None)
                await responder(
                    update, mensajes.con_motivo(mensaje_de_error(exc), mensajes.TAR_PEDIR_PRECIO),
                    teclados.cancelar(),
                )
                return R_PRECIO
            if exc.codigo == "error_guardado":
                await responder(update, mensajes.CAT_ERROR_GUARDADO, reintento)
                return R_CONF
            return await falla(update, context, exc)
        except Exception as exc:
            log.error("fallo al guardar tarifa: %s", type(exc).__name__)
            await responder(update, mensajes.CAT_ERROR_GUARDADO, reintento)
            return R_CONF
        await responder(
            update, mensajes.tar_guardada(t["snombre"], t["tnombre"], res.precio),
            teclados.tras_tarifa(t["sid"]),
        )
        sid_guardado = t["sid"]
        reiniciar(context)
        navegacion.pantalla(context, f"tar:tp:0:{sid_guardado}")
        return MENU

    def cb(fn: Any, patron: str) -> CallbackQueryHandler:
        return CallbackQueryHandler(navegacion.entrada("cat", fn), pattern=patron)  # descarta otros flujos

    texto = filters.TEXT & ~filters.COMMAND
    acciones = [
        cb(lista_inicial, f"^{teclados.CB_TIP_LISTA}$"),
        cb(lista_pagina, f"^{teclados.CB_TIP_PAG}\\d{{1,6}}$"),
        cb(crear_inicio, f"^{teclados.CB_TIP_NUEVO}$"),
        cb(detalle, f"^{teclados.CB_TIP_VER}{_UUID_RE}$"),
        cb(editar_inicio, f"^{teclados.CB_TIP_EDITAR}{_UUID_RE}$"),
        cb(activar_pedir, f"^{teclados.CB_TIP_ACTIVAR}{_UUID_RE}$"),
        cb(desactivar_pedir, f"^{teclados.CB_TIP_DESACTIVAR}{_UUID_RE}$"),
        cb(tarifas_inicio, f"^{teclados.CB_TAR_MENU}$"),
        cb(servicios_pagina, f"^{teclados.CB_TAR_SPAG}\\d{{1,6}}$"),
        cb(servicio_elegido, f"^{teclados.CB_TAR_SERV}{_UUID_RE}$"),
        cb(tipos_pagina, f"^{teclados.CB_TAR_TPAG}\\d{{1,6}}:{_UUID_RE}$"),
    ]
    conv = ConversationHandler(
        name="cat",
        entry_points=[cb(menu, f"^{teclados.CB_CAT_MENU}$"), *acciones],
        states={
            MENU: acciones,
            LISTA: acciones,
            DETALLE: acciones,
            C_NOMBRE: [MessageHandler(texto, crear_nombre)],
            C_CONF: [cb(guardar_creacion, f"^{teclados.CB_TIP_OK_CREAR}$")],
            E_VALOR: [MessageHandler(texto, editar_valor)],
            E_CONF: [cb(guardar_edicion, f"^{teclados.CB_TIP_OK_EDITAR}$")],
            CONF_ACT: [cb(activar_confirmado, f"^{teclados.CB_TIP_OK_ACT}$")],
            CONF_DES: [cb(desactivar_confirmado, f"^{teclados.CB_TIP_OK_DES}$")],
            R_SERVICIOS: acciones,
            R_TIPOS: [cb(tipo_elegido, f"^{teclados.CB_TAR_TIPO}{_UUID_RE}$"), *acciones],
            R_PRECIO: [MessageHandler(texto, precio_recibido)],
            R_CONF: [cb(guardar_tarifa, f"^{teclados.CB_TAR_OK}$")],
        },
        fallbacks=[
            cb(cancelar, f"^{teclados.CB_CANCELAR}$"),
            CommandHandler("cancelar", cancelar),
            cb(menu, f"^{teclados.CB_CAT_MENU}$"),
            *acciones,
        ],
    )
    return [conv]
