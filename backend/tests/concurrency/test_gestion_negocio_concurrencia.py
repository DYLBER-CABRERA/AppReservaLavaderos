"""SPEC-008 / RNF-02 (AC-008-11): el administrador y los clientes disputan el mismo cupo o la misma reserva
a la vez (PostgreSQL real, bloqueo lavadero -> reserva)."""
from __future__ import annotations

import pytest

from src.modules.reservas.application import ModificarReservaCmd, ReservaNoModificable, SinCupo
from tests.concurrency.test_reservas_concurrencia import N, _simultaneas, esc_factory  # noqa: F401
from tests.spec003_helpers import Escenario, local


def _historial(e: Escenario, rid) -> int:
    return int(e.escalar("SELECT count(*) FROM historial_estado WHERE reserva_id = :r", r=rid))  # type: ignore[arg-type]


@pytest.mark.concurrency
@pytest.mark.ac("AC-008-11")
def test_modificacion_del_admin_contra_reservas_y_modificaciones_de_clientes_por_el_ultimo_cupo(esc_factory):  # noqa: F811
    e = esc_factory(1)
    admin = e.nuevo_usuario("administrador")
    r_admin = e.confirmar(local(2, 8, 0), ctx=e.nuevo_usuario()).reserva
    clientes = [e.nuevo_usuario() for _ in range(N // 2)]
    propias = [e.confirmar(local(3, 8 + (i % 9), 0) if i < 9 else local(4, 8 + i - 9, 0), ctx=c).reserva
               for i, c in enumerate(clientes)]
    destino = local(5, 15, 0)
    nuevos = [e.nuevo_usuario() for _ in range(N // 2 - 1)]
    tareas = [lambda: e.reservas.confirmar_modificacion_negocio(ModificarReservaCmd(r_admin.id, destino), admin)]
    tareas += [lambda r=r, c=c: e.reservas.confirmar_modificacion(ModificarReservaCmd(r.id, destino), c)
               for r, c in zip(propias, clientes, strict=True)]
    tareas += [lambda c=c: e.confirmar(destino, ctx=c) for c in nuevos]
    res = _simultaneas(tareas)
    exitos = [r for r in res if not isinstance(r, Exception)]
    otros = [r for r in res if isinstance(r, Exception) and not isinstance(r, SinCupo)]
    assert not otros, otros
    assert len(exitos) == 1
    assert e.escalar("SELECT count(*) FROM reserva WHERE lavadero_id = :l AND estado = 'confirmada' "
                     "AND inicio < :h AND fin > :d", l=e.lav, d=destino, h=local(5, 16, 0)) == 1


@pytest.mark.concurrency
@pytest.mark.ac("AC-008-11")
def test_cancelar_del_admin_y_del_cliente_a_la_vez_una_sola_fila_final(esc_factory):  # noqa: F811
    e = esc_factory(5)
    admin = e.nuevo_usuario("administrador")
    pares = []
    for i in range(8):
        c = e.nuevo_usuario()
        pares.append((e.confirmar(local(2, 8 + i, 0), ctx=c).reserva, c))
    tareas = []
    for r, c in pares:
        tareas.append(lambda r=r: e.reservas.confirmar_cancelacion_negocio(r.id, admin))
        tareas.append(lambda r=r, c=c: e.reservas.confirmar_cancelacion(r.id, c))
    res = _simultaneas(tareas)
    assert not [x for x in res if isinstance(x, Exception)], res
    for i, (r, _c) in enumerate(pares):
        a, b = res[2 * i], res[2 * i + 1]
        assert sorted([a.ya_cancelada, b.ya_cancelada]) == [False, True]  # exactamente una cancela
        assert e.escalar("SELECT estado FROM reserva WHERE id = :r", r=r.id) == "cancelada"
        assert _historial(e, r.id) == 2  # alta + una sola cancelacion


@pytest.mark.concurrency
@pytest.mark.ac("AC-008-11")
def test_cancelar_del_admin_y_modificar_del_cliente_a_la_vez_queda_consistente(esc_factory):  # noqa: F811
    e = esc_factory(8)  # las 8 se mueven a la misma franja: sin SinCupo ajeno a la carrera que se mide
    admin = e.nuevo_usuario("administrador")
    pares = []
    for i in range(8):
        c = e.nuevo_usuario()
        pares.append((e.confirmar(local(2, 8 + i, 0), ctx=c).reserva, c))
    tareas = []
    for r, c in pares:
        tareas.append(lambda r=r: e.reservas.confirmar_cancelacion_negocio(r.id, admin))
        tareas.append(lambda r=r, c=c: e.reservas.confirmar_modificacion(ModificarReservaCmd(r.id, local(4, 10, 0)), c))
    res = _simultaneas(tareas)
    for i, (r, _c) in enumerate(pares):
        canc, mod = res[2 * i], res[2 * i + 1]
        assert not isinstance(canc, Exception), canc
        assert e.escalar("SELECT estado FROM reserva WHERE id = :r", r=r.id) == "cancelada"
        if isinstance(mod, Exception):
            assert isinstance(mod, ReservaNoModificable), mod
            assert _historial(e, r.id) == 2
        else:
            assert mod.ya_modificada is False and _historial(e, r.id) == 3
