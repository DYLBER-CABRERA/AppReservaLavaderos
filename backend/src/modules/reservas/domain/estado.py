"""Unico Enum de estados de la reserva (P0-02, BR-13). Ningun otro modulo escribe estas cadenas a mano."""
from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum


class EstadoReserva(StrEnum):
    CONFIRMADA = "confirmada"
    EN_ATENCION = "en atencion"
    FINALIZADA = "finalizada"
    CANCELADA = "cancelada"


# Estados que ocupan cupo (BR-16, DEC-035, DEC-064): cancelada y finalizada liberan el cupo.
ESTADOS_ACTIVOS: tuple[EstadoReserva, ...] = (EstadoReserva.CONFIRMADA, EstadoReserva.EN_ATENCION)


# Maquina de estados (BR-13, DEC-069): unico lugar donde se declaran las transiciones permitidas.
TRANSICIONES: Mapping[EstadoReserva, frozenset[EstadoReserva]] = {
    EstadoReserva.CONFIRMADA: frozenset({EstadoReserva.EN_ATENCION, EstadoReserva.CANCELADA}),
    EstadoReserva.EN_ATENCION: frozenset({EstadoReserva.FINALIZADA}),
    EstadoReserva.FINALIZADA: frozenset(),
    EstadoReserva.CANCELADA: frozenset(),
}


def transicion_permitida(actual: EstadoReserva, nuevo: EstadoReserva) -> bool:
    """BR-13: confirmada -> en atencion -> finalizada, y confirmada -> cancelada. Sin retrocesos."""
    return nuevo in TRANSICIONES[actual]


def puede_cambiar(estado: EstadoReserva) -> bool:
    """BR-13: solo una reserva `confirmada` se puede modificar o cancelar (SPEC-004)."""
    return estado is EstadoReserva.CONFIRMADA
