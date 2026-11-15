from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from src.shared.contexto import Rol


class EstadoInicio(StrEnum):
    RECONOCIDO = "reconocido"  # ya tiene perfil activo: mostrar menu (AC-015-03)
    REQUIERE_NOMBRE = "requiere_nombre"  # perfil nuevo: pedir nombre (AC-015-01)


@dataclass(frozen=True, slots=True)
class IniciarBotCmd:
    telegram_id: int
    payload: str | None  # texto tras `/start `


@dataclass(frozen=True, slots=True)
class ResultadoInicio:
    estado: EstadoInicio
    lavadero_id: UUID
    usuario_id: UUID | None = None
    nombre: str | None = None
    rol: Rol | None = None


@dataclass(frozen=True, slots=True)
class RegistrarClienteCmd:
    telegram_id: int
    lavadero_id: UUID
    nombre: str


@dataclass(frozen=True, slots=True)
class PerfilDto:
    usuario_id: UUID
    lavadero_id: UUID
    telegram_id: int
    nombre: str
    rol: Rol
    creado: bool  # False si ya existia (no se duplica)
