"""Unico Enum de estados de la reserva (P0-02, BR-13). Ningun otro modulo escribe estas cadenas a mano."""
from __future__ import annotations

from enum import StrEnum


class EstadoReserva(StrEnum):
    CONFIRMADA = "confirmada"
    EN_ATENCION = "en atencion"
    FINALIZADA = "finalizada"
    CANCELADA = "cancelada"


# Estados que ocupan cupo (BR-16, DEC-035). Hoy solo existen `confirmada`; SPEC-004/007 definiran el resto.
ESTADOS_ACTIVOS: tuple[EstadoReserva, ...] = (EstadoReserva.CONFIRMADA, EstadoReserva.EN_ATENCION)
