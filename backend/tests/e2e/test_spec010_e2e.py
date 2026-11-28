"""E2E SPEC-010: ConversationHandler real de Servicios (Update falso) + casos de uso reales + PostgreSQL real.

Cada prueba verifica el estado persistido en la base, no solo el mensaje. Comprobaciones transversales en
`Bot._enviar` (aplican a TODAS las pruebas): ningun texto ni boton enviado contiene un UUID (CLAUDE.md,
ids solo en callback_data) y todo callback_data cabe en 64 bytes (limite de Telegram).
"""
from __future__ import annotations

import asyncio
import re
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker
from telegram.ext import ConversationHandler

from src.bootstrap.container import componer_catalogo, componer_identidad
from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.handlers import comun
from src.interfaces.telegram.handlers.servicios import (
    C_CONF,
    C_DESC,
    C_DURACION,
    C_NOMBRE,
    CONF_ACT,
    CONF_DES,
    DETALLE,
    E_CAMPO,
    E_CONF,
    E_VALOR,
    FLUJO,
    LISTA,
    MENU,
    crear_handlers_servicios,
)
from src.modules.catalogo.domain.errores import ErrorGuardado
from tests.helpers_telegram import TextoVisible, visibles

TG = 980_000_000 + (uuid4().int % 1_000_000) * 1000
_UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
END = ConversationHandler.END


class Bot:
    """Un usuario de Telegram: toca botones y escribe texto contra el ConversationHandler real."""

    def __init__(self, ident, catalogo, tid: int, activo: UUID | None = None, data: dict | None = None) -> None:
        (self.conv,) = crear_handlers_servicios(ident, catalogo)
        self.tid = tid
        self.data: dict = data if data is not None else ({comun.LAVADERO_ACTIVO: str(activo)} if activo else {})
        self.estado: int | None = None
        self.msg = None

    def _handler(self, data, texto):
        for g in (self.conv.entry_points if self.estado is None else self.conv.states[self.estado], self.conv.fallbacks):
            for h in g:
                if data is not None and hasattr(h, "pattern") and h.pattern.match(data):
                    return h
                if texto is not None and type(h).__name__ == "MessageHandler":
                    return h
        return None

    def hay_handler(self, data=None, texto=None) -> bool:
        return self._handler(data, texto) is not None

    def _enviar(self, data=None, texto=None) -> int:
        h = self._handler(data, texto)
        assert h is not None, f"sin handler para {data!r}/{texto!r} en estado {self.estado}"
        msg = SimpleNamespace(text=texto, reply_text=AsyncMock())
        query = SimpleNamespace(answer=AsyncMock(), data=data)
        upd = SimpleNamespace(
            effective_user=SimpleNamespace(id=self.tid), effective_message=msg,
            callback_query=query if data else None,
        )
        self.msg = msg
        res = asyncio.run(h.callback(upd, SimpleNamespace(args=[], user_data=self.data)))
        self.estado = None if res == END else res
        for c in msg.reply_text.call_args_list:  # transversales (item 6 y limite de callback_data)
            assert not _UUID.search(c.args[0]), f"UUID en texto al usuario: {c.args[0]!r}"
            mk = c.kwargs.get("reply_markup")
            for fila in (mk.inline_keyboard if mk else []):
                for b in fila:
                    assert not _UUID.search(b.text), f"UUID en boton: {b.text!r}"
                    assert len(b.callback_data.encode()) <= 64
        return res

    def toca(self, data: str) -> int:
        return self._enviar(data=data)

    def escribe(self, texto: str) -> int:
        return self._enviar(texto=texto)

    @property
    def texto(self) -> str:
        return TextoVisible(self.msg.reply_text.call_args.args[0])

    @property
    def textos(self) -> list[str]:
        """Todos los mensajes enviados en la ultima interaccion, en orden."""
        return visibles(c.args[0] for c in self.msg.reply_text.call_args_list)

    @property
    def botones(self) -> list[str]:
        mk = self.msg.reply_text.call_args.kwargs.get("reply_markup")
        return [b.callback_data for fila in mk.inline_keyboard for b in fila] if mk else []

    @property
    def etiquetas(self) -> list[str]:
        mk = self.msg.reply_text.call_args.kwargs.get("reply_markup")
        return visibles(b.text for fila in mk.inline_keyboard for b in fila) if mk else []

    def abrir(self) -> int:
        return self.toca(teclados.CB_SRV_MENU)


@pytest.fixture
def mundo(engine):
    with engine.begin() as cx:
        a = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('E10-A') RETURNING id")).scalar_one()
        b = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('E10-B') RETURNING id")).scalar_one()
        ids, uids, mems = {}, {}, {}
        for k, (off, lav, rol) in {
            "admin_a": (0, a, "administrador"), "admin_b": (1, b, "administrador"),
            "cliente_a": (2, a, "cliente"), "empleado_a": (3, a, "empleado"),
        }.items():
            u = cx.execute(text("INSERT INTO usuario (telegram_id, nombre) VALUES (:t,:n) RETURNING id"),
                           {"t": TG + off, "n": k}).scalar_one()
            mems[k] = cx.execute(
                text("INSERT INTO membresia (usuario_id, lavadero_id, rol) VALUES (:u,:l,:r) RETURNING id"),
                {"u": u, "l": lav, "r": rol}).scalar_one()
            ids[k], uids[k] = TG + off, u
    sf = sessionmaker(engine, expire_on_commit=False)
    ident = componer_identidad(sf)
    cat = componer_catalogo(sf, ident)
    yield SimpleNamespace(ident=ident, cat=cat, a=a, b=b, ids=ids, uids=uids, mems=mems, eng=engine)
    with engine.begin() as cx:
        for t in ("reserva", "servicio", "tipo_vehiculo"):
            cx.execute(text(f"DELETE FROM {t} WHERE lavadero_id IN (:a,:b)"), {"a": a, "b": b})
        cx.execute(text("DELETE FROM membresia WHERE lavadero_id IN (:a,:b)"), {"a": a, "b": b})
        cx.execute(text("DELETE FROM usuario WHERE telegram_id BETWEEN :i AND :f"), {"i": TG, "f": TG + 999})
        cx.execute(text("DELETE FROM lavadero WHERE id IN (:a,:b)"), {"a": a, "b": b})


def bot_de(m, quien: str, **kw) -> Bot:
    return Bot(m.ident, m.cat, m.ids[quien], **kw)


def servicios(eng, lav=None):
    """Foto completa de la tabla servicio (de A y B), ordenada, para comparar antes/despues."""
    with eng.connect() as cx:
        return [tuple(r) for r in cx.execute(text(
            "SELECT id, lavadero_id, nombre, descripcion, duracion_min, activo FROM servicio "
            "WHERE lavadero_id IN (SELECT id FROM lavadero WHERE nombre IN ('E10-A','E10-B')) "
            + ("AND lavadero_id=:l " if lav else "") + "ORDER BY nombre, id"), {"l": lav} if lav else {}).all()]


def fila(eng, sid):
    with eng.connect() as cx:
        return cx.execute(text("SELECT nombre, descripcion, duracion_min, activo, lavadero_id FROM servicio WHERE id=:i"),
                          {"i": sid}).one_or_none()


def sembrar(eng, lav, nombre="Lavado", dur=45, desc: str | None = "Basico", activo=True) -> UUID:
    with eng.begin() as cx:
        return cx.execute(text(
            "INSERT INTO servicio (lavadero_id, nombre, descripcion, duracion_min, activo) "
            "VALUES (:l,:n,:d,:m,:a) RETURNING id"), {"l": lav, "n": nombre, "d": desc, "m": dur, "a": activo}).scalar_one()


def crear_ui(bot: Bot, nombre: str, dur: str, desc: str | None = None) -> int:
    assert bot.toca(teclados.CB_SRV_NUEVO) == C_NOMBRE
    assert bot.escribe(nombre) == C_DURACION
    assert bot.escribe(dur) == C_DESC
    assert (bot.toca(teclados.CB_SRV_SIN_DESC) if desc is None else bot.escribe(desc)) == C_CONF
    return bot.toca(teclados.CB_SRV_OK_CREAR)


def editar_ui(bot: Bot, sid: UUID, campo: str, valor: str) -> int:
    assert bot.toca(f"{teclados.CB_SRV_EDITAR}{sid}") == E_CAMPO
    assert bot.toca(f"{teclados.CB_SRV_CAMPO}{campo}") == E_VALOR
    assert bot.escribe(valor) == E_CONF
    return bot.toca(teclados.CB_SRV_OK_EDITAR)


# ------------------------------------------------------------------ crear

@pytest.mark.ac("AC-010-02")
def test_e2e_crear_con_descripcion_persiste_activo_en_el_lavadero(mundo):
    m = mundo
    bot = bot_de(m, "admin_a")  # sin enlace en sesion: unica membresia (DEC-020)
    assert bot.abrir() == MENU
    assert servicios(m.eng) == []
    assert crear_ui(bot, "  Lavado   basico  ", "45", "  Incluye aspirado  ") == MENU
    assert bot.texto == mensajes.srv_creado("Lavado basico")  # nombre normalizado
    (s,) = servicios(m.eng)
    assert s[1:] == (m.a, "Lavado basico", "Incluye aspirado", 45, True)
    assert servicios(m.eng, m.b) == []
    assert FLUJO in bot.data and bot.data[FLUJO] == {}  # flujo reiniciado, sin residuos


@pytest.mark.ac("AC-010-02")
def test_e2e_crear_sin_descripcion_guarda_null(mundo):
    m = mundo
    bot = bot_de(m, "admin_a")
    bot.abrir()
    assert crear_ui(bot, "Polichado", "90") == MENU
    (s,) = servicios(m.eng)
    assert s[2:] == ("Polichado", None, 90, True)


@pytest.mark.ac("AC-010-02")
@pytest.mark.ac("AC-010-03")
def test_e2e_crear_acepta_los_limites_validos(mundo):
    m = mundo
    bot = bot_de(m, "admin_a")
    bot.abrir()
    assert crear_ui(bot, "N" * 120, "1440", "d" * 1000) == MENU
    assert crear_ui(bot, "Min", "1") == MENU
    filas = {s[2]: s for s in servicios(m.eng)}
    assert filas["N" * 120][3:5] == ("d" * 1000, 1440) and filas["Min"][4] == 1


@pytest.mark.ac("AC-010-02")
def test_e2e_crear_confirmacion_no_escribe_hasta_confirmar(mundo):
    m = mundo
    bot = bot_de(m, "admin_a")
    bot.abrir()
    bot.toca(teclados.CB_SRV_NUEVO)
    bot.escribe("Pendiente")
    bot.escribe("30")
    assert bot.toca(teclados.CB_SRV_SIN_DESC) == C_CONF
    assert bot.texto == mensajes.srv_confirmar_crear("Pendiente", 30, None)
    assert servicios(m.eng) == []  # aun no
    assert bot.toca(teclados.CB_SRV_OK_CREAR) == MENU
    assert len(servicios(m.eng)) == 1


@pytest.mark.ac("AC-010-02")
def test_e2e_error_al_guardar_informa_y_permite_reintentar_sin_duplicar(mundo):
    """HU-A02 flujo de excepcion: el primer guardado falla, el reintento desde la misma confirmacion funciona."""
    m = mundo
    real = m.cat.crear_servicio
    llamadas = []

    def inestable(cmd, ctx):
        llamadas.append(1)
        if len(llamadas) == 1:
            raise ErrorGuardado("fallo tecnico")
        return real(cmd, ctx)

    bot = Bot(m.ident, replace(m.cat, crear_servicio=inestable), m.ids["admin_a"])
    bot.abrir()
    bot.toca(teclados.CB_SRV_NUEVO)
    bot.escribe("Reintento")
    bot.escribe("20")
    bot.toca(teclados.CB_SRV_SIN_DESC)
    assert bot.toca(teclados.CB_SRV_OK_CREAR) == C_CONF  # sigue en la confirmacion
    assert bot.texto == mensajes.SRV_ERROR_GUARDADO
    assert servicios(m.eng) == []
    assert bot.toca(teclados.CB_SRV_OK_CREAR) == MENU
    assert len(servicios(m.eng)) == 1 and servicios(m.eng)[0][2] == "Reintento"


# ------------------------------------------------------------------ editar

@pytest.mark.ac("AC-010-04")
def test_e2e_editar_un_campo_a_la_vez_conserva_los_otros(mundo):
    m = mundo
    sid = sembrar(m.eng, m.a, "Original", 45, "Desc original")
    bot = bot_de(m, "admin_a")
    bot.abrir()
    assert editar_ui(bot, sid, "n", "  Nuevo   nombre ") == MENU
    assert bot.texto == mensajes.srv_editado("Nuevo nombre")
    assert fila(m.eng, sid)[:4] == ("Nuevo nombre", "Desc original", 45, True)
    assert editar_ui(bot, sid, "d", "60") == MENU
    assert fila(m.eng, sid)[:4] == ("Nuevo nombre", "Desc original", 60, True)
    assert editar_ui(bot, sid, "p", "Otra descripcion") == MENU
    assert fila(m.eng, sid)[:4] == ("Nuevo nombre", "Otra descripcion", 60, True)


@pytest.mark.ac("AC-010-04")
def test_e2e_editar_descripcion_con_guion_la_borra(mundo):
    m = mundo
    sid = sembrar(m.eng, m.a, "Con desc", 45, "Algo")
    bot = bot_de(m, "admin_a")
    bot.abrir()
    bot.toca(f"{teclados.CB_SRV_EDITAR}{sid}")
    bot.toca(f"{teclados.CB_SRV_CAMPO}p")
    assert bot.escribe("-") == E_CONF
    assert bot.texto == mensajes.srv_confirmar_editar("descripción", "Algo", "sin descripción")
    assert fila(m.eng, sid)[1] == "Algo"  # todavia no
    assert bot.toca(teclados.CB_SRV_OK_EDITAR) == MENU
    assert fila(m.eng, sid)[:4] == ("Con desc", None, 45, True)  # NULL, no el texto "-"


@pytest.mark.ac("AC-010-03")
@pytest.mark.ac("AC-010-04")
def test_e2e_guion_en_nombre_no_es_borrado_y_en_duracion_es_invalido(mundo):
    m = mundo
    sid = sembrar(m.eng, m.a, "Intacto", 45, "Desc")
    antes = servicios(m.eng)
    bot = bot_de(m, "admin_a")
    bot.abrir()
    bot.toca(f"{teclados.CB_SRV_EDITAR}{sid}")
    bot.toca(f"{teclados.CB_SRV_CAMPO}n")
    assert bot.escribe("-") == E_CONF  # "-" es un nombre valido de 1 caracter (no es borrado); se confirma, no se guarda
    bot.toca(teclados.CB_CANCELAR)
    bot.toca(f"{teclados.CB_SRV_EDITAR}{sid}")
    bot.toca(f"{teclados.CB_SRV_CAMPO}d")
    assert bot.escribe("-") == E_VALOR  # duracion invalida
    assert servicios(m.eng) == antes


@pytest.mark.ac("AC-010-04")
def test_e2e_editar_solo_la_descripcion_borrada_se_puede_volver_a_poner(mundo):
    m = mundo
    sid = sembrar(m.eng, m.a, "S", 30, None)
    bot = bot_de(m, "admin_a")
    bot.abrir()
    bot.toca(f"{teclados.CB_SRV_EDITAR}{sid}")
    bot.toca(f"{teclados.CB_SRV_CAMPO}p")
    bot.escribe("Nueva")
    assert bot.texto == mensajes.srv_confirmar_editar("descripción", "sin descripción", "Nueva")
    bot.toca(teclados.CB_SRV_OK_EDITAR)
    assert fila(m.eng, sid)[1] == "Nueva"


@pytest.mark.ac("AC-010-04")
def test_e2e_editar_no_cambia_el_estado_activo(mundo):
    m = mundo
    sid = sembrar(m.eng, m.a, "Inactivo", 30, None, activo=False)
    bot = bot_de(m, "admin_a")
    bot.abrir()
    assert editar_ui(bot, sid, "d", "50") == MENU
    assert fila(m.eng, sid)[2:4] == (50, False)


# ------------------------------------------------------------------ activar / desactivar

@pytest.mark.ac("AC-010-05")
def test_e2e_desactivar_y_activar_con_confirmacion_son_idempotentes(mundo):
    m = mundo
    sid = sembrar(m.eng, m.a, "Toggle", 45, "x")
    bot = bot_de(m, "admin_a")
    bot.abrir()
    assert bot.toca(f"{teclados.CB_SRV_DESACTIVAR}{sid}") == CONF_DES
    assert bot.texto == mensajes.srv_confirmar_desactivar("Toggle")
    assert fila(m.eng, sid)[3] is True  # sin confirmar no cambia
    for _ in range(2):  # el segundo viene de una pantalla vieja
        bot.toca(f"{teclados.CB_SRV_DESACTIVAR}{sid}")
        assert bot.toca(teclados.CB_SRV_OK_DES) == MENU
        assert bot.texto == mensajes.srv_desactivado("Toggle")
        assert fila(m.eng, sid)[:4] == ("Toggle", "x", 45, False)
    for _ in range(2):
        assert bot.toca(f"{teclados.CB_SRV_ACTIVAR}{sid}") == CONF_ACT
        assert bot.toca(teclados.CB_SRV_OK_ACT) == MENU
        assert bot.texto == mensajes.srv_activado("Toggle")
        assert fila(m.eng, sid)[:4] == ("Toggle", "x", 45, True)
    assert len(servicios(m.eng)) == 1  # nunca se borra (P10-06)


@pytest.mark.ac("AC-010-05")
def test_e2e_detalle_ofrece_activar_o_desactivar_segun_el_estado(mundo):
    m = mundo
    on = sembrar(m.eng, m.a, "On", 30, None)
    off = sembrar(m.eng, m.a, "Off", 30, None, activo=False)
    bot = bot_de(m, "admin_a")
    bot.abrir()
    assert bot.toca(f"{teclados.CB_SRV_VER}{on}") == DETALLE
    assert f"{teclados.CB_SRV_DESACTIVAR}{on}" in bot.botones and f"{teclados.CB_SRV_ACTIVAR}{on}" not in bot.botones
    assert "Estado: activo" in bot.texto
    assert bot.toca(f"{teclados.CB_SRV_VER}{off}") == DETALLE
    assert f"{teclados.CB_SRV_ACTIVAR}{off}" in bot.botones and f"{teclados.CB_SRV_DESACTIVAR}{off}" not in bot.botones
    assert "Estado: inactivo" in bot.texto


# ------------------------------------------------------------------ validacion inmediata por paso

def _nombres_malos():
    return ["", "   ", "x" * 121, "a" * 500]


@pytest.mark.ac("AC-010-03")
@pytest.mark.parametrize("malo", _nombres_malos())
def test_e2e_crear_nombre_invalido_repite_el_paso_y_no_avanza(mundo, malo):
    m = mundo
    bot = bot_de(m, "admin_a")
    bot.abrir()
    assert bot.toca(teclados.CB_SRV_NUEVO) == C_NOMBRE
    assert bot.escribe(malo) == C_NOMBRE
    assert mensajes.SRV_PEDIR_NOMBRE in bot.texto and bot.texto != mensajes.SRV_PEDIR_NOMBRE  # motivo + se repite
    assert "nombre" not in bot.data[FLUJO]
    assert servicios(m.eng) == []
    assert bot.escribe("Valido") == C_DURACION  # y el reintento funciona desde el mismo flujo
    assert bot.data[FLUJO]["nombre"] == "Valido"


@pytest.mark.ac("AC-010-03")
@pytest.mark.parametrize("malo", ["abc", "4.5", "4,5", "0", "-5", "1441", "99999", "", "  ", "٣٠", "1e2"])
def test_e2e_crear_duracion_invalida_repite_el_paso_y_no_avanza(mundo, malo):
    m = mundo
    bot = bot_de(m, "admin_a")
    bot.abrir()
    bot.toca(teclados.CB_SRV_NUEVO)
    bot.escribe("S")
    assert bot.escribe(malo) == C_DURACION
    assert mensajes.SRV_PEDIR_DURACION in bot.texto and bot.texto != mensajes.SRV_PEDIR_DURACION
    assert "duracion" not in bot.data[FLUJO]
    assert servicios(m.eng) == []
    assert bot.escribe("1440") == C_DESC  # limite superior valido


@pytest.mark.ac("AC-010-03")
def test_e2e_crear_descripcion_de_1001_repite_el_paso_y_1000_se_acepta(mundo):
    m = mundo
    bot = bot_de(m, "admin_a")
    bot.abrir()
    bot.toca(teclados.CB_SRV_NUEVO)
    bot.escribe("S")
    bot.escribe("30")
    assert bot.escribe("d" * 1001) == C_DESC
    assert mensajes.SRV_PEDIR_DESCRIPCION in bot.texto and bot.texto != mensajes.SRV_PEDIR_DESCRIPCION
    assert "Sin descripcion" in bot.etiquetas  # el boton sigue disponible
    assert servicios(m.eng) == []
    assert bot.escribe("d" * 1000) == C_CONF
    assert bot.toca(teclados.CB_SRV_OK_CREAR) == MENU
    assert len(servicios(m.eng)[0][3]) == 1000


@pytest.mark.ac("AC-010-03")
@pytest.mark.parametrize("campo,malo", [
    ("n", ""), ("n", "x" * 121), ("d", "abc"), ("d", "4.5"), ("d", "0"), ("d", "-1"), ("d", "1441"), ("p", "d" * 1001),
])
def test_e2e_editar_valor_invalido_repite_el_paso_y_no_toca_la_base(mundo, campo, malo):
    m = mundo
    sid = sembrar(m.eng, m.a, "Estable", 45, "Desc")
    antes = servicios(m.eng)
    bot = bot_de(m, "admin_a")
    bot.abrir()
    bot.toca(f"{teclados.CB_SRV_EDITAR}{sid}")
    bot.toca(f"{teclados.CB_SRV_CAMPO}{campo}")
    assert bot.escribe(malo) == E_VALOR
    assert mensajes.srv_pedir_campo(campo) in bot.texto and bot.texto != mensajes.srv_pedir_campo(campo)
    assert "nuevo" not in bot.data[FLUJO]
    assert servicios(m.eng) == antes
    # un boton "Guardar cambio" viejo no puede guardar un valor que no se valido
    assert bot.hay_handler(teclados.CB_SRV_OK_EDITAR) is False


# ------------------------------------------------------------------ cancelar en cada paso

def _llevar_a(bot: Bot, paso: str, activo: UUID, inactivo: UUID) -> int:
    bot.abrir()
    if paso in ("nombre", "duracion", "descripcion", "confirmar_crear"):
        bot.toca(teclados.CB_SRV_NUEVO)
        if paso == "nombre":
            return C_NOMBRE
        bot.escribe("Cancelable")
        if paso == "duracion":
            return C_DURACION
        bot.escribe("30")
        if paso == "descripcion":
            return C_DESC
        bot.toca(teclados.CB_SRV_SIN_DESC)
        return C_CONF
    if paso in ("campo", "valor", "confirmar_editar"):
        bot.toca(f"{teclados.CB_SRV_EDITAR}{activo}")
        if paso == "campo":
            return E_CAMPO
        bot.toca(f"{teclados.CB_SRV_CAMPO}n")
        if paso == "valor":
            return E_VALOR
        bot.escribe("Cambiado")
        return E_CONF
    if paso == "confirmar_activar":
        bot.toca(f"{teclados.CB_SRV_ACTIVAR}{inactivo}")
        return CONF_ACT
    bot.toca(f"{teclados.CB_SRV_DESACTIVAR}{activo}")
    return CONF_DES


@pytest.mark.ac("AC-010-02")
@pytest.mark.ac("AC-010-04")
@pytest.mark.ac("AC-010-05")
@pytest.mark.parametrize("paso", [
    "nombre", "duracion", "descripcion", "confirmar_crear", "campo", "valor", "confirmar_editar",
    "confirmar_activar", "confirmar_desactivar",
])
def test_e2e_cancelar_en_cada_paso_no_cambia_la_base_y_limpia_el_flujo(mundo, paso):
    m = mundo
    activo = sembrar(m.eng, m.a, "Activo", 30, "x")
    inactivo = sembrar(m.eng, m.a, "Inactivo", 30, None, activo=False)
    antes = servicios(m.eng)
    bot = bot_de(m, "admin_a")
    assert _llevar_a(bot, paso, activo, inactivo) == bot.estado
    assert bot.toca(teclados.CB_CANCELAR) == END
    # P11-11/P11-13: primero el aviso y despues la pantalla de origen (menu de Servicios o detalle)
    assert bot.textos[-2] == mensajes.SRV_CANCELADO
    if paso in ("nombre", "duracion", "descripcion", "confirmar_crear"):
        assert bot.texto == mensajes.SRV_MENU
    else:
        assert bot.texto.startswith("Servicio: " + ("Inactivo" if paso == "confirmar_activar" else "Activo"))
    assert FLUJO not in bot.data or bot.data[FLUJO] == {}  # el destino puede reiniciar el flujo vacio
    assert servicios(m.eng) == antes
    # tras cancelar ya no hay confirmaciones vigentes: los botones viejos de confirmar no hacen nada
    for cb in (teclados.CB_SRV_OK_CREAR, teclados.CB_SRV_OK_EDITAR, teclados.CB_SRV_OK_ACT, teclados.CB_SRV_OK_DES):
        assert bot.hay_handler(cb) is False


@pytest.mark.ac("AC-010-02")
@pytest.mark.ac("AC-010-05")
def test_e2e_confirmacion_vieja_sin_flujo_responde_pantalla_vencida_y_no_escribe(mundo):
    m = mundo
    sid = sembrar(m.eng, m.a, "S", 30, None)
    antes = servicios(m.eng)
    bot = bot_de(m, "admin_a")
    bot.abrir()
    bot.toca(f"{teclados.CB_SRV_DESACTIVAR}{sid}")
    bot.data.clear()  # la sesion se perdio con la pantalla abierta
    bot.data[comun.LAVADERO_ACTIVO] = str(m.a)
    assert bot.toca(teclados.CB_SRV_OK_DES) == END
    assert bot.texto == mensajes.SRV_SESION_PERDIDA
    # idem a mitad de la creacion
    bot2 = bot_de(m, "admin_a")
    bot2.abrir()
    bot2.toca(teclados.CB_SRV_NUEVO)
    bot2.escribe("Nombre")
    bot2.data.clear()
    assert bot2.escribe("30") == END
    assert bot2.texto == mensajes.SRV_SESION_PERDIDA
    assert servicios(m.eng) == antes


# ------------------------------------------------------------------ reinicio del bot sin /start

@pytest.mark.ac("AC-010-04")
@pytest.mark.ac("AC-010-05")
def test_e2e_reinicio_del_bot_sin_start_los_botones_siguen_funcionando(mundo):
    m = mundo
    sid = sembrar(m.eng, m.a, "Persistente", 30, None)
    # Bot nuevo: sin user_data, sin estado de conversacion (como tras reiniciar el proceso)
    assert bot_de(m, "admin_a").toca(teclados.CB_SRV_LISTA) == LISTA
    b2 = bot_de(m, "admin_a")
    assert b2.toca(f"{teclados.CB_SRV_VER}{sid}") == DETALLE and "Persistente" in b2.texto
    b3 = bot_de(m, "admin_a")
    assert b3.toca(f"{teclados.CB_SRV_DESACTIVAR}{sid}") == CONF_DES
    assert b3.toca(teclados.CB_SRV_OK_DES) == MENU
    assert fila(m.eng, sid)[3] is False
    b4 = bot_de(m, "admin_a")
    assert b4.toca(f"{teclados.CB_SRV_ACTIVAR}{sid}") == CONF_ACT
    assert b4.toca(teclados.CB_SRV_OK_ACT) == MENU
    assert fila(m.eng, sid)[3] is True
    b5 = bot_de(m, "admin_a")
    assert editar_ui(b5, sid, "n", "Tras reinicio") == MENU
    assert fila(m.eng, sid)[0] == "Tras reinicio"
    b6 = bot_de(m, "admin_a")
    assert b6.toca(teclados.CB_SRV_NUEVO) == C_NOMBRE


@pytest.mark.ac("AC-010-02")
@pytest.mark.ac("AC-010-04")
@pytest.mark.ac("AC-010-05")
def test_e2e_reinicio_los_pasos_intermedios_no_se_pueden_forzar_sin_flujo(mundo):
    m = mundo
    antes = servicios(m.eng)
    bot = bot_de(m, "admin_a")  # recien reiniciado: sin conversacion
    for cb in (teclados.CB_SRV_OK_CREAR, teclados.CB_SRV_OK_EDITAR, teclados.CB_SRV_OK_ACT,
               teclados.CB_SRV_OK_DES, teclados.CB_SRV_SIN_DESC, f"{teclados.CB_SRV_CAMPO}n"):
        assert bot.hay_handler(cb) is False  # PTB ignora el update
    assert bot.hay_handler(texto="Lavado") is False  # texto suelto fuera de flujo
    assert servicios(m.eng) == antes


@pytest.mark.ac("AC-010-06")
def test_e2e_administrador_con_dos_lavaderos_sin_enlace_no_opera_hasta_elegir(mundo):
    """Con dos membresias y sin /start <id> (p. ej. tras reiniciar) iniciar_bot falla: no se opera en ninguno."""
    m = mundo
    with m.eng.begin() as cx:
        cx.execute(text("INSERT INTO membresia (usuario_id, lavadero_id, rol) VALUES (:u,:l,'administrador')"),
                   {"u": m.uids["admin_a"], "l": m.b})
    sembrar(m.eng, m.b, "DeB", 30, None)
    antes = servicios(m.eng)
    bot = bot_de(m, "admin_a")
    assert bot.toca(teclados.CB_SRV_LISTA) == END
    assert bot.texto == errores.ENLACE_INVALIDO
    assert servicios(m.eng) == antes
    con_enlace = bot_de(m, "admin_a", activo=m.b)  # con el enlace de B opera en B, y solo en B
    assert con_enlace.toca(teclados.CB_SRV_LISTA) == LISTA and "DeB" in con_enlace.texto


# ------------------------------------------------------------------ P0-07 otro lavadero

@pytest.mark.ac("AC-010-06")
def test_e2e_otro_lavadero_admin_de_b_no_ve_ni_modifica_servicios_de_a(mundo):
    m = mundo
    on = sembrar(m.eng, m.a, "ServA-activo", 30, "d")
    off = sembrar(m.eng, m.a, "ServA-inactivo", 30, None, activo=False)
    antes = servicios(m.eng)
    b = bot_de(m, "admin_b")
    b.abrir()
    assert b.toca(teclados.CB_SRV_LISTA) == MENU  # no ve ninguno de A
    assert b.texto == mensajes.SRV_SIN_SERVICIOS
    for cb in (f"{teclados.CB_SRV_VER}{on}", f"{teclados.CB_SRV_EDITAR}{on}",
               f"{teclados.CB_SRV_DESACTIVAR}{on}", f"{teclados.CB_SRV_ACTIVAR}{off}"):
        bb = bot_de(m, "admin_b")
        assert bb.toca(cb) == END
        assert bb.texto == errores.NO_ENCONTRADO
    assert servicios(m.eng) == antes


@pytest.mark.ac("AC-010-06")
def test_e2e_otro_lavadero_confirmaciones_falsificadas_con_id_de_a_no_cambian_nada(mundo):
    """Aunque el admin de B llegue a una confirmacion con el id de A en el flujo, el caso de uso lo rechaza."""
    m = mundo
    on = sembrar(m.eng, m.a, "ServA-activo", 30, "d")
    off = sembrar(m.eng, m.a, "ServA-inactivo", 30, None, activo=False)
    antes = servicios(m.eng)

    def forjar(estado, cb, flujo):
        bb = bot_de(m, "admin_b")
        bb.estado, bb.data[FLUJO] = estado, flujo
        assert bb.toca(cb) == END
        assert bb.texto == errores.NO_ENCONTRADO

    srv = lambda sid, n, a: {"id": str(sid), "nombre": n, "duracion": 30, "descripcion": None, "activo": a}  # noqa: E731
    forjar(CONF_DES, teclados.CB_SRV_OK_DES, {"servicio": srv(on, "ServA-activo", True)})
    forjar(CONF_ACT, teclados.CB_SRV_OK_ACT, {"servicio": srv(off, "ServA-inactivo", False)})
    forjar(E_CONF, teclados.CB_SRV_OK_EDITAR,
           {"servicio": srv(on, "ServA-activo", True), "campo": "n", "nuevo": "HackeadoPorB"})
    forjar(E_CONF, teclados.CB_SRV_OK_EDITAR,
           {"servicio": srv(on, "ServA-activo", True), "campo": "d", "nuevo": 999})
    assert servicios(m.eng) == antes


@pytest.mark.ac("AC-010-06")
def test_e2e_otro_lavadero_lo_que_b_crea_queda_en_b_y_cada_lista_es_propia(mundo):
    m = mundo
    sembrar(m.eng, m.a, "SoloA", 30, None)
    b = bot_de(m, "admin_b")
    b.abrir()
    assert crear_ui(b, "SoloB", "20") == MENU
    assert [s[2] for s in servicios(m.eng, m.a)] == ["SoloA"]
    assert [s[2] for s in servicios(m.eng, m.b)] == ["SoloB"]
    lb = bot_de(m, "admin_b")
    lb.toca(teclados.CB_SRV_LISTA)
    assert "SoloB" in lb.texto and "SoloA" not in lb.texto
    la = bot_de(m, "admin_a")
    la.toca(teclados.CB_SRV_LISTA)
    assert "SoloA" in la.texto and "SoloB" not in la.texto


@pytest.mark.ac("AC-010-06")
def test_e2e_otro_lavadero_sesion_apuntando_a_a_con_admin_de_b_es_rechazada(mundo):
    m = mundo
    sid = sembrar(m.eng, m.a, "ServA", 30, None)
    antes = servicios(m.eng)
    for cb in (teclados.CB_SRV_MENU, teclados.CB_SRV_LISTA, teclados.CB_SRV_NUEVO,
               f"{teclados.CB_SRV_VER}{sid}", f"{teclados.CB_SRV_DESACTIVAR}{sid}"):
        bot = bot_de(m, "admin_b", activo=m.a)  # sesion manipulada hacia el lavadero A
        assert bot.toca(cb) == END
        assert bot.texto == errores.SIN_PERFIL
    assert servicios(m.eng) == antes


@pytest.mark.ac("AC-010-06")
def test_e2e_servicio_inexistente_responde_no_encontrado(mundo):
    m = mundo
    bot = bot_de(m, "admin_a")
    assert bot.toca(f"{teclados.CB_SRV_VER}{uuid4()}") == END
    assert bot.texto == errores.NO_ENCONTRADO
    assert bot_de(m, "admin_a").toca(f"{teclados.CB_SRV_DESACTIVAR}{uuid4()}") == END


# ------------------------------------------------------------------ autorizacion (BR-04)

def _forjados(sid: UUID):
    srv = {"id": str(sid), "nombre": "Objetivo", "duracion": 30, "descripcion": None, "activo": True}
    return [
        (CONF_DES, teclados.CB_SRV_OK_DES, {"servicio": srv}),
        (CONF_ACT, teclados.CB_SRV_OK_ACT, {"servicio": srv}),
        (E_CONF, teclados.CB_SRV_OK_EDITAR, {"servicio": srv, "campo": "n", "nuevo": "Hackeado"}),
        (E_CONF, teclados.CB_SRV_OK_EDITAR, {"servicio": srv, "campo": "d", "nuevo": 1}),
        (C_CONF, teclados.CB_SRV_OK_CREAR, {"nombre": "Colado", "duracion": 30, "descripcion": None}),
    ]


@pytest.mark.ac("AC-010-06")
@pytest.mark.parametrize("quien", ["cliente_a", "empleado_a"])
def test_e2e_cliente_y_empleado_reciben_acceso_denegado_en_cada_accion(mundo, quien):
    m = mundo
    sid = sembrar(m.eng, m.a, "Objetivo", 30, "d")
    antes = servicios(m.eng)
    entradas = [
        teclados.CB_SRV_MENU, teclados.CB_SRV_LISTA, f"{teclados.CB_SRV_PAG}0", teclados.CB_SRV_NUEVO,
        f"{teclados.CB_SRV_VER}{sid}", f"{teclados.CB_SRV_EDITAR}{sid}",
        f"{teclados.CB_SRV_ACTIVAR}{sid}", f"{teclados.CB_SRV_DESACTIVAR}{sid}",
    ]
    for cb in entradas:
        bot = bot_de(m, quien)
        assert bot.toca(cb) == END, cb
        assert bot.texto == errores.NO_AUTORIZADO, cb
        assert FLUJO not in bot.data or bot.data[FLUJO] == {}
    assert servicios(m.eng) == antes


@pytest.mark.ac("AC-010-06")
@pytest.mark.parametrize("quien", ["cliente_a", "empleado_a"])
def test_e2e_confirmaciones_falsificadas_de_cliente_y_empleado_nunca_escriben(mundo, quien):
    m = mundo
    sid = sembrar(m.eng, m.a, "Objetivo", 30, None)
    antes = servicios(m.eng)
    for estado, cb, flujo in _forjados(sid):
        bot = bot_de(m, quien)
        bot.estado, bot.data[FLUJO] = estado, dict(flujo)
        assert bot.toca(cb) == END, cb
        assert bot.texto == errores.NO_AUTORIZADO, cb
    # secuencia completa de texto desde un estado de creacion forjado
    bot = bot_de(m, quien)
    bot.estado = C_NOMBRE
    assert bot.escribe("Colado") == C_DURACION
    assert bot.escribe("30") == C_DESC
    assert bot.toca(teclados.CB_SRV_SIN_DESC) == C_CONF
    assert bot.toca(teclados.CB_SRV_OK_CREAR) == END
    assert bot.texto == errores.NO_AUTORIZADO
    assert servicios(m.eng) == antes


@pytest.mark.ac("AC-010-06")
def test_e2e_mutacion_sin_chequeo_de_rol_las_pruebas_de_autorizacion_lo_detectan(mundo, monkeypatch):
    """Sensibilidad: si el chequeo de rol se rompe, el cliente SI escribe, y las aserciones de arriba fallarian."""
    m = mundo
    sid = sembrar(m.eng, m.a, "Objetivo", 30, None)
    monkeypatch.setattr(type(m.ident.autorizacion), "exigir", lambda self, ctx, *roles: None)
    bot = bot_de(m, "cliente_a")
    bot.estado = CONF_DES
    bot.data[FLUJO] = {"servicio": {"id": str(sid), "nombre": "Objetivo", "duracion": 30, "descripcion": None,
                                    "activo": True}}
    bot.toca(teclados.CB_SRV_OK_DES)
    assert fila(m.eng, sid)[3] is False  # con el chequeo roto el cliente desactiva: la prueba real lo atraparia


@pytest.mark.ac("AC-010-06")
def test_e2e_administrador_desactivado_pierde_acceso(mundo):
    m = mundo
    sid = sembrar(m.eng, m.a, "S", 30, None)
    antes = servicios(m.eng)
    with m.eng.begin() as cx:
        cx.execute(text("UPDATE membresia SET activo=false WHERE id=:i"), {"i": m.mems["admin_a"]})
    for cb in (teclados.CB_SRV_MENU, f"{teclados.CB_SRV_DESACTIVAR}{sid}"):
        bot = bot_de(m, "admin_a", activo=m.a)
        assert bot.toca(cb) == END
        assert bot.texto == errores.DESACTIVADO
    assert servicios(m.eng) == antes


# ------------------------------------------------------------------ DEC-016 / AC-010-01 (nucleo)

def _reservas(eng, lav):
    with eng.connect() as cx:
        return [tuple(r) for r in cx.execute(text("SELECT * FROM reserva WHERE lavadero_id=:l ORDER BY id"),
                                             {"l": lav}).all()]


@pytest.mark.ac("AC-010-01")
@pytest.mark.ac("AC-010-04")
@pytest.mark.ac("AC-010-05")
def test_e2e_desactivar_no_modifica_reservas_existentes_y_se_oculta_para_nuevas(mundo):
    """AC-010-01 + DEC-016: reservas reales (confirmada y en atencion) de un servicio con reservas futuras."""
    m = mundo
    sid = sembrar(m.eng, m.a, "ConReservas", 45, "d")
    otro = sembrar(m.eng, m.a, "Otro", 30, None)
    with m.eng.begin() as cx:
        tip = cx.execute(text("INSERT INTO tipo_vehiculo (lavadero_id, nombre) VALUES (:l,'T') RETURNING id"),
                         {"l": m.a}).scalar_one()
        for estado, clave in (("confirmada", "e10-1"), ("en atencion", "e10-2")):
            cx.execute(text(
                "INSERT INTO reserva (lavadero_id, cliente_membresia_id, servicio_id, tipo_vehiculo_id, inicio, fin,"
                " franjas, precio, estado, clave_idempotencia) VALUES (:l,:m,:s,:t, now()+interval '3 days',"
                " now()+interval '3 days 45 minutes', 2, 12000, :e, :k)"),
                {"l": m.a, "m": m.mems["cliente_a"], "s": sid, "t": tip, "e": estado, "k": clave})
    reservas0 = _reservas(m.eng, m.a)
    assert len(reservas0) == 2

    bot = bot_de(m, "admin_a")
    bot.abrir()
    bot.toca(f"{teclados.CB_SRV_DESACTIVAR}{sid}")
    assert "reservas ya hechas no se afectan" in bot.texto  # aviso DEC-016 en la confirmacion
    bot.toca(teclados.CB_SRV_OK_DES)
    assert "Las reservas ya hechas se mantienen" in bot.texto
    assert fila(m.eng, sid)[3] is False
    assert _reservas(m.eng, m.a) == reservas0  # filas identicas, todas las columnas

    # se oculta para nuevas reservas, pero las existentes lo siguen resolviendo (activo o no)
    assert [s.id for s in m.cat.lectura.servicios_activos(m.a)] == [otro]
    assert m.cat.lectura.servicio(m.a, sid).activo is False
    assert m.cat.lectura.servicios_por_ids(m.a, {sid})[sid].nombre == "ConReservas"
    # sigue visible para el administrador (inactivo), no se borra
    lista = bot_de(m, "admin_a")
    lista.toca(teclados.CB_SRV_LISTA)
    assert "ConReservas - 45 min - inactivo" in lista.texto

    # reactivar y editar tampoco tocan las reservas (P10-05: conservan duracion/franjas/precio propios)
    b2 = bot_de(m, "admin_a")
    b2.toca(f"{teclados.CB_SRV_ACTIVAR}{sid}")
    b2.toca(teclados.CB_SRV_OK_ACT)
    assert fila(m.eng, sid)[3] is True
    assert _reservas(m.eng, m.a) == reservas0
    assert {s.id for s in m.cat.lectura.servicios_activos(m.a)} == {sid, otro}
    assert editar_ui(bot_de(m, "admin_a"), sid, "d", "90") == MENU
    assert _reservas(m.eng, m.a) == reservas0
    assert fila(m.eng, sid)[2] == 90


# ------------------------------------------------------------------ paginacion y limite 4096 (BR-21)

def _sembrar_largos(eng, lav, k: int):
    return [sembrar(eng, lav, f"{i:02d}" + "ñ" * 118, 30 + i, None, activo=(i % 4 != 0)) for i in range(k)]


def test_e2e_listado_de_25_servicios_con_nombres_de_120_pagina_de_a_10_bajo_4096(mundo):
    m = mundo
    ids = _sembrar_largos(m.eng, m.a, 25)
    bot = bot_de(m, "admin_a")
    bot.abrir()
    assert bot.toca(teclados.CB_SRV_LISTA) == LISTA
    vistos = []
    for pagina, esperados in ((0, 10), (1, 10), (2, 5)):
        if pagina:
            assert bot.toca(f"{teclados.CB_SRV_PAG}{pagina}") == LISTA
        assert f"pagina {pagina + 1} de 3, 25 en total" in bot.texto
        lineas = bot.texto.splitlines()[1:-1]
        assert len(lineas) == esperados
        assert len(bot.texto) <= 4096
        assert all(len(ln) <= 4096 for ln in lineas)
        ver = [b for b in bot.botones if b.startswith(teclados.CB_SRV_VER)]
        assert len(ver) == esperados
        assert all(len(e) <= 40 for e in bot.etiquetas if e.startswith("0") or e.startswith("1") or e.startswith("2"))
        vistos += [UUID(b.removeprefix(teclados.CB_SRV_VER)) for b in ver]
        assert (f"{teclados.CB_SRV_PAG}{pagina + 1}" in bot.botones) == (pagina < 2)
        assert (f"{teclados.CB_SRV_PAG}{pagina - 1}" in bot.botones) == (pagina > 0)
    assert vistos == ids  # orden por nombre, cada servicio una vez, ninguno omitido
    assert bot.toca(f"{teclados.CB_SRV_PAG}999") == LISTA  # fuera de rango se acota
    assert "pagina 3 de 3" in bot.texto
    # activos e inactivos conviven en la lista
    assert "inactivo" in bot.texto


@pytest.mark.parametrize("k,paginas", [(10, 1), (11, 2)])
def test_e2e_listado_limite_de_10_no_pagina_y_11_si(mundo, k, paginas):
    m = mundo
    _sembrar_largos(m.eng, m.a, k)
    bot = bot_de(m, "admin_a")
    bot.toca(teclados.CB_SRV_LISTA)
    assert f"pagina 1 de {paginas}, {k} en total" in bot.texto
    assert (f"{teclados.CB_SRV_PAG}1" in bot.botones) == (paginas == 2)
    assert len(bot.texto) <= 4096


def test_e2e_mensajes_de_maxima_longitud_caben_en_un_mensaje(mundo):
    m = mundo
    sid = sembrar(m.eng, m.a, "N" * 120, 1440, "d" * 1000)
    bot = bot_de(m, "admin_a")
    bot.abrir()
    bot.toca(f"{teclados.CB_SRV_VER}{sid}")
    assert "d" * 1000 in bot.texto and len(bot.texto) <= 4096
    bot.toca(f"{teclados.CB_SRV_EDITAR}{sid}")
    bot.toca(f"{teclados.CB_SRV_CAMPO}p")
    bot.escribe("e" * 1000)
    assert len(bot.texto) <= 4096 and "d" * 1000 in bot.texto and "e" * 1000 in bot.texto
    b2 = bot_de(m, "admin_a")
    b2.toca(teclados.CB_SRV_NUEVO)
    b2.escribe("N" * 120)
    b2.escribe("1440")
    b2.escribe("d" * 1000)
    assert len(b2.texto) <= 4096


def test_e2e_lista_vacia_ofrece_crear(mundo):
    m = mundo
    bot = bot_de(m, "admin_a")
    bot.abrir()
    assert bot.toca(teclados.CB_SRV_LISTA) == MENU
    assert bot.texto == mensajes.SRV_SIN_SERVICIOS and teclados.CB_SRV_NUEVO in bot.botones


# ------------------------------------------------------------------ ids nunca en textos

def test_e2e_ningun_texto_ni_boton_visible_contiene_un_uuid_en_todo_el_ciclo(mundo):
    """La comprobacion vive en Bot._enviar; aqui se recorre el ciclo completo y se afirma que los ids
    SI viajan en callback_data (si no, la comprobacion seria vacua)."""
    m = mundo
    bot = bot_de(m, "admin_a")
    bot.abrir()
    crear_ui(bot, "Ciclo", "30", "desc")
    bot.toca(teclados.CB_SRV_LISTA)
    (ver,) = [b for b in bot.botones if b.startswith(teclados.CB_SRV_VER)]
    assert _UUID.search(ver)  # el id esta en callback_data...
    assert not any(_UUID.search(e) for e in bot.etiquetas) and not _UUID.search(bot.texto)  # ...no a la vista
    sid = UUID(ver.removeprefix(teclados.CB_SRV_VER))
    bot.toca(ver)
    assert not _UUID.search(bot.texto)
    editar_ui(bot, sid, "n", "Ciclo 2")
    bot.toca(f"{teclados.CB_SRV_DESACTIVAR}{sid}")
    bot.toca(teclados.CB_SRV_OK_DES)
    bot_de(m, "admin_b").toca(ver)  # error no encontrado
    assert bot_de(m, "cliente_a").toca(ver) == END  # error de acceso
    assert not _UUID.search(mensajes.srv_creado("x")) and str(m.a) not in "".join(bot.etiquetas)
