"""SPEC-015 contra PostgreSQL real (adaptadores SQL, unicidad, concurrencia del registro)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from src.bootstrap.container import componer_identidad
from src.modules.identidad_acceso.application import EstadoInicio, IniciarBotCmd, RegistrarClienteCmd
from src.modules.identidad_acceso.domain.modelo import (
    EnlaceInvalido,
    MembresiaDesactivada,
    SinPerfilEnLavadero,
)
from src.shared.contexto import Contexto, Rol

TG_BASE = 910_000_000 + (uuid4().int % 1_000_000) * 10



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
    with pytest.raises(MembresiaDesactivada):
        api.autorizacion.exigir(ctx, Rol.CLIENTE)


def _membresias(eng, usuario_id, lavaderos_activos):
    with eng.begin() as cx:
        for lav, activo in lavaderos_activos:
            cx.execute(
                text("INSERT INTO membresia (usuario_id, lavadero_id, rol, activo) VALUES (:u,:l,'cliente',:a)"),
                {"u": usuario_id, "l": lav, "a": activo},
            )


@pytest.mark.ac("AC-015-04")
@pytest.mark.ac("AC-015-05")
def test_listar_activas_sql(mundo):
    from src.modules.identidad_acceso.infrastructure.sql import MembresiaSql

    _api, a, b, eng = mundo
    sm = sessionmaker(eng, expire_on_commit=False)

    def listar(uid):
        with sm() as s:
            return MembresiaSql(s).listar_activas(uid)

    def usuario(i):
        with eng.begin() as cx:
            return cx.execute(
                text("INSERT INTO usuario (telegram_id, nombre) VALUES (:t,'U') RETURNING id"), {"t": TG_BASE + i}
            ).scalar_one()

    u_ninguna, u_una, u_varias, u_inactivas = (usuario(i) for i in (4, 5, 6, 7))
    _membresias(eng, u_una, [(a, True)])
    _membresias(eng, u_varias, [(a, True), (b, True)])
    _membresias(eng, u_inactivas, [(a, False), (b, False)])
    assert listar(u_ninguna) == []
    assert [m.lavadero_id for m in listar(u_una)] == [a]
    assert {m.lavadero_id for m in listar(u_varias)} == {a, b}
    assert listar(u_inactivas) == []
    _membresias_mixta = usuario(8)
    _membresias(eng, _membresias_mixta, [(a, False), (b, True)])
    assert [m.lavadero_id for m in listar(_membresias_mixta)] == [b]
