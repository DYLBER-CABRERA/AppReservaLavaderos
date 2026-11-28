"""E2E SPEC-009: ConversationHandler real de Telegram (Update falso) + casos de uso reales + PostgreSQL real.

Cada prueba verifica el estado persistido en la base, no solo el mensaje. Se omiten rapido si PostgreSQL no responde.
"""
from __future__ import annotations

import asyncio
from datetime import time
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker
from telegram.ext import ConversationHandler

from src.bootstrap.container import componer_configuracion, componer_identidad, componer_lectura_configuracion
from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.handlers import admin
from src.interfaces.telegram.handlers.admin import (
    CONF_DATOS,
    CONF_HORARIO,
    CONF_REGLAS,
    DIA,
    MENU,
    NOMBRE,
    REGLA,
    TRAMOS,
    VALOR,
    ZONA,
    crear_handlers_admin,
)
from tests.helpers_telegram import TextoVisible

TG = 940_000_000 + (uuid4().int % 1_000_000) * 10


class Bot:
    """Un usuario de Telegram: toca botones y escribe texto contra el ConversationHandler real."""

    def __init__(self, ident, conf, tid: int, data: dict | None = None) -> None:
        (self.conv,) = crear_handlers_admin(ident, conf)
        self.tid = tid
        self.data: dict = data if data is not None else {}
        self.estado: int | None = None
        self.msg = None

    def _handler(self, data, texto):
        grupos = [self.conv.entry_points if self.estado is None else self.conv.states[self.estado]]
        grupos.append(self.conv.fallbacks)
        for g in grupos:
            for h in g:
                if data is not None and hasattr(h, "pattern") and h.pattern.match(data):
                    return h
                if texto is not None and type(h).__name__ == "MessageHandler":
                    return h
        raise AssertionError(f"sin handler para {data!r}/{texto!r} en estado {self.estado}")

    def _enviar(self, data=None, texto=None) -> int:
        h = self._handler(data, texto)
        msg = SimpleNamespace(text=texto, reply_text=AsyncMock())
        query = SimpleNamespace(answer=AsyncMock(), data=data)
        upd = SimpleNamespace(
            effective_user=SimpleNamespace(id=self.tid), effective_message=msg,
            callback_query=query if data else None,
        )
        self.msg = msg
        res = asyncio.run(h.callback(upd, SimpleNamespace(args=[], user_data=self.data)))
        self.estado = None if res == ConversationHandler.END else res
        return res

    def toca(self, data: str) -> int:
        return self._enviar(data=data)

    def escribe(self, texto: str) -> int:
        return self._enviar(texto=texto)

    @property
    def texto(self) -> str:
        return TextoVisible(self.msg.reply_text.call_args.args[0])

    def abrir(self) -> None:
        assert self.toca(teclados.CB_CFG_MENU) == MENU


@pytest.fixture
def mundo(engine):
    with engine.begin() as cx:
        a = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('E2E-A') RETURNING id")).scalar_one()
        b = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('E2E-B') RETURNING id")).scalar_one()
        ids = {}
        for k, (off, lav, rol) in {
            "admin_a": (0, a, "administrador"), "admin_b": (1, b, "administrador"),
            "cliente_a": (2, a, "cliente"), "empleado_a": (3, a, "empleado"),
        }.items():
            u = cx.execute(
                text("INSERT INTO usuario (telegram_id, nombre) VALUES (:t,:n) RETURNING id"),
                {"t": TG + off, "n": k},
            ).scalar_one()
            cx.execute(
                text("INSERT INTO membresia (usuario_id, lavadero_id, rol) VALUES (:u,:l,:r)"),
                {"u": u, "l": lav, "r": rol},
            )
            ids[k] = TG + off
        # Estado inicial de B para comprobar que nunca cambia.
        cx.execute(text("INSERT INTO horario_atencion (lavadero_id, dia_semana, apertura, cierre) "
                        "VALUES (:l, 4, '10:00', '15:00')"), {"l": b})
    sf = sessionmaker(engine, expire_on_commit=False)
    lectura = componer_lectura_configuracion(sf)
    ident = componer_identidad(sf, lectura)
    conf = componer_configuracion(sf, ident, lectura)
    yield ident, conf, a, b, ids, engine
    with engine.begin() as cx:
        cx.execute(text("DELETE FROM horario_atencion WHERE lavadero_id IN (:a,:b)"), {"a": a, "b": b})
        cx.execute(text("DELETE FROM membresia WHERE lavadero_id IN (:a,:b)"), {"a": a, "b": b})
        cx.execute(text("DELETE FROM usuario WHERE telegram_id BETWEEN :i AND :f"), {"i": TG, "f": TG + 9})
        cx.execute(text("DELETE FROM lavadero WHERE id IN (:a,:b)"), {"a": a, "b": b})


def fila(eng, lav):
    with eng.connect() as cx:
        return tuple(cx.execute(text(
            "SELECT nombre, zona_horaria, min_anticipacion_horas, max_anticipacion_dias, limite_cambio_horas,"
            " aviso_1_horas, aviso_2_horas FROM lavadero WHERE id=:l"), {"l": lav}).one())


def horario(eng, lav):
    with eng.connect() as cx:
        return [(r.dia_semana, r.apertura, r.cierre) for r in cx.execute(text(
            "SELECT dia_semana, apertura, cierre FROM horario_atencion WHERE lavadero_id=:l "
            "ORDER BY dia_semana, apertura"), {"l": lav})]


def bot(mundo, quien: str, activo=None) -> Bot:
    ident, conf, _a, _b, ids, _e = mundo
    data = {admin.LAVADERO_ACTIVO: str(activo)} if activo else {}
    return Bot(ident, conf, ids[quien], data)


DEF_REGLAS = (2, 30, 2, 24, 1)


# ------------------------------------------------------------------ ver

@pytest.mark.ac("AC-009-01")
def test_e2e_ver_configuracion_muestra_lo_persistido_sin_ids(mundo):
    _i, _c, a, _b, _ids, eng = mundo
    with eng.begin() as cx:
        cx.execute(text("INSERT INTO horario_atencion (lavadero_id, dia_semana, apertura, cierre) VALUES "
                        "(:l,0,'08:00','12:00'),(:l,0,'14:00','18:00')"), {"l": a})
    b = bot(mundo, "admin_a")  # sin enlace en sesion: unica membresia (P15-07)
    b.abrir()
    assert b.toca(teclados.CB_CFG_VER) == MENU
    assert "E2E-A" in b.texto and "America/Bogota" in b.texto
    assert "Lunes: 08:00-12:00, 14:00-18:00" in b.texto and "Martes: Cerrado" in b.texto
    assert "E2E-B" not in b.texto and str(a) not in b.texto and "10:00" not in b.texto


# ------------------------------------------------------------------ datos (AC-009-02)

@pytest.mark.ac("AC-009-02")
def test_e2e_editar_datos_persiste_y_dato_faltante_se_rechaza_sin_tocar_la_base(mundo):
    _i, _c, a, _b, _ids, eng = mundo
    antes = fila(eng, a)
    b = bot(mundo, "admin_a")
    b.abrir()
    assert b.toca(teclados.CB_CFG_DATOS) == NOMBRE
    assert b.escribe("   ") == ZONA  # nombre vacio (dato obligatorio faltante)
    assert b.escribe("America/Bogota") == CONF_DATOS
    assert b.toca(teclados.CB_CFG_GUARDAR) == NOMBRE  # el backend lo rechaza y se vuelve a pedir
    assert "nombre" in b.texto.lower()
    assert fila(eng, a) == antes
    # Zona invalida: tambien rechazada.
    assert b.escribe("Lavadero Luna") == ZONA
    assert b.escribe("Marte/Olimpo") == CONF_DATOS
    assert b.toca(teclados.CB_CFG_GUARDAR) == NOMBRE
    assert fila(eng, a) == antes
    # Reintento valido: se persiste, normalizado.
    assert b.escribe("  Lavadero   Luna ") == ZONA
    assert b.escribe("America/Lima") == CONF_DATOS
    assert b.toca(teclados.CB_CFG_GUARDAR) == MENU
    despues = fila(eng, a)
    assert despues[:2] == ("Lavadero Luna", "America/Lima") and despues[2:] == antes[2:]
    assert mensajes.CFG_GUARDADO_DATOS in b.texto


# ------------------------------------------------------------------ horario (AC-009-01)

@pytest.mark.ac("AC-009-01")
def test_e2e_editar_un_dia_conserva_los_demas_y_cierre_invalido_no_persiste(mundo):
    _i, _c, a, _b, _ids, eng = mundo
    with eng.begin() as cx:
        cx.execute(text("INSERT INTO horario_atencion (lavadero_id, dia_semana, apertura, cierre) VALUES "
                        "(:l,0,'08:00','12:00'),(:l,0,'14:00','18:00'),(:l,1,'08:00','18:00'),(:l,5,'09:00','13:00')"),
                   {"l": a})
    base = horario(eng, a)
    b = bot(mundo, "admin_a")
    b.abrir()
    assert b.toca(teclados.CB_CFG_HORARIO) == DIA
    assert b.toca(f"{teclados.CB_CFG_DIA}2") == TRAMOS
    # Cierre anterior a apertura: rechazado por el backend, nada cambia.
    assert b.escribe("18:00-08:00") == CONF_HORARIO
    assert b.toca(teclados.CB_CFG_GUARDAR) == TRAMOS
    assert horario(eng, a) == base
    # Cierre igual a apertura: rechazado.
    assert b.escribe("09:00-09:00") == CONF_HORARIO
    assert b.toca(teclados.CB_CFG_GUARDAR) == TRAMOS
    assert horario(eng, a) == base
    # Valido: solo cambia el miercoles.
    assert b.escribe("07:00-11:00, 13:00-17:00") == CONF_HORARIO
    assert b.toca(teclados.CB_CFG_GUARDAR) == MENU
    assert horario(eng, a) == base[:3] + [(2, time(7), time(11)), (2, time(13), time(17))] + base[3:]
    # Cerrar el lunes: se quita solo ese dia.
    b.toca(teclados.CB_CFG_HORARIO)
    b.toca(f"{teclados.CB_CFG_DIA}0")
    assert b.toca(teclados.CB_CFG_CERRADO) == CONF_HORARIO
    assert b.toca(teclados.CB_CFG_GUARDAR) == MENU
    assert [d for d, *_ in horario(eng, a)] == [1, 2, 2, 5]


@pytest.mark.ac("AC-009-01")
def test_e2e_tramos_solapados_se_rechazan(mundo):
    _i, _c, a, _b, _ids, eng = mundo
    b = bot(mundo, "admin_a")
    b.abrir()
    b.toca(teclados.CB_CFG_HORARIO)
    b.toca(f"{teclados.CB_CFG_DIA}3")
    b.escribe("08:00-12:00, 11:00-15:00")
    assert b.toca(teclados.CB_CFG_GUARDAR) == TRAMOS
    assert horario(eng, a) == []


# ------------------------------------------------------------------ reglas (AC-009-03/04)

@pytest.mark.ac("AC-009-03")
def test_e2e_minimo_mayor_o_igual_al_maximo_se_rechaza_y_valido_se_persiste(mundo):
    _i, _c, a, _b, _ids, eng = mundo
    b = bot(mundo, "admin_a")
    b.abrir()
    assert b.toca(teclados.CB_CFG_REGLAS) == REGLA
    assert b.toca(f"{teclados.CB_CFG_REGLA}max") == VALOR
    assert b.escribe("1") == CONF_REGLAS  # max = 1 dia (24 h) > min 2 h: valido
    assert b.toca(teclados.CB_CFG_GUARDAR) == MENU
    assert fila(eng, a)[2:] == (2, 1, 2, 24, 1)
    # Ahora min = 24 h == max (1 dia): rechazado (P09-02).
    b.toca(teclados.CB_CFG_REGLAS)
    b.toca(f"{teclados.CB_CFG_REGLA}min")
    assert b.escribe("24") == CONF_REGLAS
    assert b.toca(teclados.CB_CFG_GUARDAR) == VALOR
    assert fila(eng, a)[2:] == (2, 1, 2, 24, 1)
    # 23 h < 24 h: valido (limite).
    assert b.escribe("23") == CONF_REGLAS
    assert b.toca(teclados.CB_CFG_GUARDAR) == MENU
    assert fila(eng, a)[2:] == (23, 1, 2, 24, 1)


@pytest.mark.ac("AC-009-04")
def test_e2e_cero_y_aviso_posterior_a_la_cita_se_rechazan_sin_tocar_la_base(mundo):
    _i, _c, a, _b, _ids, eng = mundo
    b = bot(mundo, "admin_a")
    b.abrir()
    for cb in mensajes.REGLAS:
        b.estado = None
        b.abrir()
        b.toca(teclados.CB_CFG_REGLAS)
        assert b.toca(f"{teclados.CB_CFG_REGLA}{cb}") == VALOR
        assert b.escribe("0") == CONF_REGLAS  # el borde no decide: 0 -> backend
        assert b.toca(teclados.CB_CFG_GUARDAR) == VALOR, cb
        assert b.texto.startswith("Reglas no validas")
        assert fila(eng, a)[2:] == DEF_REGLAS, cb


@pytest.mark.ac("AC-009-04")
def test_e2e_editar_reglas_validas_conserva_las_otras(mundo):
    _i, _c, a, _b, _ids, eng = mundo
    b = bot(mundo, "admin_a")
    b.abrir()
    b.toca(teclados.CB_CFG_REGLAS)
    b.toca(f"{teclados.CB_CFG_REGLA}a2")
    assert b.escribe("3") == CONF_REGLAS
    assert b.toca(teclados.CB_CFG_GUARDAR) == MENU
    assert fila(eng, a)[2:] == (2, 30, 2, 24, 3)
    assert mensajes.CFG_GUARDADO_REGLAS in b.texto


# ------------------------------------------------------------------ roles y otro lavadero (BR-04, P0-07)

@pytest.mark.ac("AC-009-01")
@pytest.mark.parametrize("quien", ["cliente_a", "empleado_a"])
def test_e2e_solo_el_administrador_configura(mundo, quien):
    _i, _c, a, _b, _ids, eng = mundo
    antes = (fila(eng, a), horario(eng, a))
    b = bot(mundo, quien, activo=a)
    assert b.toca(teclados.CB_CFG_MENU) == ConversationHandler.END
    assert b.texto == errores.NO_AUTORIZADO
    assert (fila(eng, a), horario(eng, a)) == antes


@pytest.mark.ac("AC-009-01")
@pytest.mark.ac("AC-009-02")
@pytest.mark.ac("AC-009-03")
def test_e2e_otro_lavadero_admin_de_a_no_ve_ni_modifica_b(mundo):
    """P0-07: aunque la sesion apunte a B, el admin de A no entra ni cambia nada de B."""
    ident, conf, a, b_id, ids, eng = mundo
    antes_b = (fila(eng, b_id), horario(eng, b_id))
    forzado = bot(mundo, "admin_a", activo=b_id)
    assert forzado.toca(teclados.CB_CFG_MENU) == ConversationHandler.END
    assert forzado.texto == errores.SIN_PERFIL and "E2E-B" not in forzado.texto
    # Con un contexto fabricado hacia B, los casos de uso rechazan (sin tocar B).
    from src.modules.configuracion.application import ActualizarDatosCmd, ConfigurarReglasCmd
    from src.shared.contexto import Contexto, Rol
    from src.shared.errores import ErrorDominio

    uid = ident.resolver_contexto(ids["admin_a"], a).usuario_id
    falso = Contexto(uid, b_id, Rol.ADMINISTRADOR)
    for op in (
        lambda: conf.ver_configuracion(falso),
        lambda: conf.actualizar_datos(ActualizarDatosCmd("Hack", "America/Lima"), falso),
        lambda: conf.configurar_reglas(ConfigurarReglasCmd(5, 5, 5, 5, 5), falso),
    ):
        with pytest.raises(ErrorDominio):
            op()
    assert (fila(eng, b_id), horario(eng, b_id)) == antes_b
    # El administrador de B si ve lo suyo y no lo de A.
    legitimo = bot(mundo, "admin_b")
    legitimo.abrir()
    legitimo.toca(teclados.CB_CFG_VER)
    assert "E2E-B" in legitimo.texto and "Viernes: 10:00-15:00" in legitimo.texto
    assert "E2E-A" not in legitimo.texto


@pytest.mark.ac("AC-009-01")
def test_e2e_membresia_desactivada_no_configura(mundo):
    _i, _c, a, _b, ids, eng = mundo
    with eng.begin() as cx:
        cx.execute(text("UPDATE membresia SET activo=false WHERE lavadero_id=:l AND rol='administrador'"), {"l": a})
    b = bot(mundo, "admin_a", activo=a)
    assert b.toca(teclados.CB_CFG_MENU) == ConversationHandler.END
    assert b.texto == errores.DESACTIVADO


# Constantes importadas para fijar que el flujo expone los estados esperados (evita F401 y documenta).
assert (CONF_DATOS, CONF_HORARIO, CONF_REGLAS, ZONA) is not None


@pytest.mark.ac("AC-009-01")
def test_e2e_admin_de_dos_lavaderos_sin_enlace_en_sesion_no_elige_lavadero_p09_10(mundo):
    """P09-10 (limitacion documentada): sin /start <id> en la sesion no se adivina el lavadero; con el enlace, opera
    solo sobre el elegido y no toca el otro."""
    _i, _c, a, b_id, ids, eng = mundo
    with eng.begin() as cx:
        uid = cx.execute(text("SELECT id FROM usuario WHERE telegram_id=:t"), {"t": ids["admin_a"]}).scalar_one()
        cx.execute(text("INSERT INTO membresia (usuario_id, lavadero_id, rol) VALUES (:u,:l,'administrador')"),
                   {"u": uid, "l": b_id})
    antes_b = fila(eng, b_id)
    sin = bot(mundo, "admin_a")
    assert sin.toca(teclados.CB_CFG_MENU) == ConversationHandler.END
    assert sin.texto == errores.ENLACE_INVALIDO
    con = bot(mundo, "admin_a", activo=a)
    con.abrir()
    con.toca(teclados.CB_CFG_REGLAS)
    con.toca(f"{teclados.CB_CFG_REGLA}a2")
    con.escribe("5")
    con.toca(teclados.CB_CFG_GUARDAR)
    assert fila(eng, a)[-1] == 5 and fila(eng, b_id) == antes_b
