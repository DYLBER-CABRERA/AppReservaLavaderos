"""Reglas puras de los reportes (SPEC-014): periodo, periodos rapidos, franjas disponibles y porcentajes.
Sin frameworks ni reloj propio (la fecha de hoy entra como argumento)."""
from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from datetime import date, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from src.shared.errores import ValidacionError

MAX_DIAS_PERIODO = 366  # DEC-086
TOP_SERVICIOS = 5  # DEC-088
FRANJA_MIN = 30
FORMATO_PERIODO = "dd/mm/aaaa dd/mm/aaaa"
_PERIODO = re.compile(r"\s*(\d{1,2})/(\d{1,2})/(\d{4})\s+(\d{1,2})/(\d{1,2})/(\d{4})\s*")

# dia_semana (0 = lunes ... 6 = domingo) -> tramos (apertura, cierre)
Horario = Mapping[int, Sequence[tuple[time, time]]]


class PeriodoInvalido(ValidacionError):
    """Periodo con formato invalido, fecha inexistente, fin anterior al inicio o de mas de 366 dias
    (AC-014-02, AC-014-04). `mensaje` explica el motivo; Telegram pide el formato `dd/mm/aaaa dd/mm/aaaa`."""

    codigo = "periodo_invalido"


class OpcionPeriodo(StrEnum):
    """Botones de periodo (DEC-086, AC-014-15)."""

    HOY = "hoy"
    ULTIMOS_7 = "7d"
    ULTIMOS_30 = "30d"
    ESTE_MES = "mes"


def validar_periodo(desde: date, hasta: date) -> None:
    """Inclusivo; `desde == hasta` es valido (AC-014-04)."""
    if hasta < desde:
        raise PeriodoInvalido("La fecha final es anterior a la inicial")
    if (hasta - desde).days + 1 > MAX_DIAS_PERIODO:
        raise PeriodoInvalido(f"El periodo no puede superar {MAX_DIAS_PERIODO} dias")


def parsear_periodo(texto: str | None) -> tuple[date, date]:
    """`dd/mm/aaaa dd/mm/aaaa` -> (desde, hasta), ya validado. PeriodoInvalido con el motivo."""
    m = _PERIODO.fullmatch(texto or "")
    if m is None:
        raise PeriodoInvalido(f"Escribe el periodo con el formato {FORMATO_PERIODO}")
    d1, m1, a1, d2, m2, a2 = (int(x) for x in m.groups())
    try:
        desde, hasta = date(a1, m1, d1), date(a2, m2, d2)
    except ValueError as exc:
        raise PeriodoInvalido("Una de las fechas no existe") from exc
    validar_periodo(desde, hasta)
    return desde, hasta


def periodo_rapido(opcion: OpcionPeriodo | str, hoy: date) -> tuple[date, date]:
    """AC-014-15: 7 dias = hoy y los 6 anteriores; 30 dias = hoy y los 29 anteriores; mes = del 1 a hoy."""
    match OpcionPeriodo(opcion):
        case OpcionPeriodo.HOY:
            return hoy, hoy
        case OpcionPeriodo.ULTIMOS_7:
            return hoy - timedelta(days=6), hoy
        case OpcionPeriodo.ULTIMOS_30:
            return hoy - timedelta(days=29), hoy
        case OpcionPeriodo.ESTE_MES:
            return hoy.replace(day=1), hoy


def dias_del_periodo(desde: date, hasta: date) -> list[date]:
    return [desde + timedelta(days=i) for i in range((hasta - desde).days + 1)]


def franjas_del_horario(desde: date, hasta: date, horario: Horario) -> int:
    """DEC-089: suma de `floor((cierre - apertura) / 30 min)` por tramo y por dia del periodo."""
    total = 0
    for dia in dias_del_periodo(desde, hasta):
        for apertura, cierre in horario.get(dia.weekday(), ()):
            minutos = (cierre.hour * 60 + cierre.minute) - (apertura.hour * 60 + apertura.minute)
            total += max(0, minutos) // FRANJA_MIN
    return total


def porcentaje(parte: int, total: int) -> Decimal | None:
    """Un decimal, redondeo comercial; None si `total` es 0 (sin division por cero)."""
    if total <= 0:
        return None
    return (Decimal(parte) * 100 / Decimal(total)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
