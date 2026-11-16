"""DTOs de catalogo (entrada y salida de los casos de uso)."""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ServicioDto:
    id: UUID
    lavadero_id: UUID
    nombre: str
    descripcion: str | None
    duracion_min: int
    activo: bool


@dataclass(frozen=True, slots=True)
class CrearServicioCmd:
    nombre: str | None
    duracion_min: int | str | None
    descripcion: str | None = None


@dataclass(frozen=True, slots=True)
class EditarServicioCmd:
    """Reemplazo completo de los tres campos (el borde envia los valores vigentes que no cambian)."""

    servicio_id: UUID
    nombre: str | None
    duracion_min: int | str | None
    descripcion: str | None = None
