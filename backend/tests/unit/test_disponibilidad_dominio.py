"""SPEC-002: reglas puras de las fechas ofrecidas y sugeridas (DEC-095)."""
from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from src.modules.reservas.domain.franjas import fechas_con_atencion, fechas_mas_cercanas

Z = ZoneInfo("America/Bogota")
TODOS = {d: [(time(8), time(18))] for d in range(7)}
AHORA = datetime(2030, 3, 4, 13, 0, tzinfo=UTC)  # lunes 08:00 en Bogota
HOY = date(2030, 3, 4)


@pytest.mark.ac("AC-002-06")
def test_fechas_de_la_ventana_inclusiva() -> None:
    f = fechas_con_atencion(AHORA, Z, TODOS, 2, 30)
    assert f[0] == HOY and f[-1] == HOY + timedelta(days=30) and len(f) == 31


@pytest.mark.ac("AC-002-06")
def test_hoy_no_se_ofrece_si_el_minimo_cae_despues_del_cierre() -> None:
    tarde = datetime(2030, 3, 4, 22, 30, tzinfo=UTC)  # 17:30 local; minimo 19:30 > cierre 18:00
    assert fechas_con_atencion(tarde, Z, TODOS, 2, 30)[0] == HOY + timedelta(days=1)


@pytest.mark.ac("AC-002-06")
def test_dias_sin_atencion_no_se_ofrecen() -> None:
    sin_domingo = {d: v for d, v in TODOS.items() if d != 6}
    f = fechas_con_atencion(AHORA, Z, sin_domingo, 2, 13)
    assert all(x.weekday() != 6 for x in f) and len(f) == 12


@pytest.mark.ac("AC-002-02")
def test_cinco_fechas_mas_cercanas_empate_la_mas_temprana_en_orden() -> None:
    ref = HOY + timedelta(days=10)
    fechas = [HOY + timedelta(days=d) for d in range(0, 31)]
    # 9 y 11 a 1 dia, 8 y 12 a 2, y 7 gana el empate con 13 por ser mas temprana
    assert fechas_mas_cercanas(ref, fechas) == tuple(HOY + timedelta(days=d) for d in (7, 8, 9, 11, 12))
    assert fechas_mas_cercanas(ref, [ref]) == ()
    assert fechas_mas_cercanas(ref, [HOY + timedelta(days=d) for d in (2, 20, 21)]) == tuple(
        HOY + timedelta(days=d) for d in (2, 20, 21))
