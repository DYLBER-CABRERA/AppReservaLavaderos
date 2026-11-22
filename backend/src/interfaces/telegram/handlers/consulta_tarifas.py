"""Ver servicios y tarifas (SPEC-001): consulta de SOLO LECTURA del CLIENTE. Solo DTOs <-> mensajes.

Servicios activos (10 por pagina, por nombre) -> servicio (descripcion, duracion y tipos activos) -> tipo
(duracion y precio del par, o "no disponible" sin tarifa, BR-24). Reutiliza `ConsultarCatalogo` (sin casos de
uso nuevos, DEC-048): como esa lectura no autoriza por rol, antes de cada consulta se exige el rol cliente
con `Autorizacion.exigir`. Callbacks `tf:*` (<= 64 bytes); el servicio elegido vive en `user_data` (DEC-051).
El error del backend ofrece Reintentar con el mismo callback de la pantalla que fallo. Cancelar sube un nivel.
"""
from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

from telegram import Update
from telegram.ext import CallbackQueryHandler, ContextTypes

from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.errores import mensaje_de_error
from src.interfaces.telegram.handlers import navegacion
from src.interfaces.telegram.handlers.comun import ejecutar, resolver_contexto
from src.modules.catalogo.application import CatalogoApi
from src.modules.identidad_acceso.application import IdentidadApi
from src.shared.contexto import Contexto, Rol
from src.shared.errores import ErrorDominio, NoEncontrado
from src.shared.paginacion import paginar

log = logging.getLogger(__name__)
Ctx = ContextTypes.DEFAULT_TYPE

FLUJO = "tf_flujo"
TAM_SERVICIOS = 10  # DEC-049
TAM_TIPOS = 8
_UUID_RE = "[0-9a-fA-F-]{36}"


def crear_handlers_consulta_tarifas(identidad: IdentidadApi, catalogo: CatalogoApi) -> list[Any]:
    async def responder(update: Update, texto: str, teclado: Any = None) -> None:
        if update.effective_message is not None:
            await update.effective_message.reply_text(texto, reply_markup=teclado)

    async def ack(update: Update) -> None:
        if update.callback_query is not None:
            await update.callback_query.answer()

    def estado(context: Ctx) -> dict[str, Any]:
        return context.user_data.setdefault(FLUJO, {})  # type: ignore[union-attr]

    def dato(update: Update, prefijo: str) -> str:
        return update.callback_query.data.removeprefix(prefijo)  # type: ignore[union-attr]

    def entero(update: Update, prefijo: str) -> int:
        try:
            return max(int(dato(update, prefijo)), 0)
        except ValueError:
            return 0

    def uuid_de(update: Update, prefijo: str) -> UUID | None:
        try:
            return UUID(dato(update, prefijo))
        except ValueError:
            return None

    async def contexto_cliente(update: Update, context: Ctx) -> Contexto:
        """El caso de uso de autorizacion exige rol cliente y membresia activa (AC-001-10)."""
        ctx = await resolver_contexto(identidad, update, context)
        await ejecutar(identidad.autorizacion.exigir, ctx, Rol.CLIENTE)
        return ctx

    async def error(update: Update, exc: Exception, reintento: str) -> None:
        """Mensaje claro sin trazas; un fallo del backend ofrece Reintentar (AC-001-13)."""
        texto = mensaje_de_error(exc)
        teclado = None if isinstance(exc, ErrorDominio) else teclados.reintentar(reintento)
        await responder(update, texto, teclado)

    async def vencido(update: Update, context: Ctx) -> None:
        await responder(update, mensajes.TF_SESION_PERDIDA)
        await navegacion.ir_a(update, context, navegacion.PRINCIPAL)

    # ------------------------------------------------------------------ lista de servicios
    async def mostrar_lista(update: Update, context: Ctx, pagina: int, reintento: str) -> None:
        try:
            ctx = await contexto_cliente(update, context)
            servicios = await ejecutar(catalogo.lectura.servicios_activos, ctx.lavadero_id)
        except Exception as exc:
            await error(update, exc, reintento)
            return
        context.user_data.pop(FLUJO, None)  # type: ignore[union-attr]
        if not servicios:
            navegacion.pantalla(context, "tf:l:0")
            await responder(update, mensajes.TF_SIN_SERVICIOS, teclados.volver())
            return
        pg = paginar(servicios, pagina, TAM_SERVICIOS)
        navegacion.pantalla(context, f"tf:l:{pg.pagina}")
        base = pg.pagina * TAM_SERVICIOS
        lineas = [mensajes.tf_linea(base + i + 1, s.nombre, s.descripcion) for i, s in enumerate(pg.items)]
        await responder(
            update,
            mensajes.tf_lista(lineas, pg.pagina, pg.total_paginas),
            teclados.tf_servicios(
                [(str(s.id), s.nombre) for s in pg.items], pg.pagina, pg.hay_anterior, pg.hay_siguiente
            ),
        )

    async def abrir(update: Update, context: Ctx) -> None:
        await ack(update)
        navegacion.abrir_pantalla(update, context)  # un flujo viejo no debe interceptar Cancelar ni texto
        await mostrar_lista(update, context, 0, teclados.CB_TF_MENU)

    async def lista_pagina(update: Update, context: Ctx) -> None:
        await ack(update)
        pagina = entero(update, teclados.CB_TF_LISTA)
        await mostrar_lista(update, context, pagina, f"{teclados.CB_TF_LISTA}{pagina}")

    # ------------------------------------------------------------------ servicio y sus tipos
    def _servicio_y_tipos(lavadero_id: UUID, sid: UUID):  # type: ignore[no-untyped-def]
        """Un solo salto a hilo para las lecturas de la pantalla: servicio, tipos activos y el precio de cada
        par (`tarifa`, solo lectura; None = sin tarifa)."""
        s = catalogo.lectura.servicio(lavadero_id, sid)
        tipos = catalogo.lectura.tipos_activos(lavadero_id)
        precios = {t.id: catalogo.lectura.tarifa(lavadero_id, sid, t.id).precio for t in tipos}
        return s, tipos, precios

    async def mostrar_servicio(
        update: Update, context: Ctx, sid: UUID, pag_lista: int, pag_tipos: int, reintento: str
    ) -> None:
        try:
            ctx = await contexto_cliente(update, context)
            s, tipos, precios = await ejecutar(_servicio_y_tipos, ctx.lavadero_id, sid)
        except NoEncontrado:  # ajeno o inexistente: no se revela cual (AC-001-11)
            await responder(update, errores.NO_ENCONTRADO)
            await mostrar_lista(update, context, pag_lista, teclados.CB_TF_MENU)
            return
        except Exception as exc:
            await error(update, exc, reintento)
            return
        if not s.activo:  # se desactivo mientras navegaba (AC-001-08)
            await responder(update, mensajes.TF_SERVICIO_NO_DISPONIBLE)
            await mostrar_lista(update, context, pag_lista, teclados.CB_TF_MENU)
            return
        context.user_data[FLUJO] = {"sid": str(s.id), "pag": pag_lista}  # type: ignore[index]
        navegacion.pantalla(context, f"tf:sv|{pag_lista}|{s.id}")
        if not tipos:  # AC-001-07
            await responder(update, mensajes.TF_SIN_TIPOS, teclados.tf_sin_tipos())
            return
        pg = paginar(tipos, pag_tipos, TAM_TIPOS)
        await responder(
            update,
            mensajes.tf_servicio(
                s.nombre,
                s.descripcion,
                s.duracion_min,
                [(t.nombre, precios.get(t.id)) for t in pg.items],
                pg.pagina,
                pg.total_paginas,
            ),
            teclados.tf_tipos(
                [(str(t.id), t.nombre) for t in pg.items], pg.pagina, pg.hay_anterior, pg.hay_siguiente
            ),
        )

    async def servicio_elegido(update: Update, context: Ctx) -> None:
        await ack(update)
        sid = uuid_de(update, teclados.CB_TF_SERV)
        if sid is None:
            await vencido(update, context)
            return
        pag = (context.user_data.get(FLUJO) or {}).get("pag")  # type: ignore[union-attr]
        nav_actual = str((context.user_data.get(navegacion.NAV) or {}).get("actual", ""))  # type: ignore[union-attr]
        if pag is None and nav_actual.startswith("tf:l:"):
            pag = nav_actual.removeprefix("tf:l:")
        try:
            pag_lista = int(pag or 0)
        except ValueError:
            pag_lista = 0
        await mostrar_servicio(update, context, sid, pag_lista, 0, f"{teclados.CB_TF_SERV}{sid}")

    async def tipos_pagina(update: Update, context: Ctx) -> None:
        await ack(update)
        f = context.user_data.get(FLUJO) or {}  # type: ignore[union-attr]
        if "sid" not in f:
            await vencido(update, context)
            return
        pagina = entero(update, teclados.CB_TF_TPAG)
        await mostrar_servicio(
            update, context, UUID(f["sid"]), int(f.get("pag", 0)), pagina, f"{teclados.CB_TF_TPAG}{pagina}"
        )

    # ------------------------------------------------------------------ resultado: duracion y precio del par
    async def tipo_elegido(update: Update, context: Ctx) -> None:
        await ack(update)
        f = context.user_data.get(FLUJO) or {}  # type: ignore[union-attr]
        tid = uuid_de(update, teclados.CB_TF_TIPO)
        if tid is None or "sid" not in f:  # DEC-051: sin estado se pide abrir de nuevo la consulta
            await vencido(update, context)
            return
        sid, pag = UUID(f["sid"]), int(f.get("pag", 0))
        reintento = f"{teclados.CB_TF_TIPO}{tid}"
        try:
            ctx = await contexto_cliente(update, context)
            par = await ejecutar(catalogo.lectura.par, ctx.lavadero_id, sid, tid)
        except NoEncontrado:
            await responder(update, errores.NO_ENCONTRADO)
            await mostrar_servicio(update, context, sid, pag, 0, f"{teclados.CB_TF_SERV}{sid}")
            return
        except Exception as exc:
            await error(update, exc, reintento)
            return
        if not par.servicio.activo:
            await responder(update, mensajes.TF_SERVICIO_NO_DISPONIBLE)
            await mostrar_lista(update, context, pag, teclados.CB_TF_MENU)
            return
        if not par.tipo.activo:
            await responder(update, mensajes.TF_TIPO_NO_DISPONIBLE)
            await mostrar_servicio(update, context, sid, pag, 0, f"{teclados.CB_TF_SERV}{sid}")
            return
        navegacion.pantalla(context, f"tf:rs|{pag}|{sid}")
        if par.tarifa.precio is None:  # BR-24: sin tarifa no hay precio ni reserva
            texto = mensajes.tf_sin_tarifa(par.servicio.nombre, par.tipo.nombre)
        else:
            texto = mensajes.tf_precio(
                par.servicio.nombre, par.tipo.nombre, par.servicio.duracion_min, par.tarifa.precio
            )
        await responder(update, texto, teclados.tf_tras_precio(str(sid)))

    # ------------------------------------------------------------------ Cancelar: destino de cada pantalla
    async def volver_a(update: Update, context: Ctx, destino: str) -> None:
        try:
            if destino.startswith("tf:sv|"):
                _, pag, sid = destino.split("|")
                await mostrar_servicio(update, context, UUID(sid), int(pag), 0, teclados.CB_TF_MENU)
                return
            pagina = int(destino.removeprefix("tf:l:")) if destino.startswith("tf:l:") else 0
        except ValueError:
            pagina = 0
        await mostrar_lista(update, context, pagina, teclados.CB_TF_MENU)

    navegacion.registrar_principal(identidad)
    navegacion.registrar(("tf",), volver_a)

    def cb(fn: Any, patron: str) -> CallbackQueryHandler:
        return CallbackQueryHandler(fn, pattern=patron)

    return [
        cb(abrir, f"^{teclados.CB_TF_MENU}$"),
        cb(lista_pagina, f"^{teclados.CB_TF_LISTA}\\d{{1,6}}$"),
        cb(servicio_elegido, f"^{teclados.CB_TF_SERV}{_UUID_RE}$"),
        cb(tipos_pagina, f"^{teclados.CB_TF_TPAG}\\d{{1,6}}$"),
        cb(tipo_elegido, f"^{teclados.CB_TF_TIPO}{_UUID_RE}$"),
    ]
