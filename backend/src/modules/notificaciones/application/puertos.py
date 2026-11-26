"""Puertos de notificaciones (SPEC-005). `RecordatorioRepo` lo implementa la infraestructura SQL;
`EnviadorMensajes` lo implementa la interfaz de Telegram (adaptador `EnviadorTelegram`, DEC-083)."""
from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import TYPE_CHECKING, Protocol, Self
from uuid import UUID

from src.modules.notificaciones.domain.modelo import Aviso, EstadoAviso, ResultadoEnvio, TipoAviso

if TYPE_CHECKING:
    from src.modules.notificaciones.application.dto import AvisoDto


class RecordatorioRepo(Protocol):
    """Outbox `recordatorio`. Todo lleva `lavadero_id` (BR-17). Las escrituras lanzan ErrorGuardado ante fallo
    tecnico."""

    def bloquear_reserva(self, lavadero_id: UUID, reserva_id: UUID) -> None:
        """Serializa la programacion de avisos de UNA reserva (bloqueo transaccional, sin tocar `reserva`):
        evita dos recordatorios pendientes del mismo tipo (AC-005-04) y avisos duplicados."""
        ...

    def existe(self, lavadero_id: UUID, reserva_id: UUID, tipo: TipoAviso) -> bool:
        """Hay alguna fila (en cualquier estado) de ese tipo para la reserva."""
        ...

    def insertar(
        self, lavadero_id: UUID, reserva_id: UUID, tipo: TipoAviso, programado_para: datetime
    ) -> None: ...

    def anular_pendientes(self, lavadero_id: UUID, reserva_id: UUID, tipos: Sequence[TipoAviso]) -> int:
        """Pasa a `anulado` las filas `pendiente` de esos tipos; las `enviado`/`fallido` no se tocan."""
        ...

    def reclamar(self, ahora: datetime, limite: int) -> list[Aviso]:
        """Hasta `limite` filas `pendiente` con `programado_para <= ahora`, por hora, con
        `FOR UPDATE SKIP LOCKED` (ADR-003, AC-005-12). De todos los lavaderos: cada fila trae el suyo."""
        ...

    def arrendar(self, lavadero_id: UUID, aviso_id: UUID, hasta: datetime) -> None:
        """Reclamo antes de enviar (DEC-083): `intentos + 1` y `programado_para = hasta`, para que otro tick
        no la tome mientras se envia (entrega al menos una vez, P05-06)."""
        ...

    def marcar(
        self, lavadero_id: UUID, aviso_id: UUID, estado: EstadoAviso, *,
        enviado_en: datetime | None = None, programado_para: datetime | None = None,
        solo_si_pendiente: bool = False,
    ) -> None: ...

    def por_reserva(self, lavadero_id: UUID, reserva_id: UUID) -> list[Aviso]:
        """Filas de la reserva en ESE lavadero (consulta y pruebas)."""
        ...


class NotificacionesUoW(Protocol):
    repo: RecordatorioRepo

    def __enter__(self) -> Self: ...

    def __exit__(self, *exc: object) -> None: ...

    def commit(self) -> None: ...


class EnviadorMensajes(Protocol):
    """Puerto de salida (DEC-083). El adaptador de Telegram compone el texto con `mensajes.py` (DEC-084) a
    partir del `AvisoDto` y lo envia SOLO a `aviso.telegram_id`. Debe traducir los errores de Telegram:
    `Forbidden` -> BLOQUEADO; `TimedOut`, `NetworkError`, `RetryAfter`, 5xx -> ERROR_TRANSITORIO. Una
    excepcion no traducida se trata como transitoria."""

    async def enviar(self, aviso: AvisoDto) -> ResultadoEnvio: ...


__all__ = ["EnviadorMensajes", "NotificacionesUoW", "RecordatorioRepo"]
