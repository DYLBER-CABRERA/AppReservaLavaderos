"""SPEC-004 y SPEC-007: reglas puras de estado y plazo (sin base de datos)."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from src.modules.reservas.domain.estado import (
    ESTADOS_ACTIVOS,
    TRANSICIONES,
    EstadoReserva,
    puede_cambiar,
    transicion_permitida,
)
from src.modules.reservas.domain.franjas import cambio_en_plazo

E = EstadoReserva
CITA = datetime(2030, 3, 6, 15, 0, tzinfo=UTC)


@pytest.mark.ac("AC-004-04")
@pytest.mark.ac("AC-004-08")
@pytest.mark.parametrize(
    ("falta", "esperado"),
    [
        (timedelta(hours=2), True),  # exactamente el limite: inclusivo
        (timedelta(hours=2) - timedelta(seconds=1), False),
        (timedelta(hours=2) + timedelta(seconds=1), True),
        (timedelta(0), False),
        (timedelta(hours=-1), False),
    ],
)
def test_cambio_en_plazo_es_inclusivo_al_segundo(falta, esperado):
    assert cambio_en_plazo(CITA, CITA - falta, 2) is esperado


@pytest.mark.ac("AC-004-04")
def test_cambio_en_plazo_usa_el_limite_configurado_y_cero_horas():
    assert cambio_en_plazo(CITA, CITA - timedelta(hours=5), 5)
    assert not cambio_en_plazo(CITA, CITA - timedelta(hours=5) + timedelta(seconds=1), 5)
    assert cambio_en_plazo(CITA, CITA, 0)


@pytest.mark.ac("AC-004-02")
@pytest.mark.ac("AC-004-07")
def test_solo_una_reserva_confirmada_se_puede_modificar_o_cancelar():
    assert [e for e in E if puede_cambiar(e)] == [E.CONFIRMADA]


@pytest.mark.ac("AC-007-05")
def test_tabla_de_transiciones_de_br_13():
    permitidas = {(a, b) for a in E for b in E if transicion_permitida(a, b)}
    assert permitidas == {(E.CONFIRMADA, E.EN_ATENCION), (E.EN_ATENCION, E.FINALIZADA), (E.CONFIRMADA, E.CANCELADA)}
    assert set(TRANSICIONES) == set(E)  # todos los estados declarados


@pytest.mark.ac("AC-007-05")
@pytest.mark.parametrize(
    ("actual", "nuevo"),
    [(E.CONFIRMADA, E.FINALIZADA), (E.EN_ATENCION, E.CONFIRMADA), (E.FINALIZADA, E.EN_ATENCION),
     (E.FINALIZADA, E.CONFIRMADA), (E.CANCELADA, E.CONFIRMADA), (E.CANCELADA, E.EN_ATENCION),
     (E.EN_ATENCION, E.CANCELADA), (E.FINALIZADA, E.CANCELADA), (E.CONFIRMADA, E.CONFIRMADA)],
)
def test_transiciones_prohibidas(actual, nuevo):
    assert not transicion_permitida(actual, nuevo)


@pytest.mark.ac("AC-007-15")
def test_solo_confirmada_y_en_atencion_ocupan_cupo():
    assert set(ESTADOS_ACTIVOS) == {E.CONFIRMADA, E.EN_ATENCION}
    assert E.FINALIZADA not in ESTADOS_ACTIVOS and E.CANCELADA not in ESTADOS_ACTIVOS
