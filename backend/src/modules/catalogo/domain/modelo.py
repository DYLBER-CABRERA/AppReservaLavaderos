"""Entidad Servicio y sus reglas puras (BR-03, BR-04, DEC-008, DEC-016). Sin frameworks."""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from src.modules.catalogo.domain.errores import ServicioInvalido

NOMBRE_MAX = 120
DESCRIPCION_MAX = 1000  # P10-03
DURACION_MAX_MIN = 24 * 60  # P10-03


@dataclass(frozen=True, slots=True)
class Servicio:
    id: UUID
    lavadero_id: UUID
    nombre: str
    descripcion: str | None
    duracion_min: int
    activo: bool


def normalizar_nombre(nombre: str | None) -> str:
    n = " ".join((nombre or "").split())
    if not n:
        raise ServicioInvalido("El nombre del servicio es obligatorio")
    if len(n) > NOMBRE_MAX:
        raise ServicioInvalido(f"El nombre admite como maximo {NOMBRE_MAX} caracteres")
    if any(ord(c) < 32 for c in n):
        raise ServicioInvalido("El nombre contiene caracteres no permitidos")
    return n


def normalizar_descripcion(descripcion: str | None) -> str | None:
    d = (descripcion or "").strip()
    if not d:
        return None
    if len(d) > DESCRIPCION_MAX:
        raise ServicioInvalido(f"La descripcion admite como maximo {DESCRIPCION_MAX} caracteres")
    return d


def validar_duracion(duracion: int | str | None) -> int:
    """Entero de minutos > 0 (checks de BD y SPEC-012). Rechaza bool, decimales y texto no numerico."""
    if isinstance(duracion, bool) or duracion is None:
        raise ServicioInvalido("La duracion es obligatoria (minutos)")
    if isinstance(duracion, str):
        t = duracion.strip()
        if not t.isascii() or not t.isdigit():
            raise ServicioInvalido("La duracion debe ser un numero entero de minutos")
        duracion = int(t)
    if not isinstance(duracion, int):
        raise ServicioInvalido("La duracion debe ser un numero entero de minutos")
    if duracion <= 0:
        raise ServicioInvalido("La duracion debe ser mayor que cero")
    if duracion > DURACION_MAX_MIN:
        raise ServicioInvalido(f"La duracion admite como maximo {DURACION_MAX_MIN} minutos")
    return duracion
