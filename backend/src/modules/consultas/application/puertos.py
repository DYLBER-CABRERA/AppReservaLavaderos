"""Puertos de consultas (SPEC-014): lecturas agregadas de solo lectura (P14-01)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol, Self
from uuid import UUID

from src.shared.contexto import Rol


@dataclass(frozen=True, slots=True)
class FilaDiaEstado:
    dia: date  # fecha local del lavadero del `inicio`
    estado: str
    cantidad: int


@dataclass(frozen=True, slots=True)
class FilaServicio:
    nombre: str
    cantidad: int


class ReportesRepo(Protocol):
    """Siempre filtrado por `lavadero_id` (AC-014-13). Reservas con `inicio` en `[desde, hasta)`. Un fallo
    tecnico lanza ErrorReporte."""

    def conteo_por_dia_y_estado(
        self, lavadero_id: UUID, desde: datetime, hasta: datetime, zona_horaria: str
    ) -> list[FilaDiaEstado]: ...

    def franjas_no_canceladas(self, lavadero_id: UUID, desde: datetime, hasta: datetime) -> int: ...

    def servicios_mas_solicitados(
        self, lavadero_id: UUID, desde: datetime, hasta: datetime, limite: int
    ) -> list[FilaServicio]:
        """Por reservas no canceladas, de mayor a menor, empate por nombre ascendente (DEC-088)."""
        ...

    def cancelaciones_por_rol(self, lavadero_id: UUID, desde: datetime, hasta: datetime) -> dict[Rol, int]:
        """Reservas `cancelada` del periodo por rol de la membresia responsable de la fila de
        `historial_estado` que las paso a `cancelada` (DEC-090). Las que no tienen esa fila no aparecen."""
        ...


class ReportesUoW(Protocol):
    """Transaccion de SOLO LECTURA con una instantanea coherente para las cuatro secciones."""

    repo: ReportesRepo

    def __enter__(self) -> Self: ...

    def __exit__(self, *exc: object) -> None: ...
