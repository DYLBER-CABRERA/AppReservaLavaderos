"""Handlers de configuracion (SPEC-009) con Update simulado y casos de uso falsos."""
from __future__ import annotations

import asyncio
from datetime import time
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from telegram.ext import CommandHandler, ConversationHandler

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
    parsear_tramos,
)
from src.interfaces.telegram.handlers.navegacion import crear_handlers_navegacion
from src.modules.configuracion.application import (
    ConfiguracionApi,
    ConfiguracionDto,
    DatosLavaderoDto,
    DiaHorarioDto,
    HorarioDto,
    ReglasDto,
    TramoDto,
)
from src.modules.configuracion.domain.errores import (
    DatosLavaderoInvalidos,
    ErrorGuardado,
    HorarioInvalido,
    ReglasInvalidas,
)
from src.modules.identidad_acceso.application import EstadoInicio, IdentidadApi, ResultadoInicio
from src.modules.identidad_acceso.domain.modelo import MembresiaDesactivada
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado

LAV = uuid4()
TID = 5
T = TramoDto


def cfg() -> ConfiguracionDto:
    dias = (
        DiaHorarioDto(0, (T(time(8), time(12)), T(time(14), time(18)))),
        DiaHorarioDto(1, (T(time(8), time(18)),)),
        DiaHorarioDto(5, (T(time(9), time(13)),)),
    )
    return ConfiguracionDto(
        LAV, "Lavadero Sol", "America/Bogota", ReglasDto(LAV, 2, 30, 2, 24, 1),
        HorarioDto(LAV, "America/Bogota", dias),
    )


class Fake:
    def __init__(self) -> None:
        self.cfg = cfg()
        self.err: dict[str, Exception] = {}
        self.llamadas: list[tuple] = []
        self.ctx = Contexto(uuid4(), LAV, Rol.ADMINISTRADOR)

    def _fallo(self, k: str) -> None:
        if k in self.err:
            raise self.err[k]

    def api(self) -> tuple[IdentidadApi, ConfiguracionApi]:
        def ver(ctx):
            self.llamadas.append(("ver", ctx))
            self._fallo("ver")
            return self.cfg

        def datos(cmd, ctx):
            self.llamadas.append(("datos", cmd, ctx))
            self._fallo("datos")
            return DatosLavaderoDto(LAV, cmd.nombre, cmd.zona_horaria)

        def horario(cmd, ctx):
            self.llamadas.append(("horario", cmd, ctx))
            self._fallo("horario")
            return HorarioDto(LAV, "America/Bogota", cmd.dias)

        def reglas(cmd, ctx):
            self.llamadas.append(("reglas", cmd, ctx))
            self._fallo("reglas")
            return ReglasDto(
                LAV, cmd.min_anticipacion_horas, cmd.max_anticipacion_dias,
                cmd.limite_cambio_horas, cmd.aviso_1_horas, cmd.aviso_2_horas,
            )

        def iniciar(cmd):
            self.llamadas.append(("iniciar", cmd))
            return ResultadoInicio(
                EstadoInicio.RECONOCIDO, LAV, self.ctx.usuario_id, "Ana", Rol.ADMINISTRADOR
            )

        def resolver(tid, lav):
            self.llamadas.append(("resolver", tid, lav))
            self._fallo("resolver")
            return self.ctx

        ident = IdentidadApi(iniciar, None, resolver, lambda t: t, None)  # type: ignore[arg-type]
        return ident, ConfiguracionApi(None, ver, datos, horario, reglas)  # type: ignore[arg-type]


class Bot:
    """Simula a un usuario: toca botones y escribe texto contra el ConversationHandler real."""

    def __init__(self, fake: Fake) -> None:
        ident, conf = fake.api()
        (self.conv,) = crear_handlers_admin(ident, conf)
        self.data: dict = {}
        self.estado: int | None = None
        self.msg = None

    def _handler(self, data: str | None, texto: str | None):
        grupos = [self.conv.entry_points if self.estado is None else self.conv.states[self.estado]]
        grupos.append(self.conv.fallbacks)
        for g in grupos:
            for h in g:
                if data is not None and hasattr(h, "pattern") and h.pattern.match(data):
                    return h
                if texto is not None and type(h).__name__ == "MessageHandler":
                    return h
        raise AssertionError(f"sin handler para {data!r}/{texto!r} en estado {self.estado}")

    def _enviar(self, data: str | None = None, texto: str | None = None) -> int:
        h = self._handler(data, texto)
        msg = SimpleNamespace(text=texto, reply_text=AsyncMock())
        query = SimpleNamespace(answer=AsyncMock(), data=data)
        upd = SimpleNamespace(
            effective_user=SimpleNamespace(id=TID), effective_message=msg,
            callback_query=query if data else None,
        )
        ctx = SimpleNamespace(args=[], user_data=self.data)
        self.msg, self.query = msg, query
        res = asyncio.run(h.callback(upd, ctx))
        if res is not None:  # None = el handler no cambia de estado (p. ej. aviso de boton obsoleto)
            self.estado = None if res == ConversationHandler.END else res
        return res

    def toca(self, data: str) -> int:
        return self._enviar(data=data)

    def escribe(self, texto: str) -> int:
        return self._enviar(texto=texto)

    @property
    def texto(self) -> str:
        return self.msg.reply_text.call_args.args[0]

    @property
    def previo(self) -> str:
        """Penultimo mensaje enviado por la ultima accion (p. ej. el aviso antes del menu de destino)."""
        return self.msg.reply_text.call_args_list[-2].args[0]

    @property
    def botones(self) -> list[str]:
        kb = self.msg.reply_text.call_args.kwargs["reply_markup"]
        return [b.text for f in kb.inline_keyboard for b in f] if kb else []


def abrir(fake: Fake) -> Bot:
    b = Bot(fake)
    assert b.toca(teclados.CB_CFG_MENU) == MENU
    return b


def de(fake: Fake, nombre: str) -> list[tuple]:
    return [c for c in fake.llamadas if c[0] == nombre]


# ------------------------------------------------------------------ menu

@pytest.mark.ac("AC-009-01")
def test_menu_admin_tiene_configuracion_y_los_otros_roles_no():
    assert "Configuración" in [t for _, t in mensajes.MENU[Rol.ADMINISTRADOR]]
    assert "configuracion" not in [c for c, _ in mensajes.MENU[Rol.CLIENTE]]
    assert "configuracion" not in [c for c, _ in mensajes.MENU[Rol.EMPLEADO]]
    kb = teclados.menu_por_rol(Rol.ADMINISTRADOR).inline_keyboard
    assert any(b.callback_data == teclados.CB_CFG_MENU for f in kb for b in f)


def test_menu_configuracion_opciones_y_ver():
    f = Fake()
    b = abrir(f)
    assert b.botones == ["📋 Ver configuración", "✏️ Editar datos", "🕒 Editar horario", "📏 Editar reglas", "❌ Cancelar"]
    assert b.toca(teclados.CB_CFG_VER) == MENU
    assert "Lavadero Sol" in b.texto and "America/Bogota" in b.texto
    assert "Lunes: 08:00-12:00, 14:00-18:00" in b.texto
    assert "Domingo: Cerrado" in b.texto
    assert "Aviso 1 (horas antes de la cita): 24" in b.texto
    assert str(LAV) not in b.texto


def test_no_administrador_recibe_mensaje_neutro():
    f = Fake()
    f.err["ver"] = NoAutorizado("Tu rol no permite esta operacion")
    b = Bot(f)
    assert b.toca(teclados.CB_CFG_MENU) == ConversationHandler.END
    assert b.texto == errores.NO_AUTORIZADO


def test_membresia_desactivada():
    f = Fake()
    f.err["resolver"] = MembresiaDesactivada(LAV, "interno")
    b = Bot(f)
    b.toca(teclados.CB_CFG_MENU)
    assert b.texto == errores.DESACTIVADO


def test_lavadero_resuelto_por_caso_de_uso_y_usa_el_guardado():
    f = Fake()
    abrir(f)
    assert de(f, "iniciar")[0][1].payload is None
    assert de(f, "resolver")[0][2] == LAV
    f2 = Fake()
    otro = uuid4()
    b = Bot(f2)
    b.data[admin.LAVADERO_ACTIVO] = str(otro)
    b.toca(teclados.CB_CFG_MENU)
    assert de(f2, "resolver")[0][2] == otro and not de(f2, "iniciar")


def test_cancelar_no_guarda():
    f = Fake()
    b = abrir(f)
    b.toca(teclados.CB_CFG_DATOS)
    b.escribe("Nuevo")
    assert b.toca(teclados.CB_CANCELAR) == ConversationHandler.END
    # P11-11: avisa que no se guardo nada y vuelve al menu de Configuracion
    assert b.previo == mensajes.CFG_CANCELADO and b.texto == mensajes.CFG_MENU
    assert not de(f, "datos")


# ------------------------------------------------------------------ datos

@pytest.mark.ac("AC-009-02")
def test_editar_datos_flujo_feliz():
    f = Fake()
    b = abrir(f)
    assert b.toca(teclados.CB_CFG_DATOS) == NOMBRE
    assert "Lavadero Sol" in b.texto and "⏭️ Dejar igual" in b.botones and "❌ Cancelar" in b.botones
    assert b.escribe("  Lavadero Luna ") == ZONA
    assert b.escribe("America/Lima") == CONF_DATOS
    assert "Lavadero Luna" in b.texto and "America/Lima" in b.texto
    assert not de(f, "datos")  # nada se guarda antes de confirmar
    assert b.toca(teclados.CB_CFG_GUARDAR) == MENU
    cmd = de(f, "datos")[0][1]
    assert (cmd.nombre, cmd.zona_horaria) == ("Lavadero Luna", "America/Lima")
    assert mensajes.CFG_GUARDADO_DATOS in b.texto


def test_editar_datos_dejar_igual_envia_valores_actuales():
    f = Fake()
    b = abrir(f)
    b.toca(teclados.CB_CFG_DATOS)
    b.toca(teclados.CB_CFG_IGUAL)
    assert b.toca(teclados.CB_CFG_IGUAL) == CONF_DATOS
    b.toca(teclados.CB_CFG_GUARDAR)
    cmd = de(f, "datos")[0][1]
    assert (cmd.nombre, cmd.zona_horaria) == ("Lavadero Sol", "America/Bogota")


@pytest.mark.ac("AC-009-02")
def test_datos_invalidos_muestran_mensaje_del_backend_y_reintentan():
    f = Fake()
    b = abrir(f)
    b.toca(teclados.CB_CFG_DATOS)
    b.escribe("X")
    b.escribe("Marte/Olimpo")
    f.err["datos"] = DatosLavaderoInvalidos("Zona horaria desconocida: Marte/Olimpo")
    assert b.toca(teclados.CB_CFG_GUARDAR) == NOMBRE
    assert "Zona horaria desconocida: Marte/Olimpo" in b.texto


def test_error_guardado_datos_permite_reintentar():
    f = Fake()
    b = abrir(f)
    b.toca(teclados.CB_CFG_DATOS)
    b.escribe("X")
    b.escribe("America/Lima")
    f.err["datos"] = ErrorGuardado("sql: boom")
    assert b.toca(teclados.CB_CFG_GUARDAR) == CONF_DATOS
    assert b.texto == mensajes.CFG_ERROR_GUARDADO and "sql" not in b.texto
    assert "✅ Guardar" in b.botones
    del f.err["datos"]
    assert b.toca(teclados.CB_CFG_GUARDAR) == MENU


# ------------------------------------------------------------------ horario

@pytest.mark.parametrize("texto,esperado", [
    ("08:00-12:00", [(time(8), time(12))]),
    ("8:30 - 12:00 , 14:00-18:15", [(time(8, 30), time(12)), (time(14), time(18, 15))]),
    ("25:00-26:00", None),
    ("08:00", None),
    ("08:00-12:00,", None),
    ("hola", None),
    ("08:60-09:00", None),
])
def test_parsear_tramos(texto, esperado):
    assert parsear_tramos(texto) == esperado


@pytest.mark.ac("AC-009-01")
def test_editar_un_dia_conserva_los_demas():
    f = Fake()
    b = abrir(f)
    assert b.toca(teclados.CB_CFG_HORARIO) == DIA
    assert b.botones[:7] == mensajes.DIAS_SEMANA
    assert b.toca(f"{teclados.CB_CFG_DIA}2") == TRAMOS  # miercoles, hoy cerrado
    assert b.escribe("07:00-11:00, 13:00-17:00") == CONF_HORARIO
    assert "Miércoles: 07:00-11:00, 13:00-17:00" in b.texto
    assert "Lunes: 08:00-12:00, 14:00-18:00" in b.texto  # el resto se muestra
    assert not de(f, "horario")
    assert b.toca(teclados.CB_CFG_GUARDAR) == MENU
    cmd = de(f, "horario")[0][1]
    por_dia = {d.dia_semana: [(t.apertura, t.cierre) for t in d.tramos] for d in cmd.dias}
    assert por_dia == {
        0: [(time(8), time(12)), (time(14), time(18))],
        1: [(time(8), time(18))],
        2: [(time(7), time(11)), (time(13), time(17))],
        5: [(time(9), time(13))],
    }
    assert mensajes.CFG_GUARDADO_HORARIO in b.texto


def test_cerrar_un_dia_envia_semana_sin_ese_dia_pero_con_los_demas():
    f = Fake()
    b = abrir(f)
    b.toca(teclados.CB_CFG_HORARIO)
    b.toca(f"{teclados.CB_CFG_DIA}0")
    assert b.toca(teclados.CB_CFG_CERRADO) == CONF_HORARIO
    assert "Lunes: Cerrado" in b.texto
    b.toca(teclados.CB_CFG_GUARDAR)
    cmd = de(f, "horario")[0][1]
    assert sorted(d.dia_semana for d in cmd.dias) == [1, 5]
    assert all(d.tramos for d in cmd.dias)  # nunca un solo dia


def test_horario_usa_la_semana_vigente_al_guardar():
    """Si hubo otro cambio mientras tanto, se conserva lo vigente salvo el dia editado."""
    f = Fake()
    b = abrir(f)
    b.toca(teclados.CB_CFG_HORARIO)
    b.toca(f"{teclados.CB_CFG_DIA}6")
    b.escribe("09:00-12:00")
    f.cfg = ConfiguracionDto(
        LAV, "x", "America/Bogota", f.cfg.reglas,
        HorarioDto(LAV, "America/Bogota", (DiaHorarioDto(3, (T(time(6), time(7)),)),)),
    )
    b.toca(teclados.CB_CFG_GUARDAR)
    cmd = de(f, "horario")[0][1]
    assert sorted(d.dia_semana for d in cmd.dias) == [3, 6]


@pytest.mark.ac("AC-009-01")
def test_tocar_otro_dia_mientras_se_esperan_tramos_cambia_de_dia():
    f = Fake()
    b = abrir(f)
    b.toca(teclados.CB_CFG_HORARIO)
    assert b.toca(f"{teclados.CB_CFG_DIA}2") == TRAMOS
    assert b.toca(f"{teclados.CB_CFG_DIA}0") == TRAMOS  # antes: sin respuesta
    b.query.answer.assert_awaited()
    assert b.texto.startswith("Lunes: ahora 08:00-12:00, 14:00-18:00.")
    assert mensajes.CFG_PEDIR_TRAMOS in b.texto
    assert b.escribe("10:00-11:00") == CONF_HORARIO
    assert "> Lunes: 10:00-11:00" in b.texto
    assert "Miércoles: Cerrado" in b.texto  # el dia abandonado no cambia


def test_cambiar_de_dia_desde_la_confirmacion_descarta_lo_escrito():
    f = Fake()
    b = abrir(f)
    b.toca(teclados.CB_CFG_HORARIO)
    b.toca(f"{teclados.CB_CFG_DIA}2")
    b.escribe("07:00-11:00")
    assert b.toca(f"{teclados.CB_CFG_DIA}3") == TRAMOS
    assert b.texto.startswith("Jueves: ahora Cerrado.")
    assert not de(f, "horario")


@pytest.mark.ac("AC-009-01")
def test_resumen_de_un_dia_cerrado_tiene_una_sola_linea_y_siete_dias_en_orden():
    f = Fake()
    b = abrir(f)
    b.toca(teclados.CB_CFG_HORARIO)
    b.toca(f"{teclados.CB_CFG_DIA}2")
    assert b.texto.startswith("Miércoles: ahora Cerrado.\n" + mensajes.CFG_PEDIR_TRAMOS)
    assert b.texto.count("Miércoles") == 1  # sin copiar la lista de la semana
    b.toca(f"{teclados.CB_CFG_DIA}1")
    assert b.texto.startswith("Martes: ahora 08:00-18:00.\n")
    assert b.texto.count("Martes") == 1
    b.escribe("08:00-17:00")
    b.toca(teclados.CB_CFG_GUARDAR)
    lineas = b.texto.splitlines()
    assert lineas[0] == mensajes.CFG_GUARDADO_HORARIO
    assert [ln.split(":")[0] for ln in lineas[1:]] == mensajes.DIAS_SEMANA
    assert "Martes: 08:00-17:00" in lineas


@pytest.mark.parametrize("estado_previo", ["dia", "tramos"])
def test_boton_de_otro_paso_responde_con_aviso(estado_previo):
    f = Fake()
    b = abrir(f)
    b.toca(teclados.CB_CFG_HORARIO)
    if estado_previo == "tramos":
        b.toca(f"{teclados.CB_CFG_DIA}1")
    assert b.toca(teclados.CB_CFG_IGUAL) is None  # no aplica en este paso
    b.query.answer.assert_awaited_once_with(mensajes.CFG_BOTON_OBSOLETO, show_alert=True)
    assert b.estado == (DIA if estado_previo == "dia" else TRAMOS)  # el paso sigue vigente


def test_tramos_formato_invalido_no_llama_al_backend_y_reintenta():
    f = Fake()
    b = abrir(f)
    b.toca(teclados.CB_CFG_HORARIO)
    b.toca(f"{teclados.CB_CFG_DIA}1")
    assert b.escribe("de 8 a 12") == TRAMOS
    assert b.texto == mensajes.CFG_TRAMOS_FORMATO
    assert not de(f, "horario")


@pytest.mark.ac("AC-009-01")
def test_horario_invalido_del_backend_pide_tramos_de_nuevo():
    f = Fake()
    b = abrir(f)
    b.toca(teclados.CB_CFG_HORARIO)
    b.toca(f"{teclados.CB_CFG_DIA}1")
    b.escribe("18:00-08:00")
    f.err["horario"] = HorarioInvalido("La hora de cierre debe ser posterior a la de apertura")
    assert b.toca(teclados.CB_CFG_GUARDAR) == TRAMOS
    assert "La hora de cierre debe ser posterior a la de apertura" in b.texto


def test_error_guardado_horario_reintenta():
    f = Fake()
    b = abrir(f)
    b.toca(teclados.CB_CFG_HORARIO)
    b.toca(f"{teclados.CB_CFG_DIA}1")
    b.escribe("08:00-12:00")
    f.err["horario"] = ErrorGuardado("x")
    assert b.toca(teclados.CB_CFG_GUARDAR) == CONF_HORARIO
    assert b.texto == mensajes.CFG_ERROR_GUARDADO


# ------------------------------------------------------------------ reglas

@pytest.mark.ac("AC-009-03")
def test_editar_una_regla_conserva_las_otras():
    f = Fake()
    b = abrir(f)
    assert b.toca(teclados.CB_CFG_REGLAS) == REGLA
    assert len(b.botones) == 6  # cinco reglas + Cancelar
    assert b.toca(f"{teclados.CB_CFG_REGLA}a2") == VALOR
    assert b.escribe("3") == CONF_REGLAS
    assert "1 -> 3" in b.texto
    assert not de(f, "reglas")
    assert b.toca(teclados.CB_CFG_GUARDAR) == MENU
    c = de(f, "reglas")[0][1]
    assert (
        c.min_anticipacion_horas, c.max_anticipacion_dias, c.limite_cambio_horas,
        c.aviso_1_horas, c.aviso_2_horas,
    ) == (2, 30, 2, 24, 3)
    assert mensajes.CFG_GUARDADO_REGLAS in b.texto


@pytest.mark.parametrize("texto", ["abc", "-3", "2.5", "", "1e3"])
def test_numero_invalido_no_llama_al_backend(texto):
    f = Fake()
    b = abrir(f)
    b.toca(teclados.CB_CFG_REGLAS)
    b.toca(f"{teclados.CB_CFG_REGLA}min")
    assert b.escribe(texto) == VALOR
    assert b.texto == mensajes.CFG_NUMERO_INVALIDO
    assert not de(f, "reglas")


@pytest.mark.ac("AC-009-04")
def test_reglas_invalidas_muestran_mensaje_del_backend_y_piden_otro_valor():
    f = Fake()
    b = abrir(f)
    b.toca(teclados.CB_CFG_REGLAS)
    b.toca(f"{teclados.CB_CFG_REGLA}min")
    b.escribe("0")  # el borde no decide: lo rechaza el backend (P09-01)
    f.err["reglas"] = ReglasInvalidas("la anticipacion minima (horas) debe ser positivo")
    assert b.toca(teclados.CB_CFG_GUARDAR) == VALOR
    assert "debe ser positivo" in b.texto
    assert b.texto.startswith("⚠️ Reglas no válidas")
    assert de(f, "reglas")[0][1].min_anticipacion_horas == 0


def test_error_guardado_reglas_reintenta():
    f = Fake()
    b = abrir(f)
    b.toca(teclados.CB_CFG_REGLAS)
    b.toca(f"{teclados.CB_CFG_REGLA}max")
    b.escribe("60")
    f.err["reglas"] = ErrorGuardado("x")
    assert b.toca(teclados.CB_CFG_GUARDAR) == CONF_REGLAS
    assert b.texto == mensajes.CFG_ERROR_GUARDADO


def test_error_inesperado_da_mensaje_generico_sin_detalles():
    f = Fake()
    f.err["ver"] = RuntimeError("password=secreto")
    b = Bot(f)
    assert b.toca(teclados.CB_CFG_MENU) == ConversationHandler.END
    assert b.texto == mensajes.SERVICIO_NO_DISPONIBLE and "secreto" not in b.texto


def test_estado_vencido_al_guardar_sin_flujo():
    f = Fake()
    b = abrir(f)
    b.toca(teclados.CB_CFG_DATOS)
    b.escribe("X")
    b.escribe("America/Lima")
    b.data.clear()
    assert b.toca(teclados.CB_CFG_GUARDAR) == ConversationHandler.END
    assert b.texto == mensajes.CFG_SESION_PERDIDA
    assert not de(f, "datos")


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


@pytest.mark.parametrize(
    "paso",
    ["datos_nombre", "datos_confirmar", "horario_dia", "horario_tramos", "horario_confirmar", "regla", "valor"],
)
def test_cancelar_en_un_paso_aborta_y_vuelve_al_menu_de_configuracion(paso: str) -> None:
    f = Fake()
    b = abrir(f)
    if paso.startswith("datos"):
        b.toca(teclados.CB_CFG_DATOS)
        if paso == "datos_confirmar":
            b.escribe("Nuevo")
            b.toca(teclados.CB_CFG_IGUAL)
    elif paso.startswith("horario"):
        b.toca(teclados.CB_CFG_HORARIO)
        if paso != "horario_dia":
            b.toca(f"{teclados.CB_CFG_DIA}0")
        if paso == "horario_confirmar":
            b.toca(teclados.CB_CFG_CERRADO)
    else:
        b.toca(teclados.CB_CFG_REGLAS)
        if paso == "valor":
            b.toca(f"{teclados.CB_CFG_REGLA}min_anticipacion")
    assert b.toca(teclados.CB_CANCELAR) == ConversationHandler.END
    assert b.previo == mensajes.CFG_CANCELADO and b.texto == mensajes.CFG_MENU
    assert "✏️ Editar datos" in b.botones and "cfg_flujo" not in b.data
    assert not de(f, "datos") and not de(f, "horario") and not de(f, "reglas")


def test_cancelar_en_el_menu_de_configuracion_sube_al_menu_principal() -> None:
    f = Fake()
    b = abrir(f)
    assert b.toca(teclados.CB_CANCELAR) == ConversationHandler.END
    assert b.texto == mensajes.MENU_PRINCIPAL and b.msg.reply_text.call_count == 1  # sin aviso: no habia flujo
    assert "⚙️ Configuración" in b.botones


def test_cancelar_en_ver_configuracion_sube_al_menu_principal() -> None:
    b = abrir(Fake())
    b.toca(teclados.CB_CFG_VER)
    b.toca(teclados.CB_CANCELAR)
    assert b.texto == mensajes.MENU_PRINCIPAL


def test_cada_cancelar_sube_un_nivel_paso_menu_principal() -> None:
    b = abrir(Fake())
    b.toca(teclados.CB_CFG_DATOS)
    b.toca(teclados.CB_CANCELAR)
    assert b.texto == mensajes.CFG_MENU
    b.toca(teclados.CB_CANCELAR)
    assert b.texto == mensajes.MENU_PRINCIPAL


def test_comando_cancelar_hace_lo_mismo_que_el_boton() -> None:
    f = Fake()
    b = abrir(f)
    b.toca(teclados.CB_CFG_DATOS)
    b.escribe("Nuevo")
    assert _cancelar_con_comando(b) == ConversationHandler.END
    assert b.previo == mensajes.CFG_CANCELADO and b.texto == mensajes.CFG_MENU
    assert not de(f, "datos")
    _cancelar_con_comando(b)  # ya en el menu: sube al principal
    assert b.texto == mensajes.MENU_PRINCIPAL


def test_cancelar_con_estado_perdido_muestra_el_menu_principal() -> None:
    ident, _ = Fake().api()
    msg = _cancelar_sin_estado(ident)
    assert msg.reply_text.call_args.args[0] == mensajes.MENU_PRINCIPAL
    assert teclados.CB_CFG_MENU in _botones_de(msg)
