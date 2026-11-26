"""Avisos al cliente (SPEC-005) del lado de Telegram: adaptador de envio, arranque del job y pedido de avisos.

- `EnviadorTelegram` implementa el puerto `EnviadorMensajes` (DEC-083): compone el texto con `mensajes.py`
  (DEC-084) desde el `AvisoDto` y lo envia SOLO a `aviso.telegram_id`. Traduce los errores de Telegram:
  `Forbidden` (el cliente bloqueo el bot) -> BLOQUEADO; red, `TimedOut`, `RetryAfter` y demas -> transitorio.
  El log no lleva nombre, texto ni `telegram_id` (AC-005-09).
- `iniciar_avisos` / `detener_avisos`: el bucle `ejecutar_periodicamente` de `notificaciones` (P05-05, sin
  APScheduler) se arranca en `post_init` y se cancela limpiamente al detener el bot (AC-005-15).
- `pedir_aviso`: los handlers de reservar, modificar y cancelar piden el aviso DESPUES de responder al usuario
  y solo cuando hubo un cambio real (DEC-079). Es de mejor esfuerzo: un fallo nunca revierte la reserva ni
  deja al usuario sin respuesta (AC-005-16).
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from telegram.error import Forbidden, TelegramError

from src.interfaces.telegram import mensajes
from src.interfaces.telegram.handlers.comun import ejecutar
from src.modules.notificaciones.application import (
    INTERVALO_SEGUNDOS,
    PRIMERA_ESPERA_SEGUNDOS,
    AvisoDto,
    NotificacionesApi,
    ResultadoEnvio,
    TipoAviso,
    avisar_sin_fallar,
    ejecutar_periodicamente,
)
from src.shared.contexto import Contexto

log = logging.getLogger(__name__)

TAREA = "tarea_avisos"  # clave en `application.bot_data` de la tarea del job


def texto_aviso(aviso: AvisoDto) -> str:
    """Texto fijo en espanol, sin UUID, con la fecha y hora en la zona del lavadero (AC-005-14)."""
    inicio = aviso.inicio.astimezone(ZoneInfo(aviso.zona_horaria))
    datos = (aviso.lavadero_nombre, aviso.servicio_nombre, aviso.tipo_vehiculo_nombre, inicio)
    if aviso.tipo is TipoAviso.CONFIRMACION:
        return mensajes.aviso_confirmacion(*datos, aviso.precio)
    if aviso.tipo is TipoAviso.CAMBIO:
        return mensajes.aviso_cambio(*datos)
    if aviso.tipo is TipoAviso.CANCELACION:
        return mensajes.aviso_cancelacion(*datos)
    return mensajes.aviso_recordatorio(*datos)  # recordatorio_1 y recordatorio_2


class EnviadorTelegram:
    """Adaptador del puerto `EnviadorMensajes` con el `Bot` de python-telegram-bot."""

    def __init__(self, bot: Any) -> None:
        self._bot = bot

    async def enviar(self, aviso: AvisoDto) -> ResultadoEnvio:
        try:
            await self._bot.send_message(chat_id=aviso.telegram_id, text=texto_aviso(aviso))
        except Forbidden:  # el cliente bloqueo el bot: sin reintentos (AC-005-09)
            log.info("Aviso %s: el destinatario bloqueo el bot", aviso.aviso_id)
            return ResultadoEnvio.BLOQUEADO
        except TelegramError as exc:  # TimedOut, NetworkError, RetryAfter, 5xx...: reintento (AC-005-10)
            log.warning("Aviso %s: error de Telegram (%s)", aviso.aviso_id, type(exc).__name__)
            return ResultadoEnvio.ERROR_TRANSITORIO
        return ResultadoEnvio.ENVIADO


def iniciar_avisos(
    application: Any, notificaciones: NotificacionesApi, intervalo: float = INTERVALO_SEGUNDOS,
    primera_espera: float = PRIMERA_ESPERA_SEGUNDOS,
) -> asyncio.Task[None]:
    """Arranca el job de avisos cada `intervalo` segundos (DEC-078) dentro del bucle del bot."""
    procesar = notificaciones.procesador(EnviadorTelegram(application.bot))
    tarea = asyncio.create_task(ejecutar_periodicamente(procesar, intervalo, primera_espera), name=TAREA)
    application.bot_data[TAREA] = tarea
    return tarea


async def detener_avisos(application: Any) -> None:
    """Cancela el job al cerrar el bot (sin dejar tareas colgadas). Idempotente."""
    tarea = application.bot_data.pop(TAREA, None)
    if tarea is None or tarea.done():
        return
    tarea.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await tarea


Programar = Callable[[Contexto, UUID], object]


async def pedir_aviso(programar: Programar | None, ctx: Contexto, reserva_id: UUID) -> bool:
    """Pide a `notificaciones` el aviso de una reserva ya guardada (DEC-079). Nunca lanza: False si no se pudo
    (o si `notificaciones` no esta compuesto). La reserva no cambia por un fallo aqui (AC-005-16)."""
    if programar is None:
        return False
    try:
        return bool(await ejecutar(avisar_sin_fallar, programar, ctx, reserva_id))
    except Exception as exc:  # noqa: BLE001 - el aviso es de mejor esfuerzo (P05-02)
        log.warning("No se pudo pedir el aviso de una reserva (%s)", type(exc).__name__)
        return False
