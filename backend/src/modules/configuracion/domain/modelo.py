"""Entidades y reglas puras de configuracion (BR-04, BR-14, BR-15, BR-22). Sin frameworks."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import time
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from src.modules.configuracion.domain.errores import (
    DatosLavaderoInvalidos,
    HorarioInvalido,
    PuestosInvalidos,
    ReglasInvalidas,
)

PUESTOS_MIN = 1
PUESTOS_MAX = 50  # DEC-043 / P12-04: cota conservadora no fijada por la SPEC
NOMBRE_MAX = 120
ZONA_MAX = 64
DIAS = range(7)  # 0 = lunes ... 6 = domingo (P0-05)


@dataclass(frozen=True, slots=True)
class DatosLavadero:
    lavadero_id: UUID
    nombre: str
    zona_horaria: str
    puestos: int = 1  # DEC-039; lo cambia ConfigurarPuestos (SPEC-012)


@dataclass(frozen=True, slots=True)
class ReglasReserva:
    """Defaults: 2 h, 30 d, cambio 2 h, avisos 24 h y 1 h (BR-14, BR-15). Horas siempre antes de la cita."""

    min_anticipacion_horas: int
    max_anticipacion_dias: int
    limite_cambio_horas: int
    aviso_1_horas: int
    aviso_2_horas: int


@dataclass(frozen=True, slots=True)
class Tramo:
    dia_semana: int
    apertura: time
    cierre: time


def normalizar_nombre(nombre: str | None) -> str:
    n = " ".join((nombre or "").split())
    if not n:
        raise DatosLavaderoInvalidos("El nombre del lavadero es obligatorio")
    if len(n) > NOMBRE_MAX:
        raise DatosLavaderoInvalidos(f"El nombre admite como maximo {NOMBRE_MAX} caracteres")
    if any(ord(c) < 32 for c in n):
        raise DatosLavaderoInvalidos("El nombre contiene caracteres no permitidos")
    return n


def validar_zona_horaria(zona: str | None) -> str:
    z = (zona or "").strip()
    if not z:
        raise DatosLavaderoInvalidos("La zona horaria es obligatoria")
    if len(z) > ZONA_MAX:
        raise DatosLavaderoInvalidos("Zona horaria invalida")
    try:
        ZoneInfo(z)
    except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
        raise DatosLavaderoInvalidos(f"Zona horaria desconocida: {z}") from exc
    return z


def construir_horario(dias: list[tuple[int | None, list[tuple[time | None, time | None]]]]) -> list[Tramo]:
    """Valida y devuelve los tramos ordenados. Varios tramos por dia; un dia sin tramos esta cerrado.

    Reglas: dia 0-6; apertura y cierre presentes; apertura < cierre (AC-009-01); sin solapes en el
    mismo dia (tramos contiguos, cierre == apertura siguiente, no se solapan).
    """
    tramos: list[Tramo] = []
    for dia, lista in dias:
        if dia is None or isinstance(dia, bool) or dia not in DIAS:
            raise HorarioInvalido("El dia de la semana debe estar entre 0 (lunes) y 6 (domingo)")
        for apertura, cierre in lista:
            if apertura is None or cierre is None:
                raise HorarioInvalido("Cada tramo requiere hora de apertura y de cierre")
            if cierre <= apertura:
                raise HorarioInvalido("La hora de cierre debe ser posterior a la de apertura")
            tramos.append(Tramo(dia, apertura, cierre))
    tramos.sort(key=lambda t: (t.dia_semana, t.apertura, t.cierre))
    for previo, actual in zip(tramos, tramos[1:], strict=False):
        if previo.dia_semana == actual.dia_semana and actual.apertura < previo.cierre:
            raise HorarioInvalido("Los tramos de un mismo dia no pueden solaparse")
    return tramos


def validar_puestos(puestos: int | str | None) -> int:
    """Entero de 1 a 50 (BR-23, DEC-043). Rechaza vacio, bool, decimales y texto no numerico (AC-012-04)."""
    if isinstance(puestos, bool) or puestos is None:
        raise PuestosInvalidos("Indica el numero de puestos (un entero positivo)")
    if isinstance(puestos, str):
        t = puestos.strip()
        if not t.isascii() or not t.isdigit():
            raise PuestosInvalidos("Los puestos deben ser un numero entero positivo")
        puestos = int(t)
    if not isinstance(puestos, int):
        raise PuestosInvalidos("Los puestos deben ser un numero entero positivo")
    if puestos < PUESTOS_MIN:
        raise PuestosInvalidos("Los puestos deben ser un entero mayor que cero")
    if puestos > PUESTOS_MAX:
        raise PuestosInvalidos(f"Los puestos admiten como maximo {PUESTOS_MAX}")
    return puestos


def _entero_positivo(valor: object, nombre: str) -> int:
    if valor is None:
        raise ReglasInvalidas(f"Falta el valor de {nombre}")
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise ReglasInvalidas(f"{nombre} debe ser un numero entero")
    if valor <= 0:
        raise ReglasInvalidas(f"{nombre} debe ser positivo")
    return valor


def construir_reglas(
    min_anticipacion_horas: object,
    max_anticipacion_dias: object,
    limite_cambio_horas: object,
    aviso_1_horas: object,
    aviso_2_horas: object,
) -> ReglasReserva:
    """Valores positivos (un aviso <= 0 caeria en o despues de la cita) y minimo < maximo (AC-009-03/04)."""
    minimo = _entero_positivo(min_anticipacion_horas, "la anticipacion minima (horas)")
    maximo = _entero_positivo(max_anticipacion_dias, "la anticipacion maxima (dias)")
    limite = _entero_positivo(limite_cambio_horas, "el limite para modificar o cancelar (horas)")
    a1 = _entero_positivo(aviso_1_horas, "el primer aviso (horas antes de la cita)")
    a2 = _entero_positivo(aviso_2_horas, "el segundo aviso (horas antes de la cita)")
    if minimo >= maximo * 24:
        raise ReglasInvalidas("La anticipacion minima debe ser menor que la maxima")
    return ReglasReserva(minimo, maximo, limite, a1, a2)
