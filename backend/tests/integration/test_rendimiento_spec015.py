"""RNF-015-01: identificacion y acceso responden en <= 1 s con la carga de referencia RNF-05
(50 usuarios concurrentes en el lavadero y 1 000 reservas en la base de datos)."""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from src.bootstrap.config import cargar_config
from src.bootstrap.container import componer_identidad, crear_engine
from src.modules.identidad_acceso.application import EstadoInicio, IniciarBotCmd, RegistrarClienteCmd
from src.shared.contexto import Rol

USUARIOS = 50
RESERVAS = 1000
LIMITE_S = 1.0
TG = 930_000_000 + (uuid4().int % 1_000_000) * 100


@pytest.fixture
def carga(engine):
    with engine.begin() as cx:
        lav = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('Perf') RETURNING id")).scalar_one()
        uid = cx.execute(
            text("INSERT INTO usuario (telegram_id, nombre) VALUES (:t,'Base') RETURNING id"), {"t": TG + 99}
        ).scalar_one()
        mem = cx.execute(
            text("INSERT INTO membresia (usuario_id, lavadero_id, rol) VALUES (:u,:l,'cliente') RETURNING id"),
            {"u": uid, "l": lav},
        ).scalar_one()
        srv = cx.execute(
            text("INSERT INTO servicio (lavadero_id, nombre, duracion_min) VALUES (:l,'S',30) RETURNING id"),
            {"l": lav},
        ).scalar_one()
        tip = cx.execute(
            text("INSERT INTO tipo_vehiculo (lavadero_id, nombre) VALUES (:l,'T') RETURNING id"), {"l": lav}
        ).scalar_one()
        cx.execute(
            text(
                "INSERT INTO reserva (lavadero_id, cliente_membresia_id, servicio_id, tipo_vehiculo_id,"
                " inicio, fin, franjas, precio, estado, clave_idempotencia)"
                " SELECT :l,:m,:s,:t, now() + (g * interval '30 minutes'),"
                " now() + (g * interval '30 minutes') + interval '30 minutes', 1, 10000, 'confirmada',"
                " 'perf-' || g FROM generate_series(1, :n) g"
            ),
            {"l": lav, "m": mem, "s": srv, "t": tip, "n": RESERVAS},
        )
    yield lav
    with engine.begin() as cx:
        cx.execute(text("DELETE FROM reserva WHERE lavadero_id=:l"), {"l": lav})
        cx.execute(text("DELETE FROM servicio WHERE lavadero_id=:l"), {"l": lav})
        cx.execute(text("DELETE FROM tipo_vehiculo WHERE lavadero_id=:l"), {"l": lav})
        cx.execute(text("DELETE FROM membresia WHERE lavadero_id=:l"), {"l": lav})
        cx.execute(text("DELETE FROM usuario WHERE telegram_id BETWEEN :i AND :f"), {"i": TG, "f": TG + 99})
        cx.execute(text("DELETE FROM lavadero WHERE id=:l"), {"l": lav})


@pytest.mark.ac("RNF-015-01")
def test_identificacion_y_acceso_max_1s_con_50_usuarios_y_1000_reservas(carga):
    lav = carga
    eng = crear_engine(cargar_config())  # engine de produccion (misma configuracion de pool)
    try:
        api = componer_identidad(sessionmaker(eng, expire_on_commit=False))

        def usuario(i: int) -> list[tuple[str, float]]:
            tid, lat = TG + i, []

            def medir(nombre, fn):
                t0 = time.perf_counter()
                r = fn()
                lat.append((nombre, time.perf_counter() - t0))
                return r

            nuevo = medir("iniciar_nuevo", lambda: api.iniciar_bot(IniciarBotCmd(tid, str(lav))))
            assert nuevo.estado is EstadoInicio.REQUIERE_NOMBRE
            assert medir("registrar", lambda: api.registrar_cliente(RegistrarClienteCmd(tid, lav, "Ana"))).creado
            rec = medir("iniciar_reconocido", lambda: api.iniciar_bot(IniciarBotCmd(tid, str(lav))))
            assert rec.estado is EstadoInicio.RECONOCIDO
            ctx = medir("resolver_contexto", lambda: api.resolver_contexto(tid, lav))
            medir("exigir", lambda: api.autorizacion.exigir(ctx, Rol.CLIENTE))
            return lat

        with ThreadPoolExecutor(USUARIOS) as ex:
            todos = [m for lista in ex.map(usuario, range(USUARIOS)) for m in lista]
    finally:
        eng.dispose()
    peor = max(todos, key=lambda x: x[1])
    assert len(todos) == USUARIOS * 5
    assert peor[1] <= LIMITE_S, f"{peor[0]} tardo {peor[1]:.3f}s (> {LIMITE_S}s)"


# ---------------------------------------------------------------- QA SPEC-009: cache de ExisteLavadero (P09-07)

def _carrera_de_usuarios(eng, lav, api, desplazamiento: int) -> list[tuple[str, float]]:
    def usuario(i: int) -> list[tuple[str, float]]:
        tid, lat = TG + desplazamiento + i, []

        def medir(nombre, fn):
            t0 = time.perf_counter()
            r = fn()
            lat.append((nombre, time.perf_counter() - t0))
            return r

        assert medir("iniciar_nuevo", lambda: api.iniciar_bot(IniciarBotCmd(tid, str(lav)))).estado is (
            EstadoInicio.REQUIERE_NOMBRE
        )
        assert medir("registrar", lambda: api.registrar_cliente(RegistrarClienteCmd(tid, lav, "Ana"))).creado
        assert medir("iniciar_reconocido", lambda: api.iniciar_bot(IniciarBotCmd(tid, str(lav)))).estado is (
            EstadoInicio.RECONOCIDO
        )
        return lat

    with ThreadPoolExecutor(USUARIOS) as ex:
        return [m for lista in ex.map(usuario, range(USUARIOS)) for m in lista]


@pytest.mark.ac("RNF-015-01")
def test_start_con_cache_caliente_y_pool_de_produccion_max_1s(carga):
    """Cache de ExisteLavadero ya poblada (estado normal del bot): /start sigue <= 1 s con 50 hilos."""
    from src.bootstrap.container import componer_lectura_configuracion

    lav = carga
    eng = crear_engine(cargar_config())
    try:
        sf = sessionmaker(eng, expire_on_commit=False)
        lectura = componer_lectura_configuracion(sf)
        assert lectura.existe_lavadero(lav) is True  # calienta
        api = componer_identidad(sf, lectura)
        todos = _carrera_de_usuarios(eng, lav, api, 10)
    finally:
        eng.dispose()
    peor = max(todos, key=lambda x: x[1])
    assert peor[1] <= LIMITE_S, f"{peor[0]} tardo {peor[1]:.3f}s"


@pytest.mark.ac("RNF-015-01")
def test_primer_start_con_cache_fria_es_correcto_y_dentro_del_limite(carga):
    """Cache fria: los 50 primeros /start simultaneos consultan la base; todos correctos, <= 1 s."""
    from src.bootstrap.container import componer_lectura_configuracion

    lav = carga
    eng = crear_engine(cargar_config())
    try:
        sf = sessionmaker(eng, expire_on_commit=False)
        lectura = componer_lectura_configuracion(sf)
        assert lav not in lectura.existe_lavadero._conocidos  # fria de verdad
        api = componer_identidad(sf, lectura)
        todos = _carrera_de_usuarios(eng, lav, api, 20)
        assert lav in lectura.existe_lavadero._conocidos  # se pobló tras el primer exito
    finally:
        eng.dispose()
    assert len(todos) == USUARIOS * 3
    peor = max(todos, key=lambda x: x[1])
    assert peor[1] <= LIMITE_S, f"{peor[0]} tardo {peor[1]:.3f}s"
