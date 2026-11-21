"""SPEC-003 / RNF-02: solicitudes simultaneas sobre el mismo cupo (PostgreSQL real, FOR UPDATE del lavadero)."""
from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy import create_engine, text

from src.modules.reservas.application import SinCupo
from tests.spec003_helpers import Escenario, crear_escenario, local, token

N = 20


@pytest.fixture
def esc_factory(pg_url):
    """Engine propio con pool amplio (N hilos esperando el bloqueo retienen una conexion cada uno)."""
    eng = create_engine(pg_url, pool_size=N + 10, max_overflow=0, connect_args={"connect_timeout": 2})
    creados: list[Escenario] = []

    def crear(puestos: int) -> Escenario:
        e = crear_escenario(eng, puestos=puestos)
        creados.append(e)
        return e

    yield crear
    for e in creados:
        e.limpiar()
    eng.dispose()


def _simultaneas(tareas: list[Callable[[], Any]]) -> list[Any]:
    """Ejecuta las tareas a la vez (barrera) y devuelve el resultado o la excepcion de cada una."""
    resultados: list[Any] = [None] * len(tareas)
    barrera = threading.Barrier(len(tareas))

    def correr(i: int) -> None:
        try:
            barrera.wait()
            resultados[i] = tareas[i]()
        except Exception as exc:  # noqa: BLE001
            resultados[i] = exc

    hilos = [threading.Thread(target=correr, args=(i,)) for i in range(len(tareas))]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    return resultados


@pytest.mark.concurrency
@pytest.mark.ac("AC-003-06")
def test_n_solicitudes_por_el_ultimo_cupo_exactamente_una_queda_confirmada(esc_factory):
    e = esc_factory(1)
    clientes = [e.nuevo_usuario() for _ in range(N)]
    inicio = local(2, 10, 0)
    res = _simultaneas([lambda c=c: e.confirmar(inicio, ctx=c) for c in clientes])
    exitos = [r for r in res if not isinstance(r, Exception)]
    rechazos = [r for r in res if isinstance(r, SinCupo)]
    otros = [r for r in res if isinstance(r, Exception) and not isinstance(r, SinCupo)]
    assert not otros, otros
    assert len(exitos) == 1 and len(rechazos) == N - 1
    assert all(r.mensaje == "Franja no disponible" for r in rechazos)
    assert e.total_reservas() == 1
    assert e.escalar("SELECT count(*) FROM historial_estado WHERE lavadero_id = :l", l=e.lav) == 1


@pytest.mark.concurrency
@pytest.mark.ac("AC-003-06")
def test_con_k_puestos_nunca_se_confirman_mas_de_k(esc_factory):
    e = esc_factory(3)
    clientes = [e.nuevo_usuario() for _ in range(N)]
    res = _simultaneas([lambda c=c: e.confirmar(local(2, 10, 0), ctx=c) for c in clientes])
    assert sum(1 for r in res if not isinstance(r, Exception)) == 3
    assert sum(1 for r in res if isinstance(r, SinCupo)) == N - 3
    assert e.total_reservas() == 3


@pytest.mark.concurrency
@pytest.mark.ac("AC-003-06")
def test_solicitudes_con_franjas_solapadas_nunca_exceden_los_puestos(esc_factory):
    """Servicio de 2 franjas: 10:00 y 10:30 comparten la franja 10:30; con 1 puesto solo una gana."""
    e = esc_factory(1)
    clientes = [e.nuevo_usuario() for _ in range(N)]
    inicios = [local(2, 10, 0), local(2, 10, 30)]
    res = _simultaneas([lambda c=c, i=i: e.confirmar(inicios[i % 2], ctx=c) for i, c in enumerate(clientes)])
    assert sum(1 for r in res if not isinstance(r, Exception)) == 1
    assert all(isinstance(r, SinCupo) for r in res if isinstance(r, Exception))
    assert e.total_reservas() == 1


@pytest.mark.concurrency
@pytest.mark.ac("AC-003-06")
def test_franjas_distintas_no_se_bloquean_entre_si(esc_factory):
    e = esc_factory(1)
    clientes = [e.nuevo_usuario() for _ in range(8)]
    res = _simultaneas([lambda c=c, i=i: e.confirmar(local(2, 8 + i, 0), ctx=c) for i, c in enumerate(clientes)])
    assert not [r for r in res if isinstance(r, Exception)], res
    assert e.total_reservas() == 8


@pytest.mark.concurrency
@pytest.mark.ac("AC-003-02")
def test_doble_envio_simultaneo_del_mismo_token_crea_una_sola_reserva(esc_factory):
    e = esc_factory(5)  # hay cupo de sobra: solo la idempotencia evita las duplicadas
    t = token()
    res = _simultaneas([lambda: e.confirmar(local(2, 10, 0), tok=t) for _ in range(N)])
    assert not [r for r in res if isinstance(r, Exception)], res
    assert sum(1 for r in res if not r.ya_registrada) == 1
    assert sum(1 for r in res if r.ya_registrada) == N - 1
    assert len({r.reserva.id for r in res}) == 1
    assert e.total_reservas() == 1
    with e.engine.connect() as cx:
        n = cx.execute(text("SELECT count(*) FROM historial_estado WHERE lavadero_id = :l"), {"l": e.lav}).scalar_one()
    assert n == 1


@pytest.mark.concurrency
@pytest.mark.ac("AC-003-02")
def test_mismo_token_de_dos_clientes_simultaneos_solo_uno_lo_obtiene(esc_factory):
    from src.shared.errores import NoEncontrado

    e = esc_factory(5)
    otro = e.nuevo_usuario()
    t = token()
    res = _simultaneas([lambda: e.confirmar(local(2, 10, 0), tok=t),
                        lambda: e.confirmar(local(2, 10, 0), tok=t, ctx=otro)] * 4)
    assert e.total_reservas() == 1
    assert all(isinstance(r, NoEncontrado) or not isinstance(r, Exception) for r in res), res
