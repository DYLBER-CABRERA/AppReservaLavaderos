"""DTOs de consultas (SPEC-014). Sin UUID: todo lo que contienen se puede mostrar (AC-014-17)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class PeriodoDto:
    desde: date
    hasta: date  # inclusivo


@dataclass(frozen=True, slots=True)
class ConteoEstadoDto:
    estado: str  # valor de EstadoReserva
    cantidad: int


@dataclass(frozen=True, slots=True)
class ConteoDiaDto:
    dia: date
    cantidad: int


@dataclass(frozen=True, slots=True)
class ServicioSolicitadoDto:
    nombre: str  # nombre actual del servicio (DEC-088)
    reservas: int  # reservas no canceladas del periodo


@dataclass(frozen=True, slots=True)
class OcupacionDto:
    franjas_ocupadas: int  # suma de `franjas` de reservas no canceladas
    franjas_disponibles: int  # franjas del horario del periodo x puestos vigentes
    porcentaje: Decimal | None  # un decimal; None = "sin horario de atencion" (AC-014-09)

    @property
    def sin_horario(self) -> bool:
        return self.franjas_disponibles == 0


@dataclass(frozen=True, slots=True)
class CancelacionesDto:
    total: int
    porcentaje: Decimal  # sobre el total de reservas del periodo; 0.0 si no hay reservas (AC-014-10)
    por_cliente: int
    por_negocio: int  # responsable administrador (o personal del lavadero)
    sin_responsable: int  # sin fila de historial a `cancelada` (datos cargados fuera de la aplicacion)


@dataclass(frozen=True, slots=True)
class ReporteDto:
    periodo: PeriodoDto
    zona_horaria: str
    generado_en: datetime  # hora local del lavadero
    total_reservas: int
    por_estado: tuple[ConteoEstadoDto, ...]  # los cuatro estados, en el orden de BR-13, con ceros
    por_dia: tuple[ConteoDiaDto, ...]  # todos los dias del periodo, con ceros; suma = total
    servicios_mas_solicitados: tuple[ServicioSolicitadoDto, ...]  # hasta 5
    ocupacion: OcupacionDto
    cancelaciones: CancelacionesDto

    @property
    def sin_reservas(self) -> bool:
        """"Sin reservas en el periodo" (AC-014-11)."""
        return self.total_reservas == 0
