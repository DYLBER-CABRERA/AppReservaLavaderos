"""DTOs de reservas (entrada y salida de los casos de uso de SPEC-003). Las fechas salen con la zona
horaria del lavadero; las que entran deben traer zona horaria (aware)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ConsultarFranjasCmd:
    servicio_id: UUID
    tipo_vehiculo_id: UUID
    fecha: date  # fecha local del lavadero


@dataclass(frozen=True, slots=True)
class FranjasLibresDto:
    """Inicios libres de un dia para el par servicio + tipo (nucleo de SPEC-002)."""

    fecha: date
    zona_horaria: str
    servicio_nombre: str
    tipo_vehiculo_nombre: str
    duracion_minutos: int
    precio: Decimal
    inicios: tuple[datetime, ...]


@dataclass(frozen=True, slots=True)
class PrepararReservaCmd:
    servicio_id: UUID
    tipo_vehiculo_id: UUID
    inicio: datetime
    observaciones: str | None = None


@dataclass(frozen=True, slots=True)
class ResumenReservaDto:
    """Pantalla de confirmacion (AC-003-09). No se crea nada hasta `confirmar_reserva(token, ...)`."""

    token: str  # uuid4 hex de 32 caracteres, sin estado en el servidor (DEC-031)
    tipo_vehiculo_id: UUID
    tipo_vehiculo_nombre: str
    servicio_id: UUID
    servicio_nombre: str
    inicio: datetime
    fin: datetime
    zona_horaria: str
    precio: Decimal
    duracion_minutos: int
    observaciones: str | None


@dataclass(frozen=True, slots=True)
class ConfirmarReservaCmd:
    """Repite los datos del resumen; `token` es la clave de idempotencia."""

    token: str
    servicio_id: UUID
    tipo_vehiculo_id: UUID
    inicio: datetime
    observaciones: str | None = None


@dataclass(frozen=True, slots=True)
class ReservaDto:
    id: UUID
    lavadero_id: UUID
    servicio_id: UUID
    servicio_nombre: str
    tipo_vehiculo_id: UUID
    tipo_vehiculo_nombre: str
    inicio: datetime
    fin: datetime
    zona_horaria: str
    precio: Decimal
    duracion_minutos: int
    estado: str
    observaciones: str | None


class VistaReservas(StrEnum):
    """Vistas de "Mis reservas" (SPEC-006, DEC-052, DEC-053)."""

    PROXIMAS = "proximas"  # confirmada o en atencion con fin posterior a ahora, inicio ascendente
    HISTORIAL = "historial"  # todos los estados, inicio descendente
    REALIZADAS = "realizadas"  # historial filtrado a finalizada ("Solo realizadas")


@dataclass(frozen=True, slots=True)
class FranjaSobrecupoDto:
    inicio: datetime  # en la zona del lavadero
    activas: int  # reservas activas en la franja de 30 min [inicio, inicio + 30 min)


@dataclass(frozen=True, slots=True)
class SobrecupoDto:
    """Resultado de `ConsultarSobrecupo` (DEC-044): todas las franjas, en orden cronologico."""

    puestos_nuevos: int
    zona_horaria: str
    franjas: tuple[FranjaSobrecupoDto, ...]

    @property
    def hay_sobrecupo(self) -> bool:
        return bool(self.franjas)


@dataclass(frozen=True, slots=True)
class ResultadoConfirmacionDto:
    reserva: ReservaDto
    ya_registrada: bool  # True: doble envio del mismo token; es la misma reserva (AC-003-02)
