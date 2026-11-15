"""Contexto de la peticion: quien actua y en que lavadero (ADR-004)."""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID


class Rol(StrEnum):
    CLIENTE = "cliente"
    EMPLEADO = "empleado"
    ADMINISTRADOR = "administrador"


@dataclass(frozen=True, slots=True)
class Contexto:
    usuario_id: UUID
    lavadero_id: UUID
    rol: Rol
