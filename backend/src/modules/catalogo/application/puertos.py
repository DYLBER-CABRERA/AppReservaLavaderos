"""Puertos de catalogo (implementados en infrastructure)."""
from __future__ import annotations

from typing import Protocol, Self
from uuid import UUID

from src.modules.catalogo.domain.modelo import Servicio


class ServicioRepo(Protocol):
    """Todo se filtra por lavadero_id (BR-17). Las escrituras lanzan ErrorGuardado ante fallo tecnico."""

    def obtener(self, lavadero_id: UUID, servicio_id: UUID, bloquear: bool = False) -> Servicio | None:
        """None si no existe en ESE lavadero. `bloquear` hace SELECT ... FOR UPDATE."""
        ...

    def listar(self, lavadero_id: UUID, solo_activos: bool = False) -> list[Servicio]:
        """Ordenados por nombre (sin distinguir mayusculas) y luego id."""
        ...

    def crear(
        self, lavadero_id: UUID, nombre: str, descripcion: str | None, duracion_min: int
    ) -> Servicio: ...

    def actualizar(
        self, lavadero_id: UUID, servicio_id: UUID, nombre: str, descripcion: str | None, duracion_min: int
    ) -> Servicio: ...

    def establecer_activo(self, lavadero_id: UUID, servicio_id: UUID, activo: bool) -> Servicio: ...


class CatalogoUoW(Protocol):
    """Unidad de trabajo: una transaccion corta."""

    servicios: ServicioRepo

    def __enter__(self) -> Self: ...

    def __exit__(self, *exc: object) -> None: ...

    def commit(self) -> None: ...
