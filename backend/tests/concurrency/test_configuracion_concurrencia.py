"""SPEC-009: escrituras concurrentes de configuracion (PostgreSQL real, FOR UPDATE sobre el lavadero)."""
from __future__ import annotations

import threading
from datetime import time
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from src.bootstrap.container import componer_configuracion, componer_identidad, componer_lectura_configuracion
from src.modules.configuracion.application import (
    ConfigurarHorarioCmd,
    ConfigurarReglasCmd,
    DiaHorarioDto,
    TramoDto,
)
from src.shared.contexto import Contexto, Rol

TG = 960_000_000 + (uuid4().int % 1_000_000) * 10
N = 12


@pytest.fixture
def mundo(engine):
    with engine.begin() as cx:
        a = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('Conc') RETURNING id")).scalar_one()
        u = cx.execute(text("INSERT INTO usuario (telegram_id, nombre) VALUES (:t,'adm') RETURNING id"),
                       {"t": TG}).scalar_one()
        cx.execute(text("INSERT INTO membresia (usuario_id, lavadero_id, rol) VALUES (:u,:l,'administrador')"),
                   {"u": u, "l": a})
    sf = sessionmaker(engine, expire_on_commit=False)
    lectura = componer_lectura_configuracion(sf)
    api = componer_configuracion(sf, componer_identidad(sf, lectura), lectura)
    yield api, Contexto(u, a, Rol.ADMINISTRADOR), a, engine
    with engine.begin() as cx:
        cx.execute(text("DELETE FROM horario_atencion WHERE lavadero_id=:a"), {"a": a})
        cx.execute(text("DELETE FROM membresia WHERE lavadero_id=:a"), {"a": a})
        cx.execute(text("DELETE FROM usuario WHERE telegram_id=:t"), {"t": TG})
        cx.execute(text("DELETE FROM lavadero WHERE id=:a"), {"a": a})


@pytest.mark.concurrency
@pytest.mark.ac("AC-009-01")
def test_horarios_concurrentes_el_resultado_es_uno_completo_sin_mezcla(mundo):
    """N administradores reemplazan la semana a la vez: queda exactamente la semana de uno de ellos."""
    api, ctx, a, eng = mundo
    semanas = [tuple(DiaHorarioDto(d, (TramoDto(time(6 + i % 8), time(20)),)) for d in range(i % 6 + 1))
               for i in range(N)]
    errores: list[Exception] = []
    barrera = threading.Barrier(N)

    def w(s):
        try:
            barrera.wait()
            api.configurar_horario(ConfigurarHorarioCmd(s), ctx)
        except Exception as exc:  # noqa: BLE001
            errores.append(exc)

    ts = [threading.Thread(target=w, args=(s,)) for s in semanas]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert errores == []
    with eng.connect() as cx:
        filas = sorted((r.dia_semana, r.apertura, r.cierre) for r in cx.execute(
            text("SELECT dia_semana, apertura, cierre FROM horario_atencion WHERE lavadero_id=:l"), {"l": a}))
    esperadas = [sorted((d.dia_semana, t.apertura, t.cierre) for d in s for t in d.tramos) for s in semanas]
    assert filas in esperadas, "mezcla de dos semanas o duplicados"


@pytest.mark.concurrency
@pytest.mark.ac("AC-009-03")
def test_reglas_concurrentes_quedan_consistentes(mundo):
    api, ctx, a, eng = mundo
    cmds = [ConfigurarReglasCmd(2 + i, 30 + i, 2 + i, 24 + i, 1 + i) for i in range(N)]
    errores: list[Exception] = []
    barrera = threading.Barrier(N)

    def w(c):
        try:
            barrera.wait()
            api.configurar_reglas(c, ctx)
        except Exception as exc:  # noqa: BLE001
            errores.append(exc)

    ts = [threading.Thread(target=w, args=(c,)) for c in cmds]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert errores == []
    with eng.connect() as cx:
        fila = tuple(cx.execute(text(
            "SELECT min_anticipacion_horas, max_anticipacion_dias, limite_cambio_horas, aviso_1_horas,"
            " aviso_2_horas FROM lavadero WHERE id=:l"), {"l": a}).one())
    assert fila in [(c.min_anticipacion_horas, c.max_anticipacion_dias, c.limite_cambio_horas, c.aviso_1_horas,
                     c.aviso_2_horas) for c in cmds]
