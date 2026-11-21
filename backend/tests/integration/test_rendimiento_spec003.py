"""RNF-003-01: la creacion de reservas responde en <= 1.5 s con la carga de referencia RNF-05
(50 usuarios concurrentes y 1 000 reservas en la base), con el engine/pool de produccion y un unico
event loop (mismo arnes que SPEC-010/011/013; el umbral NO se ajusta). Cada operacion cruza el mismo puente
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
from src.modules.reservas.application import ConsultarFranjasCmd, SinCupo
from src.shared.clock import RelojFalso
from tests.spec003_helpers import crear_escenario, local, token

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
    for g in range(RESERVAS - PUESTOS):  # 995 repartidas en los dias 8..29, hasta 3 por franja
        dia, k = 8 + g // 46, g % 46
        ini = local(dia, 8 + (k % 20) // 2, 30 * (k % 2), base=ahora)
        filas.append((ini, g))
    with eng.begin() as cx:
        cx.execute(text(
            "INSERT INTO reserva (lavadero_id, cliente_membresia_id, servicio_id, tipo_vehiculo_id, inicio, fin, "
            "franjas, duracion_minutos, precio, estado, clave_idempotencia) VALUES (:l, :m, :s, :t, :i, "
            ":i + interval '30 minutes', 1, 30, 10000, 'confirmada', :c)"),
            [{"l": esc.lav, "m": mem, "s": esc.servicio, "t": esc.tipo, "i": i, "c": f"p3-{g}"}
             for i, g in filas]
            + [{"l": esc.lav, "m": mem, "s": esc.servicio, "t": esc.tipo, "i": local(6, 10, 0, base=ahora),
                "c": f"p3-lleno-{n}"} for n in range(PUESTOS)])  # franja llena para la ruta "sin cupo"
    yield esc, ahora, eng
    esc.limpiar()
    eng.dispose()


@pytest.mark.ac("RNF-003-01")
def test_creacion_de_reservas_max_1_5s_con_50_usuarios_concurrentes_y_1000_reservas(carga, loop):
    esc, ahora, eng = carga
    clientes = [esc.nuevo_usuario() for _ in range(USUARIOS)]
    api = esc.reservas

    def por_loop(fn):
        return asyncio.run_coroutine_threadsafe(ejecutar(fn), loop).result()

    def usuario(i: int) -> list[tuple[str, float]]:
        ctx = clientes[i]
        inicio = local(2 + i // 20, 8 + (i % 20) // 2, 30 * (i % 2), base=ahora)
        lleno = local(6, 10, 0, base=ahora)
        tok = token()
        cargado = local(8 + i % 22, 0, base=ahora).date()
        lat: list[tuple[str, float]] = []

        def medir(nombre, fn, esperado=None):
            t0 = time.perf_counter()
            if esperado is None:
                por_loop(fn)
            else:
                with pytest.raises(esperado):
                    por_loop(fn)
            lat.append((nombre, time.perf_counter() - t0))

        medir("consultar_franjas_libres", lambda: api.consultar_franjas_libres(
            ConsultarFranjasCmd(esc.servicio, esc.tipo, cargado), ctx))
        medir("preparar_reserva", lambda: esc.preparar(inicio, "obs", ctx))
        medir("confirmar_reserva", lambda: esc.confirmar(inicio, tok, "obs", ctx))
        medir("reenvio_ya_registrada", lambda: esc.confirmar(inicio, tok, "obs", ctx))
        medir("preparar_sin_cupo", lambda: esc.preparar(lleno, None, ctx), SinCupo)
        medir("confirmar_sin_cupo", lambda: esc.confirmar(lleno, None, None, ctx), SinCupo)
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
    print(f"RNF-003-01 peor operacion: {peor[0]} {peor[1]:.3f}s de {len(todos)} operaciones")
    assert peor[1] <= LIMITE_S, f"{peor[0]} tardo {peor[1]:.3f}s (> {LIMITE_S}s)"
    with eng.connect() as cx:
        total, suma = cx.execute(
            text("SELECT count(*), sum(precio) FROM reserva WHERE lavadero_id = :l AND estado = 'confirmada'"),
            {"l": esc.lav}).one()
    assert total == RESERVAS + USUARIOS  # solo se crean las 50 de los usuarios; los rechazos no escriben
    assert suma == 10_000 * RESERVAS + 50_000 * USUARIOS
