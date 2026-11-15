"""SPEC-015 contra PostgreSQL real (adaptadores SQL, unicidad, concurrencia del registro)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from src.bootstrap.config import cargar_config
from src.bootstrap.container import componer_identidad
from src.modules.identidad_acceso.application import EstadoInicio, IniciarBotCmd, RegistrarClienteCmd
from src.modules.identidad_acceso.domain.modelo import EnlaceInvalido, SinPerfilEnLavadero
from src.shared.contexto import Contexto, Rol

TG_BASE = 910_000_000 + (uuid4().int % 1_000_000) * 10


@pytest.fixture
def engine():
    eng = create_engine(cargar_config().database_url)
    try:
        eng.connect().close()
    except OperationalError:
        pytest.skip("PostgreSQL no disponible")
    return eng


@pytest.fixture
def mundo(engine):
    with engine.begin() as cx:
        a = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('A') RETURNING id")).scalar_one()
        b = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('B') RETURNING id")).scalar_one()
    api = componer_identidad(sessionmaker(engine, expire_on_commit=False))
    yield api, a, b, engine
    with engine.begin() as cx:
        cx.execute(text("DELETE FROM membresia WHERE lavadero_id IN (:a,:b)"), {"a": a, "b": b})
        cx.execute(text("DELETE FROM usuario WHERE telegram_id BETWEEN :i AND :f"), {"i": TG_BASE, "f": TG_BASE + 9})
        cx.execute(text("DELETE FROM lavadero WHERE id IN (:a,:b)"), {"a": a, "b": b})


def _cuenta(engine, sql, **p):
    with engine.connect() as cx:
        return cx.execute(text(sql), p).scalar_one()


@pytest.mark.ac("AC-015-01")
@pytest.mark.ac("AC-015-03")
def test_flujo_registro_y_reconocimiento(mundo):
    api, a, _b, eng = mundo
    tg = TG_BASE
    assert api.iniciar_bot(IniciarBotCmd(tg, str(a))).estado is EstadoInicio.REQUIERE_NOMBRE
    p = api.registrar_cliente(RegistrarClienteCmd(tg, a, "Ana"))
    assert p.creado and p.rol is Rol.CLIENTE
    assert api.iniciar_bot(IniciarBotCmd(tg, str(a))).estado is EstadoInicio.RECONOCIDO
    assert not api.registrar_cliente(RegistrarClienteCmd(tg, a, "Ana")).creado
    assert _cuenta(eng, "SELECT count(*) FROM membresia WHERE lavadero_id=:l", l=a) == 1


@pytest.mark.ac("AC-015-03")
def test_registros_concurrentes_no_duplican(mundo):
    api, a, _b, eng = mundo
    tg = TG_BASE + 1
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(lambda _: api.registrar_cliente(RegistrarClienteCmd(tg, a, "Ana")), range(8)))
    assert sum(r.creado for r in res) == 1
    assert _cuenta(eng, "SELECT count(*) FROM usuario WHERE telegram_id=:t", t=tg) == 1
    assert _cuenta(eng, "SELECT count(*) FROM membresia WHERE lavadero_id=:l", l=a) == 1


@pytest.mark.ac("AC-015-02")
def test_enlace_invalido_o_lavadero_inexistente(mundo):
    api, *_ = mundo
    with pytest.raises(EnlaceInvalido):
        api.iniciar_bot(IniciarBotCmd(TG_BASE + 2, "no-es-uuid"))
    with pytest.raises(EnlaceInvalido):
        api.iniciar_bot(IniciarBotCmd(TG_BASE + 2, str(uuid4())))


@pytest.mark.ac("AC-015-04")
def test_otro_lavadero_y_desactivado(mundo):
    api, a, b, eng = mundo
    tg = TG_BASE + 3
    p = api.registrar_cliente(RegistrarClienteCmd(tg, a, "Ana"))
    ctx = api.resolver_contexto(tg, a)
    assert ctx == Contexto(p.usuario_id, a, Rol.CLIENTE)
    api.autorizacion.exigir(ctx, Rol.CLIENTE)
    with pytest.raises(SinPerfilEnLavadero) as e:  # usuario de A no opera en B
        api.resolver_contexto(tg, b)
    assert e.value.lavadero_id == b
    with pytest.raises(SinPerfilEnLavadero):
        api.autorizacion.exigir(Contexto(p.usuario_id, b, Rol.CLIENTE), Rol.CLIENTE)
    with eng.begin() as cx:
        cx.execute(text("UPDATE membresia SET activo=false WHERE usuario_id=:u"), {"u": p.usuario_id})
    with pytest.raises(SinPerfilEnLavadero):
        api.autorizacion.exigir(ctx, Rol.CLIENTE)
