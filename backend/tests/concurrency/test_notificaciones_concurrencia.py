"""SPEC-005 / ADR-003 (AC-005-12): dos ticks simultaneos sobre las mismas filas (PostgreSQL real,
FOR UPDATE SKIP LOCKED). Reloj en 2001 para no tocar filas reales de la base de desarrollo."""
from __future__ import annotations

import asyncio
from collections import Counter
from datetime import UTC, datetime

import pytest
from sqlalchemy import text

from src.bootstrap.container import componer_notificaciones
from src.modules.notificaciones.application import AvisoDto, EstadoAviso, ResultadoEnvio, TipoAviso
from src.modules.notificaciones.infrastructure.sql import RecordatorioSql
from src.shared.clock import RelojFalso
from tests.concurrency.test_reservas_concurrencia import _simultaneas
from tests.spec003_helpers import Escenario, crear_escenario
from tests.spec003_helpers import local as _local

AHORA_N = datetime(2001, 1, 1, 13, 0, tzinfo=UTC)


class _Enviador:
    def __init__(self) -> None:
        self.enviados: list[AvisoDto] = []

    async def enviar(self, aviso: AvisoDto) -> ResultadoEnvio:
        await asyncio.sleep(0.01)  # deja que el otro tick avance mientras este "envia"
        self.enviados.append(aviso)
        return ResultadoEnvio.ENVIADO


@pytest.fixture
def esc(engine):
    e = crear_escenario(engine, puestos=5, reloj=RelojFalso(AHORA_N))
    e.notif = componer_notificaciones(e.sf, e.identidad, e.configuracion, e.reservas, e.reloj)  # type: ignore[attr-defined]
    yield e
    e.limpiar()


def _sembrar(esc: Escenario, n: int) -> None:
    """`n` avisos de confirmacion vencidos repartidos en 5 reservas del lavadero."""
    reservas = [esc.confirmar(_local(2, 8 + i, 0, base=AHORA_N)).reserva for i in range(5)]
    with esc.sf() as s:
        repo = RecordatorioSql(s)
        for i in range(n):
            repo.insertar(esc.lav, reservas[i % 5].id, TipoAviso.CONFIRMACION, AHORA_N)
        s.commit()


def _estados(esc: Escenario) -> Counter:
    with esc.engine.connect() as cx:
        filas = cx.execute(text("SELECT estado FROM recordatorio WHERE lavadero_id = :l"), {"l": esc.lav}).all()
    return Counter(f.estado for f in filas)


@pytest.mark.concurrency
@pytest.mark.ac("AC-005-12")
def test_dos_reclamos_simultaneos_no_comparten_filas(esc: Escenario):
    _sembrar(esc, 30)
    reclamar = esc.notif.reclamar_pendientes  # type: ignore[attr-defined]
    a, b = _simultaneas([lambda: reclamar(20), lambda: reclamar(20)])
    assert not isinstance(a, Exception) and not isinstance(b, Exception), (a, b)
    ids_a = {x.aviso_id for x in a if x.lavadero_id == esc.lav}
    ids_b = {x.aviso_id for x in b if x.lavadero_id == esc.lav}
    assert ids_a.isdisjoint(ids_b)
    assert len(ids_a | ids_b) == 30
    # arrendadas: un tercer reclamo inmediato no las vuelve a tomar
    assert [x for x in reclamar(50) if x.lavadero_id == esc.lav] == []


@pytest.mark.concurrency
@pytest.mark.ac("AC-005-12")
def test_dos_ticks_simultaneos_envian_cada_fila_una_sola_vez(esc: Escenario):
    _sembrar(esc, 30)
    enviador = _Enviador()
    p1, p2 = esc.notif.procesador(enviador), esc.notif.procesador(enviador)  # type: ignore[attr-defined]

    async def ambos():
        return await asyncio.gather(p1(), p2(), p1())

    asyncio.run(ambos())
    propios = [x.aviso_id for x in enviador.enviados if x.lavadero_id == esc.lav]
    assert len(propios) == 30 and len(set(propios)) == 30
    assert _estados(esc) == Counter({EstadoAviso.ENVIADO.value: 30})
    intentos = esc.escalar("SELECT array_agg(DISTINCT intentos) FROM recordatorio WHERE lavadero_id = :l", l=esc.lav)
    assert intentos == [1]  # cada fila se reclamo una sola vez
