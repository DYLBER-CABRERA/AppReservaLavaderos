"""Modo demo contra PostgreSQL real: solo cambia la membresia propia (fuera de SPEC)."""
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from src.bootstrap.config import cargar_config
from src.modules.identidad_acceso.application.demo import CambiarRolDemo
from src.modules.identidad_acceso.infrastructure.demo_sql import MembresiaDemoSql


@pytest.fixture
def engine():
    eng = create_engine(cargar_config().database_url)
    try:
        eng.connect().close()
    except OperationalError:
        pytest.skip("PostgreSQL no disponible")
    return eng


def test_cambio_solo_propio(engine):
    with engine.begin() as cx:
        demo = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('demo') RETURNING id")).scalar_one()
        otro = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('otro') RETURNING id")).scalar_one()
        u1 = cx.execute(text("INSERT INTO usuario (telegram_id, nombre) VALUES (900000101,'a') RETURNING id")).scalar_one()
        u2 = cx.execute(text("INSERT INTO usuario (telegram_id, nombre) VALUES (900000102,'b') RETURNING id")).scalar_one()
        for u, lav in ((u1, demo), (u2, demo), (u1, otro)):
            cx.execute(
                text("INSERT INTO membresia (usuario_id, lavadero_id, rol) VALUES (:u,:l,'cliente')"),
                {"u": u, "l": lav},
            )
    try:
        uc = CambiarRolDemo(MembresiaDemoSql(sessionmaker(engine)), True, demo)
        uc(900000101, "empleado")
        with engine.connect() as cx:
            def rol(u, lav):
                return cx.execute(
                    text("SELECT rol FROM membresia WHERE usuario_id=:u AND lavadero_id=:l"), {"u": u, "l": lav}
                ).scalar_one()
            assert rol(u1, demo) == "empleado"
            assert rol(u2, demo) == "cliente"
            assert rol(u1, otro) == "cliente"
            n = cx.execute(text("SELECT count(*) FROM membresia WHERE usuario_id=:u"), {"u": u1}).scalar_one()
            assert n == 2  # DEC-018: no se crea otra membresia
    finally:
        with engine.begin() as cx:
            cx.execute(text("DELETE FROM membresia WHERE lavadero_id IN (:a,:b)"), {"a": demo, "b": otro})
            cx.execute(text("DELETE FROM usuario WHERE id IN (:a,:b)"), {"a": u1, "b": u2})
            cx.execute(text("DELETE FROM lavadero WHERE id IN (:a,:b)"), {"a": demo, "b": otro})
