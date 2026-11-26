"""SPEC-008: reglas puras de la nueva fecha elegida por el administrador (DEC-019, DEC-075, P08-03)."""
from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from src.modules.reservas.application import POLITICA_ADMINISTRADOR, POLITICA_CLIENTE
from src.modules.reservas.domain.errores import (
    FueraDeHorario,
    InicioEnElPasado,
    InicioNoAlineado,
    SolicitudInvalida,
)
from src.modules.reservas.domain.franjas import (
    Ocupacion,
    inicios_libres_futuros,
    validar_inicio_futuro,
)
from src.shared.contexto import Rol

Z = ZoneInfo("America/Bogota")
HORARIO = {d: [(time(8), time(12))] for d in range(6)}  # lunes a sabado 08:00-12:00; domingo cerrado
LUNES = date(2030, 3, 4)


def _l(h: int, m: int = 0, s: int = 0, dia: date = LUNES) -> datetime:
    return datetime.combine(dia, time(h, m, s), tzinfo=Z)


@pytest.mark.ac("AC-008-06")
def test_nueva_fecha_igual_a_ahora_o_pasada_se_rechaza_y_un_segundo_despues_se_acepta() -> None:
    with pytest.raises(InicioEnElPasado):
        validar_inicio_futuro(_l(10), 2, _l(10), Z, HORARIO)
    with pytest.raises(InicioEnElPasado):
        validar_inicio_futuro(_l(9, 30), 2, _l(10), Z, HORARIO)
    validar_inicio_futuro(_l(10), 2, _l(9, 59, 59), Z, HORARIO)  # no lanza


@pytest.mark.ac("AC-008-07")
def test_sin_ventana_minima_ni_maxima() -> None:
    ahora = _l(9, 59)
    validar_inicio_futuro(_l(10), 2, ahora, Z, HORARIO)  # a 1 minuto
    validar_inicio_futuro(_l(10, dia=LUNES + timedelta(days=91)), 2, ahora, Z, HORARIO)  # a 3 meses (lunes)


@pytest.mark.ac("AC-008-09")
def test_no_alineada_fuera_de_cierre_dia_sin_atencion_o_sin_zona_se_rechaza() -> None:
    ahora = _l(8)
    with pytest.raises(InicioNoAlineado):
        validar_inicio_futuro(_l(10, 15), 2, ahora, Z, HORARIO)
    with pytest.raises(FueraDeHorario):
        validar_inicio_futuro(_l(11, 30), 2, ahora, Z, HORARIO)  # terminaria 12:30
    validar_inicio_futuro(_l(11), 2, ahora, Z, HORARIO)  # termina justo al cierre
    with pytest.raises(FueraDeHorario):
        validar_inicio_futuro(_l(10, dia=LUNES + timedelta(days=6)), 2, ahora, Z, HORARIO)  # domingo
    with pytest.raises(SolicitudInvalida):
        validar_inicio_futuro(datetime(2030, 3, 4, 10), 2, ahora, Z, HORARIO)


@pytest.mark.ac("AC-008-04")
def test_inicios_libres_futuros_solo_despues_de_ahora_y_con_cupo() -> None:
    ocup = [Ocupacion(_l(10).astimezone(UTC), _l(11).astimezone(UTC))]
    libres = inicios_libres_futuros(LUNES, 2, HORARIO, Z, ocup, 1, _l(8, 30))
    # 08:00 ya paso y 08:30 es igual a ahora: no se ofrecen; 09:30 y 10:00-10:30 solapan con 10:00-11:00
    assert libres == [_l(9), _l(11)]


@pytest.mark.ac("AC-008-07")
def test_inicios_libres_futuros_no_aplican_ventana_de_30_dias() -> None:
    lejos = LUNES + timedelta(days=91)
    libres = inicios_libres_futuros(lejos, 2, HORARIO, Z, [], 1, _l(8))
    assert [x.strftime("%H:%M") for x in libres] == ["08:00", "08:30", "09:00", "09:30", "10:00", "10:30", "11:00"]


@pytest.mark.ac("AC-008-07")
def test_politicas_cliente_y_administrador() -> None:
    assert (POLITICA_CLIENTE.rol, POLITICA_CLIENTE.solo_propias, POLITICA_CLIENTE.aplica_limite,
            POLITICA_CLIENTE.aplica_ventana) == (Rol.CLIENTE, True, True, True)
    assert (POLITICA_ADMINISTRADOR.rol, POLITICA_ADMINISTRADOR.solo_propias, POLITICA_ADMINISTRADOR.aplica_limite,
            POLITICA_ADMINISTRADOR.aplica_ventana) == (Rol.ADMINISTRADOR, False, False, False)
