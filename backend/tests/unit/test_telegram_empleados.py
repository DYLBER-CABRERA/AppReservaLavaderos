"""Handlers de empleados (SPEC-013) con Update simulado y casos de uso falsos."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from telegram.ext import CommandHandler, ConversationHandler

from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.handlers.empleados import (
    CONF_DES,
    CONF_VIN,
    LISTA,
    MENU,
    PEDIR_ID,
    PEDIR_NOMBRE,
    crear_handlers_empleados,
)
from src.interfaces.telegram.handlers.navegacion import crear_handlers_navegacion
from src.modules.identidad_acceso.application import (
    EmpleadoDto,
    EstadoInicio,
    IdentidadApi,
    ResultadoInicio,
    ResultadoVinculacion,
)
from src.modules.identidad_acceso.domain.modelo import (
    EmpleadoYaVinculado,
    MembresiaDesactivada,
    VinculacionNoPermitida,
)
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado, NoEncontrado, ValidacionError
from src.shared.paginacion import paginar

LAV = uuid4()
TID = 5


def emp(i: int, activo: bool = True, nombre: str | None = None) -> EmpleadoDto:
    return EmpleadoDto(uuid4(), LAV, 1000 + i, nombre or f"Empleado {i}", activo)


class Fake:
    def __init__(self, n: int = 3) -> None:
        self.empleados = [emp(i) for i in range(n)]
        self.err: dict[str, Exception] = {}
        self.llamadas: list[tuple] = []
        self.ctx = Contexto(uuid4(), LAV, Rol.ADMINISTRADOR)
        self.accion = "crear"
        self.iniciar_error: Exception | None = None

    def api(self) -> IdentidadApi:
        def fallo(k: str) -> None:
            if k in self.err:
                raise self.err[k]

        def iniciar(cmd):
            self.llamadas.append(("iniciar", cmd))
            if self.iniciar_error:
                raise self.iniciar_error
            return ResultadoInicio(EstadoInicio.RECONOCIDO, LAV, self.ctx.usuario_id, "Ana", Rol.ADMINISTRADOR)

        def resolver(tid, lav):
            self.llamadas.append(("resolver", tid, lav))
            fallo("resolver")
            return self.ctx

        def listar(ctx, pagina=0, tamano=10):
            self.llamadas.append(("listar", pagina, tamano))
            fallo("listar")
            return paginar([e for e in self.empleados], pagina, tamano)

        def vincular(cmd, ctx):
            self.llamadas.append(("vincular", cmd, ctx))
            fallo("vincular")
            nombre = cmd.nombre or f"Empleado {cmd.telegram_id}"
            return ResultadoVinculacion(EmpleadoDto(uuid4(), LAV, int(cmd.telegram_id), nombre, True), self.accion)

        def desactivar(cmd, ctx):
            self.llamadas.append(("desactivar", cmd, ctx))
            fallo("desactivar")
            e = next(x for x in self.empleados if x.usuario_id == cmd.usuario_id)
            return EmpleadoDto(e.usuario_id, LAV, e.telegram_id, e.nombre, False)

        return IdentidadApi(  # type: ignore[arg-type]
            iniciar, None, resolver, lambda t: t, None, vincular, desactivar, listar
        )

    def veces(self, nombre: str) -> int:
        return sum(1 for ll in self.llamadas if ll[0] == nombre)


class Bot:
    def __init__(self, fake: Fake, data: dict | None = None) -> None:
        (self.conv,) = crear_handlers_empleados(fake.api())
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

    @property
    def etiquetas(self) -> list[str]:
        mk = self.msg.reply_text.call_args.kwargs.get("reply_markup")
        return [b.text for fila in mk.inline_keyboard for b in fila] if mk else []


def vincular_hasta_confirmar(bot: Bot, id_: str = "777", nombre: str | None = None) -> int:
    bot.enviar(teclados.CB_EMP_MENU)
    bot.enviar(teclados.CB_EMP_VINCULAR)
    bot.enviar(texto=id_)
    if nombre is None:
        return bot.enviar(teclados.CB_EMP_SIN_NOMBRE)
    return bot.enviar(texto=nombre)


# ---------------------------------------------------------------- menu y listado
def test_menu_admin_lleva_a_empleados() -> None:
    boton = next(
        b for f in teclados.menu_por_rol(Rol.ADMINISTRADOR).inline_keyboard for b in f if b.text == "👥 Empleados"
    )
    assert boton.callback_data == teclados.CB_EMP_MENU
    fake = Fake()
    bot = Bot(fake)
    assert bot.enviar(teclados.CB_EMP_MENU) == MENU
    assert bot.texto == mensajes.EMP_MENU
    assert teclados.CB_EMP_LISTA in bot.botones and teclados.CB_EMP_VINCULAR in bot.botones
    assert teclados.CB_CANCELAR in bot.botones


def test_listado_muestra_activos_e_inactivos_con_boton_solo_para_activos() -> None:
    fake = Fake(0)
    fake.empleados = [emp(1), emp(2, activo=False)]
    bot = Bot(fake)
    bot.enviar(teclados.CB_EMP_MENU)
    assert bot.enviar(teclados.CB_EMP_LISTA) == LISTA
    assert "activo" in bot.texto and "inactivo" in bot.texto
    assert "ID 1001" in bot.texto
    botones = [b for b in bot.botones if b.startswith(teclados.CB_EMP_DESACT)]
    assert botones == [f"{teclados.CB_EMP_DESACT}{fake.empleados[0].usuario_id}"]
    assert all(len(b.encode()) <= 64 for b in bot.botones)
    assert str(fake.empleados[0].usuario_id) not in bot.texto  # sin ids internos


def test_listado_vacio() -> None:
    bot = Bot(Fake(0))
    bot.enviar(teclados.CB_EMP_LISTA)
    assert bot.texto == mensajes.EMP_SIN_EMPLEADOS


def test_paginacion_anterior_siguiente_tamano_10() -> None:
    fake = Fake(25)
    bot = Bot(fake)
    bot.enviar(teclados.CB_EMP_LISTA)
    assert fake.llamadas[-1] == ("listar", 0, 10)
    assert "página 1 de 3, 25 en total" in bot.texto
    assert f"{teclados.CB_EMP_PAG}1" in bot.botones and f"{teclados.CB_EMP_PAG}-1" not in bot.botones
    assert bot.texto.count("\n") == 10  # encabezado + 10 lineas
    bot.enviar(f"{teclados.CB_EMP_PAG}1")
    assert "página 2 de 3" in bot.texto and "11. " in bot.texto
    assert f"{teclados.CB_EMP_PAG}0" in bot.botones and f"{teclados.CB_EMP_PAG}2" in bot.botones
    bot.enviar(f"{teclados.CB_EMP_PAG}2")
    assert "página 3 de 3" in bot.texto and "21. " in bot.texto
    assert f"{teclados.CB_EMP_PAG}3" not in bot.botones
    assert len(bot.texto) < 4096


def test_listado_cabe_en_4096_con_nombres_largos() -> None:
    fake = Fake(0)
    fake.empleados = [emp(i, nombre="N" * 120) for i in range(10)]
    bot = Bot(fake)
    bot.enviar(teclados.CB_EMP_LISTA)
    assert len(bot.texto) < 4096


def test_lavadero_desde_unica_membresia_si_falta_en_user_data() -> None:  # DEC-020
    fake = Fake()
    bot = Bot(fake, data={})
    assert bot.enviar(teclados.CB_EMP_MENU) == MENU
    assert fake.veces("iniciar") == 1 and fake.llamadas[0][1].payload is None
    assert ("resolver", TID, LAV) in fake.llamadas


def test_varias_membresias_pide_start_con_id() -> None:
    fake = Fake()
    fake.iniciar_error = ValidacionError("El enlace no incluye un lavadero")
    fake.iniciar_error.codigo = "enlace_invalido"  # type: ignore[misc]
    bot = Bot(fake, data={})
    assert bot.enviar(teclados.CB_EMP_MENU) == ConversationHandler.END
    assert bot.texto == errores.ENLACE_INVALIDO


# ---------------------------------------------------------------- vincular
@pytest.mark.ac("AC-013-01")
@pytest.mark.parametrize(
    ("accion", "esperado"),
    [
        ("crear", "quedó vinculado como 🧽 empleado"),
        ("cambiar_rol", "era 🚗 cliente y ahora es 🧽 empleado. Se conserva su historial"),
        ("reactivar", "vuelve a ser 🧽 empleado"),
    ],
)
def test_vincular_muestra_resultado_segun_accion(accion: str, esperado: str) -> None:
    fake = Fake()
    fake.accion = accion
    bot = Bot(fake)
    assert vincular_hasta_confirmar(bot, "777", "Pedro") == CONF_VIN
    assert "777" in bot.texto and "Pedro" in bot.texto
    assert fake.veces("vincular") == 0  # nada se guarda antes de confirmar
    assert teclados.CB_CANCELAR in bot.botones
    assert bot.enviar(teclados.CB_EMP_OK_VIN) == MENU
    cmd = next(ll for ll in fake.llamadas if ll[0] == "vincular")
    assert cmd[1].telegram_id == "777" and cmd[1].nombre == "Pedro" and cmd[2] == fake.ctx
    assert esperado in bot.texto


def test_vincular_pide_id_con_aviso_de_miid_y_nombre_opcional() -> None:
    bot = Bot(Fake())
    bot.enviar(teclados.CB_EMP_MENU)
    assert bot.enviar(teclados.CB_EMP_VINCULAR) == PEDIR_ID
    assert "/miid" in bot.texto
    assert bot.enviar(texto="777") == PEDIR_NOMBRE
    assert teclados.CB_EMP_SIN_NOMBRE in bot.botones


def test_vincular_sin_nombre_envia_none() -> None:
    fake = Fake()
    bot = Bot(fake)
    vincular_hasta_confirmar(bot)
    bot.enviar(teclados.CB_EMP_OK_VIN)
    assert next(ll for ll in fake.llamadas if ll[0] == "vincular")[1].nombre is None


def test_cancelar_en_confirmacion_no_guarda() -> None:
    fake = Fake()
    bot = Bot(fake)
    vincular_hasta_confirmar(bot)
    assert bot.enviar(teclados.CB_CANCELAR) == ConversationHandler.END
    assert bot.previo == mensajes.EMP_CANCELADO and bot.texto == mensajes.EMP_MENU  # P11-11
    assert fake.veces("vincular") == 0 and "emp_flujo" not in bot.data


@pytest.mark.ac("AC-013-03")
def test_error_ya_vinculado() -> None:
    fake = Fake()
    fake.err["vincular"] = EmpleadoYaVinculado("ya")
    bot = Bot(fake)
    vincular_hasta_confirmar(bot)
    assert bot.enviar(teclados.CB_EMP_OK_VIN) == MENU
    assert bot.texto == errores.YA_VINCULADO and "ya está vinculado" in bot.texto


def test_error_vinculacion_no_permitida() -> None:
    fake = Fake()
    fake.err["vincular"] = VinculacionNoPermitida("admin")
    bot = Bot(fake)
    vincular_hasta_confirmar(bot)
    assert bot.enviar(teclados.CB_EMP_OK_VIN) == MENU
    assert bot.texto == errores.VINCULACION_NO_PERMITIDA
    assert "administrador" in bot.texto and "desactivada" in bot.texto


def test_error_id_invalido_vuelve_a_pedir_id() -> None:
    fake = Fake()
    fake.err["vincular"] = ValidacionError("El ID de Telegram debe ser un numero entero positivo")
    bot = Bot(fake)
    vincular_hasta_confirmar(bot, "777")  # formato valido en el borde; el backend lo rechaza igual
    assert bot.enviar(teclados.CB_EMP_OK_VIN) == PEDIR_ID
    assert "numero entero positivo" in bot.texto and mensajes.EMP_PEDIR_ID in bot.texto


@pytest.mark.parametrize("malo", ["abc", "Abc", "0", "-5", "12.5", "", "   "])
def test_id_invalido_se_rechaza_al_recibirlo_sin_pedir_nombre(malo: str) -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.enviar(teclados.CB_EMP_MENU)
    bot.enviar(teclados.CB_EMP_VINCULAR)
    assert bot.enviar(texto=malo) == PEDIR_ID
    assert bot.texto == mensajes.EMP_ID_INVALIDO and "123456789" in bot.texto
    assert teclados.CB_CANCELAR in bot.botones
    assert mensajes.EMP_PEDIR_NOMBRE not in bot.texto
    assert "telegram_id" not in bot.data["emp_flujo"]  # no se guarda el valor invalido
    assert fake.veces("vincular") == 0
    # tras corregirlo el flujo sigue normal
    assert bot.enviar(texto="777") == PEDIR_NOMBRE
    assert bot.texto == mensajes.EMP_PEDIR_NOMBRE
    assert bot.enviar(teclados.CB_EMP_SIN_NOMBRE) == CONF_VIN
    assert bot.data["emp_flujo"]["telegram_id"] == "777"


def test_id_valido_avanza_al_nombre() -> None:
    bot = Bot(Fake())
    bot.enviar(teclados.CB_EMP_MENU)
    bot.enviar(teclados.CB_EMP_VINCULAR)
    assert bot.enviar(texto="123456789") == PEDIR_NOMBRE


def test_nombre_demasiado_largo_se_avisa_en_el_paso_del_nombre() -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.enviar(teclados.CB_EMP_MENU)
    bot.enviar(teclados.CB_EMP_VINCULAR)
    bot.enviar(texto="777")
    assert bot.enviar(texto="x" * 121) == PEDIR_NOMBRE
    assert "120 caracteres" in bot.texto and mensajes.EMP_PEDIR_NOMBRE in bot.texto
    assert teclados.CB_EMP_SIN_NOMBRE in bot.botones
    assert "nombre" not in bot.data["emp_flujo"]
    assert bot.enviar(texto="x" * 120) == CONF_VIN  # el limite exacto es valido
    assert fake.veces("vincular") == 0


def test_error_nombre_invalido_vuelve_a_pedir_nombre() -> None:
    fake = Fake()
    fake.err["vincular"] = ValidacionError("El nombre no puede superar 120 caracteres")
    bot = Bot(fake)
    vincular_hasta_confirmar(bot, "777", "x")
    assert bot.enviar(teclados.CB_EMP_OK_VIN) == PEDIR_NOMBRE
    assert "El nombre no puede superar" in bot.texto


@pytest.mark.parametrize(
    ("exc", "mensaje"),
    [
        (NoAutorizado("x"), errores.NO_AUTORIZADO),
        (MembresiaDesactivada(LAV), errores.DESACTIVADO),
        (NoEncontrado("x"), errores.NO_ENCONTRADO),
    ],
)
def test_errores_de_autorizacion_y_no_encontrado_al_vincular(exc: Exception, mensaje: str) -> None:
    fake = Fake()
    fake.err["vincular"] = exc
    bot = Bot(fake)
    vincular_hasta_confirmar(bot)
    assert bot.enviar(teclados.CB_EMP_OK_VIN) == ConversationHandler.END
    assert bot.texto == mensaje


def test_rol_insuficiente_al_abrir_menu() -> None:
    fake = Fake()
    fake.err["listar"] = NoAutorizado("rol")
    bot = Bot(fake)
    assert bot.enviar(teclados.CB_EMP_MENU) == ConversationHandler.END
    assert bot.texto == errores.NO_AUTORIZADO


def test_falla_inesperada_permite_reintentar_sin_trazas() -> None:
    fake = Fake()
    fake.err["vincular"] = RuntimeError("connection refused host=db secret")
    bot = Bot(fake)
    vincular_hasta_confirmar(bot)
    assert bot.enviar(teclados.CB_EMP_OK_VIN) == CONF_VIN
    assert bot.texto == mensajes.EMP_ERROR_GUARDADO and "secret" not in bot.texto
    del fake.err["vincular"]
    assert bot.enviar(teclados.CB_EMP_OK_VIN) == MENU
    assert fake.veces("vincular") == 2


# ---------------------------------------------------------------- desactivar
@pytest.mark.ac("AC-013-02")
def test_desactivar_pide_confirmacion_y_luego_desactiva() -> None:
    fake = Fake()
    objetivo = fake.empleados[1]
    bot = Bot(fake)
    bot.enviar(teclados.CB_EMP_LISTA)
    assert bot.enviar(f"{teclados.CB_EMP_DESACT}{objetivo.usuario_id}") == CONF_DES
    assert objetivo.nombre in bot.texto and "Confirmas" in bot.texto
    assert fake.veces("desactivar") == 0
    assert teclados.CB_CANCELAR in bot.botones
    assert bot.enviar(teclados.CB_EMP_OK_DES) == MENU
    llamada = next(ll for ll in fake.llamadas if ll[0] == "desactivar")
    assert llamada[1].usuario_id == objetivo.usuario_id and llamada[2] == fake.ctx
    assert "desactivado" in bot.texto and "ya no tiene acceso" in bot.texto


def test_desactivar_cancelar_no_cambia_nada() -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.enviar(teclados.CB_EMP_LISTA)
    bot.enviar(f"{teclados.CB_EMP_DESACT}{fake.empleados[0].usuario_id}")
    assert bot.enviar(teclados.CB_CANCELAR) == ConversationHandler.END
    assert fake.veces("desactivar") == 0


def test_desactivar_doble_toque_no_repite() -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.enviar(teclados.CB_EMP_LISTA)
    bot.enviar(f"{teclados.CB_EMP_DESACT}{fake.empleados[0].usuario_id}")
    bot.enviar(teclados.CB_EMP_OK_DES)
    with pytest.raises(AssertionError):  # el segundo toque ya no tiene paso que lo atienda
        bot.enviar(teclados.CB_EMP_OK_DES)
    assert fake.veces("desactivar") == 1


def test_desactivar_tras_reinicio_funciona_desde_boton_viejo() -> None:
    fake = Fake()
    bot = Bot(fake, data={})  # sin estado ni lavadero
    assert bot.enviar(f"{teclados.CB_EMP_DESACT}{fake.empleados[0].usuario_id}") == CONF_DES
    assert "este empleado" in bot.texto
    assert bot.enviar(teclados.CB_EMP_OK_DES) == MENU


def test_desactivar_no_encontrado() -> None:
    fake = Fake()
    fake.err["desactivar"] = NoEncontrado("x")
    bot = Bot(fake)
    bot.enviar(teclados.CB_EMP_LISTA)
    bot.enviar(f"{teclados.CB_EMP_DESACT}{fake.empleados[0].usuario_id}")
    assert bot.enviar(teclados.CB_EMP_OK_DES) == ConversationHandler.END
    assert bot.texto == errores.NO_ENCONTRADO


@pytest.mark.parametrize(
    ("exc", "mensaje"),
    [(NoAutorizado("x"), errores.NO_AUTORIZADO), (MembresiaDesactivada(LAV), errores.DESACTIVADO)],
)
def test_desactivar_sin_permiso(exc: Exception, mensaje: str) -> None:
    fake = Fake()
    fake.err["desactivar"] = exc
    bot = Bot(fake)
    bot.enviar(teclados.CB_EMP_LISTA)
    bot.enviar(f"{teclados.CB_EMP_DESACT}{fake.empleados[0].usuario_id}")
    assert bot.enviar(teclados.CB_EMP_OK_DES) == ConversationHandler.END
    assert bot.texto == mensaje


def test_desactivar_id_mal_formado_no_es_manejado() -> None:
    bot = Bot(Fake())
    with pytest.raises(AssertionError):
        bot.enviar(f"{teclados.CB_EMP_DESACT}no-es-un-uuid")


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


@pytest.mark.parametrize("paso", ["id", "nombre", "confirmar"])
def test_cancelar_en_vincular_desde_el_menu_vuelve_al_menu_de_empleados(paso: str) -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.enviar(teclados.CB_EMP_MENU)
    bot.enviar(teclados.CB_EMP_VINCULAR)
    if paso in ("nombre", "confirmar"):
        bot.enviar(texto="777")
    if paso == "confirmar":
        bot.enviar(teclados.CB_EMP_SIN_NOMBRE)
    assert bot.enviar(teclados.CB_CANCELAR) == ConversationHandler.END
    assert bot.previo == mensajes.EMP_CANCELADO and bot.texto == mensajes.EMP_MENU
    assert teclados.CB_EMP_LISTA in bot.botones and fake.veces("vincular") == 0


def test_cancelar_en_vincular_desde_la_lista_vuelve_a_la_lista() -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.enviar(teclados.CB_EMP_LISTA)
    bot.enviar(teclados.CB_EMP_VINCULAR)
    bot.enviar(teclados.CB_CANCELAR)
    assert bot.previo == mensajes.EMP_CANCELADO and bot.texto.startswith("👥 Empleados (página 1 de 1")


def test_cancelar_al_confirmar_desactivacion_vuelve_a_la_lista() -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.enviar(teclados.CB_EMP_LISTA)
    bot.enviar(f"{teclados.CB_EMP_DESACT}{fake.empleados[0].usuario_id}")
    bot.enviar(teclados.CB_CANCELAR)
    assert bot.previo == mensajes.EMP_CANCELADO and bot.texto.startswith("👥 Empleados (página 1 de 1")
    assert fake.veces("desactivar") == 0


def test_cancelar_en_la_lista_sube_al_menu_de_empleados_y_luego_al_principal() -> None:
    bot = Bot(Fake())
    bot.enviar(teclados.CB_EMP_MENU)
    bot.enviar(teclados.CB_EMP_LISTA)
    bot.enviar(teclados.CB_CANCELAR)
    assert bot.texto == mensajes.EMP_MENU and bot.msg.reply_text.call_count == 1
    bot.enviar(teclados.CB_CANCELAR)
    assert bot.texto == mensajes.MENU_PRINCIPAL and "👥 Empleados" in [
        b.text for f in bot.msg.reply_text.call_args.kwargs["reply_markup"].inline_keyboard for b in f
    ]


def test_cancelar_en_la_pagina_2_de_la_lista_sube_al_menu() -> None:
    bot = Bot(Fake(15))
    bot.enviar(f"{teclados.CB_EMP_PAG}1")
    assert "página 2 de 2" in bot.texto
    bot.enviar(teclados.CB_CANCELAR)
    assert bot.texto == mensajes.EMP_MENU


def test_comando_cancelar_en_empleados_hace_lo_mismo_que_el_boton() -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.enviar(teclados.CB_EMP_MENU)
    bot.enviar(teclados.CB_EMP_VINCULAR)
    bot.enviar(texto="777")
    assert _cancelar_con_comando(bot) == ConversationHandler.END
    assert bot.previo == mensajes.EMP_CANCELADO and bot.texto == mensajes.EMP_MENU
    assert fake.veces("vincular") == 0


def test_cancelar_en_empleados_con_estado_perdido_muestra_el_menu_principal() -> None:
    msg = _cancelar_sin_estado(Fake().api())
    assert msg.reply_text.call_args.args[0] == mensajes.MENU_PRINCIPAL
    assert teclados.CB_EMP_MENU in _botones_de(msg)
