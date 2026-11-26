"""SPEC-004 / RNF-02 (AC-004-11): modificar y cancelar simultaneos contra PostgreSQL real."""
from __future__ import annotations

import pytest

from src.modules.reservas.application import ModificarReservaCmd, ReservaNoModificable, SinCupo
from tests.concurrency.test_reservas_concurrencia import N, _simultaneas, esc_factory  # noqa: F401
from tests.spec003_helpers import Escenario, local


def _historial(e: Escenario, rid) -> int:
    return int(e.escalar("SELECT count(*) FROM historial_estado WHERE reserva_id = :r", r=rid))  # type: ignore[arg-type]


@pytest.mark.concurrency
@pytest.mark.ac("AC-004-11")
def test_n_modificaciones_y_reservas_por_el_ultimo_cupo_exactamente_una_gana(esc_factory):  # noqa: F811
    e = esc_factory(1)
    clientes = [e.nuevo_usuario() for _ in range(N // 2)]
    reservas = [e.confirmar(local(2, 8 + i, 0), ctx=c).reserva for i, c in enumerate(clientes)]  # 08:00..., 1 h c/u
    nuevos = [e.nuevo_usuario() for _ in range(N // 2)]
    destino = local(3, 15, 0)
    tareas = [
        lambda r=r, c=c: e.reservas.confirmar_modificacion(ModificarReservaCmd(r.id, destino), c)
        for r, c in zip(reservas, clientes, strict=True)
    ] + [lambda c=c: e.confirmar(destino, ctx=c) for c in nuevos]
    res = _simultaneas(tareas)
    exitos = [r for r in res if not isinstance(r, Exception)]
    rechazos = [r for r in res if isinstance(r, SinCupo)]
    otros = [r for r in res if isinstance(r, Exception) and not isinstance(r, SinCupo)]
    assert not otros, otros
    assert len(exitos) == 1 and len(rechazos) == len(tareas) - 1
    assert all(r.mensaje == "Franja no disponible" for r in rechazos)
    en_destino = e.escalar(
        "SELECT count(*) FROM reserva WHERE lavadero_id = :l AND estado = 'confirmada' AND inicio = :i",
        l=e.lav, i=destino)
    assert en_destino == 1
    gano_una_nueva = any(hasattr(r, "ya_registrada") for r in exitos)  # reserva nueva, no modificacion
    assert e.total_reservas() == N // 2 + (1 if gano_una_nueva else 0)


@pytest.mark.concurrency
@pytest.mark.ac("AC-004-11")
def test_modificar_y_cancelar_a_la_vez_la_misma_reserva_queda_consistente(esc_factory):  # noqa: F811
    # 8 puestos: las 8 reservas se mueven a la misma franja; con 5 puestos una modificacion podia recibir SinCupo
    # (1 de cada ~480 en una sonda) y la prueba fallaba de forma intermitente sin relacion con la carrera que mide.
    e = esc_factory(8)
    reservas = []
    for i in range(8):
        c = e.nuevo_usuario()
        reservas.append((e.confirmar(local(2, 8 + i, 0), ctx=c).reserva, c))
    tareas = []
    for r, c in reservas:
        tareas.append(lambda r=r, c=c: e.reservas.confirmar_modificacion(ModificarReservaCmd(r.id, local(4, 10, 0)), c))
        tareas.append(lambda r=r, c=c: e.reservas.confirmar_cancelacion(r.id, c))
    res = _simultaneas(tareas)
    for i, (r, _c) in enumerate(reservas):
        mod, canc = res[2 * i], res[2 * i + 1]
        assert not isinstance(canc, Exception), canc  # cancelar siempre puede (confirmada o ya modificada)
        assert e.escalar("SELECT estado FROM reserva WHERE id = :r", r=r.id) == "cancelada"
        filas = _historial(e, r.id)
        if isinstance(mod, Exception):  # la cancelacion gano: la modificacion se rechazo, 2 filas (alta + cancelar)
            assert isinstance(mod, ReservaNoModificable), mod
            assert filas == 2
        else:  # modificar y luego cancelar: 3 filas, nunca una cancelada que siga ocupando franjas
            assert mod.ya_modificada is False and filas == 3
    # ninguna reserva cancelada ocupa cupo
    assert e.escalar("SELECT count(*) FROM reserva WHERE lavadero_id = :l AND estado <> 'cancelada'", l=e.lav) == 0


@pytest.mark.concurrency
@pytest.mark.ac("AC-004-11")
def test_cancelaciones_y_modificaciones_repetidas_en_paralelo_escriben_una_sola_fila(esc_factory):  # noqa: F811
    e = esc_factory(2)
    cx_ = e.nuevo_usuario()
    r1 = e.confirmar(local(2, 10, 0), ctx=cx_).reserva
    res = _simultaneas([lambda: e.reservas.confirmar_cancelacion(r1.id, cx_) for _ in range(6)])
    assert not [x for x in res if isinstance(x, Exception)]
    assert sorted(x.ya_cancelada for x in res) == [False] + [True] * 5
    assert _historial(e, r1.id) == 2
    cm = e.nuevo_usuario()
    r2 = e.confirmar(local(2, 12, 0), ctx=cm).reserva
    res = _simultaneas([
        lambda: e.reservas.confirmar_modificacion(ModificarReservaCmd(r2.id, local(3, 12, 0)), cm) for _ in range(6)
    ])
    assert not [x for x in res if isinstance(x, Exception)]
    assert sorted(x.ya_modificada for x in res) == [False] + [True] * 5
    assert _historial(e, r2.id) == 2
