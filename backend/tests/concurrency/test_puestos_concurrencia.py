"""SPEC-012: `ConfigurarPuestos` toma FOR UPDATE del lavadero (DEC-045). PostgreSQL real."""
from __future__ import annotations

import threading

import pytest
from sqlalchemy import text

from src.modules.configuracion.application import ConfigurarPuestosCmd
from tests.spec003_helpers import crear_escenario

N = 12


@pytest.fixture
def esc(engine):
    e = crear_escenario(engine, puestos=3)
    e.admin = e.nuevo_usuario("administrador")
    yield e
    e.limpiar()


def _puestos(esc) -> int:
    return int(esc.escalar("SELECT puestos FROM lavadero WHERE id=:l", l=esc.lav))  # type: ignore[arg-type]


@pytest.mark.concurrency
@pytest.mark.ac("AC-012-05")
def test_cambios_concurrentes_de_puestos_terminan_en_uno_de_los_valores_pedidos(esc):
    valores = list(range(10, 10 + N))
    errores: list[Exception] = []
    barrera = threading.Barrier(N)

    def w(v: int) -> None:
        try:
            barrera.wait()
            esc.configuracion.configurar_puestos(ConfigurarPuestosCmd(v), esc.admin)
        except Exception as exc:  # noqa: BLE001
            errores.append(exc)

    ts = [threading.Thread(target=w, args=(v,)) for v in valores]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert errores == []
    assert _puestos(esc) in valores
    assert esc.configuracion.lectura.consultar.puestos(esc.lav) == _puestos(esc)


@pytest.mark.concurrency
@pytest.mark.ac("AC-012-05")
def test_configurar_puestos_espera_el_bloqueo_del_lavadero(esc):
    """Mientras otra transaccion tiene la fila del lavadero bloqueada (p. ej. una reserva confirmandose),
    el cambio de puestos espera y despues se aplica; nunca los dos a la vez (ADR-002)."""
    resultado: list[object] = []
    hilo = threading.Thread(
        target=lambda: resultado.append(esc.configuracion.configurar_puestos(ConfigurarPuestosCmd(8), esc.admin))
    )
    with esc.engine.connect() as cx:
        cx.execute(text("SELECT id FROM lavadero WHERE id = :l FOR UPDATE"), {"l": esc.lav})
        hilo.start()
        hilo.join(timeout=0.7)
        assert hilo.is_alive(), "no debio terminar mientras el lavadero esta bloqueado"
        assert _puestos(esc) == 3
        cx.rollback()  # libera el bloqueo
    hilo.join(timeout=10)
    assert not hilo.is_alive() and len(resultado) == 1
    assert _puestos(esc) == 8
