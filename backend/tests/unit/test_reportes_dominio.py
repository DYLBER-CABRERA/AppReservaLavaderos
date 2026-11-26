"""SPEC-014: reglas puras del reporte (periodo, periodos rapidos, franjas del horario, porcentajes)."""
from __future__ import annotations

from datetime import date, time
from decimal import Decimal

import pytest

from src.modules.consultas.application import (
    MAX_DIAS_PERIODO,
    OpcionPeriodo,
    PeriodoInvalido,
    parsear_periodo,
    validar_periodo,
)
from src.modules.consultas.domain.reportes import franjas_del_horario, periodo_rapido, porcentaje


@pytest.mark.ac("AC-014-02")
def test_fin_anterior_al_inicio_se_rechaza() -> None:
    with pytest.raises(PeriodoInvalido) as exc:
        validar_periodo(date(2030, 3, 10), date(2030, 3, 9))
    assert "anterior" in exc.value.mensaje
    with pytest.raises(PeriodoInvalido):
        parsear_periodo("10/03/2030 09/03/2030")


@pytest.mark.ac("AC-014-04")
@pytest.mark.parametrize("texto", ["31/02/2026 01/03/2026", "hola", "2026-03-01 2026-03-02", "01/03/2026",
                                   "01/13/2026 02/13/2026", "", None])
def test_formato_o_fecha_inexistente_se_rechaza_con_el_motivo(texto: str | None) -> None:
    with pytest.raises(PeriodoInvalido) as exc:
        parsear_periodo(texto)
    assert exc.value.mensaje


@pytest.mark.ac("AC-014-04")
def test_un_dia_y_hasta_366_dias_son_validos_367_no() -> None:
    assert parsear_periodo(" 05/03/2030 05/03/2030 ") == (date(2030, 3, 5), date(2030, 3, 5))
    assert parsear_periodo("1/1/2028 31/12/2028") == (date(2028, 1, 1), date(2028, 12, 31))  # bisiesto: 366
    assert MAX_DIAS_PERIODO == 366
    with pytest.raises(PeriodoInvalido) as exc:
        parsear_periodo("01/01/2029 02/01/2030")
    assert "366" in exc.value.mensaje


@pytest.mark.ac("AC-014-15")
def test_periodos_rapidos() -> None:
    hoy = date(2030, 3, 4)
    assert periodo_rapido(OpcionPeriodo.HOY, hoy) == (hoy, hoy)
    assert periodo_rapido(OpcionPeriodo.ULTIMOS_7, hoy) == (date(2030, 2, 26), hoy)
    assert periodo_rapido(OpcionPeriodo.ULTIMOS_30, hoy) == (date(2030, 2, 3), hoy)
    assert periodo_rapido(OpcionPeriodo.ESTE_MES, hoy) == (date(2030, 3, 1), hoy)
    assert periodo_rapido("mes", date(2030, 3, 1)) == (date(2030, 3, 1), date(2030, 3, 1))


@pytest.mark.ac("AC-014-08")
def test_franjas_disponibles_por_tramo_y_dia() -> None:
    lunes = date(2030, 3, 4)
    horario = {0: [(time(8), time(10))], 1: [(time(8), time(12)), (time(14), time(15, 45))]}
    assert franjas_del_horario(lunes, lunes, horario) == 4
    assert franjas_del_horario(lunes, date(2030, 3, 5), horario) == 4 + 8 + 3  # 1 h 45 -> 3 franjas
    assert franjas_del_horario(lunes, date(2030, 3, 10), horario) == 15  # el resto de la semana cerrado


@pytest.mark.ac("AC-014-09")
def test_porcentaje_un_decimal_y_sin_division_por_cero() -> None:
    assert porcentaje(2, 4) == Decimal("50.0")
    assert porcentaje(1, 3) == Decimal("33.3")
    assert porcentaje(2, 3) == Decimal("66.7")
    assert porcentaje(5, 2) == Decimal("250.0")  # sin tope (DEC-089)
    assert porcentaje(1, 0) is None
