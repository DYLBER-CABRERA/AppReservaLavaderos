"""E2E SPEC-015: handlers de Telegram (Update falso) + casos de uso reales + PostgreSQL real.

Se omiten rapido si PostgreSQL no responde (fixture `engine`).
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker
from telegram.ext import ConversationHandler

from src.bootstrap.container import componer_identidad
from src.interfaces.telegram import errores, mensajes
from src.interfaces.telegram.handlers.comun import NOMBRE, crear_handlers
from src.modules.identidad_acceso.application import RegistrarClienteCmd
from src.modules.identidad_acceso.domain.modelo import SinPerfilEnLavadero
from src.shared.contexto import Contexto, Rol
from src.shared.errores import ErrorDominio

TG = 920_000_000 + (uuid4().int % 1_000_000) * 10


@pytest.fixture
def mundo(engine):
    with engine.begin() as cx:
        a = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('A-e2e') RETURNING id")).scalar_one()
        b = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('B-e2e') RETURNING id")).scalar_one()
    api = componer_identidad(sessionmaker(engine, expire_on_commit=False))
    conv, _miid, _prox = crear_handlers(api)
    h = SimpleNamespace(start=conv.entry_points[0].callback, nombre=conv.states[NOMBRE][0].callback)
    yield api, h, a, b, engine
    with engine.begin() as cx:
        cx.execute(text("DELETE FROM membresia WHERE lavadero_id IN (:a,:b)"), {"a": a, "b": b})
        cx.execute(text("DELETE FROM usuario WHERE telegram_id BETWEEN :i AND :f"), {"i": TG, "f": TG + 9})
        cx.execute(text("DELETE FROM lavadero WHERE id IN (:a,:b)"), {"a": a, "b": b})


def mk(tid: int, texto: str | None = None, args: list[str] | None = None, data: dict | None = None):
    msg = SimpleNamespace(text=texto, reply_text=AsyncMock())
    upd = SimpleNamespace(effective_user=SimpleNamespace(id=tid), effective_message=msg, callback_query=None)
    ctx = SimpleNamespace(args=args or [], user_data=data if data is not None else {})
    return upd, ctx, msg


def dicho(msg) -> str:
    return msg.reply_text.call_args.args[0]


def n(eng, sql: str, **p) -> int:
    with eng.connect() as cx:
        return cx.execute(text(sql), p).scalar_one()


@pytest.mark.ac("AC-015-02")
@pytest.mark.ac("AC-015-05")
@pytest.mark.parametrize("modo", ["no_uuid", "uuid_inexistente", "sin_payload_sin_perfil"])
def test_e2e_enlace_sin_lavadero_valido_pide_enlace_correcto_y_no_crea_nada(mundo, modo):
    _api, h, _a, _b, eng = mundo
    tid = TG + 1
    args = {"no_uuid": ["abc"], "uuid_inexistente": [str(uuid4())], "sin_payload_sin_perfil": []}[modo]
    upd, ctx, msg = mk(tid, args=args)
    assert asyncio.run(h.start(upd, ctx)) == ConversationHandler.END
    assert dicho(msg) == errores.ENLACE_INVALIDO and "enlace del lavadero" in dicho(msg)
    assert ctx.user_data == {}  # no queda registro pendiente
    assert n(eng, "SELECT count(*) FROM usuario WHERE telegram_id=:t", t=tid) == 0


@pytest.mark.ac("AC-015-02")
def test_e2e_enlace_invalido_no_permite_registrar_por_nombre(mundo):
    """Tras un enlace invalido, enviar un nombre no registra a nadie."""
    _api, h, _a, _b, eng = mundo
    tid = TG + 2
    upd, ctx, _ = mk(tid, args=["abc"])
    asyncio.run(h.start(upd, ctx))
    upd2, _, msg2 = mk(tid, texto="Ana")
    assert asyncio.run(h.nombre(upd2, ctx)) == ConversationHandler.END
    assert dicho(msg2) == mensajes.SIN_ENLACE
    assert n(eng, "SELECT count(*) FROM usuario WHERE telegram_id=:t", t=tid) == 0


@pytest.mark.ac("AC-015-04")
def test_e2e_sin_perfil_backend_rechaza_y_mensaje_indica_enlace(mundo):
    api, _h, a, b, _eng = mundo
    tid = TG + 3
    # Sin usuario alguno: el backend rechaza al intentar operar.
    with pytest.raises(SinPerfilEnLavadero) as e:
        api.resolver_contexto(tid, a)
    assert e.value.lavadero_id == a
    assert errores.mensaje_de_error(e.value) == errores.SIN_PERFIL
    assert "enlace del lavadero" in errores.mensaje_de_error(e.value)
    # Con perfil en A, tampoco opera en B (ni con un Contexto fabricado).
    p = api.registrar_cliente(RegistrarClienteCmd(tid, a, "Ana"))
    api.autorizacion.exigir(api.resolver_contexto(tid, a), Rol.CLIENTE)
    with pytest.raises(ErrorDominio) as e2:
        api.autorizacion.exigir(Contexto(p.usuario_id, b, Rol.CLIENTE), Rol.CLIENTE)
    assert errores.mensaje_de_error(e2.value) == errores.SIN_PERFIL


@pytest.mark.ac("AC-015-04")
def test_e2e_cliente_no_asciende_a_empleado_ni_admin(mundo):
    """Rol insuficiente: el backend rechaza aunque el ctx afirme otro rol."""
    api, _h, a, _b, _eng = mundo
    p = api.registrar_cliente(RegistrarClienteCmd(TG + 4, a, "Ana"))
    with pytest.raises(ErrorDominio):
        api.autorizacion.exigir(Contexto(p.usuario_id, a, Rol.ADMINISTRADOR), Rol.ADMINISTRADOR)
    with pytest.raises(ErrorDominio):
        api.autorizacion.exigir(Contexto(p.usuario_id, a, Rol.CLIENTE), Rol.ADMINISTRADOR)


@pytest.mark.ac("AC-015-01")
@pytest.mark.ac("AC-015-03")
@pytest.mark.ac("AC-015-05")
def test_e2e_registro_completo_y_reinicio_no_duplica(mundo):
    _api, h, a, _b, eng = mundo
    tid = TG + 5
    upd, ctx, msg = mk(tid, args=[str(a)])
    assert asyncio.run(h.start(upd, ctx)) == NOMBRE
    assert dicho(msg) == mensajes.PEDIR_NOMBRE
    upd2, _, msg2 = mk(tid, texto="  Ana   Maria ")
    assert asyncio.run(h.nombre(upd2, ctx)) == ConversationHandler.END
    assert "Quedaste registrado" in dicho(msg2)
    assert n(eng, "SELECT count(*) FROM usuario WHERE telegram_id=:t AND nombre='Ana Maria'", t=tid) == 1
    # Reinicio con el enlace y sin enlace: reconoce, menu, sin duplicar.
    for args in ([str(a)], []):
        u3, c3, m3 = mk(tid, args=args)
        assert asyncio.run(h.start(u3, c3)) == ConversationHandler.END
        assert "Quedaste registrado" not in dicho(m3) and "Ana Maria" in dicho(m3)
    assert n(eng, "SELECT count(*) FROM membresia WHERE lavadero_id=:l", l=a) == 1


@pytest.mark.ac("AC-015-04")
def test_otro_lavadero_usuario_de_a_no_ve_ni_modifica_b(mundo):
    """P0-07: un usuario de A no obtiene contexto, rol ni recursos de B."""
    api, h, a, b, eng = mundo
    tid = TG + 6
    pa = api.registrar_cliente(RegistrarClienteCmd(tid, a, "Ana"))
    ctx_a = api.resolver_contexto(tid, a)
    assert ctx_a.lavadero_id == a
    # No ve B: no hay contexto, ni siquiera forzando el lavadero.
    with pytest.raises(SinPerfilEnLavadero):
        api.resolver_contexto(tid, b)
    # Un recurso de B es "no encontrado" para el contexto de A.
    with pytest.raises(ErrorDominio) as e:
        api.autorizacion.exigir_recurso(ctx_a, b)
    assert e.value.codigo == "no_encontrado"
    api.autorizacion.exigir_recurso(ctx_a, a)
    # El enlace de B no lo reconoce como miembro de B (perfil nuevo, DEC-018).
    upd, ctx, _ = mk(tid, args=[str(b)])
    assert asyncio.run(h.start(upd, ctx)) == NOMBRE
    # Registrarse en B no altera su perfil en A: membresias separadas.
    upd2, _, _ = mk(tid, texto="Otro Nombre")
    asyncio.run(h.nombre(upd2, ctx))
    assert n(eng, "SELECT count(*) FROM membresia WHERE usuario_id=:u", u=pa.usuario_id) == 2
    assert n(eng, "SELECT count(*) FROM membresia WHERE usuario_id=:u AND lavadero_id=:l AND rol='cliente'",
             u=pa.usuario_id, l=a) == 1
    assert api.resolver_contexto(tid, b).lavadero_id == b
    # Un usuario que solo existe en B no opera en A.
    tid_b = TG + 7
    api.registrar_cliente(RegistrarClienteCmd(tid_b, b, "Beto"))
    with pytest.raises(SinPerfilEnLavadero):
        api.resolver_contexto(tid_b, a)
