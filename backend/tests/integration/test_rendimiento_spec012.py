"""RNF-012-01: la configuracion de duracion y capacidad responde en <= 1.5 s con la carga de referencia RNF-05
(50 usuarios concurrentes y 1 000 reservas en la base), con el engine/pool de produccion y un unico
event loop (mismo arnes que SPEC-003/010/011/013; el umbral NO se ajusta). Cada operacion cruza el mismo puente
hilo<->loop que usa el bot (`comun.ejecutar`)."""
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
from src.modules.catalogo.application import EditarServicioCmd
from src.modules.configuracion.application import ConfigurarPuestosCmd
from src.shared.clock import RelojFalso
from tests.spec003_helpers import crear_escenario, local

USUARIOS = 50
RESERVAS = 1000
PUESTOS = 5
LIMITE_S = 1.5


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
    esc = crear_escenario(eng, puestos=PUESTOS, reloj=RelojFalso(ahora))
    esc.servicio = esc.nuevo_servicio(30)
    esc.tarifa(esc.servicio, esc.tipo)
    mem = esc.escalar("SELECT id FROM membresia WHERE usuario_id = :u AND lavadero_id = :l",
                      u=esc.cliente.usuario_id, l=esc.lav)
    filas = []
    for g in range(RESERVAS):  # repartidas en los dias 2..24, hasta 3 por franja (6 puestos de sobra al reducir)
        dia, k = 2 + g // 46, g % 46
        filas.append((local(dia, 8 + (k % 20) // 2, 30 * (k % 2), base=ahora), g))
    with eng.begin() as cx:
        cx.execute(text(
            "INSERT INTO reserva (lavadero_id, cliente_membresia_id, servicio_id, tipo_vehiculo_id, inicio, fin, "
            "franjas, duracion_minutos, precio, estado, clave_idempotencia) VALUES (:l, :m, :s, :t, :i, "
            ":i + interval '30 minutes', 1, 30, 10000, 'confirmada', :c)"),
            [{"l": esc.lav, "m": mem, "s": esc.servicio, "t": esc.tipo, "i": i, "c": f"p12-{g}"}
             for i, g in filas])
    yield esc, eng
    esc.limpiar()
    eng.dispose()


@pytest.mark.ac("RNF-012-01")
def test_duracion_y_capacidad_max_1_5s_con_50_usuarios_concurrentes_y_1000_reservas(carga, loop):
    esc, eng = carga
    admins = [esc.nuevo_usuario("administrador") for _ in range(USUARIOS)]
    cfg, rsv, cat = esc.configuracion, esc.reservas, esc.catalogo

    def por_loop(fn):
        return asyncio.run_coroutine_threadsafe(ejecutar(fn), loop).result()

    def usuario(i: int) -> list[tuple[str, float]]:
        ctx = admins[i]
        lat: list[tuple[str, float]] = []
        ops = [
            ("consultar_sobrecupo_reduccion", lambda: rsv.consultar_sobrecupo(ctx, 1)),
            ("consultar_sobrecupo_sin_cambio", lambda: rsv.consultar_sobrecupo(ctx, PUESTOS + 40)),
            ("configurar_puestos_cambia", lambda: cfg.configurar_puestos(ConfigurarPuestosCmd(6 + i % 2), ctx)),
            ("configurar_puestos_sin_cambios", lambda: cfg.configurar_puestos(ConfigurarPuestosCmd(6 + i % 2), ctx)),
            ("editar_duracion_servicio", lambda: cat.editar_servicio(
                EditarServicioCmd(esc.servicio, "Srv", 30 + i, None), ctx)),
            ("lectura_puestos", lambda: cfg.lectura.consultar.puestos(esc.lav)),
        ]
        for nombre, fn in ops:
            t0 = time.perf_counter()
            por_loop(fn)
            lat.append((nombre, time.perf_counter() - t0))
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
    print(f"RNF-012-01 peor operacion: {peor[0]} {peor[1]:.3f}s de {len(todos)} operaciones")
    assert peor[1] <= LIMITE_S, f"{peor[0]} tardo {peor[1]:.3f}s (> {LIMITE_S}s)"
    with eng.connect() as cx:
        puestos = cx.execute(text("SELECT puestos FROM lavadero WHERE id = :l"), {"l": esc.lav}).scalar_one()
        confirmadas = cx.execute(
            text("SELECT count(*) FROM reserva WHERE lavadero_id = :l AND estado = 'confirmada'"),
            {"l": esc.lav}).scalar_one()
    assert puestos in (6, 7)
    assert confirmadas == RESERVAS  # reducir o cambiar la duracion no toca reservas (BR-23, DEC-034)
