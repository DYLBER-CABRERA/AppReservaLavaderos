"""RNF-006-01: la consulta del historial responde en <= 1.5 s con la carga de referencia RNF-05
(50 usuarios concurrentes y 1 000 reservas en la base), con el engine/pool de produccion y un unico
event loop (mismo arnes que SPEC-003/010/011/012/013; el umbral NO se ajusta). Cada operacion cruza el mismo
puente hilo<->loop que usa el bot (`comun.ejecutar`)."""
from __future__ import annotations

import asyncio
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest
from sqlalchemy import text

from src.bootstrap.config import cargar_config
from src.bootstrap.container import crear_engine
from src.interfaces.telegram.handlers.comun import ejecutar
from src.modules.reservas.application import VistaReservas
from src.shared.clock import RelojFalso
from tests.spec003_helpers import crear_escenario, local

USUARIOS = 50
POR_USUARIO = 20  # 50 x 20 = 1 000 reservas
LIMITE_S = 1.5
ESTADOS = ("confirmada", "finalizada", "cancelada", "en atencion")


@pytest.fixture(scope="module")
def loop():
    """Un unico event loop (como el bot real) en vez de un asyncio.run por hilo: evita medir el arnes."""
    lp = asyncio.new_event_loop()
    hilo = threading.Thread(target=lp.run_forever, daemon=True)
    hilo.start()
    yield lp
    lp.call_soon_threadsafe(lp.stop)
    hilo.join()


@pytest.fixture
def carga(pg_url):
    eng = crear_engine(cargar_config())
    ahora = datetime.now(UTC).replace(second=0, microsecond=0)
    esc = crear_escenario(eng, puestos=50, reloj=RelojFalso(ahora))
    clientes = [esc.nuevo_usuario() for _ in range(USUARIOS)]
    filas = []
    for u, ctx in enumerate(clientes):
        mem = esc.escalar("SELECT id FROM membresia WHERE usuario_id = :u AND lavadero_id = :l",
                          u=ctx.usuario_id, l=esc.lav)
        for k in range(POR_USUARIO):  # mitad pasadas (dias -10..-1) y mitad futuras (1..10)
            dia = (k // 2 + 1) * (1 if k % 2 else -1)
            estado = ESTADOS[k % 3] if dia < 0 else ESTADOS[(0, 0, 2, 3)[k % 4]]
            filas.append({"l": esc.lav, "m": mem, "s": esc.servicio, "t": esc.tipo,
                          "i": local(dia, 8 + k % 8, base=ahora), "e": estado, "c": f"p6-{u}-{k}"})
    with eng.begin() as cx:
        cx.execute(text(
            "INSERT INTO reserva (lavadero_id, cliente_membresia_id, servicio_id, tipo_vehiculo_id, inicio, fin, "
            "franjas, duracion_minutos, precio, estado, clave_idempotencia) VALUES (:l, :m, :s, :t, :i, "
            ":i + interval '60 minutes', 2, 60, 50000, :e, :c)"), filas)
    yield esc, clientes, eng
    esc.limpiar()
    eng.dispose()


@pytest.mark.ac("RNF-006-01")
def test_historial_max_1_5s_con_50_usuarios_concurrentes_y_1000_reservas(carga, loop):
    esc, clientes, eng = carga
    api = esc.reservas

    def por_loop(fn):
        return asyncio.run_coroutine_threadsafe(ejecutar(fn), loop).result()

    def usuario(i: int) -> list[tuple[str, float]]:
        ctx = clientes[i]
        lat: list[tuple[str, float]] = []

        def medir(nombre, fn):
            t0 = time.perf_counter()
            r = por_loop(fn)
            lat.append((nombre, time.perf_counter() - t0))
            return r

        p0 = medir("historial_p0", lambda: api.listar_mis_reservas(ctx, VistaReservas.HISTORIAL, 0))
        assert len(p0.items) == 5 and p0.total_items == POR_USUARIO
        medir("historial_ultima", lambda: api.listar_mis_reservas(ctx, VistaReservas.HISTORIAL, 3))
        medir("historial_fuera_de_rango", lambda: api.listar_mis_reservas(ctx, VistaReservas.HISTORIAL, 99))
        medir("solo_realizadas", lambda: api.listar_mis_reservas(ctx, VistaReservas.REALIZADAS, 0))
        proximas = medir("proximas", lambda: api.listar_mis_reservas(ctx, VistaReservas.PROXIMAS, 0))
        assert proximas.total_items > 0
        medir("detalle", lambda: api.obtener_mi_reserva(ctx, p0.items[0].id))
        return lat

    with ThreadPoolExecutor(USUARIOS) as ex:
        todos = [m for lista in ex.map(usuario, range(USUARIOS)) for m in lista]
    assert len(todos) == USUARIOS * 6
    peor = max(todos, key=lambda x: x[1])
    por_op: dict[str, list[float]] = {}
    for nombre, seg in todos:
        por_op.setdefault(nombre, []).append(seg)
    for nombre, v in sorted(por_op.items(), key=lambda kv: -max(kv[1])):
        v.sort()
        print(f"  {nombre}: max {v[-1]:.3f}s p95 {v[int(len(v) * 0.95) - 1]:.3f}s media {sum(v) / len(v):.3f}s")
    print(f"RNF-006-01 peor operacion: {peor[0]} {peor[1]:.3f}s de {len(todos)} operaciones")
    assert peor[1] <= LIMITE_S, f"{peor[0]} tardo {peor[1]:.3f}s (> {LIMITE_S}s)"
    with eng.connect() as cx:
        total = cx.execute(text("SELECT count(*) FROM reserva WHERE lavadero_id = :l"), {"l": esc.lav}).scalar_one()
    assert total == USUARIOS * POR_USUARIO  # solo lectura: no se creo ni cambio nada
