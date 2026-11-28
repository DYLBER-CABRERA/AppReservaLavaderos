"""Handlers de tipos de vehiculo y tarifas (SPEC-011) con Update simulado y casos de uso falsos."""
from __future__ import annotations

import asyncio
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from telegram.ext import CommandHandler, ConversationHandler

from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.handlers.navegacion import crear_handlers_navegacion
from src.interfaces.telegram.handlers.tipos_tarifas import (
    C_CONF,
    C_NOMBRE,
    CONF_ACT,
    CONF_DES,
    DETALLE,
    E_CONF,
    E_VALOR,
    LISTA,
    MENU,
    R_CONF,
    R_PRECIO,
    R_SERVICIOS,
    R_TIPOS,
    crear_handlers_tipos_tarifas,
)
from src.modules.catalogo.application import (
    CatalogoApi,
    TarifaDto,
    TarifaTipoDto,
    TipoVehiculoDto,
    normalizar_nombre_tipo,
    validar_precio,
)
from src.modules.catalogo.application.dto import ServicioDto
from src.modules.catalogo.domain.errores import ErrorGuardado
from src.modules.identidad_acceso.application import EstadoInicio, IdentidadApi, ResultadoInicio
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado, NoEncontrado
from src.shared.paginacion import paginar

LAV = uuid4()
TID = 5


def tipo(i: int, activo: bool = True, nombre: str | None = None) -> TipoVehiculoDto:
    return TipoVehiculoDto(uuid4(), LAV, nombre or f"Tipo {i}", activo)


def srv(i: int, activo: bool = True) -> ServicioDto:
    return ServicioDto(uuid4(), LAV, f"Servicio {i}", None, 30, activo)


class Fake:
    def __init__(self, tipos: int = 3, servicios: int = 2) -> None:
        self.tipos = [tipo(i) for i in range(tipos)]
        self.servicios = [srv(i) for i in range(servicios)]
        self.tarifas: dict[tuple, Decimal] = {}
        self.err: dict[str, Exception] = {}
        self.llamadas: list[tuple] = []
        self.rol = Rol.ADMINISTRADOR
        self.ctx = Contexto(uuid4(), LAV, Rol.ADMINISTRADOR)

    def _f(self, k: str) -> None:
        if self.rol != Rol.ADMINISTRADOR:
            raise NoAutorizado("no")  # el caso de uso real exige administrador
        if k in self.err:
            raise self.err[k]

    def veces(self, nombre: str) -> int:
        return sum(1 for ll in self.llamadas if ll[0] == nombre)

    def escrituras(self) -> int:
        return sum(self.veces(n) for n in ("crear", "editar", "activar", "desactivar", "definir"))

    def api(self) -> tuple[IdentidadApi, CatalogoApi]:
        def rec(nombre: str, *datos: object) -> None:
            self.llamadas.append((nombre, *datos))
            self._f(nombre)

        def iniciar(cmd):
            self.llamadas.append(("iniciar", cmd))
            return ResultadoInicio(EstadoInicio.RECONOCIDO, LAV, self.ctx.usuario_id, "Ana", self.rol)

        def resolver(tid, lav):
            self.llamadas.append(("resolver", tid, lav))
            return self.ctx

        def tipo_de(tid):
            t = next((t for t in self.tipos if t.id == tid), None)
            if t is None:
                raise NoEncontrado("Tipo de vehiculo no encontrado")
            return t

        def servicio_de(sid):
            s = next((s for s in self.servicios if s.id == sid), None)
            if s is None:
                raise NoEncontrado("Servicio no encontrado")
            return s

        def listar_tipos(ctx, pagina=0, tamano=10):
            rec("listar_tipos", pagina)
            return paginar(self.tipos, pagina, tamano)

        def ver_tipo(tid, ctx):
            rec("ver_tipo", tid)
            return tipo_de(tid)

        def crear_tipo(cmd, ctx):
            rec("crear", cmd)
            nombre = normalizar_nombre_tipo(cmd.nombre)
            t = TipoVehiculoDto(uuid4(), LAV, nombre, True)
            self.tipos.append(t)
            return t

        def editar_tipo(cmd, ctx):
            rec("editar", cmd)
            nombre = normalizar_nombre_tipo(cmd.nombre)
            t = tipo_de(cmd.tipo_id)
            nuevo = TipoVehiculoDto(t.id, LAV, nombre, t.activo)
            self.tipos[self.tipos.index(t)] = nuevo
            return nuevo

        def cambiar(activo: bool):
            def f(tid, ctx):
                rec("activar" if activo else "desactivar", tid)
                t = tipo_de(tid)
                nuevo = TipoVehiculoDto(t.id, LAV, t.nombre, activo)  # idempotente
                self.tipos[self.tipos.index(t)] = nuevo
                return nuevo
            return f

        def listar_servicios(ctx, pagina=0, tamano=10):
            rec("listar_servicios", pagina)
            return paginar(self.servicios, pagina, tamano)

        def ver_servicio(sid, ctx):
            rec("ver_servicio", sid)
            return servicio_de(sid)

        def consultar(sid, ctx, pagina=0, tamano=10):
            rec("consultar", sid, pagina)
            servicio_de(sid)
            filas = [TarifaTipoDto(t, self.tarifas.get((sid, t.id))) for t in self.tipos]
            return paginar(filas, pagina, tamano)

        def definir(cmd, ctx):
            rec("definir", cmd)
            precio = validar_precio(cmd.precio)
            servicio_de(cmd.servicio_id)
            tipo_de(cmd.tipo_vehiculo_id)
            self.tarifas[(cmd.servicio_id, cmd.tipo_vehiculo_id)] = precio
            return TarifaDto(cmd.servicio_id, cmd.tipo_vehiculo_id, precio)

        ident = IdentidadApi(iniciar, None, resolver, lambda t: t, None, None, None, None)  # type: ignore[arg-type]
        cat = CatalogoApi(
            lectura=None, crear_servicio=None, editar_servicio=None, desactivar_servicio=None,  # type: ignore[arg-type]
            activar_servicio=None, ver_servicio=ver_servicio, listar_servicios=listar_servicios,  # type: ignore[arg-type]
            crear_tipo=crear_tipo, editar_tipo=editar_tipo, desactivar_tipo=cambiar(False),  # type: ignore[arg-type]
            activar_tipo=cambiar(True), ver_tipo=ver_tipo, listar_tipos=listar_tipos,  # type: ignore[arg-type]
            definir_tarifa=definir, consultar_tarifas_servicio=consultar,  # type: ignore[arg-type]
        )
        return ident, cat


class Bot:
    def __init__(self, fake: Fake, data: dict | None = None) -> None:
        ident, cat = fake.api()
        (self.conv,) = crear_handlers_tipos_tarifas(ident, cat)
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
                if texto == "/cancelar" and isinstance(h, CommandHandler):
                    return h
                if texto is not None and texto != "/cancelar" and type(h).__name__ == "MessageHandler":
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


def cb(prefijo: str, id_) -> str:
    return f"{prefijo}{id_}"


def hasta_precio(bot: Bot, fake: Fake, s=None, t=None) -> int:
    s = s or fake.servicios[0]
    t = t or fake.tipos[0]
    bot.enviar(teclados.CB_TAR_MENU)
    bot.enviar(cb(teclados.CB_TAR_SERV, s.id))
    return bot.enviar(cb(teclados.CB_TAR_TIPO, t.id))


# ---------------------------------------------------------------- menu intermedio
@pytest.mark.ac("AC-011-12")
def test_menu_admin_abre_menu_intermedio_con_tres_opciones() -> None:
    boton = next(
        b for f in teclados.menu_por_rol(Rol.ADMINISTRADOR).inline_keyboard for b in f
        if b.text == "💲 Servicios y tarifas"
    )
    assert boton.callback_data == teclados.CB_CAT_MENU
    bot = Bot(Fake())
    assert bot.enviar(teclados.CB_CAT_MENU) == ConversationHandler.END
    assert bot.texto == mensajes.CAT_MENU
    # Servicios conserva su callback de SPEC-010
    assert bot.botones[:3] == [teclados.CB_SRV_MENU, teclados.CB_TIP_LISTA, teclados.CB_TAR_MENU]
    assert teclados.CB_SRV_MENU == "srv:menu"
    assert teclados.CB_CANCELAR in bot.botones


# ---------------------------------------------------------------- tipos: lista y detalle
@pytest.mark.ac("AC-011-07")
def test_lista_muestra_estado_sin_ids() -> None:
    fake = Fake(0)
    fake.tipos = [tipo(1), tipo(2, activo=False)]
    bot = Bot(fake)
    assert bot.enviar(teclados.CB_TIP_LISTA) == LISTA
    assert "Tipo 1 - activo" in bot.texto and "Tipo 2 - inactivo" in bot.texto
    for t in fake.tipos:
        assert str(t.id) not in bot.texto
        assert not any(str(t.id) in e for e in bot.etiquetas)
    assert "Tipo 2 (inactivo)" in bot.etiquetas


def test_lista_vacia_ofrece_crear() -> None:
    bot = Bot(Fake(0))
    assert bot.enviar(teclados.CB_TIP_LISTA) == MENU
    assert bot.texto == mensajes.TIP_SIN_TIPOS
    assert teclados.CB_TIP_NUEVO in bot.botones


def test_paginacion_de_a_10_y_limite_4096() -> None:
    fake = Fake(0)
    fake.tipos = [tipo(i, nombre="N" * 120) for i in range(25)]
    bot = Bot(fake)
    bot.enviar(teclados.CB_TIP_LISTA)
    assert "página 1 de 3" in bot.texto and bot.texto.count("\n") >= 10
    assert teclados.CB_TIP_PAG + "1" in bot.botones and teclados.CB_TIP_PAG + "-1" not in bot.botones
    assert len(bot.texto) <= 4096 and all(len(b.encode()) <= 64 for b in bot.botones)
    bot.enviar(teclados.CB_TIP_PAG + "1")
    assert "página 2 de 3" in bot.texto
    assert teclados.CB_TIP_PAG + "0" in bot.botones and teclados.CB_TIP_PAG + "2" in bot.botones
    bot.enviar(teclados.CB_TIP_PAG + "2")
    assert "página 3 de 3" in bot.texto and teclados.CB_TIP_PAG + "3" not in bot.botones


@pytest.mark.ac("AC-011-07")
def test_detalle_ofrece_editar_y_cambiar_estado() -> None:
    fake = Fake(0)
    a, i = tipo(1), tipo(2, activo=False)
    fake.tipos = [a, i]
    bot = Bot(fake)
    assert bot.enviar(cb(teclados.CB_TIP_VER, a.id)) == DETALLE
    assert "Estado: activo" in bot.texto and str(a.id) not in bot.texto
    assert cb(teclados.CB_TIP_EDITAR, a.id) in bot.botones
    assert cb(teclados.CB_TIP_DESACTIVAR, a.id) in bot.botones
    bot.enviar(cb(teclados.CB_TIP_VER, i.id))
    assert cb(teclados.CB_TIP_ACTIVAR, i.id) in bot.botones
    assert all(len(b.encode()) <= 64 for b in bot.botones)


# ---------------------------------------------------------------- tipos: crear
@pytest.mark.ac("AC-011-04")
def test_crear_tipo_por_pasos_con_confirmacion() -> None:
    fake = Fake(1)
    bot = Bot(fake)
    assert bot.enviar(teclados.CB_TIP_NUEVO) == C_NOMBRE
    assert bot.texto == mensajes.TIP_PEDIR_NOMBRE and teclados.CB_CANCELAR in bot.botones
    assert bot.enviar(texto="  Moto  ") == C_CONF
    assert "Moto" in bot.texto and fake.veces("crear") == 0  # nada se guarda antes de confirmar
    assert bot.enviar(teclados.CB_TIP_OK_CREAR) == MENU
    assert fake.veces("crear") == 1
    assert fake.llamadas[-1][1].nombre == "Moto"
    assert bot.texto == mensajes.tip_creado("Moto")


@pytest.mark.ac("AC-011-05")
@pytest.mark.parametrize("malo", ["", "   ", "x" * 121])
def test_crear_nombre_invalido_avisa_y_repite_el_paso(malo: str) -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.enviar(teclados.CB_TIP_NUEVO)
    assert bot.enviar(texto=malo) == C_NOMBRE  # no avanza
    assert bot.texto.endswith(mensajes.TIP_PEDIR_NOMBRE) and bot.texto != mensajes.TIP_PEDIR_NOMBRE
    assert teclados.CB_CANCELAR in bot.botones
    assert fake.escrituras() == 0
    assert bot.enviar(texto="Camioneta") == C_CONF  # tras corregir, sigue


@pytest.mark.ac("AC-011-05")
def test_nombre_de_120_caracteres_es_valido_y_cabe_en_el_mensaje() -> None:
    bot = Bot(Fake())
    bot.enviar(teclados.CB_TIP_NUEVO)
    assert bot.enviar(texto="N" * 120) == C_CONF
    assert len(bot.texto) <= 4096


@pytest.mark.ac("AC-011-04")
def test_error_al_guardar_permite_reintentar_desde_la_confirmacion() -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.enviar(teclados.CB_TIP_NUEVO)
    bot.enviar(texto="Moto")
    fake.err["crear"] = ErrorGuardado("x")
    assert bot.enviar(teclados.CB_TIP_OK_CREAR) == C_CONF
    assert bot.texto == mensajes.CAT_ERROR_GUARDADO
    del fake.err["crear"]
    assert bot.enviar(teclados.CB_TIP_OK_CREAR) == MENU
    assert fake.tipos[-1].nombre == "Moto"


# ---------------------------------------------------------------- tipos: editar
@pytest.mark.ac("AC-011-06")
def test_editar_nombre_con_confirmacion() -> None:
    fake = Fake(1)
    t = fake.tipos[0]
    bot = Bot(fake)
    assert bot.enviar(cb(teclados.CB_TIP_EDITAR, t.id)) == E_VALOR
    assert bot.enviar(texto="Auto grande") == E_CONF
    assert "Antes: Tipo 0" in bot.texto and "Ahora: Auto grande" in bot.texto
    assert fake.veces("editar") == 0
    assert bot.enviar(teclados.CB_TIP_OK_EDITAR) == MENU
    assert fake.tipos[0].nombre == "Auto grande" and fake.tipos[0].activo
    assert str(t.id) not in bot.texto


@pytest.mark.ac("AC-011-05")
@pytest.mark.parametrize("malo", ["", "y" * 121])
def test_editar_nombre_invalido_repite_el_paso(malo: str) -> None:
    fake = Fake(1)
    bot = Bot(fake)
    bot.enviar(cb(teclados.CB_TIP_EDITAR, fake.tipos[0].id))
    assert bot.enviar(texto=malo) == E_VALOR
    assert bot.texto.endswith(mensajes.TIP_PEDIR_NOMBRE_EDIT)
    assert fake.escrituras() == 0


# ---------------------------------------------------------------- tipos: activar / desactivar
@pytest.mark.ac("AC-011-01")
@pytest.mark.ac("AC-011-07")
def test_desactivar_pide_confirmacion_con_texto_fijo_y_sin_contar_reservas() -> None:
    fake = Fake(1)
    t = fake.tipos[0]
    bot = Bot(fake)
    assert bot.enviar(cb(teclados.CB_TIP_DESACTIVAR, t.id)) == CONF_DES
    assert mensajes.TIP_AVISO_DESACTIVAR in bot.texto
    assert "se atienden normalmente" in bot.texto and "nuevas reservas" in bot.texto
    assert not any(ch.isdigit() for ch in bot.texto.replace("Tipo 0", ""))  # sin conteos
    assert fake.veces("desactivar") == 0  # recien al confirmar
    assert bot.enviar(teclados.CB_TIP_OK_DES) == MENU
    assert fake.tipos[0].activo is False and fake.veces("desactivar") == 1
    assert "atienden normalmente" in bot.texto


@pytest.mark.ac("AC-011-07")
def test_activar_y_repetir_acciones_son_idempotentes() -> None:
    fake = Fake(0)
    t = tipo(1, activo=False)
    fake.tipos = [t]
    bot = Bot(fake)
    for _ in range(2):  # repetir la misma accion no da error
        assert bot.enviar(cb(teclados.CB_TIP_ACTIVAR, t.id)) == CONF_ACT
        assert bot.enviar(teclados.CB_TIP_OK_ACT) == MENU
        assert fake.tipos[0].activo is True
    for _ in range(2):
        bot.enviar(cb(teclados.CB_TIP_DESACTIVAR, t.id))
        assert bot.enviar(teclados.CB_TIP_OK_DES) == MENU
        assert fake.tipos[0].activo is False
    bot.enviar(cb(teclados.CB_TIP_ACTIVAR, t.id))
    bot.enviar(teclados.CB_TIP_OK_ACT)
    assert fake.tipos[0].activo is True  # reversible


# ---------------------------------------------------------------- tarifas
@pytest.mark.ac("AC-011-02")
def test_tarifa_flujo_feliz_con_formato_de_miles() -> None:
    fake = Fake()
    s, t = fake.servicios[0], fake.tipos[1]
    bot = Bot(fake)
    assert bot.enviar(teclados.CB_TAR_MENU) == R_SERVICIOS
    assert "Servicio 0 - activo" in bot.texto
    assert bot.enviar(cb(teclados.CB_TAR_SERV, s.id)) == R_TIPOS
    assert "Tipo 1 - Sin tarifa - activo" in bot.texto
    assert bot.enviar(cb(teclados.CB_TAR_TIPO, t.id)) == R_PRECIO
    assert "15000" in bot.texto and "solo con números" in bot.texto
    assert bot.enviar(texto="15000") == R_CONF
    assert "$15.000" in bot.texto and fake.veces("definir") == 0
    assert bot.enviar(teclados.CB_TAR_OK) == MENU
    cmd = next(ll[1] for ll in fake.llamadas if ll[0] == "definir")
    assert (cmd.servicio_id, cmd.tipo_vehiculo_id, int(cmd.precio)) == (s.id, t.id, 15000)
    assert "$15.000" in bot.texto
    assert fake.tarifas[(s.id, t.id)] == Decimal(15000)
    assert str(s.id) not in bot.texto and str(t.id) not in bot.texto


@pytest.mark.ac("AC-011-03")
@pytest.mark.ac("AC-011-10")
@pytest.mark.parametrize(
    "malo",
    ["", "0", "-5", "abc", "15.000", "15,000", "$15000", "15000.5", "1e3", "10000001", "15 000", "quince"],
)
def test_precio_invalido_avisa_y_repite_el_paso_sin_guardar(malo: str) -> None:
    fake = Fake()
    bot = Bot(fake)
    assert hasta_precio(bot, fake) == R_PRECIO
    assert bot.enviar(texto=malo) == R_PRECIO  # no avanza
    assert bot.texto.endswith(mensajes.TAR_PEDIR_PRECIO) and bot.texto != mensajes.TAR_PEDIR_PRECIO
    assert teclados.CB_CANCELAR in bot.botones
    assert fake.escrituras() == 0
    assert bot.enviar(texto="20000") == R_CONF  # corregido, sigue


@pytest.mark.ac("AC-011-10")
def test_precio_maximo_aceptado_y_formato_de_salida() -> None:
    fake = Fake()
    bot = Bot(fake)
    hasta_precio(bot, fake)
    assert bot.enviar(texto="10000000") == R_CONF
    assert "$10.000.000" in bot.texto
    assert mensajes.formato_precio(Decimal("1500.00")) == "$1.500"
    assert mensajes.formato_precio(15000) == "$15.000"


@pytest.mark.ac("AC-011-08")
def test_editar_tarifa_muestra_el_precio_actual_y_lo_reemplaza() -> None:
    fake = Fake()
    s, t = fake.servicios[0], fake.tipos[0]
    fake.tarifas[(s.id, t.id)] = Decimal(15000)
    bot = Bot(fake)
    bot.enviar(teclados.CB_TAR_MENU)
    bot.enviar(cb(teclados.CB_TAR_SERV, s.id))
    assert "Tipo 0 - $15.000 - activo" in bot.texto
    bot.enviar(cb(teclados.CB_TAR_TIPO, t.id))
    assert "Precio actual: $15.000" in bot.texto
    bot.enviar(texto="18000")
    assert "Antes: $15.000" in bot.texto and "Ahora: $18.000" in bot.texto
    bot.enviar(teclados.CB_TAR_OK)
    assert fake.tarifas[(s.id, t.id)] == Decimal(18000)


@pytest.mark.ac("AC-011-09")
def test_par_sin_tarifa_se_informa_como_sin_tarifa() -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.enviar(teclados.CB_TAR_MENU)
    bot.enviar(cb(teclados.CB_TAR_SERV, fake.servicios[0].id))
    assert bot.texto.count("Sin tarifa") == 3
    bot.enviar(cb(teclados.CB_TAR_TIPO, fake.tipos[0].id))
    assert "Sin tarifa definida." in bot.texto


@pytest.mark.ac("AC-011-11")
def test_servicio_o_tipo_inactivo_se_indica_y_permite_guardar_tarifa() -> None:
    fake = Fake(0, 0)
    s, t = srv(1, activo=False), tipo(1, activo=False)
    fake.servicios, fake.tipos = [s], [t]
    bot = Bot(fake)
    bot.enviar(teclados.CB_TAR_MENU)
    assert "Servicio 1 - inactivo" in bot.texto and "Servicio 1 (inactivo)" in bot.etiquetas
    bot.enviar(cb(teclados.CB_TAR_SERV, s.id))
    assert "Tipo 1 - Sin tarifa - inactivo" in bot.texto and "inactivo" in bot.texto.splitlines()[1]
    bot.enviar(cb(teclados.CB_TAR_TIPO, t.id))
    bot.enviar(texto="9000")
    bot.enviar(teclados.CB_TAR_OK)
    assert fake.tarifas[(s.id, t.id)] == Decimal(9000)


def test_tarifas_sin_servicios_o_sin_tipos_informa() -> None:
    bot = Bot(Fake(2, 0))
    bot.enviar(teclados.CB_TAR_MENU)
    assert bot.texto == mensajes.TAR_SIN_SERVICIOS
    fake = Fake(0, 1)
    bot = Bot(fake)
    bot.enviar(teclados.CB_TAR_MENU)
    bot.enviar(cb(teclados.CB_TAR_SERV, fake.servicios[0].id))
    assert bot.texto == mensajes.TAR_SIN_TIPOS


@pytest.mark.ac("AC-011-09")
def test_tarifas_paginan_servicios_y_tipos_de_a_10() -> None:
    fake = Fake(23, 12)
    bot = Bot(fake)
    bot.enviar(teclados.CB_TAR_MENU)
    assert "página 1 de 2" in bot.texto and teclados.CB_TAR_SPAG + "1" in bot.botones
    bot.enviar(teclados.CB_TAR_SPAG + "1")
    assert "página 2 de 2" in bot.texto
    s = fake.servicios[0]
    bot.enviar(cb(teclados.CB_TAR_SERV, s.id))
    assert "página 1 de 3" in bot.texto
    assert f"{teclados.CB_TAR_TPAG}1:{s.id}" in bot.botones
    assert all(len(b.encode()) <= 64 for b in bot.botones)
    bot.enviar(f"{teclados.CB_TAR_TPAG}1:{s.id}")
    assert "página 2 de 3" in bot.texto and "11. Tipo 10" in bot.texto


@pytest.mark.ac("AC-011-02")
def test_tarifa_de_un_tipo_en_pagina_posterior_se_encuentra() -> None:
    fake = Fake(23, 1)
    s, t = fake.servicios[0], fake.tipos[22]
    fake.tarifas[(s.id, t.id)] = Decimal(7000)
    bot = Bot(fake)
    bot.enviar(teclados.CB_TAR_MENU)
    bot.enviar(cb(teclados.CB_TAR_SERV, s.id))
    bot.enviar(cb(teclados.CB_TAR_TIPO, t.id))
    assert "Precio actual: $7.000" in bot.texto


@pytest.mark.ac("AC-011-02")
def test_mensajes_de_tarifas_no_superan_4096_con_nombres_de_120() -> None:
    fake = Fake(0, 0)
    fake.tipos = [tipo(i, nombre="T" * 120) for i in range(10)]
    fake.servicios = [ServicioDto(uuid4(), LAV, "S" * 120, None, 30, False) for _ in range(10)]
    fake.tarifas = {(fake.servicios[0].id, t.id): Decimal(10_000_000) for t in fake.tipos}
    bot = Bot(fake)
    bot.enviar(teclados.CB_TAR_MENU)
    assert len(bot.texto) <= 4096
    bot.enviar(cb(teclados.CB_TAR_SERV, fake.servicios[0].id))
    assert len(bot.texto) <= 4096
    bot.enviar(cb(teclados.CB_TAR_TIPO, fake.tipos[0].id))
    bot.enviar(texto="1")
    assert len(bot.texto) <= 4096


@pytest.mark.ac("AC-011-02")
def test_error_al_guardar_tarifa_permite_reintentar() -> None:
    fake = Fake()
    bot = Bot(fake)
    hasta_precio(bot, fake)
    bot.enviar(texto="12000")
    fake.err["definir"] = ErrorGuardado("x")
    assert bot.enviar(teclados.CB_TAR_OK) == R_CONF
    assert bot.texto == mensajes.CAT_ERROR_GUARDADO
    del fake.err["definir"]
    assert bot.enviar(teclados.CB_TAR_OK) == MENU
    assert len(fake.tarifas) == 1


# ---------------------------------------------------------------- cancelar
@pytest.mark.ac("AC-011-05")
@pytest.mark.parametrize("via", ["boton", "comando"])
def test_cancelar_en_cada_paso_no_guarda_nada(via: str) -> None:
    def cancelar(bot: Bot) -> None:
        if via == "boton":
            bot.enviar(teclados.CB_CANCELAR)
        else:
            bot.enviar(texto="/cancelar")
        assert bot.previo == mensajes.CAT_CANCELADO  # P11-11: luego vuelve a la pantalla de origen
        assert bot.estado is None

    def crear_nombre(bot, fake):
        bot.enviar(teclados.CB_TIP_NUEVO)

    def crear_conf(bot, fake):
        bot.enviar(teclados.CB_TIP_NUEVO)
        bot.enviar(texto="Moto")

    def editar_valor(bot, fake):
        bot.enviar(cb(teclados.CB_TIP_EDITAR, fake.tipos[0].id))

    def editar_conf(bot, fake):
        editar_valor(bot, fake)
        bot.enviar(texto="Otro")

    def des(bot, fake):
        bot.enviar(cb(teclados.CB_TIP_DESACTIVAR, fake.tipos[0].id))

    def act(bot, fake):
        bot.enviar(cb(teclados.CB_TIP_ACTIVAR, fake.tipos[0].id))

    def precio(bot, fake):
        hasta_precio(bot, fake)

    def precio_conf(bot, fake):
        hasta_precio(bot, fake)
        bot.enviar(texto="1000")

    pasos = [crear_nombre, crear_conf, editar_valor, editar_conf, des, act, precio, precio_conf]
    for paso in pasos:
        fake = Fake()
        bot = Bot(fake)
        paso(bot, fake)
        cancelar(bot)
        assert fake.escrituras() == 0
        assert "cat_flujo" not in bot.data


# ---------------------------------------------------------------- autorizacion y aislamiento
@pytest.mark.ac("AC-011-12")
@pytest.mark.parametrize("rol", [Rol.EMPLEADO, Rol.CLIENTE])
@pytest.mark.parametrize(
    "entrada",
    [teclados.CB_CAT_MENU, teclados.CB_TIP_LISTA, teclados.CB_TIP_NUEVO, teclados.CB_TAR_MENU,
     f"{teclados.CB_TIP_PAG}1"],
)
def test_empleado_y_cliente_reciben_acceso_denegado(rol: Rol, entrada: str) -> None:
    fake = Fake()
    fake.rol = rol
    bot = Bot(fake)
    bot.enviar(entrada)
    assert bot.texto == errores.NO_AUTORIZADO
    assert bot.estado is None and fake.escrituras() == 0


@pytest.mark.ac("AC-011-12")
def test_botones_forjados_de_otro_rol_no_cambian_nada() -> None:
    fake = Fake()
    fake.rol = Rol.EMPLEADO
    t, s = fake.tipos[0], fake.servicios[0]
    bot = Bot(fake)
    for data in (
        cb(teclados.CB_TIP_VER, t.id), cb(teclados.CB_TIP_EDITAR, t.id),
        cb(teclados.CB_TIP_ACTIVAR, t.id), cb(teclados.CB_TIP_DESACTIVAR, t.id),
        cb(teclados.CB_TAR_SERV, s.id),
    ):
        bot.enviar(data)
        assert bot.texto == errores.NO_AUTORIZADO
    assert fake.escrituras() == 0 and fake.tipos[0].activo


@pytest.mark.ac("AC-011-12")
def test_sin_start_tras_reiniciar_resuelve_el_lavadero() -> None:
    fake = Fake()
    bot = Bot(fake, data={})  # sin lavadero activo en memoria
    assert bot.enviar(teclados.CB_TIP_LISTA) == LISTA
    assert fake.veces("iniciar") == 1
    assert next(ll for ll in fake.llamadas if ll[0] == "resolver")[2] == LAV


@pytest.mark.ac("AC-011-12")
def test_recurso_ajeno_o_inexistente_responde_no_encontrado_sin_cambios() -> None:
    fake = Fake()
    ajeno = uuid4()
    bot = Bot(fake)
    for data in (
        cb(teclados.CB_TIP_VER, ajeno), cb(teclados.CB_TIP_EDITAR, ajeno),
        cb(teclados.CB_TIP_ACTIVAR, ajeno), cb(teclados.CB_TIP_DESACTIVAR, ajeno),
        cb(teclados.CB_TAR_SERV, ajeno),
    ):
        bot.enviar(data)
        assert bot.texto == errores.NO_ENCONTRADO
        assert bot.estado is None
    # tipo ajeno elegido dentro del flujo de tarifas
    bot.enviar(teclados.CB_TAR_MENU)
    bot.enviar(cb(teclados.CB_TAR_SERV, fake.servicios[0].id))
    bot.enviar(cb(teclados.CB_TAR_TIPO, ajeno))
    assert bot.texto == errores.NO_ENCONTRADO
    assert fake.escrituras() == 0 and not fake.tarifas


def test_pulsaciones_vencidas_y_errores_inesperados_no_exponen_detalles() -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.enviar(teclados.CB_TIP_NUEVO)
    bot.enviar(texto="Moto")
    bot.data.pop("cat_flujo")  # estado perdido
    bot.enviar(teclados.CB_TIP_OK_CREAR)
    assert bot.texto == mensajes.CAT_SESION_PERDIDA
    fake.err["listar_tipos"] = RuntimeError("traza interna 10.0.0.1")
    bot2 = Bot(fake)
    bot2.enviar(teclados.CB_TIP_LISTA)
    assert bot2.texto == mensajes.SERVICIO_NO_DISPONIBLE and "10.0.0.1" not in bot2.texto


def test_mapa_de_errores_de_validacion() -> None:
    from src.modules.catalogo.domain.errores import PrecioInvalido, TipoVehiculoInvalido

    assert errores.mensaje_de_error(TipoVehiculoInvalido("El nombre es obligatorio")) == "El nombre es obligatorio"
    assert errores.mensaje_de_error(PrecioInvalido("El precio debe ser mayor que cero")) == (
        "El precio debe ser mayor que cero"
    )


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


def _es_lista_de_tipos(bot: Bot) -> bool:
    return "página 1 de 1" in bot.texto and teclados.CB_TIP_NUEVO in bot.botones


@pytest.mark.parametrize("paso", ["nombre", "confirmar"])
@pytest.mark.parametrize("origen", ["lista", "menu_vacio"])
def test_cancelar_al_crear_tipo_vuelve_a_la_pantalla_de_origen(paso: str, origen: str) -> None:
    fake = Fake(0 if origen == "menu_vacio" else 3)
    bot = Bot(fake)
    bot.enviar(teclados.CB_TIP_LISTA)
    bot.enviar(teclados.CB_TIP_NUEVO)
    if paso == "confirmar":
        bot.enviar(texto="Moto")
    assert bot.enviar(teclados.CB_CANCELAR) == ConversationHandler.END
    assert bot.previo == mensajes.CAT_CANCELADO
    if origen == "lista":
        assert _es_lista_de_tipos(bot)
    else:
        assert bot.texto == mensajes.TIP_SIN_TIPOS
    assert fake.escrituras() == 0


@pytest.mark.parametrize("accion", ["editar_valor", "editar_conf", "activar", "desactivar"])
def test_cancelar_al_editar_o_cambiar_estado_vuelve_al_detalle_del_tipo(accion: str) -> None:
    fake = Fake()
    t = fake.tipos[0]
    bot = Bot(fake)
    bot.enviar(cb(teclados.CB_TIP_VER, t.id))
    if accion.startswith("editar"):
        bot.enviar(cb(teclados.CB_TIP_EDITAR, t.id))
        if accion == "editar_conf":
            bot.enviar(texto="Otro")
    else:
        prefijo = teclados.CB_TIP_ACTIVAR if accion == "activar" else teclados.CB_TIP_DESACTIVAR
        bot.enviar(cb(prefijo, t.id))
    bot.enviar(teclados.CB_CANCELAR)
    assert bot.previo == mensajes.CAT_CANCELADO
    assert bot.texto == mensajes.tip_detalle(t.nombre, t.activo)
    assert fake.escrituras() == 0


@pytest.mark.parametrize("paso", ["precio", "confirmar"])
def test_cancelar_al_definir_precio_vuelve_a_la_lista_de_tipos_del_servicio(paso: str) -> None:
    fake = Fake()
    s = fake.servicios[0]
    bot = Bot(fake)
    hasta_precio(bot, fake, s)
    if paso == "confirmar":
        bot.enviar(texto="1000")
    assert bot.enviar(teclados.CB_CANCELAR) == ConversationHandler.END
    assert bot.previo == mensajes.CAT_CANCELADO
    assert s.nombre in bot.texto and cb(teclados.CB_TAR_TIPO, fake.tipos[0].id) in bot.botones
    assert fake.escrituras() == 0 and not fake.tarifas


def test_cancelar_al_definir_precio_desde_la_pagina_2_vuelve_a_esa_pagina() -> None:
    fake = Fake(tipos=15)
    s = fake.servicios[0]
    bot = Bot(fake)
    bot.enviar(teclados.CB_TAR_MENU)
    bot.enviar(cb(teclados.CB_TAR_SERV, s.id))
    bot.enviar(f"{teclados.CB_TAR_TPAG}1:{s.id}")
    bot.enviar(cb(teclados.CB_TAR_TIPO, fake.tipos[12].id))
    bot.enviar(teclados.CB_CANCELAR)
    assert bot.previo == mensajes.CAT_CANCELADO and "página 2 de 2" in bot.texto


def test_cada_cancelar_sube_un_nivel_en_tarifas() -> None:
    fake = Fake()
    bot = Bot(fake)
    hasta_precio(bot, fake)
    bot.enviar(teclados.CB_CANCELAR)  # precio -> tipos del servicio (con aviso)
    assert bot.previo == mensajes.CAT_CANCELADO
    bot.enviar(teclados.CB_CANCELAR)  # tipos del servicio -> lista de servicios
    assert cb(teclados.CB_TAR_SERV, fake.servicios[0].id) in bot.botones and bot.msg.reply_text.call_count == 1
    bot.enviar(teclados.CB_CANCELAR)  # lista de servicios -> menu "Servicios y tarifas"
    assert bot.texto == mensajes.CAT_MENU and bot.msg.reply_text.call_count == 1
    bot.enviar(teclados.CB_CANCELAR)  # menu intermedio -> menu principal
    assert bot.texto == mensajes.MENU_PRINCIPAL and bot.msg.reply_text.call_count == 1


def test_cancelar_tras_guardar_una_tarifa_sube_a_la_lista_de_servicios() -> None:
    fake = Fake()
    bot = Bot(fake)
    hasta_precio(bot, fake)
    bot.enviar(texto="1000")
    bot.enviar(teclados.CB_TAR_OK)
    bot.enviar(teclados.CB_CANCELAR)
    assert cb(teclados.CB_TAR_SERV, fake.servicios[0].id) in bot.botones


def test_cancelar_en_detalle_lista_y_menu_de_tipos_sube_un_nivel_cada_vez() -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.enviar(teclados.CB_CAT_MENU)
    bot.enviar(teclados.CB_TIP_LISTA)
    bot.enviar(cb(teclados.CB_TIP_VER, fake.tipos[0].id))
    bot.enviar(teclados.CB_CANCELAR)  # detalle -> lista
    assert _es_lista_de_tipos(bot) and bot.msg.reply_text.call_count == 1
    bot.enviar(teclados.CB_CANCELAR)  # lista de tipos -> menu intermedio
    assert bot.texto == mensajes.CAT_MENU and bot.msg.reply_text.call_count == 1
    bot.enviar(teclados.CB_CANCELAR)  # menu intermedio -> principal
    assert bot.texto == mensajes.MENU_PRINCIPAL and teclados.CB_CAT_MENU in bot.botones


def test_cancelar_en_la_pagina_2_de_tipos_sube_al_menu_intermedio() -> None:
    bot = Bot(Fake(tipos=15))
    bot.enviar(f"{teclados.CB_TIP_PAG}1")
    bot.enviar(teclados.CB_CANCELAR)
    assert bot.texto == mensajes.CAT_MENU


def test_cancelar_en_el_menu_de_servicios_sube_al_menu_intermedio() -> None:
    """Menu Servicios (modulo servicios) -> Servicios y tarifas (modulo tipos y tarifas)."""
    from src.interfaces.telegram.handlers.servicios import crear_handlers_servicios

    fake = Fake()
    ident, cat = fake.api()
    (conv_srv,) = crear_handlers_servicios(ident, cat)
    crear_handlers_tipos_tarifas(ident, cat)  # registra el destino Servicios y tarifas
    datos: dict = {"lavadero_activo": str(LAV)}

    def tocar(handlers, data: str) -> SimpleNamespace:
        h = next(h for h in handlers if hasattr(h, "pattern") and h.pattern.match(data))
        msg = SimpleNamespace(text=None, reply_text=AsyncMock())
        upd = SimpleNamespace(
            effective_user=SimpleNamespace(id=TID), effective_message=msg,
            callback_query=SimpleNamespace(answer=AsyncMock(), data=data),
        )
        asyncio.run(h.callback(upd, SimpleNamespace(args=[], user_data=datos)))
        return msg

    tocar(conv_srv.entry_points, teclados.CB_SRV_MENU)
    msg = tocar(conv_srv.fallbacks, teclados.CB_CANCELAR)
    assert msg.reply_text.call_args.args[0] == mensajes.CAT_MENU and msg.reply_text.call_count == 1
    assert teclados.CB_TIP_LISTA in _botones_de(msg)


@pytest.mark.parametrize("via", ["boton", "comando"])
def test_cancelar_en_un_paso_de_tarifas_vuelve_al_origen_con_ambas_vias(via: str) -> None:
    fake = Fake()
    bot = Bot(fake)
    hasta_precio(bot, fake)
    bot.enviar(texto="1000")
    if via == "boton":
        bot.enviar(teclados.CB_CANCELAR)
    else:
        assert _cancelar_con_comando(bot) == ConversationHandler.END
    assert bot.previo == mensajes.CAT_CANCELADO
    assert fake.servicios[0].nombre in bot.texto and not fake.tarifas
    assert bot.estado is None


def test_cancelar_en_tipos_con_estado_perdido_muestra_el_menu_principal() -> None:
    ident, _ = Fake().api()
    msg = _cancelar_sin_estado(ident)
    assert msg.reply_text.call_args.args[0] == mensajes.MENU_PRINCIPAL
    assert teclados.CB_CAT_MENU in _botones_de(msg)


def test_cancelar_con_estado_perdido_en_un_rol_no_administrador_muestra_su_menu() -> None:
    fake = Fake()
    fake.rol = Rol.EMPLEADO
    fake.ctx = Contexto(fake.ctx.usuario_id, LAV, Rol.EMPLEADO)
    ident, _ = fake.api()
    msg = _cancelar_sin_estado(ident)
    assert msg.reply_text.call_args.args[0] == mensajes.MENU_PRINCIPAL
    assert teclados.CB_CAT_MENU not in _botones_de(msg) and teclados.CB_CFG_MENU not in _botones_de(msg)
