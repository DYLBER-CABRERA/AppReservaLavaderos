"""Entidades y reglas puras de identidad (BR-06, BR-17, BR-19, DEC-018)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from uuid import UUID

from src.shared.contexto import Rol
from src.shared.errores import NoAutorizado, ValidacionError

NOMBRE_MAX = 120


class EnlaceInvalido(ValidacionError):
    """El enlace de inicio no trae un lavadero valido (BR-19, AC-015-02)."""

    codigo = "enlace_invalido"


class SinPerfilEnLavadero(NoAutorizado):
    """Sin membresia activa en el lavadero (BR-06, AC-015-04). Telegram indica el enlace del lavadero."""

    codigo = "sin_perfil_en_lavadero"

    def __init__(self, lavadero_id: UUID | None, mensaje: str = "") -> None:
        super().__init__(mensaje or "Sin perfil o rol activo en este lavadero")
        self.lavadero_id = lavadero_id


class MembresiaDesactivada(NoAutorizado):
    """La membresia existe pero esta desactivada (BR-06, AC-015-04, P15-06). Codigo propio."""

    codigo = "membresia_desactivada"

    def __init__(self, lavadero_id: UUID | None, mensaje: str = "") -> None:
        super().__init__(mensaje or "Tu acceso a este lavadero esta desactivado")
        self.lavadero_id = lavadero_id


@dataclass(frozen=True, slots=True)
class Usuario:
    id: UUID
    telegram_id: int
    nombre: str


@dataclass(frozen=True, slots=True)
class Membresia:
    id: UUID
    usuario_id: UUID
    lavadero_id: UUID
    rol: Rol
    activo: bool


def parsear_lavadero_id(payload: str | None) -> UUID:
    """Extrae el lavadero_id del payload de `/start <lavadero_id>`; EnlaceInvalido si no es un UUID."""
    if payload is None or not payload.strip():
        raise EnlaceInvalido("El enlace no incluye un lavadero")
    try:
        return UUID(payload.strip())
    except ValueError:
        raise EnlaceInvalido("El enlace no contiene un identificador de lavadero valido") from None


def normalizar_nombre(nombre: str | None) -> str:
    limpio = re.sub(r"\s+", " ", (nombre or "")).strip()
    if not limpio:
        raise ValidacionError("El nombre es obligatorio")
    if len(limpio) > NOMBRE_MAX:
        raise ValidacionError(f"El nombre no puede superar {NOMBRE_MAX} caracteres")
    if any(ord(c) < 32 for c in limpio):
        raise ValidacionError("El nombre contiene caracteres no validos")
    return limpio
