"""Fase 0: unicidades del esquema (BR-24, BR-10, DEC-018) y seed. Requiere PostgreSQL migrado."""
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, OperationalError

from src.bootstrap.config import cargar_config

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from seed_lavadero import sembrar  # noqa: E402


@pytest.fixture
def engine():
    eng = create_engine(cargar_config().database_url)
    try:
        eng.connect().close()
    except OperationalError:
        pytest.skip("PostgreSQL no disponible")
    return eng


def _uno(cx, sql, **p):
    return cx.execute(text(sql), p).scalar_one()


def test_seed_crea_lavadero_y_admin(engine):
    lav, usr = sembrar(engine, 900000001, "Lavadero Test", "Admin Test", "America/Bogota")
    try:
        with engine.connect() as cx:
            rol = _uno(cx, "SELECT rol FROM membresia WHERE usuario_id=:u AND lavadero_id=:l", u=usr, l=lav)
            assert rol == "administrador"
            assert _uno(cx, "SELECT puestos FROM lavadero WHERE id=:l", l=lav) == 1
    finally:
        with engine.begin() as cx:
            cx.execute(text("DELETE FROM membresia WHERE lavadero_id=:l"), {"l": lav})
            cx.execute(text("DELETE FROM usuario WHERE id=:u"), {"u": usr})
            cx.execute(text("DELETE FROM lavadero WHERE id=:l"), {"l": lav})


def test_unicidades(engine):
    with engine.connect() as cx:
        tx = cx.begin()
        try:
            lav = _uno(cx, "INSERT INTO lavadero (nombre) VALUES ('t') RETURNING id")
            usr = _uno(cx, "INSERT INTO usuario (telegram_id, nombre) VALUES (900000002,'u') RETURNING id")
            mem = _uno(cx, "INSERT INTO membresia (usuario_id,lavadero_id,rol) VALUES (:u,:l,'cliente') RETURNING id", u=usr, l=lav)
            srv = _uno(cx, "INSERT INTO servicio (lavadero_id,nombre,duracion_min) VALUES (:l,'s',30) RETURNING id", l=lav)
            tip = _uno(cx, "INSERT INTO tipo_vehiculo (lavadero_id,nombre) VALUES (:l,'t') RETURNING id", l=lav)

            def falla(sql, **p):
                sp = cx.begin_nested()
                with pytest.raises(IntegrityError):
                    cx.execute(text(sql), p)
                sp.rollback()

            falla("INSERT INTO membresia (usuario_id,lavadero_id,rol) VALUES (:u,:l,'empleado')", u=usr, l=lav)
            cx.execute(text("INSERT INTO tarifa (lavadero_id,servicio_id,tipo_vehiculo_id,precio) VALUES (:l,:s,:t,10)"), dict(l=lav, s=srv, t=tip))
            falla("INSERT INTO tarifa (lavadero_id,servicio_id,tipo_vehiculo_id,precio) VALUES (:l,:s,:t,20)", l=lav, s=srv, t=tip)
            falla("INSERT INTO tarifa (lavadero_id,servicio_id,tipo_vehiculo_id,precio) VALUES (:l,:s,:t,0)", l=lav, s=srv, t=tip)
            ins = (
                "INSERT INTO reserva (lavadero_id,cliente_membresia_id,servicio_id,tipo_vehiculo_id,inicio,fin,franjas,precio,clave_idempotencia) "
                "VALUES (:l,:m,:s,:t,now(),now()+interval '30 min',1,10,'k1')"
            )
            cx.execute(text(ins), dict(l=lav, m=mem, s=srv, t=tip))
            falla(ins, l=lav, m=mem, s=srv, t=tip)
            falla("UPDATE lavadero SET puestos=0 WHERE id=:l", l=lav)
        finally:
            tx.rollback()
