"""Entidades y reglas puras de identidad (BR-06, BR-17, BR-19, DEC-018)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from src.shared.contexto import Rol
from src.shared.errores import Conflicto, NoAutorizado, ValidacionError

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


class EmpleadoYaVinculado(Conflicto):
    """El ID ya es empleado activo del lavadero (AC-013-03): se informa sin duplicar."""

    codigo = "empleado_ya_vinculado"


class VinculacionNoPermitida(Conflicto):
    """El ID no puede pasar a empleado (administrador del lavadero o cliente desactivado, P13-02/P13-03)."""

    codigo = "vinculacion_no_permitida"


class AccionVinculacion(StrEnum):
    CREAR = "crear"  # sin membresia en el lavadero: se crea como empleado
    CAMBIAR_ROL = "cambiar_rol"  # cliente activo -> empleado en la misma membresia (AC-013-01, DEC-018)
    REACTIVAR = "reactivar"  # empleado desactivado -> activo


def decidir_vinculacion(mem: Membresia | None) -> AccionVinculacion:
    """Regla pura de DEC-018 (un rol por usuario por lavadero) para vincular como empleado."""
    if mem is None:
        return AccionVinculacion.CREAR
    if mem.rol is Rol.EMPLEADO:
        if mem.activo:
            raise EmpleadoYaVinculado("El usuario ya esta vinculado como empleado")
        return AccionVinculacion.REACTIVAR
    if mem.rol is Rol.ADMINISTRADOR:
        raise VinculacionNoPermitida("El administrador del lavadero no puede vincularse como empleado")
    if not mem.activo:
        raise VinculacionNoPermitida("El cliente esta desactivado en este lavadero; no se vincula")
    return AccionVinculacion.CAMBIAR_ROL


def parsear_telegram_id(valor: int | str | None) -> int:
    """ID de Telegram que escribe el administrador: entero positivo (ValidacionError si no)."""
    if isinstance(valor, bool):
        raise ValidacionError("El ID de Telegram no es valido")
    if isinstance(valor, str):
        t = valor.strip()
        if not t.isascii() or not t.isdigit():
            raise ValidacionError("El ID de Telegram debe ser un numero entero positivo")
        valor = int(t)
    if not isinstance(valor, int) or valor <= 0 or valor > 2**63 - 1:
        raise ValidacionError("El ID de Telegram debe ser un numero entero positivo")
    return valor
