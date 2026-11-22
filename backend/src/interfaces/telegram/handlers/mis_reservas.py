"""Mis reservas (SPEC-006): historial y proximas del CLIENTE. Solo DTOs <-> mensajes.

Menu (Proximas / Historial) -> lista de 5 por pagina (el backend pagina en SQL y acota la pagina) -> detalle.
El rol cliente, la membresia dueña y el lavadero los exige cada caso de uso (`ListarMisReservas`,
`ObtenerMiReserva`); aqui solo se pasa el contexto resuelto. Callbacks: `mr:menu`, `mr:prox:<n>`,
`mr:hist:a:<n>` (todas), `mr:hist:r:<n>` (solo realizadas) y `mr:d:<id>`; todos <= 64 bytes. El id de la
reserva solo viaja en `callback_data`, nunca en el texto. Un fallo del backend ofrece Reintentar con el
mismo callback.
"""
from __future__ import annotations

import logging
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from telegram import Update
from telegram.ext import CallbackQueryHandler, ContextTypes

from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.errores import mensaje_de_error
from src.interfaces.telegram.handlers import navegacion
from src.interfaces.telegram.handlers.comun import ejecutar, resolver_contexto
from src.modules.identidad_acceso.application import IdentidadApi
from src.modules.reservas.application import ReservasApi, VistaReservas
from src.shared.contexto import Rol
from src.shared.errores import ErrorDominio, NoEncontrado

log = logging.getLogger(__name__)
Ctx = ContextTypes.DEFAULT_TYPE

FLUJO = "mr_flujo"
LISTA_DEFECTO = f"{teclados.CB_MR_HIST}a:0"
_TITULOS = {
    VistaReservas.PROXIMAS: "Próximas reservas",
    VistaReservas.HISTORIAL: "Historial de reservas",
    VistaReservas.REALIZADAS: "Servicios realizados",
}
_FILTROS = {VistaReservas.PROXIMAS: None, VistaReservas.HISTORIAL: "a", VistaReservas.REALIZADAS: "r"}
_VACIOS = {
    VistaReservas.PROXIMAS: mensajes.MR_SIN_PROXIMAS,
    VistaReservas.HISTORIAL: mensajes.MR_SIN_RESERVAS,
    VistaReservas.REALIZADAS: mensajes.MR_SIN_REALIZADAS,
}


def crear_handlers_mis_reservas(identidad: IdentidadApi, reservas: ReservasApi) -> list[Any]:
    async def responder(update: Update, texto: str, teclado: Any = None) -> None:
        if update.effective_message is not None:
            await update.effective_message.reply_text(texto, reply_markup=teclado)

    async def ack(update: Update) -> None:
        if update.callback_query is not None:
            await update.callback_query.answer()

    def dato(update: Update, prefijo: str) -> str:
        return update.callback_query.data.removeprefix(prefijo)  # type: ignore[union-attr]

    async def error(update: Update, exc: Exception, reintento: str) -> None:
        """Mensaje claro sin trazas; un fallo del backend ofrece Reintentar (AC-006-13)."""
        texto = mensaje_de_error(exc)
        teclado = None if isinstance(exc, ErrorDominio) else teclados.reintentar(reintento)
        await responder(update, texto, teclado)

    def lista_actual(context: Ctx) -> str:
        return str((context.user_data.get(FLUJO) or {}).get("lista", LISTA_DEFECTO))  # type: ignore[union-attr]

    # ------------------------------------------------------------------ menu
    async def mostrar_menu(update: Update, context: Ctx) -> None:
        navegacion.pantalla(context, "mr:menu")
        await responder(update, mensajes.MR_MENU, teclados.mr_menu())

    async def menu(update: Update, context: Ctx) -> None:
        await ack(update)
        navegacion.abrir_pantalla(update, context)  # un flujo viejo no debe interceptar Cancelar ni texto
        try:  # AC-006-09: el menu tambien exige rol cliente (mismo mensaje que las listas)
            ctx = await resolver_contexto(identidad, update, context)
            await ejecutar(identidad.autorizacion.exigir, ctx, Rol.CLIENTE)
        except Exception as exc:
            await error(update, exc, teclados.CB_MR_MENU)
            return
        await mostrar_menu(update, context)

    # ------------------------------------------------------------------ lista
    async def mostrar_lista(update: Update, context: Ctx, vista: VistaReservas, pagina: int) -> None:
        filtro = _FILTROS[vista]
        prefijo = teclados.CB_MR_PROX if filtro is None else f"{teclados.CB_MR_HIST}{filtro}:"
        reintento = f"{prefijo}{pagina}"
        try:
            ctx = await resolver_contexto(identidad, update, context)
            res = await ejecutar(
                reservas.listar_mis_reservas, ctx, vista, pagina, mensajes.MR_TAMANO_PAGINA
            )
        except Exception as exc:
            await error(update, exc, reintento)
            return
        actual = f"{prefijo}{res.pagina}"  # el backend acota la pagina fuera de rango (AC-006-01)
        navegacion.pantalla(context, actual)
        context.user_data[FLUJO] = {"lista": actual}  # type: ignore[index]
        if not res.items:
            await responder(update, _VACIOS[vista], teclados.mr_vacia(filtro))
            return
        lineas = [
            mensajes.mr_linea(
                res.pagina * mensajes.MR_TAMANO_PAGINA + i + 1,
                r.inicio.astimezone(ZoneInfo(r.zona_horaria)), r.servicio_nombre, r.tipo_vehiculo_nombre,
                r.estado, r.precio,
            )
            for i, r in enumerate(res.items)
        ]
        etiquetas = [
            (str(r.id), f"{res.pagina * mensajes.MR_TAMANO_PAGINA + i + 1}. "
             f"{r.inicio.astimezone(ZoneInfo(r.zona_horaria)):%d/%m %H:%M} {r.servicio_nombre}")
            for i, r in enumerate(res.items)
        ]
        await responder(
            update,
            mensajes.mr_lista(_TITULOS[vista], lineas, res.pagina, res.total_paginas),
            teclados.mr_lista(etiquetas, prefijo, res.pagina, res.hay_anterior, res.hay_siguiente, filtro),
        )

    async def proximas(update: Update, context: Ctx) -> None:
        await ack(update)
        pagina = _entero(dato(update, teclados.CB_MR_PROX))
        await mostrar_lista(update, context, VistaReservas.PROXIMAS, pagina)

    async def historial(update: Update, context: Ctx) -> None:
        await ack(update)
        filtro, _, pagina = dato(update, teclados.CB_MR_HIST).partition(":")
        vista = VistaReservas.REALIZADAS if filtro == "r" else VistaReservas.HISTORIAL
        await mostrar_lista(update, context, vista, _entero(pagina))

    # ------------------------------------------------------------------ detalle
    async def detalle(update: Update, context: Ctx) -> None:
        await ack(update)
        try:
            rid = UUID(dato(update, teclados.CB_MR_DET))
        except ValueError:
            await responder(update, errores.NO_ENCONTRADO)
            return
        lista = lista_actual(context)
        try:
            ctx = await resolver_contexto(identidad, update, context)
            r = await ejecutar(reservas.obtener_mi_reserva, ctx, rid)
        except NoEncontrado:  # ajena o inexistente: no se revela cual (AC-006-08); se vuelve a la lista
            await responder(update, errores.NO_ENCONTRADO)
            await ir_a_lista(update, context, lista)
            return
        except Exception as exc:
            await error(update, exc, f"{teclados.CB_MR_DET}{rid}")
            return
        zona = ZoneInfo(r.zona_horaria)
        navegacion.pantalla(context, f"mr:det|{lista}|{rid}")
        await responder(
            update,
            mensajes.mr_detalle(
                r.servicio_nombre, r.tipo_vehiculo_nombre, r.inicio.astimezone(zona), r.fin.astimezone(zona),
                r.duracion_minutos, r.precio, r.estado, r.observaciones,
            ),
            teclados.mr_detalle(lista),
        )

    # ------------------------------------------------------------------ Cancelar: destino de cada pantalla
    async def ir_a_lista(update: Update, context: Ctx, destino: str) -> None:
        if destino.startswith(teclados.CB_MR_PROX):
            pagina = _entero(destino.removeprefix(teclados.CB_MR_PROX))
            await mostrar_lista(update, context, VistaReservas.PROXIMAS, pagina)
            return
        filtro, _, pagina = destino.removeprefix(teclados.CB_MR_HIST).partition(":")
        vista = VistaReservas.REALIZADAS if filtro == "r" else VistaReservas.HISTORIAL
        await mostrar_lista(update, context, vista, _entero(pagina))

    async def volver_a(update: Update, context: Ctx, destino: str) -> None:
        if destino.startswith((teclados.CB_MR_PROX, teclados.CB_MR_HIST)):
            await ir_a_lista(update, context, destino)
        else:  # mr:menu y cualquier otro
            await mostrar_menu(update, context)

    navegacion.registrar_principal(identidad)
    navegacion.registrar(("mr",), volver_a)

    def cb(fn: Any, patron: str) -> CallbackQueryHandler:
        return CallbackQueryHandler(fn, pattern=patron)

    return [
        cb(menu, f"^{teclados.CB_MR_MENU}$"),
        cb(proximas, f"^{teclados.CB_MR_PROX}\\d{{1,6}}$"),
        cb(historial, f"^{teclados.CB_MR_HIST}[ar]:\\d{{1,6}}$"),
        cb(detalle, f"^{teclados.CB_MR_DET}[0-9a-fA-F-]{{36}}$"),
    ]


def _entero(texto: str) -> int:
    try:
        return max(int(texto), 0)
    except ValueError:
        return 0
