"""RNF-013-01: la gestion de empleados responde en <= 1.5 s con la carga de referencia RNF-05
(50 usuarios concurrentes y 1 000 reservas en la base), usando el engine/pool de produccion."""
from __future__ import annotations

import asyncio
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from src.bootstrap.config import cargar_config
from src.bootstrap.container import componer_identidad, crear_engine
from src.interfaces.telegram import teclados
from src.interfaces.telegram.handlers import comun
from src.interfaces.telegram.handlers.empleados import crear_handlers_empleados
from src.modules.identidad_acceso.application import DesactivarEmpleadoCmd, VincularEmpleadoCmd
from src.shared.contexto import Contexto, Rol

USUARIOS = 50
RESERVAS = 1000
EMPLEADOS_INICIALES = 30
LIMITE_S = 1.5
TG = 950_000_000 + (uuid4().int % 1_000_000) * 1000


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
def carga(engine):
    with engine.begin() as cx:
        lav = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('Perf013') RETURNING id")).scalar_one()
        uid = cx.execute(text("INSERT INTO usuario (telegram_id, nombre) VALUES (:t,'Adm') RETURNING id"),
                         {"t": TG}).scalar_one()
        mem = cx.execute(text("INSERT INTO membresia (usuario_id, lavadero_id, rol) VALUES (:u,:l,'administrador')"
                              " RETURNING id"), {"u": uid, "l": lav}).scalar_one()
        srv = cx.execute(text("INSERT INTO servicio (lavadero_id, nombre, duracion_min) VALUES (:l,'S',30)"
                              " RETURNING id"), {"l": lav}).scalar_one()
        tip = cx.execute(text("INSERT INTO tipo_vehiculo (lavadero_id, nombre) VALUES (:l,'T') RETURNING id"),
                         {"l": lav}).scalar_one()
        cx.execute(text(
            "INSERT INTO reserva (lavadero_id, cliente_membresia_id, servicio_id, tipo_vehiculo_id, inicio, fin,"
            " franjas, precio, estado, clave_idempotencia)"
            " SELECT :l,:m,:s,:t, now() + (g * interval '30 minutes'),"
            " now() + (g * interval '30 minutes') + interval '30 minutes', 1, 10000, 'confirmada', 'p13-' || g"
            " FROM generate_series(1, :n) g"), {"l": lav, "m": mem, "s": srv, "t": tip, "n": RESERVAS})
    yield lav, uid
    with engine.begin() as cx:
        for t in ("reserva", "servicio", "tipo_vehiculo"):
            cx.execute(text(f"DELETE FROM {t} WHERE lavadero_id=:l"), {"l": lav})
        cx.execute(text("DELETE FROM membresia WHERE lavadero_id=:l"), {"l": lav})
        cx.execute(text("DELETE FROM usuario WHERE telegram_id BETWEEN :i AND :f"), {"i": TG, "f": TG + 999})
        cx.execute(text("DELETE FROM lavadero WHERE id=:l"), {"l": lav})


@pytest.mark.ac("RNF-013-01")
def test_empleados_max_1_5s_con_50_usuarios_concurrentes_y_1000_reservas(carga, loop):
    lav, uid = carga
    eng = crear_engine(cargar_config())
    try:
        api = componer_identidad(sessionmaker(eng, expire_on_commit=False))
        ctx = Contexto(uid, lav, Rol.ADMINISTRADOR)
        base = [api.vincular_empleado(VincularEmpleadoCmd(TG + 500 + i, f"Base{i:02d}"), ctx)
                for i in range(EMPLEADOS_INICIALES)]
        for i in range(5):  # empleados que nunca se desactivan: verifican el acceso bajo carga
            api.vincular_empleado(VincularEmpleadoCmd(TG + 900 + i, f"Fijo{i}"), ctx)
        (conv,) = crear_handlers_empleados(api)
        entrada = next(h for h in conv.entry_points if h.pattern.match(teclados.CB_EMP_LISTA))

        def listar_por_telegram(pagina: int) -> None:
            msg = SimpleNamespace(text=None, reply_text=AsyncMock())
            q = SimpleNamespace(answer=AsyncMock(), data=teclados.CB_EMP_LISTA)
            upd = SimpleNamespace(effective_user=SimpleNamespace(id=TG), effective_message=msg, callback_query=q)
            ctx_tg = SimpleNamespace(args=[], user_data={comun.LAVADERO_ACTIVO: str(lav)})
            asyncio.run_coroutine_threadsafe(entrada.callback(upd, ctx_tg), loop).result()
            assert "Empleados (página" in msg.reply_text.call_args.args[0]

        def usuario(i: int) -> list[tuple[str, float]]:
            lat = []
            nuevo = TG + 100 + i
            ops = [
                ("listar_p0", lambda: api.listar_empleados(ctx, 0, 10)),
                ("listar_p2", lambda: api.listar_empleados(ctx, 2, 10)),
                ("listar_telegram", lambda: listar_por_telegram(0)),
                ("vincular", lambda: api.vincular_empleado(VincularEmpleadoCmd(nuevo, f"N{i:02d}"), ctx)),
                ("acceso_empleado", lambda: api.resolver_contexto(TG + 900 + (i % 5), lav)),
                ("desactivar", lambda: api.desactivar_empleado(
                    DesactivarEmpleadoCmd(base[i % EMPLEADOS_INICIALES].empleado.usuario_id), ctx)),
            ]
            for nombre, fn in ops:
                t0 = time.perf_counter()
                fn()
                lat.append((nombre, time.perf_counter() - t0))
            return lat

        with ThreadPoolExecutor(USUARIOS) as ex:
            todos = [m for lista in ex.map(usuario, range(USUARIOS)) for m in lista]
    finally:
        eng.dispose()
    assert len(todos) == USUARIOS * 6
    peor = max(todos, key=lambda x: x[1])
    print(f"RNF-013-01 peor operacion: {peor[0]} {peor[1]:.3f}s de {len(todos)} operaciones")
    assert peor[1] <= LIMITE_S, f"{peor[0]} tardo {peor[1]:.3f}s (> {LIMITE_S}s)"
    with eng.connect() as cx:  # tras dispose el engine reabre; el estado final es coherente
        total = cx.execute(text("SELECT count(*) FROM membresia WHERE lavadero_id=:l AND rol='empleado'"),
                           {"l": lav}).scalar_one()
    assert total == EMPLEADOS_INICIALES + 5 + USUARIOS
