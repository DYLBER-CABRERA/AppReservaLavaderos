"""Entidad Servicio y sus reglas puras (BR-03, BR-04, DEC-008, DEC-016). Sin frameworks."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from src.modules.catalogo.domain.errores import PrecioInvalido, ServicioInvalido, TipoVehiculoInvalido

NOMBRE_MAX = 120
DESCRIPCION_MAX = 1000  # P10-03
DURACION_MAX_MIN = 24 * 60  # P10-03
PRECIO_MAX = 10_000_000  # DEC-024 (COP)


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


@dataclass(frozen=True, slots=True)
class TipoVehiculo:
    id: UUID
    lavadero_id: UUID
    nombre: str
    activo: bool


@dataclass(frozen=True, slots=True)
class Tarifa:
    """Precio vigente del par servicio + tipo de vehiculo (DEC-008). Una por par (uq_tarifa_servicio_tipo)."""

    lavadero_id: UUID
    servicio_id: UUID
    tipo_vehiculo_id: UUID
    precio: Decimal


def normalizar_nombre_tipo(nombre: str | None) -> str:
    """Mismas reglas que el nombre de servicio (DEC-030); repetidos permitidos (DEC-025)."""
    try:
        return normalizar_nombre(nombre)
    except ServicioInvalido as exc:
        raise TipoVehiculoInvalido(exc.mensaje.replace("del servicio", "del tipo de vehiculo")) from exc


def validar_precio(precio: int | str | None) -> Decimal:
    """UNICA validacion del precio (DEC-024, AC-011-03, AC-011-10): entero en COP, 1..10.000.000.
    Acepta int o texto de solo digitos ASCII (sin separadores de miles ni decimales; P11-02).
    Rechaza None, bool, float, Decimal, negativos, cero, texto no numerico y > maximo."""
    if isinstance(precio, bool) or precio is None:
        raise PrecioInvalido("El precio es obligatorio")
    if isinstance(precio, str):
        t = precio.strip()
        if not t.isascii() or not t.isdigit():
            raise PrecioInvalido("El precio debe ser un numero entero de pesos, solo digitos")
        valor = int(t)
    elif isinstance(precio, int):
        valor = precio
    else:
        raise PrecioInvalido("El precio debe ser un numero entero de pesos")
    if valor <= 0:
        raise PrecioInvalido("El precio debe ser mayor que cero")
    if valor > PRECIO_MAX:
        raise PrecioInvalido(f"El precio admite como maximo {PRECIO_MAX} pesos")
    return Decimal(valor)
