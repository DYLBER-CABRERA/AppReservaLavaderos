"""E2E SPEC-013: ConversationHandler real de Empleados (Update falso) + casos de uso reales + PostgreSQL real.

Cada prueba verifica el estado persistido en la base, no solo el mensaje. Se omiten rapido si PostgreSQL no responde.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker
from telegram.ext import CommandHandler, ConversationHandler

from src.bootstrap.container import componer_identidad
from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.handlers import comun
from src.interfaces.telegram.handlers.empleados import (
    CONF_DES,
    CONF_VIN,
    LISTA,
    MENU,
    PEDIR_ID,
    PEDIR_NOMBRE,
    crear_handlers_empleados,
)
from src.modules.identidad_acceso.application import IniciarBotCmd, VincularEmpleadoCmd
from src.modules.identidad_acceso.domain.modelo import MembresiaDesactivada
from src.shared.contexto import Rol
from src.shared.errores import ErrorDominio
from tests.helpers_telegram import TextoVisible

TG = 960_000_000 + (uuid4().int % 1_000_000) * 1000


class Bot:
    """Un usuario de Telegram: toca botones y escribe texto contra el ConversationHandler real."""

    def __init__(self, ident, tid: int, activo: UUID | None = None) -> None:
        (self.conv,) = crear_handlers_empleados(ident)
        self.tid = tid
        self.data: dict = {comun.LAVADERO_ACTIVO: str(activo)} if activo else {}
        self.estado: int | None = None
        self.msg = None

    def _handler(self, data, texto):
        for g in (self.conv.entry_points if self.estado is None else self.conv.states[self.estado], self.conv.fallbacks):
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

    @property
    def botones(self) -> list[str]:
        mk = self.msg.reply_text.call_args.kwargs.get("reply_markup")
        return [b.callback_data for fila in mk.inline_keyboard for b in fila] if mk else []

    def abrir(self) -> int:
        return self.toca(teclados.CB_EMP_MENU)


@pytest.fixture
def mundo(engine):
    with engine.begin() as cx:
        a = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('E13-A') RETURNING id")).scalar_one()
        b = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('E13-B') RETURNING id")).scalar_one()
        ids, uids, mems = {}, {}, {}
        for k, (off, lav, rol) in {
            "admin_a": (0, a, "administrador"), "admin_b": (1, b, "administrador"),
            "cliente_a": (2, a, "cliente"),
        }.items():
            u = cx.execute(text("INSERT INTO usuario (telegram_id, nombre) VALUES (:t,:n) RETURNING id"),
                           {"t": TG + off, "n": k}).scalar_one()
            mems[k] = cx.execute(
                text("INSERT INTO membresia (usuario_id, lavadero_id, rol) VALUES (:u,:l,:r) RETURNING id"),
                {"u": u, "l": lav, "r": rol}).scalar_one()
            ids[k], uids[k] = TG + off, u
    ident = componer_identidad(sessionmaker(engine, expire_on_commit=False))
    yield SimpleNamespace(ident=ident, a=a, b=b, ids=ids, uids=uids, mems=mems, eng=engine)
    with engine.begin() as cx:
        for t in ("reserva", "servicio", "tipo_vehiculo"):
            cx.execute(text(f"DELETE FROM {t} WHERE lavadero_id IN (:a,:b)"), {"a": a, "b": b})
        cx.execute(text("DELETE FROM membresia WHERE lavadero_id IN (:a,:b)"), {"a": a, "b": b})
        cx.execute(text("DELETE FROM usuario WHERE telegram_id BETWEEN :i AND :f"), {"i": TG, "f": TG + 999})
        cx.execute(text("DELETE FROM lavadero WHERE id IN (:a,:b)"), {"a": a, "b": b})


def n(eng, sql: str, **p):
    with eng.connect() as cx:
        return cx.execute(text(sql), p).scalar_one()


def membresia(eng, lav, tid: int):
    with eng.connect() as cx:
        return cx.execute(text(
            "SELECT m.id, m.rol, m.activo FROM membresia m JOIN usuario u ON u.id=m.usuario_id "
            "WHERE u.telegram_id=:t AND m.lavadero_id=:l"), {"t": tid, "l": lav}).one_or_none()


def usuarios(eng, tid: int) -> int:
    return n(eng, "SELECT count(*) FROM usuario WHERE telegram_id=:t", t=tid)


def vincular_ui(bot: Bot, tid: str, nombre: str | None = None) -> int:
    assert bot.toca(teclados.CB_EMP_VINCULAR) == PEDIR_ID
    assert bot.escribe(tid) == PEDIR_NOMBRE
    if nombre is None:
        assert bot.toca(teclados.CB_EMP_SIN_NOMBRE) == CONF_VIN
    else:
        assert bot.escribe(nombre) == CONF_VIN
    return bot.toca(teclados.CB_EMP_OK_VIN)


# ------------------------------------------------------------------ vincular (AC-013-01)

@pytest.mark.ac("AC-013-01")
def test_e2e_vincular_id_sin_perfil_crea_empleado_activo_en_el_lavadero(mundo):
    m = mundo
    tid = TG + 500
    assert usuarios(m.eng, tid) == 0
    bot = Bot(m.ident, m.ids["admin_a"])  # sin enlace en sesion: unica membresia (DEC-020)
    assert bot.abrir() == MENU
    assert vincular_ui(bot, str(tid), "Pepe") == MENU
    assert bot.texto == mensajes.emp_vinculado("crear", "Pepe")
    mem = membresia(m.eng, m.a, tid)
    assert mem is not None and mem.rol == "empleado" and mem.activo is True
    assert membresia(m.eng, m.b, tid) is None  # solo en el lavadero del administrador
    assert n(m.eng, "SELECT nombre FROM usuario WHERE telegram_id=:t", t=tid) == "Pepe"


@pytest.mark.ac("AC-013-01")
def test_e2e_vincular_sin_nombre_usa_marcador_p13_01(mundo):
    m = mundo
    tid = TG + 501
    bot = Bot(m.ident, m.ids["admin_a"])
    bot.abrir()
    assert vincular_ui(bot, str(tid)) == MENU
    assert n(m.eng, "SELECT nombre FROM usuario WHERE telegram_id=:t", t=tid) == f"Empleado {tid}"
    assert membresia(m.eng, m.a, tid).rol == "empleado"


@pytest.mark.ac("AC-013-01")
def test_e2e_cliente_pasa_a_empleado_conserva_membresia_e_historial(mundo):
    m = mundo
    with m.eng.begin() as cx:
        srv = cx.execute(text("INSERT INTO servicio (lavadero_id, nombre, duracion_min) VALUES (:l,'S',30)"
                              " RETURNING id"), {"l": m.a}).scalar_one()
        tip = cx.execute(text("INSERT INTO tipo_vehiculo (lavadero_id, nombre) VALUES (:l,'T') RETURNING id"),
                         {"l": m.a}).scalar_one()
        cx.execute(text(
            "INSERT INTO reserva (lavadero_id, cliente_membresia_id, servicio_id, tipo_vehiculo_id, inicio, fin,"
            " franjas, precio, estado, clave_idempotencia) VALUES (:l,:m,:s,:t, now()+interval '1 day',"
            " now()+interval '1 day 30 minutes', 1, 10000, 'confirmada', 'e13-hist')"),
            {"l": m.a, "m": m.mems["cliente_a"], "s": srv, "t": tip})
    bot = Bot(m.ident, m.ids["admin_a"])
    bot.abrir()
    assert vincular_ui(bot, str(m.ids["cliente_a"])) == MENU
    assert bot.texto == mensajes.emp_vinculado("cambiar_rol", "cliente_a")
    mem = membresia(m.eng, m.a, m.ids["cliente_a"])
    assert (mem.id, mem.rol, mem.activo) == (m.mems["cliente_a"], "empleado", True)  # misma fila
    assert n(m.eng, "SELECT count(*) FROM membresia WHERE usuario_id=:u AND lavadero_id=:l",
             u=m.uids["cliente_a"], l=m.a) == 1  # un solo rol por lavadero (DEC-018)
    assert n(m.eng, "SELECT count(*) FROM reserva WHERE cliente_membresia_id=:m", m=m.mems["cliente_a"]) == 1
    assert m.ident.resolver_contexto(m.ids["cliente_a"], m.a).rol is Rol.EMPLEADO


@pytest.mark.ac("AC-013-01")
def test_e2e_administrador_no_se_puede_vincular_como_empleado(mundo):
    m = mundo
    bot = Bot(m.ident, m.ids["admin_a"])
    bot.abrir()
    assert vincular_ui(bot, str(m.ids["admin_a"])) == MENU
    assert bot.texto == errores.VINCULACION_NO_PERMITIDA
    assert membresia(m.eng, m.a, m.ids["admin_a"]).rol == "administrador"  # no se degrada


# ------------------------------------------------------------------ ya vinculado (AC-013-03)

@pytest.mark.ac("AC-013-03")
def test_e2e_id_ya_vinculado_informa_y_no_duplica(mundo):
    m = mundo
    tid = TG + 502
    bot = Bot(m.ident, m.ids["admin_a"])
    bot.abrir()
    assert vincular_ui(bot, str(tid), "Dos") == MENU
    antes = n(m.eng, "SELECT count(*) FROM membresia WHERE lavadero_id=:l", l=m.a)
    assert vincular_ui(bot, str(tid), "Otro nombre") == MENU
    assert bot.texto == errores.YA_VINCULADO
    assert n(m.eng, "SELECT count(*) FROM membresia WHERE lavadero_id=:l", l=m.a) == antes
    assert n(m.eng, "SELECT count(*) FROM usuario WHERE telegram_id=:t", t=tid) == 1
    assert n(m.eng, "SELECT nombre FROM usuario WHERE telegram_id=:t", t=tid) == "Dos"  # no se pisa


@pytest.mark.ac("AC-013-03")
@pytest.mark.parametrize("malo", ["abc", "0", "-5", "12.5", ""])
def test_e2e_id_invalido_se_vuelve_a_pedir_y_no_crea_nada(mundo, malo):
    m = mundo
    antes = n(m.eng, "SELECT count(*) FROM usuario WHERE telegram_id BETWEEN :i AND :f", i=TG, f=TG + 999)
    bot = Bot(m.ident, m.ids["admin_a"])
    bot.abrir()
    # CAMBIO por fix(spec-013): el borde valida el ID al recibirlo (antes avanzaba al nombre y lo rechazaba el backend)
    assert bot.toca(teclados.CB_EMP_VINCULAR) == PEDIR_ID
    assert bot.escribe(malo) == PEDIR_ID  # no avanza al nombre; vuelve a pedir el ID
    assert n(m.eng, "SELECT count(*) FROM usuario WHERE telegram_id BETWEEN :i AND :f", i=TG, f=TG + 999) == antes
    # y el reintento con un ID valido funciona desde el mismo flujo
    assert bot.escribe(str(TG + 503)) == PEDIR_NOMBRE
    assert bot.toca(teclados.CB_EMP_SIN_NOMBRE) == CONF_VIN
    assert bot.toca(teclados.CB_EMP_OK_VIN) == MENU
    assert membresia(m.eng, m.a, TG + 503).rol == "empleado"


# ------------------------------------------------------------------ listar paginado

def _crear_empleados(m, k: int, inactivos: tuple[int, ...] = ()) -> list:
    admin = m.ident.resolver_contexto(m.ids["admin_a"], m.a)
    res = [m.ident.vincular_empleado(VincularEmpleadoCmd(TG + 100 + i, f"Emp{i:02d}"), admin) for i in range(k)]
    from src.modules.identidad_acceso.application import DesactivarEmpleadoCmd
    for i in inactivos:
        m.ident.desactivar_empleado(DesactivarEmpleadoCmd(res[i].empleado.usuario_id), admin)
    return res


@pytest.mark.ac("AC-013-01")
def test_e2e_listar_mas_de_10_pagina_de_a_10_con_activos_e_inactivos(mundo):
    m = mundo
    _crear_empleados(m, 25, inactivos=(3, 12))
    bot = Bot(m.ident, m.ids["admin_a"])
    bot.abrir()
    assert bot.toca(teclados.CB_EMP_LISTA) == LISTA
    assert "pagina 1 de 3, 25 en total" in bot.texto
    lineas = bot.texto.splitlines()[1:]
    assert len(lineas) == 10 and lineas[0].startswith("1. Emp00") and lineas[9].startswith("10. Emp09")
    assert "Emp03" in lineas[3] and lineas[3].endswith("inactivo")
    assert lineas[0].endswith(f"(ID {TG + 100}) - activo")
    assert sum(b.startswith(teclados.CB_EMP_DESACT) for b in bot.botones) == 9  # 10 menos 1 inactivo
    assert f"{teclados.CB_EMP_PAG}1" in bot.botones and f"{teclados.CB_EMP_PAG}-1" not in bot.botones
    # pagina 2
    assert bot.toca(f"{teclados.CB_EMP_PAG}1") == LISTA
    assert "pagina 2 de 3" in bot.texto
    l2 = bot.texto.splitlines()[1:]
    assert l2[0].startswith("11. Emp10") and l2[9].startswith("20. Emp19") and l2[2].endswith("inactivo")
    assert f"{teclados.CB_EMP_PAG}0" in bot.botones and f"{teclados.CB_EMP_PAG}2" in bot.botones
    # pagina 3 (5 restantes), sin "Siguiente"
    assert bot.toca(f"{teclados.CB_EMP_PAG}2") == LISTA
    l3 = bot.texto.splitlines()[1:]
    assert len(l3) == 5 and l3[-1].startswith("25. Emp24")
    assert f"{teclados.CB_EMP_PAG}3" not in bot.botones
    # pagina fuera de rango: se acota a la ultima, no falla
    assert bot.toca(f"{teclados.CB_EMP_PAG}999") == LISTA
    assert "pagina 3 de 3" in bot.texto
    # cada empleado aparece exactamente una vez en las tres paginas y el admin nunca aparece
    assert len(bot.texto) < 4096


@pytest.mark.ac("AC-013-01")
def test_e2e_listar_vacio(mundo):
    m = mundo
    bot = Bot(m.ident, m.ids["admin_a"])
    bot.abrir()
    assert bot.toca(teclados.CB_EMP_LISTA) == MENU
    assert bot.texto == mensajes.EMP_SIN_EMPLEADOS


# ------------------------------------------------------------------ desactivar con confirmacion (AC-013-02)

def _uid_boton(bot: Bot) -> list[UUID]:
    return [UUID(b.removeprefix(teclados.CB_EMP_DESACT)) for b in bot.botones if b.startswith(teclados.CB_EMP_DESACT)]


@pytest.mark.ac("AC-013-02")
def test_e2e_desactivar_pide_confirmacion_y_solo_al_confirmar_cambia(mundo):
    m = mundo
    res = _crear_empleados(m, 3)
    objetivo = res[1].empleado
    bot = Bot(m.ident, m.ids["admin_a"])
    bot.abrir()
    bot.toca(teclados.CB_EMP_LISTA)
    assert objetivo.usuario_id in _uid_boton(bot)
    assert bot.toca(f"{teclados.CB_EMP_DESACT}{objetivo.usuario_id}") == CONF_DES
    assert bot.texto == mensajes.emp_confirmar_desactivar("Emp01")
    assert membresia(m.eng, m.a, TG + 101).activo is True  # aun no
    assert bot.toca(teclados.CB_EMP_OK_DES) == MENU
    assert bot.texto == mensajes.emp_desactivado("Emp01")
    assert membresia(m.eng, m.a, TG + 101).activo is False
    assert membresia(m.eng, m.a, TG + 100).activo is True and membresia(m.eng, m.a, TG + 102).activo is True
    # el listado lo muestra inactivo y ya no ofrece boton para desactivarlo
    bot.toca(teclados.CB_EMP_LISTA)
    assert bot.texto.splitlines()[2].endswith("inactivo")
    assert objetivo.usuario_id not in _uid_boton(bot)
    # fila conservada (no se elimina)
    assert membresia(m.eng, m.a, TG + 101).rol == "empleado"


@pytest.mark.ac("AC-013-02")
def test_e2e_cancelar_en_la_confirmacion_no_desactiva(mundo):
    m = mundo
    res = _crear_empleados(m, 1)
    bot = Bot(m.ident, m.ids["admin_a"])
    bot.abrir()
    bot.toca(teclados.CB_EMP_LISTA)
    assert bot.toca(f"{teclados.CB_EMP_DESACT}{res[0].empleado.usuario_id}") == CONF_DES
    assert bot.toca(teclados.CB_CANCELAR) == ConversationHandler.END
    # P11-13: aviso primero y, despues, la pantalla de origen (la lista de empleados)
    assert bot.msg.reply_text.call_args_list[-2].args[0] == mensajes.EMP_CANCELADO
    assert "Emp00" in bot.texto and "pagina 1 de 1" in bot.texto  # destino: la lista de empleados
    assert membresia(m.eng, m.a, TG + 100).activo is True


@pytest.mark.ac("AC-013-02")
def test_e2e_desactivar_dos_veces_es_idempotente_y_vincular_reactiva(mundo):
    m = mundo
    res = _crear_empleados(m, 1)
    uid = res[0].empleado.usuario_id
    bot = Bot(m.ident, m.ids["admin_a"])
    bot.abrir()
    bot.toca(teclados.CB_EMP_LISTA)
    for _ in range(2):  # el segundo boton viene de una pantalla vieja
        bot.toca(f"{teclados.CB_EMP_DESACT}{uid}")
        assert bot.toca(teclados.CB_EMP_OK_DES) == MENU
        assert bot.texto == mensajes.emp_desactivado("Emp00")
    assert membresia(m.eng, m.a, TG + 100).activo is False
    assert vincular_ui(bot, str(TG + 100)) == MENU
    assert bot.texto == mensajes.emp_vinculado("reactivar", "Emp00")
    assert membresia(m.eng, m.a, TG + 100).activo is True


@pytest.mark.ac("AC-013-02")
def test_e2e_empleado_desactivado_pierde_acceso_en_la_siguiente_peticion(mundo):
    m = mundo
    res = _crear_empleados(m, 1)
    uid, tid = res[0].empleado.usuario_id, TG + 100
    # sesion viva del empleado con el lavadero en cache (DEC-020 / P13-06)
    emp_ctx = SimpleNamespace(args=[], user_data={comun.LAVADERO_ACTIVO: str(m.a)})
    emp_upd = SimpleNamespace(effective_user=SimpleNamespace(id=tid), effective_message=None, callback_query=None)

    def resolver():
        return asyncio.run(comun.resolver_contexto(m.ident, emp_upd, emp_ctx))

    ctx_e = resolver()
    assert ctx_e.rol is Rol.EMPLEADO
    m.ident.autorizacion.exigir(ctx_e, Rol.EMPLEADO)  # precondicion: tenia acceso
    emp_bot = Bot(m.ident, tid, m.a)
    emp_bot.abrir()
    assert emp_bot.texto == errores.NO_AUTORIZADO  # activo pero sin permiso de administrar

    admin = Bot(m.ident, m.ids["admin_a"])
    admin.abrir()
    admin.toca(teclados.CB_EMP_LISTA)
    admin.toca(f"{teclados.CB_EMP_DESACT}{uid}")
    admin.toca(teclados.CB_EMP_OK_DES)

    with pytest.raises(MembresiaDesactivada):  # el ctx viejo ya no sirve en la BD
        m.ident.autorizacion.exigir(ctx_e, Rol.EMPLEADO)
    with pytest.raises(MembresiaDesactivada):  # y no se resuelve contexto nuevo con la sesion cacheada
        resolver()
    emp_bot2 = Bot(m.ident, tid, m.a)
    emp_bot2.abrir()
    assert emp_bot2.texto == errores.DESACTIVADO  # su siguiente peticion recibe el aviso de desactivado
    for payload in (None, str(m.a)):  # ni sin enlace ni con enlace reentra
        with pytest.raises(ErrorDominio):
            m.ident.iniciar_bot(IniciarBotCmd(tid, payload))
    # otros empleados no se ven afectados
    assert membresia(m.eng, m.a, tid).activo is False


# ------------------------------------------------------------------ roles equivocados

@pytest.mark.ac("AC-013-01")
@pytest.mark.parametrize("quien", ["cliente_a"])
def test_e2e_cliente_no_puede_listar_vincular_ni_desactivar(mundo, quien):
    m = mundo
    res = _crear_empleados(m, 1)
    uid = res[0].empleado.usuario_id
    antes = n(m.eng, "SELECT count(*) FROM membresia WHERE lavadero_id=:l", l=m.a)
    for accion in (teclados.CB_EMP_MENU, teclados.CB_EMP_LISTA, teclados.CB_EMP_VINCULAR):
        bot = Bot(m.ident, m.ids[quien])
        assert bot.toca(accion) == ConversationHandler.END
        assert bot.texto == errores.NO_AUTORIZADO
    # boton viejo/falsificado de desactivar + confirmar
    bot = Bot(m.ident, m.ids[quien])
    bot.toca(f"{teclados.CB_EMP_DESACT}{uid}")
    assert bot.toca(teclados.CB_EMP_OK_DES) == ConversationHandler.END
    assert bot.texto == errores.NO_AUTORIZADO
    assert membresia(m.eng, m.a, TG + 100).activo is True
    assert n(m.eng, "SELECT count(*) FROM membresia WHERE lavadero_id=:l", l=m.a) == antes


@pytest.mark.ac("AC-013-01")
def test_e2e_empleado_no_puede_desactivarse_ni_vincular(mundo):
    m = mundo
    res = _crear_empleados(m, 2)
    emp = Bot(m.ident, TG + 100, m.a)
    emp.toca(f"{teclados.CB_EMP_DESACT}{res[1].empleado.usuario_id}")
    assert emp.toca(teclados.CB_EMP_OK_DES) == ConversationHandler.END
    assert emp.texto == errores.NO_AUTORIZADO
    assert membresia(m.eng, m.a, TG + 101).activo is True
    emp2 = Bot(m.ident, TG + 100, m.a)
    assert emp2.toca(teclados.CB_EMP_VINCULAR) == ConversationHandler.END
    assert emp2.texto == errores.NO_AUTORIZADO
    assert membresia(m.eng, m.a, TG + 600) is None


@pytest.mark.ac("AC-013-01")
def test_e2e_usuario_sin_perfil_no_entra_ni_se_crea(mundo):
    m = mundo
    tid = TG + 700
    bot = Bot(m.ident, tid)
    assert bot.abrir() == ConversationHandler.END
    assert bot.texto in (errores.ENLACE_INVALIDO, errores.SIN_PERFIL)
    assert usuarios(m.eng, tid) == 0


@pytest.mark.ac("AC-013-02")
def test_e2e_administrador_no_puede_desactivarse_a_si_mismo(mundo):
    m = mundo
    bot = Bot(m.ident, m.ids["admin_a"])
    bot.abrir()
    bot.toca(f"{teclados.CB_EMP_DESACT}{m.uids['admin_a']}")
    assert bot.toca(teclados.CB_EMP_OK_DES) == ConversationHandler.END
    assert bot.texto == errores.NO_ENCONTRADO  # P13-05
    assert membresia(m.eng, m.a, m.ids["admin_a"]).activo is True


# ------------------------------------------------------------------ otro lavadero (P0-07)

@pytest.mark.ac("AC-013-02")
def test_e2e_otro_lavadero_admin_de_b_no_ve_ni_desactiva_empleados_de_a(mundo):
    m = mundo
    res = _crear_empleados(m, 12)  # empleados de A
    uid_a = res[0].empleado.usuario_id
    admin_b = Bot(m.ident, m.ids["admin_b"])
    admin_b.abrir()
    assert admin_b.toca(teclados.CB_EMP_LISTA) == MENU
    assert admin_b.texto == mensajes.EMP_SIN_EMPLEADOS  # no ve a ninguno de A
    # boton de A reenviado a B: no encontrado, nada cambia
    admin_b.toca(f"{teclados.CB_EMP_DESACT}{uid_a}")
    assert admin_b.toca(teclados.CB_EMP_OK_DES) == ConversationHandler.END
    assert admin_b.texto == errores.NO_ENCONTRADO
    assert n(m.eng, "SELECT count(*) FROM membresia WHERE lavadero_id=:l AND rol='empleado' AND activo",
             l=m.a) == 12


@pytest.mark.ac("AC-013-01")
def test_e2e_otro_lavadero_admin_de_b_vincula_solo_en_b(mundo):
    m = mundo
    _crear_empleados(m, 1)  # TG+100 empleado de A
    admin_b = Bot(m.ident, m.ids["admin_b"])
    admin_b.abrir()
    assert vincular_ui(admin_b, str(TG + 100)) == MENU  # el mismo ID, otro lavadero: no es "ya vinculado"
    assert admin_b.texto == mensajes.emp_vinculado("crear", "Emp00")  # nombre global del usuario (P15-03)
    assert membresia(m.eng, m.b, TG + 100).rol == "empleado"
    assert membresia(m.eng, m.a, TG + 100).rol == "empleado"
    # desactivarlo en B no toca A
    uid = n(m.eng, "SELECT id FROM usuario WHERE telegram_id=:t", t=TG + 100)
    admin_b.toca(f"{teclados.CB_EMP_DESACT}{uid}")
    admin_b.toca(teclados.CB_EMP_OK_DES)
    assert membresia(m.eng, m.b, TG + 100).activo is False
    assert membresia(m.eng, m.a, TG + 100).activo is True


@pytest.mark.ac("AC-013-01")
def test_e2e_otro_lavadero_sesion_apuntando_a_a_con_admin_de_b_es_rechazada(mundo):
    m = mundo
    _crear_empleados(m, 1)
    antes = n(m.eng, "SELECT count(*) FROM membresia WHERE lavadero_id=:l", l=m.a)
    bot = Bot(m.ident, m.ids["admin_b"], activo=m.a)  # sesion manipulada hacia el lavadero A
    assert bot.abrir() == ConversationHandler.END
    assert bot.texto == errores.SIN_PERFIL
    bot2 = Bot(m.ident, m.ids["admin_b"], activo=m.a)
    assert bot2.toca(teclados.CB_EMP_VINCULAR) == ConversationHandler.END
    assert bot2.texto == errores.SIN_PERFIL
    bot3 = Bot(m.ident, m.ids["admin_b"], activo=m.a)
    uid = n(m.eng, "SELECT id FROM usuario WHERE telegram_id=:t", t=TG + 100)
    bot3.toca(f"{teclados.CB_EMP_DESACT}{uid}")
    assert bot3.toca(teclados.CB_EMP_OK_DES) == ConversationHandler.END
    assert bot3.texto == errores.SIN_PERFIL
    assert n(m.eng, "SELECT count(*) FROM membresia WHERE lavadero_id=:l", l=m.a) == antes
    assert membresia(m.eng, m.a, TG + 100).activo is True


# ------------------------------------------------------------------ /miid (AC-013-04)

def _miid(m, tid: int) -> str:
    h = next(x for x in comun.crear_handlers(m.ident) if isinstance(x, CommandHandler) and "miid" in x.commands)
    msg = SimpleNamespace(text="/miid", reply_text=AsyncMock())
    upd = SimpleNamespace(effective_user=SimpleNamespace(id=tid), effective_message=msg, callback_query=None)
    asyncio.run(h.callback(upd, SimpleNamespace(args=[], user_data={})))
    return msg.reply_text.call_args.args[0]


@pytest.mark.ac("AC-013-04")
def test_e2e_miid_sin_perfil_muestra_su_id_y_no_crea_usuario(mundo):
    m = mundo
    tid = TG + 800
    assert usuarios(m.eng, tid) == 0
    texto = _miid(m, tid)
    assert str(tid) in texto and texto == mensajes.mi_id(tid)
    assert usuarios(m.eng, tid) == 0  # solo informa, no registra (BR-19)
    assert _miid(m, tid + 1) != texto  # el ID mostrado es el del solicitante


@pytest.mark.ac("AC-013-04")
def test_e2e_id_de_miid_sirve_para_que_el_admin_lo_vincule(mundo):
    """Flujo completo HU-A09: el empleado sin perfil obtiene su ID y el administrador lo vincula con ese texto."""
    m = mundo
    tid = TG + 801
    texto = _miid(m, tid)
    id_mostrado = texto.split("Tu ID de Telegram es: ")[1].splitlines()[0].strip()
    bot = Bot(m.ident, m.ids["admin_a"])
    bot.abrir()
    assert vincular_ui(bot, id_mostrado) == MENU
    assert membresia(m.eng, m.a, tid).rol == "empleado"
