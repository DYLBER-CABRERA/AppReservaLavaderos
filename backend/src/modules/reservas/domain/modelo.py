"""Entidad y reglas puras de la reserva (SPEC-003). Sin frameworks."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from src.modules.reservas.domain.errores import ObservacionesInvalidas, SolicitudInvalida
from src.modules.reservas.domain.estado import EstadoReserva
from src.modules.reservas.domain.franjas import fin_de_reserva, franjas_ocupadas

OBSERVACIONES_MAX = 300  # DEC-036
_TOKEN = re.compile(r"[0-9a-f]{32}")


@dataclass(frozen=True, slots=True)
class NuevaReserva:
    """Reserva por insertar: precio y duracion son el snapshot vigente al crear (DEC-034)."""

    lavadero_id: UUID
    cliente_membresia_id: UUID
    servicio_id: UUID
    tipo_vehiculo_id: UUID
    inicio: datetime
    fin: datetime
    franjas: int
    duracion_minutos: int
    precio: Decimal
    observaciones: str | None
    clave_idempotencia: str
    estado: EstadoReserva = EstadoReserva.CONFIRMADA  # BR-12


@dataclass(frozen=True, slots=True)
class Reserva:
    id: UUID
    lavadero_id: UUID
    cliente_membresia_id: UUID
    servicio_id: UUID
    tipo_vehiculo_id: UUID
    inicio: datetime
    fin: datetime
    franjas: int
    duracion_minutos: int
    precio: Decimal
    estado: EstadoReserva
    observaciones: str | None
    clave_idempotencia: str


def validar_token(token: str | None) -> str:
    """El token (uuid4 hex, 32 caracteres) es la clave de idempotencia (DEC-031)."""
    t = (token or "").strip().lower()
    if not _TOKEN.fullmatch(t):
        raise SolicitudInvalida("La solicitud no es valida; vuelve a empezar la reserva")
    return t


def normalizar_observaciones(texto: str | None) -> str | None:
    """Opcionales; maximo 300 caracteres (DEC-036, AC-003-12). Vacio -> None."""
    t = (texto or "").strip()
    if len(t) > OBSERVACIONES_MAX:
        raise ObservacionesInvalidas(f"Las observaciones admiten como maximo {OBSERVACIONES_MAX} caracteres")
    return t or None


def construir_reserva(
    lavadero_id: UUID,
    cliente_membresia_id: UUID,
    servicio_id: UUID,
    tipo_vehiculo_id: UUID,
    inicio: datetime,
    duracion_minutos: int,
    precio: Decimal,
    observaciones: str | None,
    token: str,
) -> NuevaReserva:
    franjas = franjas_ocupadas(duracion_minutos)
    return NuevaReserva(
        lavadero_id, cliente_membresia_id, servicio_id, tipo_vehiculo_id,
        inicio, fin_de_reserva(inicio, franjas), franjas, duracion_minutos, precio, observaciones, token,
    )
