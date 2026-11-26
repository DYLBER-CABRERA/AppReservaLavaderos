"""Handlers de SPEC-015 con Update simulado y casos de uso falsos."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.exc import OperationalError
from telegram.ext import ConversationHandler

from src.interfaces.telegram import app as app_tg
from src.interfaces.telegram import errores, mensajes
from src.interfaces.telegram.handlers.comun import NOMBRE, crear_handlers
from src.modules.identidad_acceso.application import (
    EstadoInicio,
    IdentidadApi,
    PerfilDto,
    ResultadoInicio,
)
from src.modules.identidad_acceso.domain.modelo import (
    EnlaceInvalido,
    MembresiaDesactivada,
    SinPerfilEnLavadero,
)
from src.shared.contexto import Rol
from src.shared.errores import ValidacionError

LAV = uuid4()
TID = 777


class Fake:
    """Casos de uso falsos: registran llamadas y devuelven o lanzan lo configurado."""

    def __init__(self) -> None:
        self.inicio: object = ResultadoInicio(EstadoInicio.REQUIERE_NOMBRE, LAV)
        self.registro: object = None
        self.llamadas: list[tuple] = []

    def _res(self, v: object) -> object:
        if isinstance(v, Exception):
            raise v
        return v

    def api(self) -> IdentidadApi:
        def iniciar(cmd):
            self.llamadas.append(("iniciar", cmd))
            return self._res(self.inicio)

        def registrar(cmd):
            self.llamadas.append(("registrar", cmd))
            return self._res(self.registro)

        return IdentidadApi(iniciar, registrar, None, lambda t: t, None)  # type: ignore[arg-type]


def perfil(rol=Rol.CLIENTE, creado=True) -> PerfilDto:
    return PerfilDto(uuid4(), LAV, TID, "Ana", rol, creado)


def mk(texto: str | None = None, args: list[str] | None = None, data: dict | None = None):
    msg = SimpleNamespace(text=texto, reply_text=AsyncMock())
    query = SimpleNamespace(answer=AsyncMock())
    update = SimpleNamespace(
        effective_user=SimpleNamespace(id=TID), effective_message=msg, callback_query=query
    )
    ctx = SimpleNamespace(args=args or [], user_data=data if data is not None else {})
    return update, ctx, msg, query


def handlers(fake: Fake):
    conv, miid, prox = crear_handlers(fake.api())
    return {
        "start": conv.entry_points[0].callback,
        "nombre": conv.states[NOMBRE][0].callback,
        "no_texto": conv.states[NOMBRE][1].callback,
        "cancelar": conv.fallbacks[2].callback,
        "miid": miid.callback,
        "prox": prox.callback,
    }


def run(coro):
    return asyncio.run(coro)


def texto(msg) -> str:
    return msg.reply_text.call_args.args[0]


def botones(msg) -> list[str]:
    kb = msg.reply_text.call_args.kwargs["reply_markup"]
    return [b.text for fila in kb.inline_keyboard for b in fila]


@pytest.mark.ac("AC-015-01")
def test_start_nuevo_pide_nombre_y_registra():
    f = Fake()
    h = handlers(f)
    u, c, m, _ = mk(args=[str(LAV)])
    assert run(h["start"](u, c)) == NOMBRE
    assert texto(m) == mensajes.PEDIR_NOMBRE
    assert botones(m) == ["❌ Cancelar"]
    assert f.llamadas[0][1].payload == str(LAV)

    f.registro = perfil()
    u2, _, m2, _ = mk(texto="  Ana  ")
    assert run(h["nombre"](u2, c)) == ConversationHandler.END
    cmd = f.llamadas[1][1]
    assert (cmd.telegram_id, cmd.lavadero_id, cmd.nombre) == (TID, LAV, "  Ana  ")
    assert "Quedaste registrado" in texto(m2)
    # Las opciones del cliente ya funcionan (SPEC-003, SPEC-006, SPEC-001 y SPEC-002): ninguna es "proximamente"
    assert botones(m2) == ["🚗 Reservar turno", "📋 Mis reservas", "💲 Ver servicios y tarifas", "🔎 Ver disponibilidad"]


@pytest.mark.ac("AC-015-03")
@pytest.mark.parametrize("rol", list(Rol))
def test_start_reconocido_muestra_menu_por_rol(rol):
    f = Fake()
    f.inicio = ResultadoInicio(EstadoInicio.RECONOCIDO, LAV, uuid4(), "Ana", rol)
    u, c, m, _ = mk(args=[str(LAV)])
    assert run(handlers(f)["start"](u, c)) == ConversationHandler.END
    assert [x for x, _ in mensajes.MENU[rol]] and len(botones(m)) == len(mensajes.MENU[rol])
    assert rol.value in texto(m)
    assert not any(c[0] == "registrar" for c in f.llamadas)


@pytest.mark.ac("AC-015-05")
@pytest.mark.parametrize("rol", list(Rol))
@pytest.mark.parametrize("args", [[], ["   "]])
def test_start_sin_payload_reconocido_muestra_menu_del_rol(rol, args):
    f = Fake()
    f.inicio = ResultadoInicio(EstadoInicio.RECONOCIDO, uuid4(), uuid4(), "Ana", rol)
    u, c, m, _ = mk(args=args)
    assert run(handlers(f)["start"](u, c)) == ConversationHandler.END
    assert f.llamadas == [("iniciar", f.llamadas[0][1])]
    assert f.llamadas[0][1].payload is None  # sin enlace: no se deriva lavadero del payload
    assert len(botones(m)) == len(mensajes.MENU[rol])
    assert rol.value in texto(m)
    assert texto(m) != errores.ENLACE_INVALIDO
    assert c.user_data == {}


@pytest.mark.ac("AC-015-02")
@pytest.mark.ac("AC-015-05")
@pytest.mark.parametrize("args", [[], ["abc"]])
def test_start_enlace_invalido(args):
    """Usuario NO registrado (sin membresia unica): sin payload o payload invalido."""
    f = Fake()
    f.inicio = EnlaceInvalido("x")
    u, c, m, _ = mk(args=args)
    assert run(handlers(f)["start"](u, c)) == ConversationHandler.END
    assert texto(m) == errores.ENLACE_INVALIDO
    assert "enlace del lavadero" in texto(m)


def test_start_membresia_desactivada():
    f = Fake()
    f.inicio = MembresiaDesactivada(LAV, "interno")
    u, c, m, _ = mk(args=[str(LAV)])
    run(handlers(f)["start"](u, c))
    assert texto(m) == errores.DESACTIVADO
    assert "interno" not in texto(m)


def test_registro_desactivado_termina():
    f = Fake()
    h = handlers(f)
    u, c, m, _ = mk(args=[str(LAV)])
    run(h["start"](u, c))
    f.registro = MembresiaDesactivada(LAV)
    u2, _, m2, _ = mk(texto="Ana")
    assert run(h["nombre"](u2, c)) == ConversationHandler.END
    assert texto(m2) == errores.DESACTIVADO


def test_nombre_invalido_muestra_mensaje_y_reintenta():
    f = Fake()
    h = handlers(f)
    u, c, m, _ = mk(args=[str(LAV)])
    run(h["start"](u, c))
    f.registro = ValidacionError("El nombre es obligatorio")
    u2, _, m2, _ = mk(texto="   ")
    assert run(h["nombre"](u2, c)) == NOMBRE
    assert texto(m2) == "El nombre es obligatorio"


def test_backend_caido_en_registro_permite_reintentar():
    f = Fake()
    h = handlers(f)
    u, c, m, _ = mk(args=[str(LAV)])
    run(h["start"](u, c))
    f.registro = OperationalError("select 1", {}, Exception("password=secreto host=db"))
    u2, _, m2, _ = mk(texto="Ana")
    assert run(h["nombre"](u2, c)) == NOMBRE
    assert texto(m2) == mensajes.REINTENTAR_NOMBRE
    assert "secreto" not in texto(m2)


def test_nombre_sin_enlace_previo():
    f = Fake()
    u, c, m, _ = mk(texto="Ana")
    assert run(handlers(f)["nombre"](u, c)) == ConversationHandler.END
    assert texto(m) == mensajes.SIN_ENLACE


def test_nombre_no_texto_vuelve_a_pedir():
    u, c, m, _ = mk()
    assert run(handlers(Fake())["no_texto"](u, c)) == NOMBRE
    assert texto(m) == mensajes.NOMBRE_NO_TEXTO


def test_cancelar_limpia_estado():
    f = Fake()
    h = handlers(f)
    u, c, m, q = mk(data={"lavadero_pendiente": str(LAV)})
    assert run(h["cancelar"](u, c)) == ConversationHandler.END
    assert c.user_data == {}
    assert texto(m) == mensajes.CANCELADO
    q.answer.assert_awaited()


@pytest.mark.ac("AC-015-04")
def test_membresia_desactivada_se_mapea_a_desactivado():
    assert errores.mensaje_de_error(MembresiaDesactivada(LAV)) == errores.DESACTIVADO


def test_sin_perfil_siempre_indica_enlace():
    msg = errores.mensaje_de_error(SinPerfilEnLavadero(LAV))
    assert msg == errores.SIN_PERFIL and "enlace del lavadero" in msg


def test_miid_sin_perfil():
    f = Fake()
    u, c, m, _ = mk()
    run(handlers(f)["miid"](u, c))
    assert str(TID) in texto(m)
    assert f.llamadas == []  # no consulta perfil


def test_proximamente_responde_alerta():
    u, c, _, q = mk()
    run(handlers(Fake())["prox"](u, c))
    assert q.answer.call_args.args[0] == mensajes.PROXIMAMENTE


def test_error_global_mensaje_generico_sin_traza(caplog):
    from telegram import Update

    msg = SimpleNamespace(reply_text=AsyncMock())
    upd = MagicMock(spec=Update)
    upd.effective_message = msg
    err = OperationalError("select 1", {}, Exception("password=secreto"))
    ctx = SimpleNamespace(error=err)
    with caplog.at_level("ERROR"):
        run(app_tg.manejar_error(upd, ctx))
    assert msg.reply_text.call_args.args[0] == mensajes.SERVICIO_NO_DISPONIBLE
    assert "secreto" not in caplog.text and "Traceback" not in caplog.text


def test_error_no_previsto_en_mapa():
    assert errores.mensaje_de_error(RuntimeError("x")) == mensajes.SERVICIO_NO_DISPONIBLE


def test_aplicacion_se_construye():
    app = app_tg.crear_aplicacion("123:ABC", Fake().api())
    assert app.handlers


def test_start_descarta_los_flujos_de_texto_pendientes():
    f = Fake()
    h = handlers(f)
    claves = ("cfg_flujo", "emp_flujo", "srv_flujo", "cat_flujo", "hp_flujo", "rv_flujo")
    u, c, _, _ = mk(args=[str(LAV)], data={k: {"paso": "texto"} for k in claves})
    run(h["start"](u, c))
    assert not any(k in c.user_data for k in claves)
