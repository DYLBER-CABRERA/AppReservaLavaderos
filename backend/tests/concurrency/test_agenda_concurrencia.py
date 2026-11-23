"""SPEC-007 / RNF-02 (AC-007-13): atencion y cancelacion simultaneas contra PostgreSQL real."""
from __future__ import annotations

import pytest

from src.modules.reservas.application import EstadoReserva, ReservaNoModificable
from tests.concurrency.test_reservas_concurrencia import _simultaneas, esc_factory  # noqa: F401
from tests.spec003_helpers import Escenario, local


def _historial(e: Escenario, rid) -> int:
    return int(e.escalar("SELECT count(*) FROM historial_estado WHERE reserva_id = :r", r=rid))  # type: ignore[arg-type]


@pytest.mark.concurrency
@pytest.mark.ac("AC-007-13")
def test_iniciar_atencion_y_cancelar_a_la_vez_dan_uno_de_dos_estados_validos(esc_factory):  # noqa: F811
    e = esc_factory(10)
    emp = e.nuevo_usuario("empleado")
    pares = []
    for i in range(10):
        c = e.nuevo_usuario()
        pares.append((e.confirmar(local(2, 8 + i, 0), ctx=c).reserva, c))
    tareas = []
    for r, c in pares:
        tareas.append(lambda r=r: e.reservas.cambiar_estado_reserva(emp, r.id, EstadoReserva.EN_ATENCION))
        tareas.append(lambda r=r, c=c: e.reservas.confirmar_cancelacion(r.id, c))
    res = _simultaneas(tareas)
    for i, (r, _c) in enumerate(pares):
        inicio, cancelacion = res[2 * i], res[2 * i + 1]
        estado = e.escalar("SELECT estado FROM reserva WHERE id = :r", r=r.id)
        filas = _historial(e, r.id)
        if estado == "en atencion":  # el inicio gano: la cancelacion se rechazo
            assert not isinstance(inicio, Exception), inicio
            assert isinstance(cancelacion, ReservaNoModificable), cancelacion
        else:  # la cancelacion gano: el inicio se rechazo
            assert estado == "cancelada"
            assert not isinstance(cancelacion, Exception), cancelacion
            assert isinstance(inicio, Exception) and inicio.__class__.__name__ == "TransicionInvalida", inicio
        assert filas == 2  # alta + exactamente un cambio; nunca dos filas contradictorias


@pytest.mark.concurrency
@pytest.mark.ac("AC-007-13")
def test_varios_empleados_inician_la_misma_reserva_a_la_vez_una_sola_fila(esc_factory):  # noqa: F811
    e = esc_factory(2)
    r = e.confirmar(local(2, 10, 0)).reserva
    empleados = [e.nuevo_usuario("empleado") for _ in range(8)]
    res = _simultaneas([
        lambda x=x: e.reservas.cambiar_estado_reserva(x, r.id, EstadoReserva.EN_ATENCION) for x in empleados
    ])
    assert not [x for x in res if isinstance(x, Exception)], res
    assert sorted(x.ya_estaba for x in res) == [False] + [True] * 7
    assert _historial(e, r.id) == 2
    assert e.escalar("SELECT estado FROM reserva WHERE id = :r", r=r.id) == "en atencion"
