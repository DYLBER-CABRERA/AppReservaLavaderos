"""Puertos del modulo identidad_acceso (implementados en infrastructure)."""
from __future__ import annotations

from typing import Protocol, Self
from uuid import UUID

from src.modules.identidad_acceso.domain.modelo import Membresia, Usuario
from src.shared.contexto import Rol


class UsuarioRepo(Protocol):
    def por_telegram_id(self, telegram_id: int) -> Usuario | None: ...

    def obtener_o_crear(self, telegram_id: int, nombre: str) -> Usuario:
        """Idempotente y seguro ante concurrencia (telegram_id unico)."""
        ...


class MembresiaRepo(Protocol):
    def obtener(self, usuario_id: UUID, lavadero_id: UUID) -> Membresia | None: ...

    def listar_activas(self, usuario_id: UUID) -> list[Membresia]:
        """Membresias activas del usuario (en todos los lavaderos), para `/start` sin payload (P15-07)."""
        ...

    def obtener_o_crear(self, usuario_id: UUID, lavadero_id: UUID, rol: Rol) -> tuple[Membresia, bool]:
        """Devuelve (membresia, creada). Un rol por usuario por lavadero (DEC-018): si existe, no la toca."""
        ...

    def obtener_bloqueada(self, usuario_id: UUID, lavadero_id: UUID) -> Membresia | None:
        """Como `obtener` pero con SELECT ... FOR UPDATE (serializa cambios de rol concurrentes, SPEC-013)."""
        ...

    def actualizar(self, usuario_id: UUID, lavadero_id: UUID, rol: Rol, activo: bool) -> Membresia:
        """Cambia rol/estado de la membresia existente (misma fila: se conserva el historial, DEC-018)."""
        ...

    def listar_por_rol(self, lavadero_id: UUID, rol: Rol) -> list[tuple[Membresia, Usuario]]:
        """Membresias (activas e inactivas) del lavadero con ese rol, ordenadas por nombre."""
        ...

    def nombres_por_ids(self, lavadero_id: UUID, membresia_ids: set[UUID]) -> dict[UUID, str]:
        """`usuario.nombre` de cada membresia DE ESE lavadero, en una sola consulta (SPEC-007, DEC-067).
        Los ids ajenos o inexistentes simplemente no aparecen."""
        ...

    def telegram_id_de(self, lavadero_id: UUID, membresia_id: UUID) -> int | None:
        """`usuario.telegram_id` de la membresia DE ESE lavadero (activa o no), o None (SPEC-005)."""
        ...


class LavaderoLectura(Protocol):
    def existe(self, lavadero_id: UUID) -> bool: ...


class IdentidadUoW(Protocol):
    """Unidad de trabajo: una transaccion corta."""

    usuarios: UsuarioRepo
    membresias: MembresiaRepo
    lavaderos: LavaderoLectura

    def __enter__(self) -> Self: ...

    def __exit__(self, *exc: object) -> None: ...

    def commit(self) -> None: ...
