"""E2E SPEC-011: ConversationHandler real de Tipos de vehiculo y Tarifas (Update falso) + casos de uso reales +
PostgreSQL real. Cada prueba verifica el estado persistido en la base, no solo el mensaje.

Comprobaciones transversales en `Bot._enviar` (aplican a TODAS las pruebas): ningun texto ni boton enviado contiene
un UUID (ids solo en callback_data), todo callback_data cabe en 64 bytes, ningun mensaje supera 4096 caracteres
(BR-21) y ningun texto/etiqueta contiene mojibake (p. ej. "â—€" en lugar de "◀").

El despacho imita a python-telegram-bot: sin estado solo atienden los entry_points de la conversacion; con estado,
sus `states[estado]` y despues los `fallbacks`; si ningun handler de la conversacion atiende el update, lo recibe el
handler global de Cancelar (`crear_handlers_navegacion`), como en `app.py`.
"""
from __future__ import annotations

import asyncio
import re
from dataclasses import replace
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker
from telegram.ext import ConversationHandler

from src.bootstrap.container import componer_catalogo, componer_identidad
from src.interfaces.telegram import emojis, errores, mensajes, teclados
from src.interfaces.telegram.handlers import comun
from src.interfaces.telegram.handlers.navegacion import crear_handlers_navegacion
from src.interfaces.telegram.handlers.tipos_tarifas import (
    C_CONF,
    C_NOMBRE,
    CONF_ACT,
    CONF_DES,
    DETALLE,
    E_CONF,
    E_VALOR,
    FLUJO,
    LISTA,
    MENU,
    R_CONF,
    R_PRECIO,
    R_SERVICIOS,
    R_TIPOS,
    crear_handlers_tipos_tarifas,
)
from src.modules.catalogo.domain.errores import ErrorGuardado
from src.shared.errores import NoEncontrado
from tests.helpers_telegram import TextoVisible, visibles

TG = 970_000_000 + (uuid4().int % 1_000_000) * 1000
_UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
_MOJIBAKE = re.compile("[ÃâÂ€�]")  # Ã â Â € y el caracter de reemplazo
END = ConversationHandler.END
ANTERIOR = "◀️ Anterior"
SIGUIENTE = "Siguiente ▶️"
PRECIO_MAX = 10_000_000


class Bot:
    """Un usuario de Telegram: toca botones y escribe texto/comandos contra los handlers reales."""

    def __init__(self, ident, catalogo, tid: int, activo: UUID | None = None, data: dict | None = None) -> None:
        (self.conv,) = crear_handlers_tipos_tarifas(ident, catalogo)
        self.globales = crear_handlers_navegacion(ident)  # Cancelar sin conversacion (estado perdido)
        self.tid = tid
        self.data: dict = data if data is not None else ({comun.LAVADERO_ACTIVO: str(activo)} if activo else {})
        self.estado: int | None = None
        self.msg = None

    @staticmethod
    def _atiende(h, data, texto) -> bool:
        if data is not None:
            return hasattr(h, "pattern") and h.pattern is not None and h.pattern.match(data) is not None
        if texto is not None and texto.startswith("/"):
            return type(h).__name__ == "CommandHandler" and texto[1:] in h.commands
        return texto is not None and type(h).__name__ == "MessageHandler"

    def _handler(self, data, texto):
        grupos = [self.conv.entry_points] if self.estado is None else [
            self.conv.states[self.estado], self.conv.fallbacks]
        for g in (*grupos, self.globales):
            for h in g:
                if self._atiende(h, data, texto):
                    return h
        return None

    def hay_handler(self, data=None, texto=None) -> bool:
        return self._handler(data, texto) is not None

    def _enviar(self, data=None, texto=None) -> int | None:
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
        if h in self.globales:  # el handler global no toca la conversacion
            pass
        else:
            self.estado = None if res == END else res
        for c in msg.reply_text.call_args_list:  # transversales
            assert not _UUID.search(c.args[0]), f"UUID en texto al usuario: {c.args[0]!r}"
            assert len(c.args[0]) <= 4096, f"mensaje de {len(c.args[0])} caracteres"
            assert not _MOJIBAKE.search(c.args[0]), f"mojibake en texto: {c.args[0]!r}"
            mk = c.kwargs.get("reply_markup")
            for fila in (mk.inline_keyboard if mk else []):
                for b in fila:
                    assert not _UUID.search(b.text), f"UUID en boton: {b.text!r}"
                    assert not _MOJIBAKE.search(b.text), f"mojibake en boton: {b.text!r}"
                    assert len(b.callback_data.encode()) <= 64, b.callback_data
        return res

    def toca(self, data: str):
        return self._enviar(data=data)

    def escribe(self, texto: str):
        return self._enviar(texto=texto)

    @property
    def texto(self) -> str:
        return TextoVisible(self.msg.reply_text.call_args.args[0])

    @property
    def textos(self) -> list[str]:
        """Todos los mensajes de la ultima interaccion, en orden."""
        return visibles(c.args[0] for c in self.msg.reply_text.call_args_list)

    @property
    def botones(self) -> list[str]:
        mk = self.msg.reply_text.call_args.kwargs.get("reply_markup")
        return [b.callback_data for fila in mk.inline_keyboard for b in fila] if mk else []

    @property
    def etiquetas(self) -> list[str]:
        mk = self.msg.reply_text.call_args.kwargs.get("reply_markup")
        return visibles(b.text for fila in mk.inline_keyboard for b in fila) if mk else []


@pytest.fixture
def mundo(engine):
    with engine.begin() as cx:
        a = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('E11-A') RETURNING id")).scalar_one()
        b = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('E11-B') RETURNING id")).scalar_one()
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
        for t in ("reserva", "tarifa", "servicio", "tipo_vehiculo"):
            cx.execute(text(f"DELETE FROM {t} WHERE lavadero_id IN (:a,:b)"), {"a": a, "b": b})
        cx.execute(text("DELETE FROM membresia WHERE lavadero_id IN (:a,:b)"), {"a": a, "b": b})
        cx.execute(text("DELETE FROM usuario WHERE telegram_id BETWEEN :i AND :f"), {"i": TG, "f": TG + 999})
        cx.execute(text("DELETE FROM lavadero WHERE id IN (:a,:b)"), {"a": a, "b": b})


def bot_de(m, quien: str, cat=None, **kw) -> Bot:
    return Bot(m.ident, cat or m.cat, m.ids[quien], **kw)


# ------------------------------------------------------------------ siembra y fotos de la base

def foto(m) -> tuple:
    """Foto COMPLETA (todas las columnas) de servicio, tipo_vehiculo y tarifa de A y B; antes/despues."""
    out = []
    with m.eng.connect() as cx:
        for t in ("servicio", "tipo_vehiculo", "tarifa"):
            out.append([tuple(r) for r in cx.execute(
                text(f"SELECT * FROM {t} WHERE lavadero_id IN (:a,:b) ORDER BY id"), {"a": m.a, "b": m.b}).all()])
    return tuple(out)


def tipos_de(m, lav) -> list[tuple]:
    with m.eng.connect() as cx:
        return [tuple(r) for r in cx.execute(
            text("SELECT nombre, activo, lavadero_id FROM tipo_vehiculo WHERE lavadero_id=:l ORDER BY nombre, id"),
            {"l": lav}).all()]


def fila_tipo(eng, tid):
    with eng.connect() as cx:
        return cx.execute(text("SELECT nombre, activo, lavadero_id FROM tipo_vehiculo WHERE id=:i"),
                          {"i": tid}).one_or_none()


def precio_de(eng, sid, tid):
    with eng.connect() as cx:
        return cx.execute(text("SELECT precio FROM tarifa WHERE servicio_id=:s AND tipo_vehiculo_id=:t"),
                          {"s": sid, "t": tid}).scalar_one_or_none()


def n_tarifas(eng, lav) -> int:
    with eng.connect() as cx:
        return cx.execute(text("SELECT count(*) FROM tarifa WHERE lavadero_id=:l"), {"l": lav}).scalar_one()


def sembrar_srv(eng, lav, nombre="Lavado", activo=True, dur=45) -> UUID:
    with eng.begin() as cx:
        return cx.execute(text(
            "INSERT INTO servicio (lavadero_id, nombre, duracion_min, activo) VALUES (:l,:n,:m,:a) RETURNING id"),
            {"l": lav, "n": nombre, "m": dur, "a": activo}).scalar_one()


def sembrar_tipo(eng, lav, nombre="Moto", activo=True) -> UUID:
    with eng.begin() as cx:
        return cx.execute(text(
            "INSERT INTO tipo_vehiculo (lavadero_id, nombre, activo) VALUES (:l,:n,:a) RETURNING id"),
            {"l": lav, "n": nombre, "a": activo}).scalar_one()


def sembrar_tarifa(eng, lav, sid, tid, precio: int) -> None:
    with eng.begin() as cx:
        cx.execute(text("INSERT INTO tarifa (lavadero_id, servicio_id, tipo_vehiculo_id, precio) "
                        "VALUES (:l,:s,:t,:p)"), {"l": lav, "s": sid, "t": tid, "p": precio})


def reservas(eng, lav) -> list[tuple]:
    with eng.connect() as cx:
        return [tuple(r) for r in cx.execute(text("SELECT * FROM reserva WHERE lavadero_id=:l ORDER BY id"),
                                             {"l": lav}).all()]


def sembrar_reservas(m, sid, tid, precio=12000) -> list[tuple]:
    with m.eng.begin() as cx:
        for estado, clave in (("confirmada", "e11-1"), ("en atencion", "e11-2"), ("finalizada", "e11-3"),
                              ("cancelada", "e11-4")):
            cx.execute(text(
                "INSERT INTO reserva (lavadero_id, cliente_membresia_id, servicio_id, tipo_vehiculo_id, inicio, fin,"
                " franjas, precio, estado, clave_idempotencia) VALUES (:l,:m,:s,:t, now()+interval '3 days',"
                " now()+interval '3 days 45 minutes', 2, :p, :e, :k)"),
                {"l": m.a, "m": m.mems["cliente_a"], "s": sid, "t": tid, "p": precio, "e": estado, "k": clave})
    r = reservas(m.eng, m.a)
    assert len(r) == 4
    return r


# ------------------------------------------------------------------ flujos de UI

def crear_ui(bot: Bot, nombre: str) -> int:
    assert bot.toca(teclados.CB_TIP_NUEVO) == C_NOMBRE
    assert bot.escribe(nombre) == C_CONF
    return bot.toca(teclados.CB_TIP_OK_CREAR)


def editar_ui(bot: Bot, tid: UUID, nombre: str) -> int:
    assert bot.toca(f"{teclados.CB_TIP_EDITAR}{tid}") == E_VALOR
    assert bot.escribe(nombre) == E_CONF
    return bot.toca(teclados.CB_TIP_OK_EDITAR)


def definir_ui(bot: Bot, sid: UUID, tid: UUID, precio: str) -> int:
    assert bot.toca(f"{teclados.CB_TAR_SERV}{sid}") == R_TIPOS
    assert bot.toca(f"{teclados.CB_TAR_TIPO}{tid}") == R_PRECIO
    assert bot.escribe(precio) == R_CONF
    return bot.toca(teclados.CB_TAR_OK)


def cambiar_estado_ui(bot: Bot, tid: UUID, activar: bool) -> int:
    pedir, ok = (teclados.CB_TIP_ACTIVAR, teclados.CB_TIP_OK_ACT) if activar else (
        teclados.CB_TIP_DESACTIVAR, teclados.CB_TIP_OK_DES)
    assert bot.toca(f"{pedir}{tid}") == (CONF_ACT if activar else CONF_DES)
    return bot.toca(ok)


# ================================================================== AC-011-04 crear

@pytest.mark.ac("AC-011-04")
def test_e2e_crear_tipo_persiste_activo_en_el_lavadero_y_normaliza(mundo):
    m = mundo
    bot = bot_de(m, "admin_a")  # sin enlace en sesion: unica membresia (DEC-020)
    assert bot.toca(teclados.CB_CAT_MENU) == END
    assert tipos_de(m, m.a) == []
    assert crear_ui(bot, "  Camioneta   doble   cabina  ") == MENU
    assert bot.texto == mensajes.tip_creado("Camioneta doble cabina")
    assert tipos_de(m, m.a) == [("Camioneta doble cabina", True, m.a)]
    assert tipos_de(m, m.b) == []
    assert bot.data[FLUJO] == {}  # flujo reiniciado, sin residuos


@pytest.mark.ac("AC-011-04")
def test_e2e_crear_tipo_acepta_120_caracteres_y_nombres_repetidos(mundo):
    m = mundo
    bot = bot_de(m, "admin_a")
    assert crear_ui(bot, "N" * 120) == MENU
    assert crear_ui(bot, "Moto") == MENU
    assert crear_ui(bot, "Moto") == MENU  # DEC-025: repetidos permitidos
    filas = tipos_de(m, m.a)
    assert sorted(f[0] for f in filas) == sorted(["N" * 120, "Moto", "Moto"])
    assert all(f[1] is True and f[2] == m.a for f in filas)


@pytest.mark.ac("AC-011-04")
def test_e2e_crear_tipo_no_escribe_hasta_confirmar(mundo):
    m = mundo
    bot = bot_de(m, "admin_a")
    bot.toca(teclados.CB_TIP_NUEVO)
    assert bot.escribe("Pendiente") == C_CONF
    assert bot.texto == mensajes.tip_confirmar_crear("Pendiente")
    assert tipos_de(m, m.a) == []  # aun no
    assert bot.toca(teclados.CB_TIP_OK_CREAR) == MENU
    assert len(tipos_de(m, m.a)) == 1


@pytest.mark.ac("AC-011-04")
def test_e2e_error_al_guardar_el_tipo_informa_y_permite_reintentar_sin_duplicar(mundo):
    """HU-A03 flujo de excepcion: el primer guardado falla, el reintento desde la misma confirmacion funciona."""
    m = mundo
    real = m.cat.crear_tipo
    llamadas = []

    def inestable(cmd, ctx):
        llamadas.append(1)
        if len(llamadas) == 1:
            raise ErrorGuardado("fallo tecnico")
        return real(cmd, ctx)

    bot = bot_de(m, "admin_a", cat=replace(m.cat, crear_tipo=inestable))
    bot.toca(teclados.CB_TIP_NUEVO)
    bot.escribe("Reintento")
    assert bot.toca(teclados.CB_TIP_OK_CREAR) == C_CONF  # sigue en la confirmacion
    assert bot.texto == mensajes.CAT_ERROR_GUARDADO
    assert tipos_de(m, m.a) == []
    assert bot.toca(teclados.CB_TIP_OK_CREAR) == MENU
    assert [t[0] for t in tipos_de(m, m.a)] == ["Reintento"]


# ================================================================== AC-011-05 / 06 nombre y edicion

@pytest.mark.ac("AC-011-05")
@pytest.mark.parametrize("malo", ["", "   ", "x" * 121, "a" * 500])
def test_e2e_crear_nombre_invalido_repite_el_paso_y_no_guarda(mundo, malo):
    m = mundo
    antes = foto(m)
    bot = bot_de(m, "admin_a")
    assert bot.toca(teclados.CB_TIP_NUEVO) == C_NOMBRE
    assert bot.escribe(malo) == C_NOMBRE
    assert mensajes.TIP_PEDIR_NOMBRE in bot.texto and bot.texto != mensajes.TIP_PEDIR_NOMBRE  # motivo + se repite
    assert "nombre" not in bot.data[FLUJO]
    assert foto(m) == antes
    assert bot.hay_handler(teclados.CB_TIP_OK_CREAR) is False  # no hay "Crear" vigente con un dato no valido
    assert bot.escribe("Valido") == C_CONF  # y el reintento funciona desde el mismo flujo
    assert bot.toca(teclados.CB_TIP_OK_CREAR) == MENU
    assert [t[0] for t in tipos_de(m, m.a)] == ["Valido"]


@pytest.mark.ac("AC-011-05")
@pytest.mark.parametrize("malo", ["", "   ", "x" * 121])
def test_e2e_editar_nombre_invalido_repite_el_paso_y_no_toca_la_base(mundo, malo):
    m = mundo
    tid = sembrar_tipo(m.eng, m.a, "Estable")
    antes = foto(m)
    bot = bot_de(m, "admin_a")
    assert bot.toca(f"{teclados.CB_TIP_EDITAR}{tid}") == E_VALOR
    assert bot.escribe(malo) == E_VALOR
    assert mensajes.TIP_PEDIR_NOMBRE_EDIT in bot.texto and bot.texto != mensajes.TIP_PEDIR_NOMBRE_EDIT
    assert "nuevo" not in bot.data[FLUJO]
    assert foto(m) == antes
    assert bot.hay_handler(teclados.CB_TIP_OK_EDITAR) is False
    assert bot.escribe("Corregido") == E_CONF
    assert bot.toca(teclados.CB_TIP_OK_EDITAR) == MENU
    assert fila_tipo(m.eng, tid)[0] == "Corregido"


@pytest.mark.ac("AC-011-06")
def test_e2e_editar_nombre_reemplaza_conserva_estado_y_no_toca_otros_tipos(mundo):
    m = mundo
    inactivo = sembrar_tipo(m.eng, m.a, "Viejo", activo=False)
    otro = sembrar_tipo(m.eng, m.a, "Otro")
    otro_b = sembrar_tipo(m.eng, m.b, "Viejo")
    bot = bot_de(m, "admin_a")
    assert editar_ui(bot, inactivo, "  Nuevo   nombre ") == MENU
    assert bot.texto == mensajes.tip_editado("Nuevo nombre")
    assert fila_tipo(m.eng, inactivo) == ("Nuevo nombre", False, m.a)  # activo no cambia
    assert fila_tipo(m.eng, otro) == ("Otro", True, m.a)
    assert fila_tipo(m.eng, otro_b) == ("Viejo", True, m.b)


@pytest.mark.ac("AC-011-06")
def test_e2e_editar_no_escribe_hasta_confirmar(mundo):
    m = mundo
    tid = sembrar_tipo(m.eng, m.a, "Antes")
    bot = bot_de(m, "admin_a")
    bot.toca(f"{teclados.CB_TIP_EDITAR}{tid}")
    assert bot.escribe("Despues") == E_CONF
    assert bot.texto == mensajes.tip_confirmar_editar("Antes", "Despues")
    assert fila_tipo(m.eng, tid)[0] == "Antes"
    assert bot.toca(teclados.CB_TIP_OK_EDITAR) == MENU
    assert fila_tipo(m.eng, tid)[0] == "Despues"


# ================================================================== AC-011-07 / 01 activar y desactivar

@pytest.mark.ac("AC-011-07")
def test_e2e_desactivar_y_activar_son_idempotentes_reversibles_y_nunca_borran(mundo):
    m = mundo
    tid = sembrar_tipo(m.eng, m.a, "Toggle")
    bot = bot_de(m, "admin_a")
    assert bot.toca(f"{teclados.CB_TIP_DESACTIVAR}{tid}") == CONF_DES
    assert bot.texto == mensajes.tip_confirmar_desactivar("Toggle")
    assert fila_tipo(m.eng, tid)[1] is True  # sin confirmar no cambia
    for _ in range(2):  # el segundo viene de una pantalla vieja: no da error ni cambia nada mas
        assert cambiar_estado_ui(bot, tid, activar=False) == MENU
        assert bot.texto == mensajes.tip_desactivado("Toggle")
        assert fila_tipo(m.eng, tid) == ("Toggle", False, m.a)
    for _ in range(2):
        assert cambiar_estado_ui(bot, tid, activar=True) == MENU
        assert bot.texto == mensajes.tip_activado("Toggle")
        assert fila_tipo(m.eng, tid) == ("Toggle", True, m.a)
    assert cambiar_estado_ui(bot, tid, activar=False) == MENU  # reversible de nuevo
    assert fila_tipo(m.eng, tid)[1] is False
    assert len(tipos_de(m, m.a)) == 1  # nunca se borra (DEC-026)


@pytest.mark.ac("AC-011-07")
def test_e2e_detalle_ofrece_activar_o_desactivar_segun_el_estado(mundo):
    m = mundo
    on = sembrar_tipo(m.eng, m.a, "On")
    off = sembrar_tipo(m.eng, m.a, "Off", activo=False)
    bot = bot_de(m, "admin_a")
    assert bot.toca(f"{teclados.CB_TIP_VER}{on}") == DETALLE
    assert f"{teclados.CB_TIP_DESACTIVAR}{on}" in bot.botones and f"{teclados.CB_TIP_ACTIVAR}{on}" not in bot.botones
    assert "Estado: activo" in bot.texto
    assert bot.toca(f"{teclados.CB_TIP_VER}{off}") == DETALLE
    assert f"{teclados.CB_TIP_ACTIVAR}{off}" in bot.botones and f"{teclados.CB_TIP_DESACTIVAR}{off}" not in bot.botones
    assert "Estado: inactivo" in bot.texto


@pytest.mark.ac("AC-011-01")
@pytest.mark.ac("AC-011-07")
def test_e2e_desactivar_tipo_con_reservas_futuras_avisa_y_no_modifica_ninguna_columna(mundo):
    """DEC-016 con reservas reales (confirmada, en atencion, finalizada, cancelada) de un tipo con tarifa."""
    m = mundo
    sid = sembrar_srv(m.eng, m.a, "Lavado")
    tid = sembrar_tipo(m.eng, m.a, "Camioneta")
    sembrar_tarifa(m.eng, m.a, sid, tid, 15000)
    r0 = sembrar_reservas(m, sid, tid, precio=12000)
    bot = bot_de(m, "admin_a")
    bot.toca(f"{teclados.CB_TIP_DESACTIVAR}{tid}")
    assert mensajes.TIP_AVISO_DESACTIVAR in bot.texto  # aviso fijo de DEC-016 en la confirmacion
    assert reservas(m.eng, m.a) == r0
    assert bot.toca(teclados.CB_TIP_OK_DES) == MENU
    assert "Las reservas ya hechas se atienden normalmente" in bot.texto
    assert fila_tipo(m.eng, tid)[1] is False
    assert reservas(m.eng, m.a) == r0  # filas identicas, todas las columnas (incluido precio)
    assert precio_de(m.eng, sid, tid) == Decimal(15000)  # la tarifa se conserva
    # sigue visible para el administrador (inactivo) y las reservas lo siguen resolviendo
    lista = bot_de(m, "admin_a")
    lista.toca(teclados.CB_TIP_LISTA)
    assert "Camioneta - inactivo" in lista.texto
    assert m.cat.lectura.tipo_vehiculo(m.a, tid).activo is False
    # reactivar tampoco toca las reservas
    assert cambiar_estado_ui(bot_de(m, "admin_a"), tid, activar=True) == MENU
    assert fila_tipo(m.eng, tid)[1] is True
    assert reservas(m.eng, m.a) == r0


@pytest.mark.ac("AC-011-06")
@pytest.mark.ac("AC-011-07")
def test_e2e_editar_nombre_y_reactivar_no_modifican_reservas_existentes(mundo):
    m = mundo
    sid = sembrar_srv(m.eng, m.a)
    tid = sembrar_tipo(m.eng, m.a, "Auto", activo=False)
    sembrar_tarifa(m.eng, m.a, sid, tid, 9000)
    r0 = sembrar_reservas(m, sid, tid, precio=7777)
    bot = bot_de(m, "admin_a")
    assert editar_ui(bot, tid, "Automovil") == MENU
    assert reservas(m.eng, m.a) == r0
    assert cambiar_estado_ui(bot, tid, activar=True) == MENU
    assert reservas(m.eng, m.a) == r0
    assert fila_tipo(m.eng, tid) == ("Automovil", True, m.a)


# ================================================================== AC-011-02 / 03 / 10 tarifas

@pytest.mark.ac("AC-011-02")
def test_e2e_definir_tarifa_persiste_el_precio_del_par_con_el_lavadero(mundo):
    m = mundo
    sid = sembrar_srv(m.eng, m.a, "Lavado")
    t1, t2 = sembrar_tipo(m.eng, m.a, "Auto"), sembrar_tipo(m.eng, m.a, "Moto")
    bot = bot_de(m, "admin_a")
    assert bot.toca(teclados.CB_TAR_MENU) == R_SERVICIOS
    assert bot.toca(f"{teclados.CB_TAR_SERV}{sid}") == R_TIPOS
    assert "Sin tarifa" in bot.texto and "$" not in bot.texto
    assert bot.toca(f"{teclados.CB_TAR_TIPO}{t1}") == R_PRECIO
    assert "Sin tarifa definida." in bot.texto
    assert bot.escribe("15000") == R_CONF
    assert precio_de(m.eng, sid, t1) is None  # aun no se guarda
    assert bot.toca(teclados.CB_TAR_OK) == MENU
    assert bot.texto == mensajes.tar_guardada("Lavado", "Auto", 15000) and "$15.000" in bot.texto
    assert precio_de(m.eng, sid, t1) == Decimal(15000)
    assert precio_de(m.eng, sid, t2) is None  # el otro tipo sigue sin tarifa
    with m.eng.connect() as cx:
        assert cx.execute(text("SELECT lavadero_id FROM tarifa WHERE servicio_id=:s AND tipo_vehiculo_id=:t"),
                          {"s": sid, "t": t1}).scalar_one() == m.a
    assert n_tarifas(m.eng, m.a) == 1 and n_tarifas(m.eng, m.b) == 0


@pytest.mark.ac("AC-011-02")
@pytest.mark.ac("AC-011-10")
@pytest.mark.parametrize("valor", ["1", "10000000", "  2500  "])
def test_e2e_precio_en_los_limites_validos_se_acepta(mundo, valor):
    m = mundo
    sid, tid = sembrar_srv(m.eng, m.a), sembrar_tipo(m.eng, m.a)
    assert definir_ui(bot_de(m, "admin_a"), sid, tid, valor) == MENU
    assert precio_de(m.eng, sid, tid) == Decimal(valor.strip())


_NO_NUMERICOS = ["abc", "-5", "0", "-1", "", "   ", "0000", "+5", "12abc", "١٥٠٠٠"]
_NO_ENTEROS_O_GRANDES = ["15.000", "$15000", "1e3", "15000.5", "1.5", "15,5", "15 000", "10000001",
                         "99999999999999999999"]


def _rechaza_precio(m, valor):
    sid, tid = sembrar_srv(m.eng, m.a), sembrar_tipo(m.eng, m.a)
    sembrar_tarifa(m.eng, m.a, sid, tid, 5000)
    antes = foto(m)
    bot = bot_de(m, "admin_a")
    assert bot.toca(f"{teclados.CB_TAR_SERV}{sid}") == R_TIPOS
    assert bot.toca(f"{teclados.CB_TAR_TIPO}{tid}") == R_PRECIO
    assert bot.escribe(valor) == R_PRECIO  # repite ESE paso
    assert mensajes.TAR_PEDIR_PRECIO in bot.texto and bot.texto != mensajes.TAR_PEDIR_PRECIO  # motivo informado
    assert "precio" not in bot.data[FLUJO]["tar"]
    assert bot.hay_handler(teclados.CB_TAR_OK) is False  # sin "Guardar tarifa" vigente
    assert foto(m) == antes
    assert bot.escribe("6000") == R_CONF  # el reintento valido funciona desde el mismo flujo
    assert bot.toca(teclados.CB_TAR_OK) == MENU
    assert precio_de(m.eng, sid, tid) == Decimal(6000)


@pytest.mark.ac("AC-011-03")
@pytest.mark.parametrize("valor", _NO_NUMERICOS)
def test_e2e_precio_negativo_cero_o_no_numerico_se_rechaza_en_el_paso(mundo, valor):
    _rechaza_precio(mundo, valor)


@pytest.mark.ac("AC-011-10")
@pytest.mark.parametrize("valor", _NO_ENTEROS_O_GRANDES)
def test_e2e_precio_no_entero_o_mayor_al_maximo_se_rechaza_con_motivo(mundo, valor):
    _rechaza_precio(mundo, valor)


@pytest.mark.ac("AC-011-10")
def test_e2e_precio_sobre_el_maximo_informa_el_tope(mundo):
    m = mundo
    sid, tid = sembrar_srv(m.eng, m.a), sembrar_tipo(m.eng, m.a)
    bot = bot_de(m, "admin_a")
    bot.toca(f"{teclados.CB_TAR_SERV}{sid}")
    bot.toca(f"{teclados.CB_TAR_TIPO}{tid}")
    bot.escribe(str(PRECIO_MAX + 1))
    assert "10000000" in bot.texto  # informa el motivo (tope)
    bot.escribe("1.5")
    assert "entero" in bot.texto
    assert n_tarifas(m.eng, m.a) == 0


@pytest.mark.ac("AC-011-02")
def test_e2e_error_al_guardar_la_tarifa_informa_y_permite_reintentar(mundo):
    """HU-A04 flujo de excepcion."""
    m = mundo
    sid, tid = sembrar_srv(m.eng, m.a), sembrar_tipo(m.eng, m.a)
    real = m.cat.definir_tarifa
    llamadas = []

    def inestable(cmd, ctx):
        llamadas.append(1)
        if len(llamadas) == 1:
            raise ErrorGuardado("fallo tecnico")
        return real(cmd, ctx)

    bot = bot_de(m, "admin_a", cat=replace(m.cat, definir_tarifa=inestable))
    bot.toca(f"{teclados.CB_TAR_SERV}{sid}")
    bot.toca(f"{teclados.CB_TAR_TIPO}{tid}")
    bot.escribe("8000")
    assert bot.toca(teclados.CB_TAR_OK) == R_CONF
    assert bot.texto == mensajes.CAT_ERROR_GUARDADO
    assert n_tarifas(m.eng, m.a) == 0
    assert bot.toca(teclados.CB_TAR_OK) == MENU
    assert precio_de(m.eng, sid, tid) == Decimal(8000) and n_tarifas(m.eng, m.a) == 1


@pytest.mark.ac("AC-011-08")
def test_e2e_editar_tarifa_reemplaza_el_valor_sin_duplicar_el_par(mundo):
    m = mundo
    sid, tid = sembrar_srv(m.eng, m.a, "Lavado"), sembrar_tipo(m.eng, m.a, "Auto")
    sembrar_tarifa(m.eng, m.a, sid, tid, 15000)
    bot = bot_de(m, "admin_a")
    bot.toca(f"{teclados.CB_TAR_SERV}{sid}")
    assert "$15.000" in bot.texto
    bot.toca(f"{teclados.CB_TAR_TIPO}{tid}")
    assert "Precio actual: $15.000." in bot.texto
    bot.escribe("18000")
    assert bot.texto == mensajes.tar_confirmar("Lavado", "Auto", 15000, 18000)  # Antes/Ahora
    assert precio_de(m.eng, sid, tid) == Decimal(15000)  # aun no
    assert bot.toca(teclados.CB_TAR_OK) == MENU
    assert precio_de(m.eng, sid, tid) == Decimal(18000)
    assert n_tarifas(m.eng, m.a) == 1  # reemplaza, no agrega (DEC-027)
    # y de nuevo hacia abajo, desde un Bot nuevo (sin estado)
    assert definir_ui(bot_de(m, "admin_a"), sid, tid, "1") == MENU
    assert precio_de(m.eng, sid, tid) == Decimal(1) and n_tarifas(m.eng, m.a) == 1


@pytest.mark.ac("AC-011-08")
@pytest.mark.ac("AC-011-11")
def test_e2e_editar_tarifa_no_modifica_reservas_ni_con_tipo_o_servicio_inactivo(mundo):
    """DEC-027 + DEC-028 con reservas reales: conservan el precio con el que se hicieron (todas las columnas)."""
    m = mundo
    sid, tid = sembrar_srv(m.eng, m.a, "Lavado"), sembrar_tipo(m.eng, m.a, "Auto")
    sembrar_tarifa(m.eng, m.a, sid, tid, 15000)
    r0 = sembrar_reservas(m, sid, tid, precio=12000)
    assert definir_ui(bot_de(m, "admin_a"), sid, tid, "18000") == MENU
    assert precio_de(m.eng, sid, tid) == Decimal(18000)
    assert reservas(m.eng, m.a) == r0  # el precio de las reservas sigue en 12000
    cambiar_estado_ui(bot_de(m, "admin_a"), tid, activar=False)  # tipo inactivo
    assert definir_ui(bot_de(m, "admin_a"), sid, tid, "20000") == MENU
    with m.eng.begin() as cx:
        cx.execute(text("UPDATE servicio SET activo=false WHERE id=:s"), {"s": sid})  # servicio inactivo
    assert definir_ui(bot_de(m, "admin_a"), sid, tid, "21000") == MENU
    assert precio_de(m.eng, sid, tid) == Decimal(21000)
    assert reservas(m.eng, m.a) == r0


@pytest.mark.ac("AC-011-11")
def test_e2e_tarifa_de_servicio_y_tipo_inactivos_se_guarda_y_se_conserva_al_reactivar(mundo):
    m = mundo
    sid, tid = sembrar_srv(m.eng, m.a, "Lavado", activo=False), sembrar_tipo(m.eng, m.a, "Auto", activo=False)
    bot = bot_de(m, "admin_a")
    assert bot.toca(f"{teclados.CB_TAR_SERV}{sid}") == R_TIPOS
    assert "inactivo" in bot.texto and "no se ofrece" in bot.texto  # aviso de DEC-028
    assert "Auto (inactivo)" in "".join(bot.etiquetas)
    assert definir_ui(bot_de(m, "admin_a"), sid, tid, "12000") == MENU
    assert precio_de(m.eng, sid, tid) == Decimal(12000)
    # el par no se ofrece mientras alguno este inactivo, pero la tarifa se devuelve (DEC-028)
    par = m.cat.lectura.tarifa(m.a, sid, tid)
    assert par.definida and par.precio == Decimal(12000)
    assert sid not in {s.id for s in m.cat.lectura.servicios_activos(m.a)}
    assert tid not in {t.id for t in m.cat.lectura.tipos_activos(m.a)}
    cambiar_estado_ui(bot_de(m, "admin_a"), tid, activar=True)
    assert tid in {t.id for t in m.cat.lectura.tipos_activos(m.a)}
    assert sid not in {s.id for s in m.cat.lectura.servicios_activos(m.a)}  # sigue inactivo el servicio
    with m.eng.begin() as cx:
        cx.execute(text("UPDATE servicio SET activo=true WHERE id=:s"), {"s": sid})
    assert sid in {s.id for s in m.cat.lectura.servicios_activos(m.a)}
    assert m.cat.lectura.tarifa(m.a, sid, tid).precio == Decimal(12000)  # se conservo al reactivar


# ================================================================== AC-011-09 par sin tarifa (API de lectura y UI)

@pytest.mark.ac("AC-011-09")
def test_api_par_sin_tarifa_informa_sin_tarifa_y_la_ui_lo_muestra(mundo):
    m = mundo
    sid, tid = sembrar_srv(m.eng, m.a, "Lavado"), sembrar_tipo(m.eng, m.a, "Auto")
    otro = sembrar_tipo(m.eng, m.a, "Moto")
    sembrar_tarifa(m.eng, m.a, sid, otro, 9000)
    par = m.cat.lectura.tarifa(m.a, sid, tid)
    assert par.definida is False and par.precio is None  # BR-24: sin tarifa, no se reserva
    assert m.cat.lectura.tarifa(m.a, sid, otro).precio == Decimal(9000)
    assert m.cat.lectura.tarifa(m.a, uuid4(), tid).definida is False  # par inexistente: tambien "sin tarifa"
    bot = bot_de(m, "admin_a")
    bot.toca(f"{teclados.CB_TAR_SERV}{sid}")
    lineas = {ln.split(". ", 1)[1] for ln in bot.texto.splitlines() if ln[:1].isdigit()}
    assert "Auto - Sin tarifa - activo" in lineas and "Moto - $9.000 - activo" in lineas
    assert any("Sin tarifa" in e for e in bot.etiquetas)


@pytest.mark.ac("AC-011-09")
@pytest.mark.ac("AC-011-11")
def test_api_con_servicio_o_tipo_inactivo_devuelve_la_tarifa_pero_el_par_no_se_ofrece(mundo):
    """DEC-028: la regla de oferta (par activo + tarifa) es de quien reserva (SPEC-003); aqui se verifica
    que la lectura expone los tres datos necesarios (tarifa, activo del servicio, activo del tipo)."""
    m = mundo
    s_on, s_off = sembrar_srv(m.eng, m.a, "On"), sembrar_srv(m.eng, m.a, "Off", activo=False)
    t_on, t_off = sembrar_tipo(m.eng, m.a, "TOn"), sembrar_tipo(m.eng, m.a, "TOff", activo=False)
    for s in (s_on, s_off):
        for t in (t_on, t_off):
            sembrar_tarifa(m.eng, m.a, s, t, 10000)
    ofrecidos = {(s.id, t.id) for s in m.cat.lectura.servicios_activos(m.a)
                 for t in m.cat.lectura.tipos_activos(m.a) if m.cat.lectura.tarifa(m.a, s.id, t.id).definida}
    assert ofrecidos == {(s_on, t_on)}
    for s in (s_on, s_off):
        for t in (t_on, t_off):
            assert m.cat.lectura.tarifa(m.a, s, t).precio == Decimal(10000)  # siempre se devuelve
    assert m.cat.lectura.servicio(m.a, s_off).activo is False
    assert m.cat.lectura.tipo_vehiculo(m.a, t_off).activo is False


@pytest.mark.ac("AC-011-12")
def test_api_lectura_no_cruza_lavaderos(mundo):
    m = mundo
    sa, ta = sembrar_srv(m.eng, m.a), sembrar_tipo(m.eng, m.a)
    sb, tb = sembrar_srv(m.eng, m.b), sembrar_tipo(m.eng, m.b)
    sembrar_tarifa(m.eng, m.a, sa, ta, 10000)
    assert m.cat.lectura.tarifa(m.b, sa, ta).definida is False  # B no ve la tarifa de A
    assert m.cat.lectura.tarifa(m.a, sa, tb).definida is False and m.cat.lectura.tarifa(m.a, sb, ta).definida is False
    with pytest.raises(NoEncontrado):
        m.cat.lectura.tipo_vehiculo(m.b, ta)
    with pytest.raises(NoEncontrado):
        m.cat.lectura.servicio(m.b, sa)
    assert [t.id for t in m.cat.lectura.tipos_activos(m.b)] == [tb]


# ================================================================== reinicio del bot sin /start

@pytest.mark.ac("AC-011-07")
@pytest.mark.ac("AC-011-04")
@pytest.mark.ac("AC-011-06")
def test_e2e_reinicio_del_bot_sin_start_los_botones_de_tipos_siguen_funcionando(mundo):
    m = mundo
    tid = sembrar_tipo(m.eng, m.a, "Persistente")
    # Bot nuevo cada vez: sin user_data ni estado de conversacion (como tras reiniciar el proceso)
    assert bot_de(m, "admin_a").toca(teclados.CB_TIP_LISTA) == LISTA
    b2 = bot_de(m, "admin_a")
    assert b2.toca(f"{teclados.CB_TIP_VER}{tid}") == DETALLE and "Persistente" in b2.texto
    b3 = bot_de(m, "admin_a")
    assert b3.toca(f"{teclados.CB_TIP_DESACTIVAR}{tid}") == CONF_DES
    assert b3.toca(teclados.CB_TIP_OK_DES) == MENU
    assert fila_tipo(m.eng, tid)[1] is False
    b4 = bot_de(m, "admin_a")
    assert b4.toca(f"{teclados.CB_TIP_ACTIVAR}{tid}") == CONF_ACT
    assert b4.toca(teclados.CB_TIP_OK_ACT) == MENU
    assert fila_tipo(m.eng, tid)[1] is True
    assert editar_ui(bot_de(m, "admin_a"), tid, "Tras reinicio") == MENU
    assert fila_tipo(m.eng, tid)[0] == "Tras reinicio"
    assert bot_de(m, "admin_a").toca(teclados.CB_TIP_NUEVO) == C_NOMBRE


@pytest.mark.ac("AC-011-02")
@pytest.mark.ac("AC-011-08")
def test_e2e_reinicio_del_bot_sin_start_la_pantalla_de_tarifas_reabre_desde_los_botones_viejos(mundo):
    m = mundo
    sid, tid = sembrar_srv(m.eng, m.a), sembrar_tipo(m.eng, m.a)
    assert bot_de(m, "admin_a").toca(teclados.CB_TAR_MENU) == R_SERVICIOS
    assert bot_de(m, "admin_a").toca(f"{teclados.CB_TAR_SPAG}0") == R_SERVICIOS
    assert bot_de(m, "admin_a").toca(f"{teclados.CB_TAR_TPAG}0:{sid}") == R_TIPOS
    b = bot_de(m, "admin_a")
    assert b.toca(f"{teclados.CB_TAR_SERV}{sid}") == R_TIPOS  # entry point: reconstruye el servicio en memoria
    assert b.toca(f"{teclados.CB_TAR_TIPO}{tid}") == R_PRECIO
    assert b.escribe("7000") == R_CONF
    assert b.toca(teclados.CB_TAR_OK) == MENU
    assert precio_de(m.eng, sid, tid) == Decimal(7000)


@pytest.mark.ac("AC-011-02")
@pytest.mark.ac("AC-011-08")
def test_e2e_reinicio_sin_estado_los_pasos_de_tarifa_no_se_pueden_forzar(mundo):
    m = mundo
    sid, tid = sembrar_srv(m.eng, m.a), sembrar_tipo(m.eng, m.a)
    sembrar_tarifa(m.eng, m.a, sid, tid, 5000)
    antes = foto(m)
    bot = bot_de(m, "admin_a")  # recien reiniciado: sin conversacion
    for cb in (f"{teclados.CB_TAR_TIPO}{tid}", teclados.CB_TAR_OK, teclados.CB_TIP_OK_CREAR,
               teclados.CB_TIP_OK_EDITAR, teclados.CB_TIP_OK_ACT, teclados.CB_TIP_OK_DES):
        assert bot.hay_handler(cb) is False  # PTB ignora el update
    assert bot.hay_handler(texto="15000") is False  # precio suelto fuera de flujo
    assert bot.hay_handler(texto="Moto") is False
    assert foto(m) == antes


@pytest.mark.ac("AC-011-02")
@pytest.mark.ac("AC-011-08")
@pytest.mark.parametrize("paso", ["elegir_tipo", "precio", "confirmar"])
def test_e2e_estado_perdido_en_tarifas_responde_pantalla_vencida_y_no_escribe(mundo, paso):
    """La conversacion sigue viva pero `user_data` se perdio (p. ej. reinicio): no se guarda nada ni se avanza."""
    m = mundo
    sid, tid = sembrar_srv(m.eng, m.a), sembrar_tipo(m.eng, m.a)
    sembrar_tarifa(m.eng, m.a, sid, tid, 5000)
    antes = foto(m)
    bot = bot_de(m, "admin_a")
    bot.toca(f"{teclados.CB_TAR_SERV}{sid}")
    if paso != "elegir_tipo":
        bot.toca(f"{teclados.CB_TAR_TIPO}{tid}")
    if paso == "confirmar":
        bot.escribe("9999")
    bot.data.clear()
    accion = {"elegir_tipo": lambda: bot.toca(f"{teclados.CB_TAR_TIPO}{tid}"),
              "precio": lambda: bot.escribe("9999"),
              "confirmar": lambda: bot.toca(teclados.CB_TAR_OK)}[paso]
    assert accion() == END
    assert bot.texto == mensajes.CAT_SESION_PERDIDA
    assert foto(m) == antes


@pytest.mark.ac("AC-011-07")
@pytest.mark.ac("AC-011-04")
@pytest.mark.ac("AC-011-06")
def test_e2e_estado_perdido_en_tipos_responde_pantalla_vencida_y_no_escribe(mundo):
    m = mundo
    tid = sembrar_tipo(m.eng, m.a, "S")
    antes = foto(m)
    for preparar, accion in (
        (lambda b: b.toca(f"{teclados.CB_TIP_DESACTIVAR}{tid}"), lambda b: b.toca(teclados.CB_TIP_OK_DES)),
        (lambda b: b.toca(f"{teclados.CB_TIP_ACTIVAR}{tid}"), lambda b: b.toca(teclados.CB_TIP_OK_ACT)),
        (lambda b: (b.toca(teclados.CB_TIP_NUEVO), b.escribe("N")), lambda b: b.toca(teclados.CB_TIP_OK_CREAR)),
        (lambda b: (b.toca(f"{teclados.CB_TIP_EDITAR}{tid}"), b.escribe("N")),
         lambda b: b.toca(teclados.CB_TIP_OK_EDITAR)),
        (lambda b: b.toca(f"{teclados.CB_TIP_EDITAR}{tid}"), lambda b: b.escribe("N")),
    ):
        bot = bot_de(m, "admin_a")
        preparar(bot)
        bot.data.clear()
        assert accion(bot) == END
        assert bot.texto == mensajes.CAT_SESION_PERDIDA
    assert foto(m) == antes


@pytest.mark.ac("AC-011-12")
def test_e2e_administrador_con_dos_lavaderos_sin_enlace_no_opera_hasta_elegir(mundo):
    """Con dos membresias y sin /start <id> (tras reiniciar) no se opera en ninguno; con el enlace, solo en ese."""
    m = mundo
    with m.eng.begin() as cx:
        cx.execute(text("INSERT INTO membresia (usuario_id, lavadero_id, rol) VALUES (:u,:l,'administrador')"),
                   {"u": m.uids["admin_a"], "l": m.b})
    sembrar_tipo(m.eng, m.b, "DeB")
    antes = foto(m)
    bot = bot_de(m, "admin_a")
    assert bot.toca(teclados.CB_TIP_LISTA) == END and bot.texto == errores.ENLACE_INVALIDO
    assert bot_de(m, "admin_a").toca(teclados.CB_TIP_NUEVO) == END
    assert foto(m) == antes
    con_enlace = bot_de(m, "admin_a", activo=m.b)
    assert con_enlace.toca(teclados.CB_TIP_LISTA) == LISTA and "DeB" in con_enlace.texto


# ================================================================== Cancelar (P11-11..13)

CAT_MENU_TXT = mensajes.CAT_MENU
PREF_LISTA = "Tipos de vehiculo (pagina 1 de 1"
PREF_SERVICIOS = "Elige un servicio (pagina 1 de 1"
PREF_TIPOS_TARIFA = "Tarifas de Lavado (pagina 1 de 1"


def _llevar_a(bot: Bot, paso: str, sid: UUID, activo: UUID, inactivo: UUID):
    """Deja al Bot en el paso indicado; devuelve (estado esperado, hay aviso, prefijo del texto de destino)."""
    if paso == "menu_catalogo":
        assert bot.toca(teclados.CB_CAT_MENU) == END
        return None, False, mensajes.MENU_PRINCIPAL
    if paso == "lista":
        assert bot.toca(teclados.CB_TIP_LISTA) == LISTA
        return LISTA, False, CAT_MENU_TXT
    if paso == "detalle":
        bot.toca(teclados.CB_TIP_LISTA)
        assert bot.toca(f"{teclados.CB_TIP_VER}{activo}") == DETALLE
        return DETALLE, False, PREF_LISTA
    if paso in ("crear_nombre", "crear_confirmar"):
        bot.toca(teclados.CB_TIP_LISTA)
        assert bot.toca(teclados.CB_TIP_NUEVO) == C_NOMBRE
        if paso == "crear_nombre":
            return C_NOMBRE, True, PREF_LISTA
        assert bot.escribe("Cancelable") == C_CONF
        return C_CONF, True, PREF_LISTA
    if paso in ("editar_nombre", "editar_confirmar", "activar", "desactivar"):
        bot.toca(teclados.CB_TIP_LISTA)
        bot.toca(f"{teclados.CB_TIP_VER}{inactivo if paso == 'activar' else activo}")
        det = "Tipo de vehiculo: " + ("Inactivo" if paso == "activar" else "Activo")
        if paso == "activar":
            assert bot.toca(f"{teclados.CB_TIP_ACTIVAR}{inactivo}") == CONF_ACT
            return CONF_ACT, True, det
        if paso == "desactivar":
            assert bot.toca(f"{teclados.CB_TIP_DESACTIVAR}{activo}") == CONF_DES
            return CONF_DES, True, det
        assert bot.toca(f"{teclados.CB_TIP_EDITAR}{activo}") == E_VALOR
        if paso == "editar_nombre":
            return E_VALOR, True, det
        assert bot.escribe("Cambiado") == E_CONF
        return E_CONF, True, det
    assert bot.toca(teclados.CB_TAR_MENU) == R_SERVICIOS
    if paso == "tar_servicios":
        return R_SERVICIOS, False, CAT_MENU_TXT
    assert bot.toca(f"{teclados.CB_TAR_SERV}{sid}") == R_TIPOS
    if paso == "tar_tipos":
        return R_TIPOS, False, PREF_SERVICIOS
    assert bot.toca(f"{teclados.CB_TAR_TIPO}{activo}") == R_PRECIO
    if paso == "tar_precio":
        return R_PRECIO, True, PREF_TIPOS_TARIFA
    assert bot.escribe("12345") == R_CONF
    return R_CONF, True, PREF_TIPOS_TARIFA


PASOS = ["menu_catalogo", "lista", "detalle", "crear_nombre", "crear_confirmar", "editar_nombre", "editar_confirmar",
         "activar", "desactivar", "tar_servicios", "tar_tipos", "tar_precio", "tar_confirmar"]


@pytest.mark.ac("AC-011-04")
@pytest.mark.ac("AC-011-06")
@pytest.mark.ac("AC-011-07")
@pytest.mark.ac("AC-011-08")
@pytest.mark.parametrize("via", ["boton", "comando"])
@pytest.mark.parametrize("paso", PASOS)
def test_e2e_cancelar_sube_un_nivel_segun_p11_13_sin_cambiar_la_base(mundo, paso, via):
    m = mundo
    sid = sembrar_srv(m.eng, m.a, "Lavado")
    activo = sembrar_tipo(m.eng, m.a, "Activo")
    inactivo = sembrar_tipo(m.eng, m.a, "Inactivo", activo=False)
    sembrar_tarifa(m.eng, m.a, sid, activo, 5000)
    antes = foto(m)
    bot = bot_de(m, "admin_a")
    esperado, aviso, destino = _llevar_a(bot, paso, sid, activo, inactivo)
    assert bot.estado == esperado
    assert (bot.toca(teclados.CB_CANCELAR) if via == "boton" else bot.escribe("/cancelar")) in (END, None)
    if aviso:  # primero el aviso y, despues, la pantalla de origen (P11-13c)
        assert len(bot.textos) == 2 and bot.textos[0] == mensajes.CAT_CANCELADO
    else:
        assert len(bot.textos) == 1 and mensajes.CAT_CANCELADO not in bot.textos
    assert bot.texto == destino if destino in (CAT_MENU_TXT, mensajes.MENU_PRINCIPAL) else bot.texto.startswith(destino)
    if destino == mensajes.MENU_PRINCIPAL:
        assert teclados.CB_CAT_MENU in bot.botones and teclados.CB_CFG_MENU in bot.botones
    assert bot.estado is None  # la conversacion termino
    assert bot.data.get(FLUJO) in (None, {}) and "cat_flujo" not in {k for k, v in bot.data.items() if v}
    assert foto(m) == antes  # nada se guardo
    # no queda ningun paso intermedio vigente: ni botones de confirmar ni texto suelto
    for cb in (teclados.CB_TIP_OK_CREAR, teclados.CB_TIP_OK_EDITAR, teclados.CB_TIP_OK_ACT, teclados.CB_TIP_OK_DES,
               teclados.CB_TAR_OK, f"{teclados.CB_TAR_TIPO}{activo}"):
        assert bot.hay_handler(cb) is False, cb
    assert bot.hay_handler(texto="15000") is False and bot.hay_handler(texto="Moto") is False


@pytest.mark.ac("AC-011-04")
@pytest.mark.ac("AC-011-07")
@pytest.mark.parametrize("via", ["boton", "comando"])
def test_e2e_cancelar_tras_guardar_un_tipo_sube_desde_el_menu_de_resultado_al_menu_de_servicios_y_tarifas(mundo, via):
    m = mundo
    bot = bot_de(m, "admin_a")
    bot.toca(teclados.CB_TIP_LISTA)
    assert crear_ui(bot, "Guardado") == MENU  # pantalla de resultado: menu de tipos (P11-13b)
    assert len(tipos_de(m, m.a)) == 1
    bot.toca(teclados.CB_CANCELAR) if via == "boton" else bot.escribe("/cancelar")
    assert bot.textos == [mensajes.CAT_MENU]  # un nivel arriba, sin aviso
    assert len(tipos_de(m, m.a)) == 1  # lo ya guardado no se revierte


@pytest.mark.ac("AC-011-02")
@pytest.mark.ac("AC-011-08")
@pytest.mark.parametrize("via", ["boton", "comando"])
def test_e2e_cancelar_tras_guardar_una_tarifa_sube_a_la_lista_de_servicios_de_tarifas(mundo, via):
    m = mundo
    sid, tid = sembrar_srv(m.eng, m.a, "Lavado"), sembrar_tipo(m.eng, m.a, "Auto")
    bot = bot_de(m, "admin_a")
    bot.toca(teclados.CB_TAR_MENU)
    assert definir_ui(bot, sid, tid, "9000") == MENU
    bot.toca(teclados.CB_CANCELAR) if via == "boton" else bot.escribe("/cancelar")  # P11-13a
    assert len(bot.textos) == 1 and bot.texto.startswith(PREF_SERVICIOS)
    assert precio_de(m.eng, sid, tid) == Decimal(9000)


@pytest.mark.ac("AC-011-02")
def test_e2e_cancelar_en_la_pagina_2_de_tipos_vuelve_a_esa_misma_pagina(mundo):
    m = mundo
    sid = sembrar_srv(m.eng, m.a, "Lavado")
    ids = [sembrar_tipo(m.eng, m.a, f"T{i:02d}") for i in range(12)]
    antes = foto(m)
    bot = bot_de(m, "admin_a")
    bot.toca(f"{teclados.CB_TAR_SERV}{sid}")
    assert bot.toca(f"{teclados.CB_TAR_TPAG}1:{sid}") == R_TIPOS and "pagina 2 de 2" in bot.texto
    bot.toca(f"{teclados.CB_TAR_TIPO}{ids[11]}")
    bot.toca(teclados.CB_CANCELAR)
    assert bot.textos[0] == mensajes.CAT_CANCELADO and "pagina 2 de 2" in bot.textos[1]  # misma pagina
    assert foto(m) == antes


@pytest.mark.ac("AC-011-04")
@pytest.mark.parametrize("quien,tiene_cat", [("admin_a", True), ("cliente_a", False), ("empleado_a", False)])
@pytest.mark.parametrize("via", ["boton", "comando"])
def test_e2e_cancelar_con_estado_perdido_muestra_el_menu_principal_del_rol_sin_aviso(mundo, quien, tiene_cat, via):
    m = mundo
    antes = foto(m)
    bot = bot_de(m, quien)  # recien reiniciado: sin estado ni user_data
    assert bot.hay_handler(teclados.CB_CANCELAR) and bot.hay_handler(texto="/cancelar")
    bot.toca(teclados.CB_CANCELAR) if via == "boton" else bot.escribe("/cancelar")
    assert bot.textos == [mensajes.MENU_PRINCIPAL]  # sin aviso
    assert (teclados.CB_CAT_MENU in bot.botones) is tiene_cat
    assert (teclados.CB_CFG_MENU in bot.botones) is tiene_cat  # cliente/empleado no ven el menu del administrador
    assert foto(m) == antes


@pytest.mark.ac("AC-011-04")
def test_e2e_cancelar_con_conversacion_viva_pero_datos_perdidos_va_al_menu_principal_sin_aviso(mundo):
    m = mundo
    antes = foto(m)
    bot = bot_de(m, "admin_a")
    bot.toca(teclados.CB_TIP_NUEVO)
    bot.escribe("Algo")
    bot.data.clear()  # se perdio la memoria con el flujo a medias
    bot.toca(teclados.CB_CANCELAR)
    assert bot.textos == [mensajes.MENU_PRINCIPAL]
    assert foto(m) == antes
    assert bot.hay_handler(teclados.CB_TIP_OK_CREAR) is False


# ================================================================== AC-011-12 otro lavadero (P0-07)

@pytest.mark.ac("AC-011-12")
def test_e2e_otro_lavadero_admin_de_b_no_ve_ni_modifica_tipos_ni_tarifas_de_a(mundo):
    m = mundo
    sa = sembrar_srv(m.eng, m.a, "ServA")
    on, off = sembrar_tipo(m.eng, m.a, "TipoA-on"), sembrar_tipo(m.eng, m.a, "TipoA-off", activo=False)
    sembrar_tarifa(m.eng, m.a, sa, on, 11000)
    antes = foto(m)
    b = bot_de(m, "admin_b")
    assert b.toca(teclados.CB_TIP_LISTA) == MENU  # no ve ninguno de A: lista vacia
    assert b.texto == mensajes.TIP_SIN_TIPOS
    assert b.toca(teclados.CB_TAR_MENU) == END and b.texto == mensajes.TAR_SIN_SERVICIOS  # ni servicios de A
    for cb in (f"{teclados.CB_TIP_VER}{on}", f"{teclados.CB_TIP_EDITAR}{on}", f"{teclados.CB_TIP_DESACTIVAR}{on}",
               f"{teclados.CB_TIP_ACTIVAR}{off}", f"{teclados.CB_TAR_SERV}{sa}", f"{teclados.CB_TAR_TPAG}0:{sa}"):
        bb = bot_de(m, "admin_b")
        assert bb.toca(cb) == END, cb
        assert bb.texto == errores.NO_ENCONTRADO, cb
    assert foto(m) == antes


@pytest.mark.ac("AC-011-12")
def test_e2e_otro_lavadero_tipo_ajeno_elegido_en_la_pantalla_de_tarifas_de_b_no_se_acepta(mundo):
    m = mundo
    sb, ta = sembrar_srv(m.eng, m.b, "ServB"), sembrar_tipo(m.eng, m.a, "TipoA")
    sembrar_tipo(m.eng, m.b, "TipoB")
    sa, tb = sembrar_srv(m.eng, m.a, "ServA"), sembrar_tipo(m.eng, m.b, "OtroB")
    antes = foto(m)
    bot = bot_de(m, "admin_b")
    assert bot.toca(f"{teclados.CB_TAR_SERV}{sb}") == R_TIPOS
    assert bot.toca(f"{teclados.CB_TAR_TIPO}{ta}") == END  # el tipo de A llega por un boton forjado
    assert bot.texto == errores.NO_ENCONTRADO
    bot2 = bot_de(m, "admin_a")  # y al reves: servicio de A + tipo de B
    assert bot2.toca(f"{teclados.CB_TAR_SERV}{sa}") == R_TIPOS
    assert bot2.toca(f"{teclados.CB_TAR_TIPO}{tb}") == END and bot2.texto == errores.NO_ENCONTRADO
    assert foto(m) == antes


@pytest.mark.ac("AC-011-12")
def test_e2e_otro_lavadero_pares_mixtos_forjados_se_rechazan_sin_cambiar_nada(mundo):
    """Confirmacion forjada de la tarifa con un par que mezcla recursos de A y de B (las FK no son compuestas)."""
    m = mundo
    sa, ta = sembrar_srv(m.eng, m.a, "ServA"), sembrar_tipo(m.eng, m.a, "TipoA")
    sb, tb = sembrar_srv(m.eng, m.b, "ServB"), sembrar_tipo(m.eng, m.b, "TipoB")
    sembrar_tarifa(m.eng, m.a, sa, ta, 5000)
    antes = foto(m)

    def forjar(quien, s, t):
        bot = bot_de(m, quien)
        bot.estado = R_CONF
        bot.data[FLUJO] = {"tar": {"sid": str(s), "snombre": "x", "tid": str(t), "tnombre": "y",
                                   "actual": None, "precio": 77777}}
        assert bot.toca(teclados.CB_TAR_OK) == END
        assert bot.texto == errores.NO_ENCONTRADO

    forjar("admin_a", sa, tb)   # servicio de A + tipo de B, ejecutado por A
    forjar("admin_a", sb, ta)   # servicio de B + tipo de A, ejecutado por A
    forjar("admin_a", sb, tb)   # par entero de B, ejecutado por A
    forjar("admin_b", sa, tb)   # servicio de A + tipo de B, ejecutado por B
    forjar("admin_b", sb, ta)   # servicio de B + tipo de A, ejecutado por B
    forjar("admin_b", sa, ta)   # par entero de A, ejecutado por B
    assert foto(m) == antes  # ni filas nuevas ni precios cambiados
    # control positivo: el par propio SI se guarda (la prueba no pasa por vacia)
    bot = bot_de(m, "admin_b")
    bot.estado = R_CONF
    bot.data[FLUJO] = {"tar": {"sid": str(sb), "snombre": "ServB", "tid": str(tb), "tnombre": "TipoB",
                               "actual": None, "precio": 777}}
    assert bot.toca(teclados.CB_TAR_OK) == MENU
    assert precio_de(m.eng, sb, tb) == Decimal(777)


@pytest.mark.ac("AC-011-12")
def test_e2e_otro_lavadero_confirmaciones_forjadas_de_tipos_con_id_de_a_no_cambian_nada(mundo):
    m = mundo
    on, off = sembrar_tipo(m.eng, m.a, "TipoA-on"), sembrar_tipo(m.eng, m.a, "TipoA-off", activo=False)
    antes = foto(m)

    def forjar(estado, cb, flujo):
        bb = bot_de(m, "admin_b")
        bb.estado, bb.data[FLUJO] = estado, flujo
        assert bb.toca(cb) == END
        assert bb.texto == errores.NO_ENCONTRADO

    t = lambda i, n, a: {"tipo": {"id": str(i), "nombre": n, "activo": a}}  # noqa: E731
    forjar(CONF_DES, teclados.CB_TIP_OK_DES, t(on, "TipoA-on", True))
    forjar(CONF_ACT, teclados.CB_TIP_OK_ACT, t(off, "TipoA-off", False))
    forjar(E_CONF, teclados.CB_TIP_OK_EDITAR, {**t(on, "TipoA-on", True), "nuevo": "HackeadoPorB"})
    assert foto(m) == antes


@pytest.mark.ac("AC-011-12")
def test_e2e_otro_lavadero_lo_que_b_crea_queda_en_b_y_cada_lista_es_propia(mundo):
    m = mundo
    sembrar_tipo(m.eng, m.a, "SoloA")
    b = bot_de(m, "admin_b")
    assert crear_ui(b, "SoloB") == MENU
    sb, tb = sembrar_srv(m.eng, m.b, "ServB"), fila_id(m.eng, m.b, "SoloB")
    assert definir_ui(bot_de(m, "admin_b"), sb, tb, "4000") == MENU
    assert [t[0] for t in tipos_de(m, m.a)] == ["SoloA"] and [t[0] for t in tipos_de(m, m.b)] == ["SoloB"]
    assert n_tarifas(m.eng, m.a) == 0 and n_tarifas(m.eng, m.b) == 1
    lb, la = bot_de(m, "admin_b"), bot_de(m, "admin_a")
    lb.toca(teclados.CB_TIP_LISTA)
    la.toca(teclados.CB_TIP_LISTA)
    assert "SoloB" in lb.texto and "SoloA" not in lb.texto
    assert "SoloA" in la.texto and "SoloB" not in la.texto


def fila_id(eng, lav, nombre) -> UUID:
    with eng.connect() as cx:
        return cx.execute(text("SELECT id FROM tipo_vehiculo WHERE lavadero_id=:l AND nombre=:n"),
                          {"l": lav, "n": nombre}).scalar_one()


@pytest.mark.ac("AC-011-12")
def test_e2e_otro_lavadero_sesion_apuntando_a_a_con_admin_de_b_es_rechazada(mundo):
    m = mundo
    sa, ta = sembrar_srv(m.eng, m.a), sembrar_tipo(m.eng, m.a)
    antes = foto(m)
    for cb in (teclados.CB_CAT_MENU, teclados.CB_TIP_LISTA, teclados.CB_TIP_NUEVO, teclados.CB_TAR_MENU,
               f"{teclados.CB_TIP_VER}{ta}", f"{teclados.CB_TIP_DESACTIVAR}{ta}", f"{teclados.CB_TAR_SERV}{sa}"):
        bot = bot_de(m, "admin_b", activo=m.a)  # sesion manipulada hacia el lavadero A
        assert bot.toca(cb) == END, cb
        assert bot.texto == errores.SIN_PERFIL, cb
    assert foto(m) == antes


@pytest.mark.ac("AC-011-12")
def test_e2e_tipo_y_servicio_inexistentes_responden_no_encontrado(mundo):
    m = mundo
    antes = foto(m)
    for cb in (f"{teclados.CB_TIP_VER}{uuid4()}", f"{teclados.CB_TIP_DESACTIVAR}{uuid4()}",
               f"{teclados.CB_TIP_EDITAR}{uuid4()}", f"{teclados.CB_TAR_SERV}{uuid4()}"):
        bot = bot_de(m, "admin_a")
        assert bot.toca(cb) == END and bot.texto == errores.NO_ENCONTRADO
    assert foto(m) == antes


# ================================================================== AC-011-12 autorizacion (BR-04)

def _forjados(sid: UUID, tid: UUID):
    tipo = {"id": str(tid), "nombre": "Objetivo", "activo": True}
    tar = {"sid": str(sid), "snombre": "S", "tid": str(tid), "tnombre": "T", "actual": None, "precio": 99999}
    return [
        (CONF_DES, teclados.CB_TIP_OK_DES, {"tipo": tipo}),
        (CONF_ACT, teclados.CB_TIP_OK_ACT, {"tipo": tipo}),
        (E_CONF, teclados.CB_TIP_OK_EDITAR, {"tipo": tipo, "nuevo": "Hackeado"}),
        (C_CONF, teclados.CB_TIP_OK_CREAR, {"nombre": "Colado"}),
        (R_CONF, teclados.CB_TAR_OK, {"tar": tar}),
    ]


@pytest.mark.ac("AC-011-12")
@pytest.mark.parametrize("quien", ["cliente_a", "empleado_a"])
def test_e2e_cliente_y_empleado_reciben_acceso_denegado_en_cada_accion(mundo, quien):
    m = mundo
    sid, tid = sembrar_srv(m.eng, m.a), sembrar_tipo(m.eng, m.a, "Objetivo")
    sembrar_tarifa(m.eng, m.a, sid, tid, 5000)
    antes = foto(m)
    entradas = [
        teclados.CB_CAT_MENU, teclados.CB_TIP_LISTA, f"{teclados.CB_TIP_PAG}0", teclados.CB_TIP_NUEVO,
        f"{teclados.CB_TIP_VER}{tid}", f"{teclados.CB_TIP_EDITAR}{tid}",
        f"{teclados.CB_TIP_ACTIVAR}{tid}", f"{teclados.CB_TIP_DESACTIVAR}{tid}",
        teclados.CB_TAR_MENU, f"{teclados.CB_TAR_SPAG}0", f"{teclados.CB_TAR_SERV}{sid}",
        f"{teclados.CB_TAR_TPAG}0:{sid}",
    ]
    for cb in entradas:
        bot = bot_de(m, quien)
        assert bot.toca(cb) == END, cb
        assert bot.texto == errores.NO_AUTORIZADO, cb
        assert bot.data.get(FLUJO) in (None, {})
    assert foto(m) == antes


@pytest.mark.ac("AC-011-12")
@pytest.mark.parametrize("quien", ["cliente_a", "empleado_a"])
def test_e2e_confirmaciones_falsificadas_de_cliente_y_empleado_nunca_escriben(mundo, quien):
    m = mundo
    sid, tid = sembrar_srv(m.eng, m.a), sembrar_tipo(m.eng, m.a, "Objetivo")
    antes = foto(m)
    for estado, cb, flujo in _forjados(sid, tid):
        bot = bot_de(m, quien)
        bot.estado, bot.data[FLUJO] = estado, dict(flujo)
        assert bot.toca(cb) == END, cb
        assert bot.texto == errores.NO_AUTORIZADO, cb
    # secuencia completa de texto desde un estado de creacion forjado
    bot = bot_de(m, quien)
    bot.estado = C_NOMBRE
    assert bot.escribe("Colado") == C_CONF
    assert bot.toca(teclados.CB_TIP_OK_CREAR) == END and bot.texto == errores.NO_AUTORIZADO
    # y desde la pantalla de elegir tipo / escribir precio forjadas
    bot = bot_de(m, quien)
    bot.estado = R_TIPOS
    bot.data[FLUJO] = {"tar": {"sid": str(sid), "snombre": "S", "sactivo": True}}
    assert bot.toca(f"{teclados.CB_TAR_TIPO}{tid}") == END and bot.texto == errores.NO_AUTORIZADO
    bot = bot_de(m, quien)
    bot.estado = R_PRECIO
    bot.data[FLUJO] = {"tar": {"sid": str(sid), "snombre": "S", "tid": str(tid), "tnombre": "T", "actual": None}}
    assert bot.escribe("12345") == R_CONF
    assert bot.toca(teclados.CB_TAR_OK) == END and bot.texto == errores.NO_AUTORIZADO
    assert foto(m) == antes


@pytest.mark.ac("AC-011-12")
def test_e2e_mutacion_sin_chequeo_de_rol_las_pruebas_de_autorizacion_lo_detectan(mundo, monkeypatch):
    """Sensibilidad: si el chequeo de rol se rompe, el cliente SI escribe, y las aserciones de arriba fallarian."""
    m = mundo
    sid, tid = sembrar_srv(m.eng, m.a), sembrar_tipo(m.eng, m.a, "Objetivo")
    monkeypatch.setattr(type(m.ident.autorizacion), "exigir", lambda self, ctx, *roles: None)
    bot = bot_de(m, "cliente_a")
    bot.estado = R_CONF
    bot.data[FLUJO] = {"tar": {"sid": str(sid), "snombre": "S", "tid": str(tid), "tnombre": "T", "actual": None,
                               "precio": 4321}}
    bot.toca(teclados.CB_TAR_OK)
    assert precio_de(m.eng, sid, tid) == Decimal(4321)  # con el chequeo roto el cliente define tarifas


@pytest.mark.ac("AC-011-12")
def test_e2e_administrador_desactivado_pierde_acceso(mundo):
    m = mundo
    sid, tid = sembrar_srv(m.eng, m.a), sembrar_tipo(m.eng, m.a)
    antes = foto(m)
    with m.eng.begin() as cx:
        cx.execute(text("UPDATE membresia SET activo=false WHERE id=:i"), {"i": m.mems["admin_a"]})
    for cb in (teclados.CB_CAT_MENU, teclados.CB_TIP_LISTA, f"{teclados.CB_TIP_DESACTIVAR}{tid}",
               teclados.CB_TAR_MENU, f"{teclados.CB_TAR_SERV}{sid}"):
        bot = bot_de(m, "admin_a", activo=m.a)
        assert bot.toca(cb) == END
        assert bot.texto == errores.DESACTIVADO
    assert foto(m) == antes


# ================================================================== paginacion y limite 4096 (BR-21)

def _largos(eng, lav, k: int, activo_cada=4):
    return [sembrar_tipo(eng, lav, f"{i:02d}" + "ñ" * 118, activo=(i % activo_cada != 0)) for i in range(k)]


def test_e2e_lista_de_25_tipos_con_nombres_de_120_pagina_de_a_10_bajo_4096(mundo):
    m = mundo
    ids = _largos(m.eng, m.a, 25)
    bot = bot_de(m, "admin_a")
    assert bot.toca(teclados.CB_TIP_LISTA) == LISTA
    vistos = []
    for pagina, esperados in ((0, 10), (1, 10), (2, 5)):
        if pagina:
            assert bot.toca(f"{teclados.CB_TIP_PAG}{pagina}") == LISTA
        assert f"pagina {pagina + 1} de 3, 25 en total" in bot.texto
        lineas = bot.texto.splitlines()[1:-1]
        assert len(lineas) == esperados and len(bot.texto) <= 4096
        ver = [b for b in bot.botones if b.startswith(teclados.CB_TIP_VER)]
        assert len(ver) == esperados
        vistos += [UUID(b.removeprefix(teclados.CB_TIP_VER)) for b in ver]
        assert (f"{teclados.CB_TIP_PAG}{pagina + 1}" in bot.botones) == (pagina < 2)
        assert (f"{teclados.CB_TIP_PAG}{pagina - 1}" in bot.botones) == (pagina > 0)
        assert (SIGUIENTE in bot.etiquetas) == (pagina < 2) and (ANTERIOR in bot.etiquetas) == (pagina > 0)
    assert vistos == ids  # orden por nombre, cada tipo una vez, ninguno omitido
    assert bot.toca(f"{teclados.CB_TIP_PAG}999") == LISTA and "pagina 3 de 3" in bot.texto  # se acota
    assert "inactivo" in bot.texto


@pytest.mark.parametrize("k,paginas", [(10, 1), (11, 2)])
def test_e2e_lista_de_tipos_limite_de_10_no_pagina_y_11_si(mundo, k, paginas):
    m = mundo
    _largos(m.eng, m.a, k)
    bot = bot_de(m, "admin_a")
    bot.toca(teclados.CB_TIP_LISTA)
    assert f"pagina 1 de {paginas}, {k} en total" in bot.texto
    assert (f"{teclados.CB_TIP_PAG}1" in bot.botones) == (paginas == 2)
    assert (SIGUIENTE in bot.etiquetas) == (paginas == 2) and ANTERIOR not in bot.etiquetas
    assert len(bot.texto) <= 4096


def test_e2e_lista_de_tarifas_de_25_tipos_y_de_25_servicios_con_nombres_de_120_bajo_4096(mundo):
    m = mundo
    sid = sembrar_srv(m.eng, m.a, "S" * 120)
    tipos = _largos(m.eng, m.a, 25)
    for i, t in enumerate(tipos):
        if i % 2:
            sembrar_tarifa(m.eng, m.a, sid, t, PRECIO_MAX if i % 4 == 1 else 1)
    _ = [sembrar_srv(m.eng, m.a, f"{i:02d}" + "ñ" * 118, activo=i % 3 != 0) for i in range(24)]  # 25 en total
    bot = bot_de(m, "admin_a")
    # tipos de un servicio (>10 filas)
    assert bot.toca(f"{teclados.CB_TAR_SERV}{sid}") == R_TIPOS
    vistos = []
    for pagina, esperados in ((0, 10), (1, 10), (2, 5)):
        if pagina:
            assert bot.toca(f"{teclados.CB_TAR_TPAG}{pagina}:{sid}") == R_TIPOS
        assert f"pagina {pagina + 1} de 3, 25 tipos" in bot.texto
        assert len(bot.texto) <= 4096
        lineas = [ln for ln in bot.texto.splitlines() if re.match(r"^\d+\. ", ln)]
        assert len(lineas) == esperados
        tip = [b for b in bot.botones if b.startswith(teclados.CB_TAR_TIPO)]
        assert len(tip) == esperados
        vistos += [UUID(b.removeprefix(teclados.CB_TAR_TIPO)) for b in tip]
        assert (SIGUIENTE in bot.etiquetas) == (pagina < 2) and (ANTERIOR in bot.etiquetas) == (pagina > 0)
        assert all(len(e) <= 25 + len(" (inactivo)") + len(" - $10.000.000") for e in bot.etiquetas if e[:1].isdigit())
    assert vistos == tipos
    # lista de servicios de Tarifas (>10 filas)
    sp = bot_de(m, "admin_a")
    assert sp.toca(teclados.CB_TAR_MENU) == R_SERVICIOS
    assert "pagina 1 de 3, 25 en total" in sp.texto and len(sp.texto) <= 4096
    assert sp.toca(f"{teclados.CB_TAR_SPAG}1") == R_SERVICIOS
    assert ANTERIOR in sp.etiquetas and SIGUIENTE in sp.etiquetas and len(sp.texto) <= 4096
    assert sp.toca(f"{teclados.CB_TAR_SPAG}2") == R_SERVICIOS and SIGUIENTE not in sp.etiquetas


def test_e2e_flechas_de_paginacion_se_envian_como_caracteres_correctos_no_como_mojibake(mundo):
    """Defecto corregido en aad7ff9: las flechas salian como 'â—€'/'â–¶'. Se verifica el texto enviado Y el fuente."""
    m = mundo
    sid = sembrar_srv(m.eng, m.a, "S")
    _largos(m.eng, m.a, 25)
    bot = bot_de(m, "admin_a")
    bot.toca(teclados.CB_TIP_LISTA)
    bot.toca(f"{teclados.CB_TIP_PAG}1")  # pagina intermedia: ambas flechas
    nav = [e for e in bot.etiquetas if "Anterior" in e or "Siguiente" in e]
    assert nav == [ANTERIOR, SIGUIENTE]
    assert [ord(c) for c in ANTERIOR[:2] + SIGUIENTE[-2:]] == [0x25C0, 0xFE0F, 0x25B6, 0xFE0F]
    bot.toca(f"{teclados.CB_TAR_SERV}{sid}")
    bot.toca(f"{teclados.CB_TAR_TPAG}1:{sid}")
    assert [e for e in bot.etiquetas if "Anterior" in e or "Siguiente" in e] == [ANTERIOR, SIGUIENTE]
    sp = bot_de(m, "admin_a")
    sembrar_srv(m.eng, m.a, "S2")
    for i in range(10):
        sembrar_srv(m.eng, m.a, f"X{i}")
    sp.toca(teclados.CB_TAR_MENU)
    sp.toca(f"{teclados.CB_TAR_SPAG}1")
    assert [e for e in sp.etiquetas if "Anterior" in e or "Siguiente" in e] == [ANTERIOR]
    # el fuente no contiene secuencias de mojibake (UTF-8 leido como cp1252)
    import inspect
    for mod in (teclados, mensajes, emojis):
        fuente = inspect.getsource(mod)
        assert _MOJIBAKE.search(fuente) is None, f"mojibake en {mod.__name__}"
        assert "◀" in fuente or mod is not emojis  # feat/ui-emojis: las flechas viven en emojis.py


def test_e2e_mensajes_de_maxima_longitud_caben_en_un_mensaje(mundo):
    m = mundo
    sid = sembrar_srv(m.eng, m.a, "S" * 120)
    tid = sembrar_tipo(m.eng, m.a, "T" * 120)
    sembrar_tarifa(m.eng, m.a, sid, tid, PRECIO_MAX)
    bot = bot_de(m, "admin_a")
    bot.toca(f"{teclados.CB_TIP_VER}{tid}")
    assert "T" * 120 in bot.texto
    bot.toca(f"{teclados.CB_TIP_DESACTIVAR}{tid}")
    assert "T" * 120 in bot.texto
    bot.toca(f"{teclados.CB_TIP_EDITAR}{tid}")
    bot.escribe("U" * 120)
    assert "T" * 120 in bot.texto and "U" * 120 in bot.texto
    b2 = bot_de(m, "admin_a")
    b2.toca(f"{teclados.CB_TAR_SERV}{sid}")
    assert "$10.000.000" in b2.texto
    b2.toca(f"{teclados.CB_TAR_TIPO}{tid}")
    assert "Precio actual: $10.000.000." in b2.texto
    b2.escribe("1")
    assert "Antes: $10.000.000" in b2.texto and "Ahora: $1" in b2.texto
    b2.toca(teclados.CB_TAR_OK)
    assert "S" * 120 in b2.texto and "T" * 120 in b2.texto


def test_e2e_listas_vacias_ofrecen_el_siguiente_paso(mundo):
    m = mundo
    bot = bot_de(m, "admin_a")
    assert bot.toca(teclados.CB_TIP_LISTA) == MENU
    assert bot.texto == mensajes.TIP_SIN_TIPOS and teclados.CB_TIP_NUEVO in bot.botones
    assert bot.toca(teclados.CB_TAR_MENU) == END and bot.texto == mensajes.TAR_SIN_SERVICIOS
    sembrar_srv(m.eng, m.a)
    b2 = bot_de(m, "admin_a")
    b2.toca(teclados.CB_TAR_MENU)
    assert b2.toca(f"{teclados.CB_TAR_SERV}{fila_srv_id(m.eng, m.a)}") == MENU  # sin tipos: no hay que elegir
    assert b2.texto == mensajes.TAR_SIN_TIPOS


def fila_srv_id(eng, lav) -> UUID:
    with eng.connect() as cx:
        return cx.execute(text("SELECT id FROM servicio WHERE lavadero_id=:l LIMIT 1"), {"l": lav}).scalar_one()


# ================================================================== ids nunca en textos

def test_e2e_ningun_texto_ni_boton_visible_contiene_un_uuid_en_todo_el_ciclo(mundo):
    """La comprobacion vive en Bot._enviar; aqui se recorre el ciclo completo y se afirma que los ids
    SI viajan en callback_data (si no, la comprobacion seria vacua)."""
    m = mundo
    sid = sembrar_srv(m.eng, m.a, "Lavado")
    bot = bot_de(m, "admin_a")
    bot.toca(teclados.CB_CAT_MENU)
    crear_ui(bot, "Ciclo")
    bot.toca(teclados.CB_TIP_LISTA)
    (ver,) = [b for b in bot.botones if b.startswith(teclados.CB_TIP_VER)]
    assert _UUID.search(ver)  # el id esta en callback_data...
    assert not any(_UUID.search(e) for e in bot.etiquetas) and not _UUID.search(bot.texto)  # ...no a la vista
    tid = UUID(ver.removeprefix(teclados.CB_TIP_VER))
    bot.toca(ver)
    editar_ui(bot, tid, "Ciclo 2")
    cambiar_estado_ui(bot, tid, activar=False)
    cambiar_estado_ui(bot, tid, activar=True)
    bot.toca(teclados.CB_TAR_MENU)
    assert any(_UUID.search(b) for b in bot.botones)
    definir_ui(bot, sid, tid, "5000")
    bot.toca(f"{teclados.CB_TAR_TPAG}0:{sid}")
    assert any(_UUID.search(b) for b in bot.botones) and not any(_UUID.search(e) for e in bot.etiquetas)
    bot_de(m, "admin_b").toca(ver)  # error no encontrado
    assert bot_de(m, "cliente_a").toca(ver) == END  # error de acceso
    bot.toca(teclados.CB_CANCELAR)
    assert str(m.a) not in "".join(bot.etiquetas) + bot.texto
