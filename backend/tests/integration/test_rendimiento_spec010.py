"""RNF-010-01: la gestion del catalogo de servicios responde en <= 1.5 s con la carga de referencia RNF-05
(50 usuarios concurrentes y 1 000 reservas en la base), con el engine/pool de produccion y un unico
event loop (mismo arnes que SPEC-013; el umbral NO se ajusta)."""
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
from src.bootstrap.container import componer_catalogo, componer_identidad, crear_engine
from src.interfaces.telegram import teclados
from src.interfaces.telegram.handlers import comun
from src.interfaces.telegram.handlers.servicios import crear_handlers_servicios
from src.modules.catalogo.application import CrearServicioCmd, EditarServicioCmd

USUARIOS = 50
RESERVAS = 1000
SERVICIOS_INICIALES = 30
LIMITE_S = 1.5
TG = 990_000_000 + (uuid4().int % 1_000_000) * 1000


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
        lav = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('Perf010') RETURNING id")).scalar_one()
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
            " now() + (g * interval '30 minutes') + interval '30 minutes', 1, 10000, 'confirmada', 'p10-' || g"
            " FROM generate_series(1, :n) g"), {"l": lav, "m": mem, "s": srv, "t": tip, "n": RESERVAS})
    yield lav, uid
    with engine.begin() as cx:
        for t in ("reserva", "servicio", "tipo_vehiculo"):
            cx.execute(text(f"DELETE FROM {t} WHERE lavadero_id=:l"), {"l": lav})
        cx.execute(text("DELETE FROM membresia WHERE lavadero_id=:l"), {"l": lav})
        cx.execute(text("DELETE FROM usuario WHERE telegram_id BETWEEN :i AND :f"), {"i": TG, "f": TG + 999})
        cx.execute(text("DELETE FROM lavadero WHERE id=:l"), {"l": lav})


@pytest.mark.ac("RNF-010-01")
def test_catalogo_max_1_5s_con_50_usuarios_concurrentes_y_1000_reservas(carga, loop):
    lav, _uid = carga
    eng = crear_engine(cargar_config())
    try:
        sf = sessionmaker(eng, expire_on_commit=False)
        ident = componer_identidad(sf)
        api = componer_catalogo(sf, ident)
        ctx = ident.resolver_contexto(TG, lav)
        base = [api.crear_servicio(CrearServicioCmd(f"Base{i:02d}", 30 + i, "d"), ctx)
                for i in range(SERVICIOS_INICIALES)]
        (conv,) = crear_handlers_servicios(ident, api)

        def por_telegram(cb: str, esperado: str) -> None:
            h = next(x for x in conv.entry_points if x.pattern.match(cb))
            msg = SimpleNamespace(text=None, reply_text=AsyncMock())
            q = SimpleNamespace(answer=AsyncMock(), data=cb)
            upd = SimpleNamespace(effective_user=SimpleNamespace(id=TG), effective_message=msg, callback_query=q)
            ctx_tg = SimpleNamespace(args=[], user_data={comun.LAVADERO_ACTIVO: str(lav)})
            asyncio.run_coroutine_threadsafe(h.callback(upd, ctx_tg), loop).result()
            assert esperado in msg.reply_text.call_args.args[0]

        def usuario(i: int) -> list[tuple[str, float]]:
            lat = []
            objetivo = base[i % SERVICIOS_INICIALES]
            ops = [
                ("listar_p0", lambda: api.listar_servicios(ctx, 0, 10)),
                ("listar_p2", lambda: api.listar_servicios(ctx, 2, 10)),
                ("listar_telegram", lambda: por_telegram(teclados.CB_SRV_LISTA, "Servicios (pagina")),
                ("detalle_telegram", lambda: por_telegram(f"{teclados.CB_SRV_VER}{objetivo.id}", "Servicio:")),
                ("crear", lambda: api.crear_servicio(CrearServicioCmd(f"Nuevo{i:02d}", 20, None), ctx)),
                ("editar", lambda: api.editar_servicio(
                    EditarServicioCmd(objetivo.id, f"Base{i % SERVICIOS_INICIALES:02d}", 30 + i, "e"), ctx)),
                ("desactivar", lambda: api.desactivar_servicio(objetivo.id, ctx)),
                ("lectura_activos", lambda: api.lectura.servicios_activos(lav)),
                ("activar", lambda: api.activar_servicio(objetivo.id, ctx)),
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
    assert len(todos) == USUARIOS * 9
    peor = max(todos, key=lambda x: x[1])
    print(f"RNF-010-01 peor operacion: {peor[0]} {peor[1]:.3f}s de {len(todos)} operaciones")
    assert peor[1] <= LIMITE_S, f"{peor[0]} tardo {peor[1]:.3f}s (> {LIMITE_S}s)"
    with eng.connect() as cx:
        total = cx.execute(text("SELECT count(*) FROM servicio WHERE lavadero_id=:l AND nombre <> 'S'"),
                           {"l": lav}).scalar_one()
        activos = cx.execute(text("SELECT count(*) FROM servicio WHERE lavadero_id=:l AND activo"),
                             {"l": lav}).scalar_one()
        res = cx.execute(text("SELECT count(*) FROM reserva WHERE lavadero_id=:l AND estado='confirmada'"),
                         {"l": lav}).scalar_one()
    assert total == SERVICIOS_INICIALES + USUARIOS
    assert activos == total + 1  # todos reactivados (la ultima escritura de cada usuario es activar) + 'S'
    assert res == RESERVAS  # DEC-016: las reservas no se tocaron
