"""Handlers de servicios (SPEC-010) con Update simulado y casos de uso falsos."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from telegram.ext import CommandHandler, ConversationHandler

from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.handlers.navegacion import crear_handlers_navegacion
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
    LISTA,
    MENU,
    crear_handlers_servicios,
)
from src.modules.catalogo.application import (
    CatalogoApi,
    normalizar_descripcion,
    normalizar_nombre,
    validar_duracion,
)
from src.modules.catalogo.application.dto import ServicioDto
from src.modules.catalogo.domain.errores import ErrorGuardado
from src.modules.identidad_acceso.application import (
    EstadoInicio,
    IdentidadApi,
    ResultadoInicio,
)
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado, NoEncontrado
from src.shared.paginacion import paginar

LAV = uuid4()
TID = 5


def srv(i: int, activo: bool = True, desc: str | None = "Con cera") -> ServicioDto:
    return ServicioDto(uuid4(), LAV, f"Servicio {i}", desc, 30 + i, activo)


class Fake:
    def __init__(self, n: int = 3) -> None:
        self.servicios = [srv(i) for i in range(n)]
        self.err: dict[str, Exception] = {}
        self.llamadas: list[tuple] = []
        self.ctx = Contexto(uuid4(), LAV, Rol.ADMINISTRADOR)

    def _f(self, k: str) -> None:
        if k in self.err:
            raise self.err[k]

    def api(self) -> tuple[IdentidadApi, CatalogoApi]:
        def iniciar(cmd):
            self.llamadas.append(("iniciar", cmd))
            return ResultadoInicio(EstadoInicio.RECONOCIDO, LAV, self.ctx.usuario_id, "Ana", Rol.ADMINISTRADOR)

        def resolver(tid, lav):
            self.llamadas.append(("resolver", tid, lav))
            self._f("resolver")
            return self.ctx

        def listar(ctx, pagina=0, tamano=10):
            self.llamadas.append(("listar", pagina, tamano))
            self._f("listar")
            return paginar(self.servicios, pagina, tamano)

        def buscar(sid):
            return next((s for s in self.servicios if s.id == sid), None)

        def ver(sid, ctx):
            self.llamadas.append(("ver", sid))
            self._f("ver")
            s = buscar(sid)
            if s is None:
                raise NoEncontrado("Servicio no encontrado")
            return s

        def crear(cmd, ctx):
            self.llamadas.append(("crear", cmd))
            self._f("crear")
            return ServicioDto(uuid4(), LAV, cmd.nombre, cmd.descripcion, cmd.duracion_min, True)

        def editar(cmd, ctx):
            self.llamadas.append(("editar", cmd))
            self._f("editar")
            return ServicioDto(cmd.servicio_id, LAV, cmd.nombre, cmd.descripcion, cmd.duracion_min, True)

        def activar(sid, ctx):
            self.llamadas.append(("activar", sid))
            self._f("activar")
            s = buscar(sid)
            return ServicioDto(s.id, LAV, s.nombre, s.descripcion, s.duracion_min, True)

        def desactivar(sid, ctx):
            self.llamadas.append(("desactivar", sid))
            self._f("desactivar")
            s = buscar(sid)
            return ServicioDto(s.id, LAV, s.nombre, s.descripcion, s.duracion_min, False)

        ident = IdentidadApi(iniciar, None, resolver, lambda t: t, None, None, None, None)  # type: ignore[arg-type]
        cat = CatalogoApi(None, crear, editar, desactivar, activar, ver, listar, *([None] * 8))  # type: ignore[arg-type]
        return ident, cat

    def veces(self, nombre: str) -> int:
        return sum(1 for ll in self.llamadas if ll[0] == nombre)


class Bot:
    def __init__(self, fake: Fake, data: dict | None = None) -> None:
        ident, cat = fake.api()
        (self.conv,) = crear_handlers_servicios(ident, cat)
        self.data: dict = data if data is not None else {"lavadero_activo": str(LAV)}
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

    def enviar(self, data: str | None = None, texto: str | None = None) -> int:
        h = self._handler(data, texto)
        msg = SimpleNamespace(text=texto, reply_text=AsyncMock())
        query = SimpleNamespace(answer=AsyncMock(), data=data)
        upd = SimpleNamespace(
            effective_user=SimpleNamespace(id=TID), effective_message=msg,
            callback_query=query if data else None,
        )
        self.msg = msg
        res = asyncio.run(h.callback(upd, SimpleNamespace(args=[], user_data=self.data)))
        self.estado = None if res == ConversationHandler.END else res
        return res

    @property
    def texto(self) -> str:
        return self.msg.reply_text.call_args.args[0]

    @property
    def previo(self) -> str:
        """Penultimo mensaje enviado por la ultima accion (p. ej. el aviso antes del menu de destino)."""
        return self.msg.reply_text.call_args_list[-2].args[0]

    @property
    def botones(self) -> list[str]:
        mk = self.msg.reply_text.call_args.kwargs.get("reply_markup")
        return [b.callback_data for fila in mk.inline_keyboard for b in fila] if mk else []


def crear_hasta_descripcion(bot: Bot, nombre: str = "Lavado", dur: str = "45") -> int:
    bot.enviar(teclados.CB_SRV_MENU)
    bot.enviar(teclados.CB_SRV_NUEVO)
    bot.enviar(texto=nombre)
    return bot.enviar(texto=dur)


# ---------------------------------------------------------------- menu y listado
def test_menu_admin_lleva_a_servicios() -> None:
    boton = next(
        b for f in teclados.menu_por_rol(Rol.ADMINISTRADOR).inline_keyboard for b in f
        if b.text == "💲 Servicios y tarifas"
    )
    assert boton.callback_data == teclados.CB_CAT_MENU  # SPEC-011: menu intermedio
    bot = Bot(Fake())
    assert bot.enviar(teclados.CB_SRV_MENU) == MENU
    assert bot.texto == mensajes.SRV_MENU
    assert teclados.CB_SRV_LISTA in bot.botones and teclados.CB_SRV_NUEVO in bot.botones
    assert teclados.CB_CANCELAR in bot.botones


def test_listado_muestra_estado_duracion_sin_ids() -> None:
    fake = Fake(0)
    fake.servicios = [srv(1), srv(2, activo=False)]
    bot = Bot(fake)
    assert bot.enviar(teclados.CB_SRV_LISTA) == LISTA
    assert "31 min - activo" in bot.texto and "32 min - inactivo" in bot.texto
    for s in fake.servicios:
        assert str(s.id) not in bot.texto
    assert all(len(b.encode()) <= 64 for b in bot.botones)


def test_listado_vacio() -> None:
    bot = Bot(Fake(0))
    bot.enviar(teclados.CB_SRV_LISTA)
    assert bot.texto == mensajes.SRV_SIN_SERVICIOS


def test_paginacion_de_a_10_y_limite_4096() -> None:
    fake = Fake(0)
    fake.servicios = [ServicioDto(uuid4(), LAV, "N" * 120, None, 30, True) for _ in range(25)]
    bot = Bot(fake)
    bot.enviar(teclados.CB_SRV_LISTA)
    assert fake.llamadas[-1] == ("listar", 0, 10)
    assert "pagina 1 de 3, 25 en total" in bot.texto
    assert f"{teclados.CB_SRV_PAG}1" in bot.botones and f"{teclados.CB_SRV_PAG}-1" not in bot.botones
    assert len(bot.texto) < 4096  # BR-21 con el peor caso (nombres de 120 caracteres)
    bot.enviar(f"{teclados.CB_SRV_PAG}1")
    assert "pagina 2 de 3" in bot.texto and "11. " in bot.texto
    assert f"{teclados.CB_SRV_PAG}0" in bot.botones and f"{teclados.CB_SRV_PAG}2" in bot.botones
    bot.enviar(f"{teclados.CB_SRV_PAG}2")
    assert "pagina 3 de 3" in bot.texto and f"{teclados.CB_SRV_PAG}3" not in bot.botones


def test_detalle_sin_id_y_con_botones_segun_estado() -> None:
    fake = Fake(0)
    fake.servicios = [srv(1), srv(2, activo=False)]
    bot = Bot(fake)
    assert bot.enviar(f"{teclados.CB_SRV_VER}{fake.servicios[0].id}") == DETALLE
    assert "Servicio 1" in bot.texto and "Con cera" in bot.texto and str(fake.servicios[0].id) not in bot.texto
    assert f"{teclados.CB_SRV_DESACTIVAR}{fake.servicios[0].id}" in bot.botones
    bot.enviar(f"{teclados.CB_SRV_VER}{fake.servicios[1].id}")
    assert f"{teclados.CB_SRV_ACTIVAR}{fake.servicios[1].id}" in bot.botones


# ---------------------------------------------------------------- crear
@pytest.mark.ac("AC-010-02")
def test_crear_flujo_feliz_con_confirmacion() -> None:
    fake = Fake()
    bot = Bot(fake)
    assert crear_hasta_descripcion(bot) == C_DESC
    assert bot.enviar(texto="Incluye aspirado") == C_CONF
    assert "Lavado" in bot.texto and "45 min" in bot.texto and "Incluye aspirado" in bot.texto
    assert fake.veces("crear") == 0  # nada se guarda antes de confirmar
    assert bot.enviar(teclados.CB_SRV_OK_CREAR) == MENU
    (_, cmd) = next(ll for ll in fake.llamadas if ll[0] == "crear")
    assert (cmd.nombre, cmd.duracion_min, cmd.descripcion) == ("Lavado", 45, "Incluye aspirado")
    assert "Lavado" in bot.texto


@pytest.mark.ac("AC-010-02")
def test_crear_sin_descripcion_por_boton() -> None:
    fake = Fake()
    bot = Bot(fake)
    crear_hasta_descripcion(bot)
    assert bot.enviar(teclados.CB_SRV_SIN_DESC) == C_CONF
    assert "sin descripcion" in bot.texto
    bot.enviar(teclados.CB_SRV_OK_CREAR)
    assert next(ll for ll in fake.llamadas if ll[0] == "crear")[1].descripcion is None


@pytest.mark.ac("AC-010-03")
@pytest.mark.parametrize("malo", ["", "   ", "x" * 121])
def test_nombre_invalido_avisa_y_repite_el_mismo_paso(malo: str) -> None:
    bot = Bot(Fake())
    bot.enviar(teclados.CB_SRV_MENU)
    bot.enviar(teclados.CB_SRV_NUEVO)
    assert bot.enviar(texto=malo) == C_NOMBRE
    assert mensajes.SRV_PEDIR_NOMBRE in bot.texto and bot.texto != mensajes.SRV_PEDIR_NOMBRE  # motivo + paso
    assert teclados.CB_CANCELAR in bot.botones
    assert "nombre" not in bot.data["srv_flujo"]
    assert bot.enviar(texto="Ok") == C_DURACION  # el siguiente intento valido avanza


@pytest.mark.ac("AC-010-03")
@pytest.mark.parametrize("malo", ["abc", "0", "-5", "1441", "4.5", "", "30 min"])
def test_duracion_invalida_avisa_y_repite_el_mismo_paso(malo: str) -> None:
    bot = Bot(Fake())
    bot.enviar(teclados.CB_SRV_MENU)
    bot.enviar(teclados.CB_SRV_NUEVO)
    bot.enviar(texto="Lavado")
    assert bot.enviar(texto=malo) == C_DURACION
    assert mensajes.SRV_PEDIR_DURACION in bot.texto and bot.texto != mensajes.SRV_PEDIR_DURACION
    assert "duracion" not in bot.data["srv_flujo"]
    assert bot.enviar(texto="1440") == C_DESC  # limite incluido


@pytest.mark.ac("AC-010-03")
def test_descripcion_larga_avisa_y_repite_el_mismo_paso() -> None:
    bot = Bot(Fake())
    crear_hasta_descripcion(bot)
    assert bot.enviar(texto="d" * 1001) == C_DESC
    assert mensajes.SRV_PEDIR_DESCRIPCION in bot.texto and "1000" in bot.texto
    assert teclados.CB_SRV_SIN_DESC in bot.botones
    assert bot.enviar(texto="d" * 1000) == C_CONF


def test_validaciones_son_las_del_backend() -> None:
    assert normalizar_nombre("  Lavado   completo ") == "Lavado completo"
    assert normalizar_descripcion("  ") is None
    assert validar_duracion("45") == 45


@pytest.mark.ac("AC-010-02")
def test_error_al_guardar_permite_reintentar_desde_la_misma_confirmacion() -> None:
    fake = Fake()
    fake.err["crear"] = ErrorGuardado("x")
    bot = Bot(fake)
    crear_hasta_descripcion(bot)
    bot.enviar(teclados.CB_SRV_SIN_DESC)
    assert bot.enviar(teclados.CB_SRV_OK_CREAR) == C_CONF
    assert bot.texto == mensajes.SRV_ERROR_GUARDADO and teclados.CB_SRV_OK_CREAR in bot.botones
    del fake.err["crear"]
    assert bot.enviar(teclados.CB_SRV_OK_CREAR) == MENU


def test_fallo_inesperado_al_guardar_no_expone_detalle() -> None:
    fake = Fake()
    fake.err["crear"] = RuntimeError("bd caida")
    bot = Bot(fake)
    crear_hasta_descripcion(bot)
    bot.enviar(teclados.CB_SRV_SIN_DESC)
    assert bot.enviar(teclados.CB_SRV_OK_CREAR) == C_CONF
    assert "bd caida" not in bot.texto and bot.texto == mensajes.SRV_ERROR_GUARDADO


@pytest.mark.parametrize("pasos", [0, 1, 2])
def test_cancelar_en_cada_paso(pasos: int) -> None:
    bot = Bot(Fake())
    bot.enviar(teclados.CB_SRV_MENU)
    bot.enviar(teclados.CB_SRV_NUEVO)
    if pasos >= 1:
        bot.enviar(texto="Lavado")
    if pasos >= 2:
        bot.enviar(texto="30")
    assert teclados.CB_CANCELAR in bot.botones
    assert bot.enviar(teclados.CB_CANCELAR) == ConversationHandler.END
    assert bot.previo == mensajes.SRV_CANCELADO and bot.texto == mensajes.SRV_MENU  # P11-11
    assert "srv_flujo" not in bot.data


# ---------------------------------------------------------------- editar
def editar_hasta_valor(bot: Bot, s: ServicioDto, campo: str) -> int:
    bot.enviar(f"{teclados.CB_SRV_VER}{s.id}")
    assert bot.enviar(f"{teclados.CB_SRV_EDITAR}{s.id}") == E_CAMPO
    return bot.enviar(f"{teclados.CB_SRV_CAMPO}{campo}")


@pytest.mark.ac("AC-010-04")
def test_editar_nombre_envia_vigentes_de_los_demas_campos() -> None:
    fake = Fake()
    s = fake.servicios[1]
    bot = Bot(fake)
    assert editar_hasta_valor(bot, s, "n") == E_VALOR
    assert bot.enviar(texto="Nuevo nombre") == E_CONF
    assert "Servicio 1" in bot.texto and "Nuevo nombre" in bot.texto
    assert fake.veces("editar") == 0
    assert bot.enviar(teclados.CB_SRV_OK_EDITAR) == MENU
    cmd = next(ll for ll in fake.llamadas if ll[0] == "editar")[1]
    assert (cmd.servicio_id, cmd.nombre, cmd.duracion_min, cmd.descripcion) == (
        s.id, "Nuevo nombre", s.duracion_min, s.descripcion
    )


@pytest.mark.ac("AC-010-04")
def test_editar_duracion_conserva_nombre_y_descripcion() -> None:
    fake = Fake()
    s = fake.servicios[0]
    bot = Bot(fake)
    editar_hasta_valor(bot, s, "d")
    bot.enviar(texto="90")
    bot.enviar(teclados.CB_SRV_OK_EDITAR)
    cmd = next(ll for ll in fake.llamadas if ll[0] == "editar")[1]
    assert (cmd.nombre, cmd.duracion_min, cmd.descripcion) == (s.nombre, 90, s.descripcion)


@pytest.mark.ac("AC-010-04")
def test_editar_descripcion_con_guion_la_borra() -> None:
    fake = Fake()
    s = fake.servicios[0]
    bot = Bot(fake)
    editar_hasta_valor(bot, s, "p")
    assert "-" in bot.texto
    bot.enviar(texto="-")
    assert "sin descripcion" in bot.texto
    bot.enviar(teclados.CB_SRV_OK_EDITAR)
    cmd = next(ll for ll in fake.llamadas if ll[0] == "editar")[1]
    assert cmd.descripcion is None and cmd.nombre == s.nombre and cmd.duracion_min == s.duracion_min


@pytest.mark.ac("AC-010-03")
@pytest.mark.parametrize(
    ("campo", "malo"),
    [("n", " "), ("n", "x" * 121), ("d", "abc"), ("d", "0"), ("d", "1441"), ("p", "d" * 1001)],
)
def test_editar_valor_invalido_repite_el_mismo_paso(campo: str, malo: str) -> None:
    fake = Fake()
    bot = Bot(fake)
    editar_hasta_valor(bot, fake.servicios[0], campo)
    assert bot.enviar(texto=malo) == E_VALOR
    assert mensajes.srv_pedir_campo(campo) in bot.texto and bot.texto != mensajes.srv_pedir_campo(campo)
    assert "nuevo" not in bot.data["srv_flujo"]
    assert fake.veces("editar") == 0


@pytest.mark.ac("AC-010-06")
def test_editar_servicio_inexistente_o_de_otro_lavadero() -> None:
    bot = Bot(Fake())
    assert bot.enviar(f"{teclados.CB_SRV_EDITAR}{uuid4()}") == ConversationHandler.END
    assert bot.texto == errores.NO_ENCONTRADO


# ---------------------------------------------------------------- activar y desactivar
@pytest.mark.ac("AC-010-01")
@pytest.mark.ac("AC-010-05")
def test_desactivar_muestra_aviso_dec016_y_pide_confirmacion() -> None:
    fake = Fake()
    s = fake.servicios[0]
    bot = Bot(fake)
    assert bot.enviar(f"{teclados.CB_SRV_DESACTIVAR}{s.id}") == CONF_DES
    assert "reservas ya hechas no se afectan" in bot.texto and "dejara de poder reservarse" in bot.texto
    assert fake.veces("desactivar") == 0
    assert bot.enviar(teclados.CB_SRV_OK_DES) == MENU
    assert fake.veces("desactivar") == 1
    assert "desactivado" in bot.texto and str(s.id) not in bot.texto


@pytest.mark.ac("AC-010-05")
def test_activar_con_confirmacion() -> None:
    fake = Fake(0)
    fake.servicios = [srv(1, activo=False)]
    bot = Bot(fake)
    assert bot.enviar(f"{teclados.CB_SRV_ACTIVAR}{fake.servicios[0].id}") == CONF_ACT
    assert fake.veces("activar") == 0
    assert bot.enviar(teclados.CB_SRV_OK_ACT) == MENU
    assert fake.veces("activar") == 1 and "activo" in bot.texto


def test_cancelar_desactivacion_no_cambia_nada() -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.enviar(f"{teclados.CB_SRV_DESACTIVAR}{fake.servicios[0].id}")
    assert bot.enviar(teclados.CB_CANCELAR) == ConversationHandler.END
    assert fake.veces("desactivar") == 0


def test_error_al_desactivar_permite_reintentar() -> None:
    fake = Fake()
    fake.err["desactivar"] = ErrorGuardado("x")
    bot = Bot(fake)
    bot.enviar(f"{teclados.CB_SRV_DESACTIVAR}{fake.servicios[0].id}")
    assert bot.enviar(teclados.CB_SRV_OK_DES) == CONF_DES
    assert bot.texto == mensajes.SRV_ERROR_GUARDADO


# ---------------------------------------------------------------- autorizacion y lavadero
@pytest.mark.ac("AC-010-06")
@pytest.mark.parametrize("entrada", [teclados.CB_SRV_MENU, teclados.CB_SRV_LISTA, teclados.CB_SRV_NUEVO])
def test_no_administrador_recibe_acceso_denegado(entrada: str) -> None:
    fake = Fake()
    fake.err["listar"] = NoAutorizado("rol")
    bot = Bot(fake)
    assert bot.enviar(entrada) == ConversationHandler.END
    assert bot.texto == errores.NO_AUTORIZADO
    assert "srv_flujo" not in bot.data


@pytest.mark.ac("AC-010-06")
def test_denegado_al_ver_detalle() -> None:
    fake = Fake()
    fake.err["ver"] = NoAutorizado("rol")
    bot = Bot(fake)
    assert bot.enviar(f"{teclados.CB_SRV_VER}{fake.servicios[0].id}") == ConversationHandler.END
    assert bot.texto == errores.NO_AUTORIZADO


def test_lavadero_se_resuelve_sin_start_tras_reinicio() -> None:
    fake = Fake()
    bot = Bot(fake, data={})  # sin lavadero_activo: el bot se reinicio
    assert bot.enviar(teclados.CB_SRV_LISTA) == LISTA
    assert fake.veces("iniciar") == 1
    assert ("resolver", TID, LAV) in fake.llamadas
    # y un boton antiguo (detalle) funciona como punto de entrada
    assert bot.enviar(f"{teclados.CB_SRV_VER}{fake.servicios[0].id}") == DETALLE


def test_pagina_corrupta_no_rompe() -> None:
    bot = Bot(Fake())
    h = next(h for h in bot.conv.entry_points if h.pattern.pattern.startswith("^srv:pg:"))
    msg = SimpleNamespace(text=None, reply_text=AsyncMock())
    upd = SimpleNamespace(
        effective_user=SimpleNamespace(id=TID), effective_message=msg,
        callback_query=SimpleNamespace(answer=AsyncMock(), data="srv:pg:x"),
    )
    asyncio.run(h.callback(upd, SimpleNamespace(args=[], user_data=bot.data)))
    assert msg.reply_text.call_args.args[0] == mensajes.SRV_SESION_PERDIDA


def test_error_inesperado_muestra_mensaje_generico_sin_traza() -> None:
    fake = Fake()
    fake.err["listar"] = RuntimeError("psycopg boom " + str(uuid4()))
    bot = Bot(fake)
    bot.enviar(teclados.CB_SRV_LISTA)
    assert bot.texto == mensajes.SERVICIO_NO_DISPONIBLE


def test_callback_data_dentro_del_limite_de_telegram() -> None:
    fake = Fake()
    assert all(len(f"{teclados.CB_SRV_DESACTIVAR}{s.id}".encode()) <= 64 for s in fake.servicios)


# ---------------------------------------------------------------- Cancelar sube un nivel (P11-11)
def _cancelar_con_comando(bot) -> int:
    """/cancelar atendido por el CommandHandler de la conversacion (igual que el boton)."""
    h = next(h for h in bot.conv.fallbacks if isinstance(h, CommandHandler))
    msg = SimpleNamespace(text="/cancelar", reply_text=AsyncMock())
    upd = SimpleNamespace(
        effective_user=SimpleNamespace(id=TID), effective_message=msg, callback_query=None
    )
    bot.msg = msg
    res = asyncio.run(h.callback(upd, SimpleNamespace(args=[], user_data=bot.data)))
    bot.estado = None if res == ConversationHandler.END else res
    return res


def _cancelar_sin_estado(ident, data: dict | None = None) -> SimpleNamespace:
    """Cancelar (boton) con el estado en memoria perdido: lo atiende el handler global."""
    boton = crear_handlers_navegacion(ident)[0]
    msg = SimpleNamespace(text=None, reply_text=AsyncMock())
    upd = SimpleNamespace(
        effective_user=SimpleNamespace(id=TID), effective_message=msg,
        callback_query=SimpleNamespace(answer=AsyncMock(), data=teclados.CB_CANCELAR),
    )
    asyncio.run(boton.callback(upd, SimpleNamespace(args=[], user_data={} if data is None else data)))
    return msg


def _botones_de(msg) -> list[str]:
    mk = msg.reply_text.call_args.kwargs.get("reply_markup")
    return [b.callback_data for fila in mk.inline_keyboard for b in fila] if mk else []


def _texto_inicio(txt: str, prefijo: str) -> bool:
    return txt.startswith(prefijo)


@pytest.mark.parametrize("origen", ["menu", "lista"])
def test_cancelar_al_crear_vuelve_a_la_pantalla_de_origen(origen: str) -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.enviar(teclados.CB_SRV_MENU)
    if origen == "lista":
        bot.enviar(teclados.CB_SRV_LISTA)
    bot.enviar(teclados.CB_SRV_NUEVO)
    bot.enviar(texto="Lavado")
    assert bot.enviar(teclados.CB_CANCELAR) == ConversationHandler.END
    assert bot.previo == mensajes.SRV_CANCELADO
    if origen == "menu":
        assert bot.texto == mensajes.SRV_MENU
    else:
        assert _texto_inicio(bot.texto, "🧽 Servicios (pagina 1 de 1")
    assert fake.veces("crear") == 0


@pytest.mark.parametrize("paso", ["campo", "valor", "confirmar"])
def test_cancelar_al_editar_vuelve_al_detalle_del_servicio(paso: str) -> None:
    fake = Fake()
    s = fake.servicios[0]
    bot = Bot(fake)
    bot.enviar(f"{teclados.CB_SRV_VER}{s.id}")
    bot.enviar(f"{teclados.CB_SRV_EDITAR}{s.id}")
    if paso != "campo":
        bot.enviar(f"{teclados.CB_SRV_CAMPO}n")
    if paso == "confirmar":
        bot.enviar(texto="Otro nombre")
    bot.enviar(teclados.CB_CANCELAR)
    assert bot.previo == mensajes.SRV_CANCELADO
    assert bot.texto == mensajes.srv_detalle(s.nombre, s.duracion_min, s.descripcion, s.activo)
    assert fake.veces("editar") == 0


@pytest.mark.parametrize("accion", [teclados.CB_SRV_ACTIVAR, teclados.CB_SRV_DESACTIVAR])
def test_cancelar_al_activar_o_desactivar_vuelve_al_detalle(accion: str) -> None:
    fake = Fake()
    s = fake.servicios[0]
    bot = Bot(fake)
    bot.enviar(f"{teclados.CB_SRV_VER}{s.id}")
    bot.enviar(f"{accion}{s.id}")
    bot.enviar(teclados.CB_CANCELAR)
    assert bot.previo == mensajes.SRV_CANCELADO
    assert bot.texto == mensajes.srv_detalle(s.nombre, s.duracion_min, s.descripcion, s.activo)
    assert fake.veces("activar") == 0 and fake.veces("desactivar") == 0


def test_cancelar_en_detalle_lista_y_menu_sube_un_nivel_cada_vez() -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.enviar(teclados.CB_SRV_MENU)
    bot.enviar(teclados.CB_SRV_LISTA)
    bot.enviar(f"{teclados.CB_SRV_VER}{fake.servicios[0].id}")
    bot.enviar(teclados.CB_CANCELAR)  # detalle -> lista
    assert _texto_inicio(bot.texto, "🧽 Servicios (pagina 1 de 1") and bot.msg.reply_text.call_count == 1
    bot.enviar(teclados.CB_CANCELAR)  # lista -> menu de Servicios
    assert bot.texto == mensajes.SRV_MENU and bot.msg.reply_text.call_count == 1
    # desde el menu de Servicios sube a "Servicios y tarifas": ver test_telegram_tipos_tarifas.py


def test_comando_cancelar_en_servicios_hace_lo_mismo_que_el_boton() -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.enviar(teclados.CB_SRV_MENU)
    bot.enviar(teclados.CB_SRV_NUEVO)
    bot.enviar(texto="Lavado")
    assert _cancelar_con_comando(bot) == ConversationHandler.END
    assert bot.previo == mensajes.SRV_CANCELADO and bot.texto == mensajes.SRV_MENU
    assert fake.veces("crear") == 0


def test_cancelar_en_servicios_con_estado_perdido_muestra_el_menu_principal() -> None:
    ident, _ = Fake().api()
    msg = _cancelar_sin_estado(ident)
    assert msg.reply_text.call_args.args[0] == mensajes.MENU_PRINCIPAL
    assert teclados.CB_CAT_MENU in _botones_de(msg)
