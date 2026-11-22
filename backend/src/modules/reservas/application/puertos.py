"""Puertos de reservas (implementados en infrastructure)."""
from __future__ import annotations

from datetime import datetime
from typing import Protocol, Self
from uuid import UUID

from src.modules.reservas.domain.franjas import Ocupacion
from src.modules.reservas.domain.modelo import NuevaReserva, Reserva


class ReservaRepo(Protocol):
    """Todo se filtra por lavadero_id (BR-17). Las escrituras lanzan ErrorGuardado ante fallo tecnico."""

    def bloquear_lavadero(self, lavadero_id: UUID) -> None:
        """SELECT ... FOR UPDATE de la fila del lavadero (ADR-002). NoEncontrado si no existe."""
        ...

    def por_clave(self, lavadero_id: UUID, clave: str) -> Reserva | None:
        """Reserva con esa clave de idempotencia en ESE lavadero (ADR-007)."""
        ...

    def ocupaciones(self, lavadero_id: UUID, desde: datetime, hasta: datetime) -> list[Ocupacion]:
        """Reservas activas (DEC-035) cuyo intervalo se solapa con [desde, hasta)."""
        ...

    def insertar(self, nueva: NuevaReserva, responsable_membresia_id: UUID, ahora: datetime) -> Reserva:
        """Inserta la reserva y su primer `historial_estado` (None -> estado) en la transaccion actual."""
        ...

    def ocupaciones_futuras(self, lavadero_id: UUID, desde: datetime) -> list[Ocupacion]:
        """Reservas activas (DEC-035) del lavadero cuyo `fin` es posterior a `desde` (SPEC-012, sobrecupo)."""
        ...


class ReservasUoW(Protocol):
    """Unidad de trabajo: una transaccion corta."""

    repo: ReservaRepo

    def __enter__(self) -> Self: ...

    def __exit__(self, *exc: object) -> None: ...

    def commit(self) -> None: ...
