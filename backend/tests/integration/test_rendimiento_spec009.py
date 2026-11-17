"""RNF-009-01: la configuracion responde en <= 1.5 s con la carga de referencia RNF-05
(50 usuarios concurrentes y 1 000 reservas en la base), usando el engine/pool de produccion."""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import time as hora
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from src.bootstrap.config import cargar_config
from src.bootstrap.container import (
    componer_configuracion,
    componer_identidad,
    componer_lectura_configuracion,
    crear_engine,
)
from src.modules.configuracion.application import (
    ActualizarDatosCmd,
    ConfigurarHorarioCmd,
    ConfigurarReglasCmd,
    DiaHorarioDto,
    TramoDto,
)
from src.shared.contexto import Contexto, Rol

USUARIOS = 50
ADMINS_ESTRES = 10  # perfil de estres: 10 administradores escribiendo simultaneamente
ADMINS_ESCRIBIENDO = 5  # carga realista: pocos administradores editan; el resto consulta
RESERVAS = 1000
LIMITE_S = 1.5
TG = 970_000_000 + (uuid4().int % 1_000_000) * 100


@pytest.fixture
def carga(engine):
    with engine.begin() as cx:
        lav = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('Perf009') RETURNING id")).scalar_one()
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
            " now() + (g * interval '30 minutes') + interval '30 minutes', 1, 10000, 'confirmada', 'p9-' || g"
            " FROM generate_series(1, :n) g"), {"l": lav, "m": mem, "s": srv, "t": tip, "n": RESERVAS})
    yield lav, uid
    with engine.begin() as cx:
        for t in ("reserva", "servicio", "tipo_vehiculo", "horario_atencion"):
            cx.execute(text(f"DELETE FROM {t} WHERE lavadero_id=:l"), {"l": lav})
        cx.execute(text("DELETE FROM membresia WHERE lavadero_id=:l"), {"l": lav})
        cx.execute(text("DELETE FROM usuario WHERE telegram_id=:t"), {"t": TG})
        cx.execute(text("DELETE FROM lavadero WHERE id=:l"), {"l": lav})


@pytest.mark.ac("RNF-009-01")
def test_configuracion_max_1_5s_con_50_usuarios_concurrentes_y_1000_reservas(carga):
    _medir(carga, ADMINS_ESCRIBIENDO)


@pytest.mark.ac("RNF-009-01")
def test_estres_10_administradores_escribiendo_a_la_vez(carga):
    """Estres: 50 usuarios concurrentes, 10 de ellos administradores escribiendo a la vez sobre el mismo
    lavadero (decision del estudiante, PQ09-01/P13-16). Las escrituras se serializan con FOR UPDATE (ADR-002):
    el limite de escritores concurrentes por lavadero es una propiedad del diseno. Mismo umbral (1.5 s)."""
    _medir(carga, ADMINS_ESTRES)


def _medir(carga, admins: int) -> None:
    lav, uid = carga
    eng = crear_engine(cargar_config())
    try:
        sf = sessionmaker(eng, expire_on_commit=False)
        lectura = componer_lectura_configuracion(sf)
        api = componer_configuracion(sf, componer_identidad(sf, lectura), lectura)
        ctx = Contexto(uid, lav, Rol.ADMINISTRADOR)
        semana = ConfigurarHorarioCmd(tuple(DiaHorarioDto(d, (TramoDto(hora(8), hora(12)), TramoDto(hora(14), hora(18))))
                                            for d in range(7)))

        def usuario(i: int) -> list[tuple[str, float]]:
            lat = []
            ops = [
                ("ver", lambda: api.ver_configuracion(ctx)),
                ("lectura_api", lambda: api.lectura.consultar(lav)),
            ]
            if i < admins:
                ops += [
                    ("horario", lambda: api.configurar_horario(semana, ctx)),
                    ("reglas", lambda: api.configurar_reglas(ConfigurarReglasCmd(2, 30, 2, 24, 1), ctx)),
                    ("datos", lambda: api.actualizar_datos(ActualizarDatosCmd(f"Perf {i}", "America/Bogota"), ctx)),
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
    assert len(todos) == USUARIOS * 2 + admins * 3
    peor = max(todos, key=lambda x: x[1])
    print(f"[RNF-009-01] admins={admins} peor operacion: {peor[0]} {peor[1]:.3f}s")
    assert peor[1] <= LIMITE_S, f"{peor[0]} tardo {peor[1]:.3f}s (> {LIMITE_S}s)"
