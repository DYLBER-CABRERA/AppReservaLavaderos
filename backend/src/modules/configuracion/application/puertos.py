"""Puertos de configuracion (implementados en infrastructure)."""
from __future__ import annotations

from typing import Protocol, Self
from uuid import UUID

from src.modules.configuracion.domain.modelo import DatosLavadero, ReglasReserva, Tramo


class ConfiguracionRepo(Protocol):
    """Todo se filtra por lavadero_id (BR-17). Las escrituras lanzan ErrorGuardado ante fallo tecnico."""

    def obtener(
        self, lavadero_id: UUID, bloquear: bool = False
    ) -> tuple[DatosLavadero, ReglasReserva] | None:
        """None si el lavadero no existe. `bloquear` hace SELECT ... FOR UPDATE de la fila del lavadero."""
        ...

    def listar_horario(self, lavadero_id: UUID) -> list[Tramo]: ...

    def guardar_datos(self, lavadero_id: UUID, nombre: str, zona_horaria: str) -> None: ...

    def guardar_reglas(self, lavadero_id: UUID, reglas: ReglasReserva) -> None: ...

    def reemplazar_horario(self, lavadero_id: UUID, tramos: list[Tramo]) -> None: ...

    def guardar_puestos(self, lavadero_id: UUID, puestos: int) -> None:
        """UPDATE de `lavadero.puestos` (SPEC-012). ErrorGuardado ante fallo tecnico."""
        ...


class ConfiguracionUoW(Protocol):
    """Unidad de trabajo: una transaccion corta."""

    repo: ConfiguracionRepo

    def __enter__(self) -> Self: ...

    def __exit__(self, *exc: object) -> None: ...

    def commit(self) -> None: ...
