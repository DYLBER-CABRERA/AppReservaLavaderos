"""Agenda y atencion del servicio (SPEC-007): empleado y administrador. Solo DTOs <-> mensajes.

Agenda de una fecha (hoy por defecto, zona del lavadero), 8 por pagina, con "Ayer", "Manana", "Otra fecha"
(texto `dd/mm/aaaa`) y "Actualizar" (cada consulta lee la base, DEC-072). Del detalle de una reserva el
empleado puede "Iniciar atencion" o "Finalizar"; el administrador solo lee (DEC-066): los botones salen de los
indicadores `puede_iniciar` / `puede_finalizar` del DTO y el backend decide igualmente (BR-11).
Rol, lavadero y membresia activa los exige cada caso de uso; aqui solo se pasa el contexto resuelto.

Callbacks (todos <= 64 bytes; el id de la reserva solo viaja en `callback_data`, nunca en el texto):
`ag:hoy`, `ag:d:AAAA-MM-DD:<pagina>`, `ag:otra`, `ag:ver:<id>`, `ag:ini:<id>`, `ag:fin:<id>`.
"Otra fecha" es un paso de texto: conversacion `ag` (estado en `user_data["ag_flujo"]`), registrada en
`navegacion.CONVERSACIONES` para que abrir otra pantalla la descarte.
"""
from __future__ import annotations

import logging
import re
from datetime import date, datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from telegram import Update
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.errores import mensaje_de_error
from src.interfaces.telegram.handlers import navegacion
from src.interfaces.telegram.handlers.comun import ejecutar, resolver_contexto
from src.modules.identidad_acceso.application import IdentidadApi
from src.modules.reservas.application import (
    TAMANO_AGENDA,
    EstadoReserva,
    ReservaNoActiva,
    ReservasApi,
    SolicitudInvalida,
    TransicionInvalida,
)
from src.shared.contexto import Rol
from src.shared.errores import ErrorDominio, NoEncontrado
from src.shared.paginacion import LIMITE_TELEGRAM

log = logging.getLogger(__name__)
Ctx = ContextTypes.DEFAULT_TYPE

FLUJO = "ag_flujo"  # paso de texto de "Otra fecha"
LISTA = "ag_lista"  # callback de la ultima agenda mostrada (a donde vuelve el detalle)
FECHA = 0
_UUID_RE = "[0-9a-fA-F-]{36}"
_FECHA_TEXTO = re.compile(r"^(\d{2})/(\d{2})/(\d{4})$")
FECHA_MIN = date(1900, 1, 1)  # fuera de [FECHA_MIN, FECHA_MAX] la fecha es invalida (BUG-007-01)
FECHA_MAX = date(2200, 12, 31)


def fecha_en_rango(fecha: date) -> bool:
    return FECHA_MIN <= fecha <= FECHA_MAX


def parsear_fecha(texto: str) -> date | None:
    """`dd/mm/aaaa` estricto; None si no es una fecha real (31/02/2026, texto)."""
    m = _FECHA_TEXTO.match(texto.strip())
    if m is None:
        return None
    try:
        fecha = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None
    return fecha if fecha_en_rango(fecha) else None


def crear_handlers_agenda(identidad: IdentidadApi, reservas: ReservasApi) -> list[Any]:
    async def responder(update: Update, texto: str, teclado: Any = None) -> None:
        if update.effective_message is not None:
            if len(texto) > LIMITE_TELEGRAM:  # BR-21: red de seguridad; la agenda ya va paginada
                texto = texto[: LIMITE_TELEGRAM - 1] + "…"
            await update.effective_message.reply_text(texto, reply_markup=teclado)

    async def ack(update: Update, texto: str | None = None, alerta: bool = False) -> None:
        if update.callback_query is not None:
            await update.callback_query.answer(texto, show_alert=alerta)

    def dato(update: Update, prefijo: str) -> str:
        return update.callback_query.data.removeprefix(prefijo)  # type: ignore[union-attr]

    def id_de(update: Update, prefijo: str) -> UUID | None:
        try:
            return UUID(dato(update, prefijo))
        except ValueError:
            return None

    async def error(update: Update, exc: Exception, reintento: str) -> None:
        """Mensaje claro sin trazas; un fallo del backend ofrece Reintentar (AC-007-16)."""
        if isinstance(exc, ErrorDominio) and exc.codigo != "error_guardado":
            await responder(update, mensaje_de_error(exc))
            return
        # fallo tecnico (ErrorGuardado u otro): el estado no cambia y se ofrece Reintentar (AC-007-16)
        texto = mensajes.AG_ERROR_GUARDADO if isinstance(exc, ErrorDominio) else mensaje_de_error(exc)
        await responder(update, texto, teclados.reintentar(reintento))

    def lista_actual(context: Ctx) -> str:
        return str(context.user_data.get(LISTA, teclados.CB_AG_HOY))  # type: ignore[union-attr]

    # ------------------------------------------------------------------ agenda
    async def mostrar_agenda(update: Update, context: Ctx, fecha: date | None, pagina: int) -> str:
        """Dibuja la agenda. Devuelve "ok", "invalida" (fecha fuera de rango) o "error"."""
        reintento = (
            teclados.CB_AG_HOY if fecha is None else f"{teclados.CB_AG_DIA}{fecha.isoformat()}:{pagina}"
        )
        try:
            ctx = await resolver_contexto(identidad, update, context)
            if fecha is not None and not fecha_en_rango(fecha):
                # fecha extrema (p. ej. un callback forjado): invalida, sin consultar ni dibujar botones;
                # el rol se exige igualmente en el caso de uso
                await ejecutar(identidad.autorizacion.exigir, ctx, Rol.EMPLEADO, Rol.ADMINISTRADOR)
                return "invalida"
            res = await ejecutar(reservas.consultar_agenda, ctx, fecha, pagina, TAMANO_AGENDA)
        except SolicitudInvalida:
            return "invalida"
        except Exception as exc:
            await error(update, exc, reintento)
            return "error"
        pg = res.pagina
        actual = f"{teclados.CB_AG_DIA}{res.fecha.isoformat()}:{pg.pagina}"  # el backend acota la pagina
        context.user_data[LISTA] = actual  # type: ignore[index]
        navegacion.pantalla(context, actual)
        lineas = [
            mensajes.ag_linea(
                i.inicio, i.fin, i.servicio_nombre, i.tipo_vehiculo_nombre, i.cliente_nombre, i.estado
            )
            for i in pg.items
        ]
        etiquetas = [
            (str(i.reserva_id), f"{i.inicio:%H:%M} {i.servicio_nombre} - {i.cliente_nombre}")
            for i in pg.items
        ]
        await responder(
            update,
            mensajes.ag_lista(res.fecha, lineas, pg.pagina, pg.total_paginas, pg.total_items),
            teclados.ag_lista(etiquetas, res.fecha, pg.pagina, pg.hay_anterior, pg.hay_siguiente),
        )
        return "ok"

    async def hoy(update: Update, context: Ctx) -> int:
        await ack(update)
        await mostrar_agenda(update, context, None, 0)
        return ConversationHandler.END

    async def dia(update: Update, context: Ctx) -> int:
        texto, _, pagina = dato(update, teclados.CB_AG_DIA).partition(":")
        try:
            fecha = date.fromisoformat(texto)
            n = max(int(pagina), 0)
        except ValueError:
            await ack(update, mensajes.AG_NO_VIGENTE, alerta=True)
            return ConversationHandler.END
        await ack(update)
        if await mostrar_agenda(update, context, fecha, n) == "invalida":
            await responder(update, mensajes.AG_FECHA_INVALIDA)
        return ConversationHandler.END

    # ------------------------------------------------------------------ "Otra fecha" (texto)
    async def otra_fecha(update: Update, context: Ctx) -> int:
        await ack(update)
        try:  # AC-007-06: el rol se exige tambien al abrir el paso de texto
            ctx = await resolver_contexto(identidad, update, context)
            await ejecutar(identidad.autorizacion.exigir, ctx, Rol.EMPLEADO, Rol.ADMINISTRADOR)
        except Exception as exc:
            await error(update, exc, teclados.CB_AG_OTRA)
            return ConversationHandler.END
        context.user_data[FLUJO] = {"paso": "fecha"}  # type: ignore[index]
        navegacion.iniciar_flujo(context, mensajes.CANCELADO_SIN_CAMBIOS, lista_actual(context))
        await responder(update, mensajes.AG_PEDIR_FECHA, teclados.cancelar())
        return FECHA

    async def fecha_recibida(update: Update, context: Ctx) -> int:
        if FLUJO not in context.user_data:  # type: ignore[operator]
            await responder(update, mensajes.AG_NO_VIGENTE)
            return ConversationHandler.END
        texto = (update.effective_message.text or "") if update.effective_message else ""
        fecha = parsear_fecha(texto)
        if fecha is None:  # validacion inmediata: se repregunta y la pantalla no cambia
            await responder(update, mensajes.AG_FECHA_INVALIDA, teclados.cancelar())
            return FECHA
        resultado = await mostrar_agenda(update, context, fecha, 0)
        if resultado == "invalida":
            await responder(update, mensajes.AG_FECHA_INVALIDA, teclados.cancelar())
            return FECHA
        context.user_data.pop(FLUJO, None)  # type: ignore[union-attr]
        return ConversationHandler.END

    # ------------------------------------------------------------------ detalle y acciones
    async def mostrar_detalle(update: Update, context: Ctx, rid: UUID, lista: str) -> None:
        try:
            ctx = await resolver_contexto(identidad, update, context)
            d = await ejecutar(reservas.obtener_reserva_de_agenda, ctx, rid)
        except NoEncontrado:  # inexistente o de otro lavadero: misma respuesta (AC-007-14)
            await responder(update, errores.NO_ENCONTRADO)
            await volver_a(update, context, lista)
            return
        except ReservaNoActiva as exc:  # cancelada: no se muestran sus datos (AC-007-08)
            await responder(update, mensaje_de_error(exc))
            await volver_a(update, context, lista)
            return
        except Exception as exc:
            await error(update, exc, f"{teclados.CB_AG_VER}{rid}")
            return
        r = d.reserva
        navegacion.pantalla(context, f"ag:ver|{lista}|{rid}")
        await responder(
            update,
            mensajes.ag_detalle(
                d.cliente_nombre, r.tipo_vehiculo_nombre, r.servicio_nombre, _local(r.inicio, r.zona_horaria),
                _local(r.fin, r.zona_horaria), r.duracion_minutos, r.precio, r.estado, r.observaciones,
            ),
            teclados.ag_detalle(lista, str(r.id), d.puede_iniciar, d.puede_finalizar),
        )

    async def ver(update: Update, context: Ctx) -> int:
        await ack(update)
        rid = id_de(update, teclados.CB_AG_VER)
        if rid is None:
            await responder(update, errores.NO_ENCONTRADO)
            return ConversationHandler.END
        await mostrar_detalle(update, context, rid, lista_actual(context))
        return ConversationHandler.END

    async def _cambiar(update: Update, context: Ctx, prefijo: str, nuevo: EstadoReserva) -> int:
        await ack(update)
        rid = id_de(update, prefijo)
        lista = lista_actual(context)
        if rid is None:
            await responder(update, errores.NO_ENCONTRADO)
            return ConversationHandler.END
        try:
            ctx = await resolver_contexto(identidad, update, context)
            res = await ejecutar(reservas.cambiar_estado_reserva, ctx, rid, nuevo)
        except NoEncontrado:
            await responder(update, errores.NO_ENCONTRADO)
            await volver_a(update, context, lista)
            return ConversationHandler.END
        except TransicionInvalida as exc:  # el estado no cambio: se muestra el vigente
            await responder(update, mensaje_de_error(exc))
            await mostrar_detalle(update, context, rid, lista)
            return ConversationHandler.END
        except Exception as exc:  # AC-007-16: el estado no cambia; Reintentar
            await error(update, exc, f"{prefijo}{rid}")
            return ConversationHandler.END
        if nuevo is EstadoReserva.EN_ATENCION:
            texto = mensajes.AG_YA_INICIADA if res.ya_estaba else mensajes.AG_INICIADA
        else:
            texto = mensajes.AG_YA_FINALIZADA if res.ya_estaba else mensajes.AG_FINALIZADA
        await responder(update, texto)
        await mostrar_detalle(update, context, rid, lista)
        return ConversationHandler.END

    async def iniciar(update: Update, context: Ctx) -> int:
        return await _cambiar(update, context, teclados.CB_AG_INI, EstadoReserva.EN_ATENCION)

    async def finalizar(update: Update, context: Ctx) -> int:
        return await _cambiar(update, context, teclados.CB_AG_FIN, EstadoReserva.FINALIZADA)

    # ------------------------------------------------------------------ Cancelar: destino de cada pantalla
    async def volver_a(update: Update, context: Ctx, destino: str) -> None:
        if destino.startswith("ag:ver|"):
            _, lista, rid = destino.split("|")
            await mostrar_detalle(update, context, UUID(rid), lista)
        elif destino.startswith(teclados.CB_AG_DIA):
            texto, _, pagina = destino.removeprefix(teclados.CB_AG_DIA).partition(":")
            await mostrar_agenda(update, context, date.fromisoformat(texto), int(pagina or 0))
        else:  # ag:hoy y cualquier otro
            await mostrar_agenda(update, context, None, 0)

    navegacion.registrar_principal(identidad)
    navegacion.registrar(("ag",), volver_a)

    async def cancelar(update: Update, context: Ctx) -> int:
        await ack(update)
        await navegacion.cancelar(update, context)
        return ConversationHandler.END

    def cb(fn: Any, patron: str) -> CallbackQueryHandler:
        return CallbackQueryHandler(navegacion.entrada("ag", fn), pattern=patron)

    acciones = [
        cb(hoy, f"^{teclados.CB_AG_HOY}$"),
        cb(dia, f"^{teclados.CB_AG_DIA}\\d{{4}}-\\d{{2}}-\\d{{2}}:\\d{{1,6}}$"),
        cb(otra_fecha, f"^{teclados.CB_AG_OTRA}$"),
        cb(ver, f"^{teclados.CB_AG_VER}{_UUID_RE}$"),
        cb(iniciar, f"^{teclados.CB_AG_INI}{_UUID_RE}$"),
        cb(finalizar, f"^{teclados.CB_AG_FIN}{_UUID_RE}$"),
    ]
    conv = ConversationHandler(
        name="ag",
        entry_points=acciones,
        states={FECHA: [MessageHandler(filters.TEXT & ~filters.COMMAND, fecha_recibida), *acciones]},
        fallbacks=[cb(cancelar, f"^{teclados.CB_CANCELAR}$"), CommandHandler("cancelar", cancelar)],
    )
    return [conv]


def _local(dt: datetime, zona: str) -> datetime:
    return dt.astimezone(ZoneInfo(zona))
