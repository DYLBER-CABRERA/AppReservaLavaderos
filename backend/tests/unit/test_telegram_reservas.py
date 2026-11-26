"""Handlers de Reservar turno (SPEC-003) con Update simulado y casos de uso falsos (sin PostgreSQL)."""
from __future__ import annotations

import asyncio
import pathlib
import re
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from telegram.ext import CommandHandler, ConversationHandler

from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.handlers.navegacion import crear_handlers_navegacion
from src.interfaces.telegram.handlers.reservas import FLUJO, OBS, PASO, crear_handlers_reservas
from src.modules.catalogo.application import ServicioDto, TarifaParDto, TipoVehiculoDto
from src.modules.configuracion.application import (
    ConfiguracionDto,
    DiaHorarioDto,
    HorarioDto,
    ReglasDto,
    TramoDto,
)
from src.modules.identidad_acceso.application import EstadoInicio, IdentidadApi, ResultadoInicio
from src.modules.reservas.application import (
    ErrorGuardado,
    FranjasLibresDto,
    FueraDeHorario,
    FueraDeVentana,
    InicioEnElPasado,
    InicioNoAlineado,
    ObservacionesInvalidas,
    ReservaDto,
    ReservasApi,
    ResultadoConfirmacionDto,
    ResumenReservaDto,
    ServicioInactivo,
    SinCupo,
    SinTarifa,
    SolicitudInvalida,
    TipoVehiculoInactivo,
)
from src.shared.clock import RelojFalso
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado, NoEncontrado

LAV = uuid4()
TID = 7
ZONA = "America/Bogota"
BOG = ZoneInfo(ZONA)
AHORA = datetime(2026, 11, 21, 10, 0, tzinfo=BOG)  # sabado
# Primer dia reservable (min 2 h): hoy sabado 21/11; el domingo esta cerrado.
SAB = date(2026, 11, 21)
LUN = date(2026, 11, 23)


class Fake:
    def __init__(self, tipos: int = 2, servicios: int = 2) -> None:
        self.tipos = [TipoVehiculoDto(uuid4(), LAV, f"Tipo {i}", True) for i in range(tipos)]
        self.servicios = [ServicioDto(uuid4(), LAV, f"Servicio {i}", None, 45, True) for i in range(servicios)]
        self.precios: dict[tuple, Decimal] = {}
        for s in self.servicios:
            for t in self.tipos:
                self.precios[(s.id, t.id)] = Decimal("15000")
        self.rol = Rol.CLIENTE
        self.ctx = Contexto(uuid4(), LAV, Rol.CLIENTE)
        self.horas: list[time] = [time(9, 0), time(9, 30), time(10, 0)]
        self.err: dict[str, Exception] = {}
        self.llamadas: list[tuple] = []
        self.tokens = 0
        self.precio_final: Decimal | None = None  # DEC-034: el precio guardado puede diferir del listado
        self.token_visto: dict[str, ReservaDto] = {}
        self.reglas = ReglasDto(LAV, 2, 30, 2, 24, 2)
        tramo = (TramoDto(time(8, 0), time(18, 0)),)
        self.horario = HorarioDto(LAV, ZONA, tuple(DiaHorarioDto(d, tramo) for d in range(6)))  # domingo cerrado

    def veces(self, nombre: str) -> int:
        return sum(1 for ll in self.llamadas if ll[0] == nombre)

    def ultimo(self, nombre: str) -> tuple:
        return [ll for ll in self.llamadas if ll[0] == nombre][-1]

    def _falla(self, clave: str) -> None:
        if clave in self.err:
            raise self.err[clave]

    def apis(self):  # type: ignore[no-untyped-def]
        def resolver(tid, lav):
            return self.ctx

        def iniciar(cmd):
            return ResultadoInicio(EstadoInicio.RECONOCIDO, LAV, self.ctx.usuario_id, "Ana", self.rol)

        def exigir(ctx, *roles):
            self.llamadas.append(("exigir", roles))
            if self.rol != Rol.CLIENTE:  # el caso de uso real exige el rol
                raise NoAutorizado("no")
            return uuid4()

        ident = IdentidadApi(
            iniciar, None, resolver, lambda t: t,  # type: ignore[arg-type]
            SimpleNamespace(exigir=exigir),  # type: ignore[arg-type]
        )

        def tipos_activos(lav):
            self.llamadas.append(("tipos_activos", lav))
            return [t for t in self.tipos if t.activo]

        def servicios_activos(lav):
            self.llamadas.append(("servicios_activos", lav))
            return [s for s in self.servicios if s.activo]

        def tarifa(lav, sid, tid):
            return TarifaParDto(sid, tid, self.precios.get((sid, tid)))

        cat = SimpleNamespace(
            lectura=SimpleNamespace(tipos_activos=tipos_activos, servicios_activos=servicios_activos, tarifa=tarifa)
        )
        cfg = SimpleNamespace(
            lectura=SimpleNamespace(
                consultar=lambda lav: ConfiguracionDto(LAV, "Lavadero", ZONA, self.reglas, self.horario)
            )
        )

        def franjas(cmd, ctx):
            self.llamadas.append(("franjas", cmd, ctx))
            self._falla("franjas")
            s = next(s for s in self.servicios if s.id == cmd.servicio_id)
            t = next(t for t in self.tipos if t.id == cmd.tipo_vehiculo_id)
            inicios = tuple(datetime.combine(cmd.fecha, h, tzinfo=BOG).astimezone(UTC) for h in self.horas)
            return FranjasLibresDto(cmd.fecha, ZONA, s.nombre, t.nombre, 45, Decimal("15000"), inicios)

        def preparar(cmd, ctx):
            self.llamadas.append(("preparar", cmd, ctx))
            self._falla("preparar")
            s = next(s for s in self.servicios if s.id == cmd.servicio_id)
            t = next(t for t in self.tipos if t.id == cmd.tipo_vehiculo_id)
            self.tokens += 1
            token = f"{self.tokens:032x}"
            return ResumenReservaDto(
                token, t.id, t.nombre, s.id, s.nombre, cmd.inicio, cmd.inicio + timedelta(minutes=60), ZONA,
                self.precios[(s.id, t.id)], 45, cmd.observaciones,
            )

        def confirmar(cmd, ctx):
            self.llamadas.append(("confirmar", cmd, ctx))
            self._falla("confirmar")
            previa = self.token_visto.get(cmd.token)
            if previa is not None:
                return ResultadoConfirmacionDto(previa, True)
            s = next(s for s in self.servicios if s.id == cmd.servicio_id)
            t = next(t for t in self.tipos if t.id == cmd.tipo_vehiculo_id)
            r = ReservaDto(
                uuid4(), LAV, s.id, s.nombre, t.id, t.nombre, cmd.inicio, cmd.inicio + timedelta(minutes=60), ZONA,
                self.precio_final or self.precios[(s.id, t.id)], 45, "confirmada", cmd.observaciones,
            )
            self.token_visto[cmd.token] = r
            return ResultadoConfirmacionDto(r, False)

        res = ReservasApi(franjas, preparar, confirmar)  # type: ignore[arg-type]
        return ident, cat, cfg, res


class Bot:
    def __init__(self, fake: Fake, data: dict | None = None) -> None:
        self.fake = fake
        ident, cat, cfg, res = fake.apis()
        (self.conv,) = crear_handlers_reservas(ident, cat, cfg, res, RelojFalso(AHORA))
        self.glob = crear_handlers_navegacion(ident)
        self.data: dict = data if data is not None else {"lavadero_activo": str(LAV)}
        self.estado: int | None = None
        self.msg = None

    def _handler(self, data, texto):
        grupos = [self.conv.entry_points if self.estado is None else self.conv.states[self.estado]]
        grupos.append(self.conv.fallbacks if self.estado is not None else [])
        grupos.append(self.glob)
        for g in grupos:
            for h in g:
                if data is not None and hasattr(h, "pattern") and h.pattern.match(data):
                    return h
                if texto == "/cancelar" and isinstance(h, CommandHandler):
                    return h
                if texto is not None and texto != "/cancelar" and type(h).__name__ == "MessageHandler":
                    return h
        raise AssertionError(f"sin handler para {data!r}/{texto!r} en estado {self.estado}")

    def enviar(self, data: str | None = None, texto: str | None = None) -> int | None:
        h = self._handler(data, texto)
        msg = SimpleNamespace(text=texto, reply_text=AsyncMock())
        query = SimpleNamespace(answer=AsyncMock(), data=data)
        upd = SimpleNamespace(
            effective_user=SimpleNamespace(id=TID), effective_message=msg,
            callback_query=query if data else None,
        )
        self.msg = msg
        res = asyncio.run(h.callback(upd, SimpleNamespace(args=[], user_data=self.data)))
        if res is None or res == ConversationHandler.END:
            self.estado = None
        else:
            self.estado = res
        return res

    @property
    def textos(self) -> list[str]:
        return [c.args[0] for c in self.msg.reply_text.call_args_list]

    @property
    def texto(self) -> str:
        return self.msg.reply_text.call_args.args[0]

    def _kb(self):
        return self.msg.reply_text.call_args.kwargs.get("reply_markup")

    @property
    def botones(self) -> list[str]:
        mk = self._kb()
        return [b.callback_data for fila in mk.inline_keyboard for b in fila] if mk else []

    @property
    def etiquetas(self) -> list[str]:
        mk = self._kb()
        return [b.text for fila in mk.inline_keyboard for b in fila] if mk else []

    def boton_con(self, prefijo: str) -> str:
        return next(b for b in self.botones if b.startswith(prefijo))


def hasta_tipo(bot: Bot) -> int:
    return bot.enviar(teclados.CB_RV_MENU)


def hasta_servicio(bot: Bot, tipo=None) -> int:
    hasta_tipo(bot)
    return bot.enviar(f"{teclados.CB_RV_TIPO}{(tipo or bot.fake.tipos[0]).id}")


def hasta_fecha(bot: Bot) -> int:
    hasta_servicio(bot)
    return bot.enviar(f"{teclados.CB_RV_SERV}{bot.fake.servicios[0].id}")


def hasta_hora(bot: Bot, dia: date = LUN) -> int:
    hasta_fecha(bot)
    return bot.enviar(f"{teclados.CB_RV_FECHA}{dia.isoformat()}")


def hasta_obs(bot: Bot) -> int:
    hasta_hora(bot)
    return bot.enviar(f"{teclados.CB_RV_HORA}0930")


def hasta_resumen(bot: Bot, obs: str | None = None) -> int:
    hasta_obs(bot)
    if obs is None:
        return bot.enviar(teclados.CB_RV_OMITIR)
    return bot.enviar(texto=obs)


# ---------------------------------------------------------------- menu y tipo de vehiculo
def test_menu_cliente_tiene_boton_reservar() -> None:
    boton = next(
        b for f in teclados.menu_por_rol(Rol.CLIENTE).inline_keyboard for b in f if b.text == "🚗 Reservar turno"
    )
    assert boton.callback_data == teclados.CB_RV_MENU
    assert "proximamente" not in boton.text


def test_tipo_solo_activos_sin_ids_en_texto() -> None:
    fake = Fake(0)
    fake.tipos = [
        TipoVehiculoDto(uuid4(), LAV, "Moto", True), TipoVehiculoDto(uuid4(), LAV, "Camion", False),
    ]
    bot = Bot(fake)
    assert hasta_tipo(bot) == PASO
    assert bot.texto == mensajes.RV_ELEGIR_TIPO
    assert bot.etiquetas == ["Moto", "❌ Cancelar"]
    assert re.search(r"[0-9a-f]{8}-[0-9a-f]{4}", bot.texto) is None


@pytest.mark.ac("AC-003-07")
def test_sin_tipos_activos_avisa() -> None:
    fake = Fake(0)
    bot = Bot(fake)
    hasta_tipo(bot)
    assert bot.texto == mensajes.RV_SIN_TIPOS


def test_tipos_paginados_y_limites() -> None:
    fake = Fake(20)
    bot = Bot(fake)
    hasta_tipo(bot)
    assert "Página 1 de 3" in bot.texto
    assert f"{teclados.CB_RV_TIPO_PAG}1" in bot.botones and f"{teclados.CB_RV_TIPO_PAG}-1" not in bot.botones
    assert sum(1 for b in bot.botones if b.startswith(teclados.CB_RV_TIPO) and "rv:tp" not in b) == 8
    bot.enviar(f"{teclados.CB_RV_TIPO_PAG}2")
    assert "Página 3 de 3" in bot.texto and f"{teclados.CB_RV_TIPO_PAG}1" in bot.botones
    assert all(len(b.encode()) <= 64 for b in bot.botones) and len(bot.texto) <= 4096


# ---------------------------------------------------------------- servicio con tarifa
@pytest.mark.ac("AC-003-05")
def test_servicio_solo_con_tarifa_y_activo_con_precio_y_duracion() -> None:
    fake = Fake(1, 3)
    fake.precios.pop((fake.servicios[1].id, fake.tipos[0].id))  # sin tarifa: no se ofrece (BR-24)
    fake.servicios[2] = ServicioDto(fake.servicios[2].id, LAV, "Servicio 2", None, 45, False)
    bot = Bot(fake)
    assert hasta_servicio(bot) == PASO
    assert "Servicio 0 - $15.000 - 45 min" in bot.texto
    assert "Servicio 1" not in bot.texto and "Servicio 2" not in bot.texto
    assert bot.etiquetas[0] == "Servicio 0 - $15.000"
    assert bot.botones == [f"{teclados.CB_RV_SERV}{fake.servicios[0].id}", teclados.CB_CANCELAR]


@pytest.mark.ac("AC-003-05")
def test_tipo_sin_ningun_servicio_con_tarifa_lo_dice() -> None:
    fake = Fake(1, 1)
    fake.precios.clear()
    bot = Bot(fake)
    hasta_servicio(bot)
    assert "no hay servicios con precio" in bot.texto and bot.botones == [teclados.CB_CANCELAR]


@pytest.mark.ac("AC-003-10")
def test_tipo_de_otro_lavadero_no_se_acepta() -> None:
    bot = Bot(Fake())
    hasta_tipo(bot)
    assert bot.enviar(f"{teclados.CB_RV_TIPO}{uuid4()}") == PASO  # no esta entre los tipos del lavadero
    assert bot.textos[0] == mensajes.RV_TIPO_INACTIVO and bot.texto == mensajes.RV_ELEGIR_TIPO
    assert bot.fake.veces("preparar") == 0 and bot.fake.veces("confirmar") == 0


# ---------------------------------------------------------------- fecha
@pytest.mark.ac("AC-003-04")
def test_fechas_dentro_de_la_ventana_paginadas_de_7_en_7() -> None:
    bot = Bot(Fake())
    hasta_fecha(bot)
    fechas = [b for b in bot.botones if b.startswith(teclados.CB_RV_FECHA) and "dp" not in b]
    assert len(fechas) == 7
    assert fechas[0] == f"{teclados.CB_RV_FECHA}2026-11-21"  # hoy 10:00 + 2 h = hoy
    assert "sáb 21/11" in bot.etiquetas and "lun 23/11" in bot.etiquetas
    assert "dom 22/11" not in bot.etiquetas  # domingo cerrado
    assert "Página 1 de 4" in bot.texto
    ultimas = []
    for p in (1, 2, 3):
        bot.enviar(f"{teclados.CB_RV_FECHA_PAG}{p}")
        ultimas = [b for b in bot.botones if b.startswith(teclados.CB_RV_FECHA) and "dp" not in b]
    assert ultimas[-1] == f"{teclados.CB_RV_FECHA}2026-12-21"  # hoy + 30 dias, inclusive
    assert not any("2026-12-22" in b for b in bot.botones)


def test_fecha_cerca_del_limite_minimo_usa_la_hora_del_lavadero() -> None:
    fake = Fake()
    fake.reglas = ReglasDto(LAV, 20, 30, 2, 24, 2)  # 10:00 + 20 h = domingo (cerrado) -> arranca el lunes
    bot = Bot(fake)
    hasta_fecha(bot)
    assert bot.botones[0] == f"{teclados.CB_RV_FECHA}2026-11-23"


# ---------------------------------------------------------------- hora
def test_franjas_con_hora_local_y_paginadas() -> None:
    fake = Fake()
    fake.horas = [time(8, 0) if i == 0 else time(8 + i // 2, 30 * (i % 2)) for i in range(15)]
    bot = Bot(fake)
    assert hasta_hora(bot) == PASO
    assert fake.ultimo("franjas")[1].fecha == LUN
    assert bot.etiquetas[0] == "08:00" and len(bot.etiquetas) == 12 + 2  # 12 horas, Siguiente y Cancelar
    assert "Página 1 de 2" in bot.texto and f"{teclados.CB_RV_HORA_PAG}1" in bot.botones
    bot.enviar(f"{teclados.CB_RV_HORA_PAG}1")
    assert "Página 2 de 2" in bot.texto
    assert all(b.startswith(("rv:h", "cancelar")) for b in bot.botones)


def test_sin_franjas_lo_dice_y_vuelve_a_elegir_fecha() -> None:
    fake = Fake()
    fake.horas = []
    bot = Bot(fake)
    hasta_hora(bot)
    assert "No hay horas libres" in bot.textos[0] and "lun 23/11/2026" in bot.textos[0]
    assert bot.texto.startswith("🚗 Vehículo: Tipo 0") and bot.botones[0].startswith(teclados.CB_RV_FECHA)
    assert bot.data[FLUJO]["paso"] == "fecha"


# ---------------------------------------------------------------- observaciones
@pytest.mark.ac("AC-003-12")
def test_observaciones_mas_de_300_se_rechazan_y_repregunta_el_mismo_paso() -> None:
    bot = Bot(Fake())
    assert hasta_obs(bot) == OBS
    assert bot.texto == mensajes.RV_OBSERVACIONES and bot.botones == [teclados.CB_RV_OMITIR, teclados.CB_CANCELAR]
    assert bot.enviar(texto="x" * 301) == OBS
    assert bot.texto.startswith(mensajes.RV_OBSERVACIONES_LARGA) and mensajes.RV_OBSERVACIONES in bot.texto
    assert bot.fake.veces("preparar") == 0
    assert bot.enviar(texto="x" * 300) == PASO  # el limite es inclusivo
    assert bot.fake.ultimo("preparar")[1].observaciones == "x" * 300


@pytest.mark.ac("AC-003-12")
def test_observaciones_invalidas_del_backend_repreguntan_observaciones() -> None:
    fake = Fake()
    bot = Bot(fake)
    hasta_obs(bot)
    fake.err["preparar"] = ObservacionesInvalidas("largo")
    assert bot.enviar(texto="hola") == OBS
    assert bot.texto.startswith(mensajes.RV_OBSERVACIONES_LARGA)


def test_omitir_observaciones_las_deja_en_none() -> None:
    bot = Bot(Fake())
    hasta_resumen(bot)
    assert bot.fake.ultimo("preparar")[1].observaciones is None
    assert "Observaciones: ninguna" in bot.texto


# ---------------------------------------------------------------- resumen y confirmacion
@pytest.mark.ac("AC-003-09")
def test_resumen_muestra_datos_y_no_crea_nada() -> None:
    bot = Bot(Fake())
    assert hasta_resumen(bot, "Sin cera") == PASO
    t = bot.texto
    for esperado in ("Tipo 0", "Servicio 0", "lun 23/11/2026", "09:30", "$15.000", "45 min", "Sin cera"):
        assert esperado in t
    assert bot.fake.veces("confirmar") == 0
    token = f"{1:032x}"
    assert bot.botones == [f"{teclados.CB_RV_OK}{token}", teclados.CB_CANCELAR]
    assert all(len(b.encode()) <= 64 for b in bot.botones)
    assert re.search(r"[0-9a-f]{8}-[0-9a-f]{4}", t) is None and token not in t


@pytest.mark.ac("AC-003-09")
def test_cancelar_en_el_resumen_no_crea_nada_y_sube_un_nivel() -> None:
    bot = Bot(Fake())
    hasta_resumen(bot)
    assert bot.enviar(teclados.CB_CANCELAR) == OBS  # sube a observaciones
    assert bot.texto == mensajes.RV_OBSERVACIONES
    assert bot.fake.veces("confirmar") == 0
    assert "resumen" not in bot.data[FLUJO]


@pytest.mark.ac("AC-003-01")
def test_confirmar_crea_la_reserva_con_los_datos_del_resumen() -> None:
    fake = Fake()
    bot = Bot(fake)
    hasta_resumen(bot, "Sin cera")
    bot.enviar(bot.boton_con(teclados.CB_RV_OK))
    assert bot.texto.startswith("✅ Reserva confirmada")
    for esperado in ("Tipo 0", "Servicio 0", "lun 23/11/2026", "09:30", "$15.000", "45 min", "Sin cera"):
        assert esperado in bot.texto
    cmd = fake.ultimo("confirmar")[1]
    assert cmd.token == f"{1:032x}" and cmd.servicio_id == fake.servicios[0].id
    assert cmd.tipo_vehiculo_id == fake.tipos[0].id and cmd.observaciones == "Sin cera"
    assert cmd.inicio == datetime(2026, 11, 23, 9, 30, tzinfo=BOG) and cmd.inicio.utcoffset() is not None
    assert fake.ultimo("confirmar")[2].rol == Rol.CLIENTE
    assert bot.botones == [teclados.CB_RV_FIN]


@pytest.mark.ac("AC-003-02")
def test_doble_toque_reusa_el_token_y_avisa_ya_registrada() -> None:
    fake = Fake()
    bot = Bot(fake)
    hasta_resumen(bot)
    boton = bot.boton_con(teclados.CB_RV_OK)
    bot.enviar(boton)
    assert bot.texto.startswith("✅ Reserva confirmada")
    primera = fake.ultimo("confirmar")[1]
    bot.enviar(boton)  # segundo toque sobre el mismo mensaje
    assert bot.texto.startswith("⚠️ Tu reserva ya estaba registrada")
    assert "Servicio 0" in bot.texto and "09:30" in bot.texto  # mismos datos
    segunda = fake.ultimo("confirmar")[1]
    assert segunda.token == primera.token and fake.veces("confirmar") == 2
    assert fake.tokens == 1  # no se preparo un resumen nuevo


@pytest.mark.ac("AC-003-11")
def test_la_confirmacion_muestra_el_precio_guardado_por_la_reserva() -> None:
    fake = Fake()
    fake.precio_final = Decimal("18000")
    bot = Bot(fake)
    hasta_resumen(bot)
    bot.enviar(bot.boton_con(teclados.CB_RV_OK))
    assert "$18.000" in bot.texto and "$15.000" not in bot.texto


@pytest.mark.ac("AC-003-03")
def test_sin_cupo_ofrece_alternativas_del_mismo_dia_y_reinicia_desde_el_resumen() -> None:
    fake = Fake()
    bot = Bot(fake)
    hasta_resumen(bot, "Nota")
    alts = tuple(datetime(2026, 11, 23, h, 0, tzinfo=BOG).astimezone(UTC) for h in (10, 11, 14))
    fake.err["confirmar"] = SinCupo(alts)
    bot.enviar(bot.boton_con(teclados.CB_RV_OK))
    assert bot.texto == mensajes.RV_SIN_CUPO_ALTERNATIVAS
    assert bot.etiquetas == ["10:00", "11:00", "14:00", "🔁 Elegir otra hora", "❌ Cancelar"]
    assert bot.botones[:3] == [f"{teclados.CB_RV_ALT}{i}" for i in range(3)]
    del fake.err["confirmar"]
    bot.enviar(f"{teclados.CB_RV_ALT}1")
    cmd = fake.ultimo("preparar")[1]
    assert cmd.inicio == datetime(2026, 11, 23, 11, 0, tzinfo=BOG) and cmd.observaciones == "Nota"
    assert "11:00" in bot.texto and bot.texto.startswith("📋 Revisa tu reserva")
    bot.enviar(bot.boton_con(teclados.CB_RV_OK))
    assert bot.texto.startswith("✅ Reserva confirmada") and "11:00" in bot.texto


@pytest.mark.ac("AC-003-06")
def test_sin_cupo_sin_alternativas_avisa_y_deja_elegir_otra_hora() -> None:
    fake = Fake()
    bot = Bot(fake)
    hasta_resumen(bot)
    fake.err["confirmar"] = SinCupo(())
    bot.enviar(bot.boton_con(teclados.CB_RV_OK))
    assert bot.texto == mensajes.RV_SIN_CUPO_SIN_ALTERNATIVAS
    assert bot.botones == [teclados.CB_RV_OTRA, teclados.CB_CANCELAR]
    bot.enviar(teclados.CB_RV_OTRA)
    assert bot.texto.startswith("🧽 Servicio 0, lun 23/11/2026") and bot.data[FLUJO]["paso"] == "hora"


@pytest.mark.ac("AC-003-03")
def test_sin_cupo_al_preparar_tambien_ofrece_alternativas() -> None:
    fake = Fake()
    bot = Bot(fake)
    hasta_obs(bot)
    fake.err["preparar"] = SinCupo((datetime(2026, 11, 23, 10, 0, tzinfo=BOG),))
    bot.enviar(teclados.CB_RV_OMITIR)
    assert bot.texto == mensajes.RV_SIN_CUPO_ALTERNATIVAS and "10:00" in bot.etiquetas


@pytest.mark.ac("AC-003-04")
@pytest.mark.parametrize("exc", [FueraDeVentana("x"), InicioEnElPasado("x")])
def test_fuera_de_ventana_o_pasado_avisa_y_vuelve_a_elegir_fecha(exc) -> None:
    fake = Fake()
    bot = Bot(fake)
    hasta_resumen(bot)
    fake.err["confirmar"] = exc
    bot.enviar(bot.boton_con(teclados.CB_RV_OK))
    assert bot.textos[0] == errores.mensaje_de_error(exc)
    assert bot.botones[0].startswith(teclados.CB_RV_FECHA) and bot.data[FLUJO]["paso"] == "fecha"


@pytest.mark.ac("AC-003-08")
@pytest.mark.parametrize("exc", [InicioNoAlineado("x"), FueraDeHorario("x")])
def test_hora_no_valida_avisa_y_vuelve_a_elegir_hora(exc) -> None:
    fake = Fake()
    bot = Bot(fake)
    hasta_resumen(bot)
    fake.err["confirmar"] = exc
    bot.enviar(bot.boton_con(teclados.CB_RV_OK))
    assert bot.textos[0] == errores.mensaje_de_error(exc)
    assert bot.botones[0].startswith(teclados.CB_RV_HORA) and bot.data[FLUJO]["paso"] == "hora"


@pytest.mark.ac("AC-003-05")
@pytest.mark.ac("AC-003-07")
@pytest.mark.parametrize("exc", [SinTarifa("x"), ServicioInactivo("x"), TipoVehiculoInactivo("x")])
def test_par_no_reservable_avisa_y_vuelve_a_elegir_tipo(exc) -> None:
    fake = Fake()
    bot = Bot(fake)
    hasta_resumen(bot)
    fake.err["confirmar"] = exc
    bot.enviar(bot.boton_con(teclados.CB_RV_OK))
    assert bot.textos[0] == errores.mensaje_de_error(exc)
    assert bot.texto == mensajes.RV_ELEGIR_TIPO and bot.data[FLUJO]["paso"] == "tipo"


@pytest.mark.ac("AC-003-10")
def test_servicio_de_otro_lavadero_es_no_encontrado_sin_detalles() -> None:
    fake = Fake()
    bot = Bot(fake)
    hasta_resumen(bot)
    fake.err["confirmar"] = NoEncontrado("Servicio no encontrado")
    bot.enviar(bot.boton_con(teclados.CB_RV_OK))
    assert bot.textos[0] == errores.NO_ENCONTRADO and bot.texto == mensajes.RV_ELEGIR_TIPO


def test_solicitud_invalida_reinicia_con_mensaje() -> None:
    fake = Fake()
    bot = Bot(fake)
    hasta_resumen(bot)
    fake.err["confirmar"] = SolicitudInvalida("x")
    bot.enviar(bot.boton_con(teclados.CB_RV_OK))
    assert bot.textos[0] == mensajes.RV_SOLICITUD_INVALIDA and bot.texto == mensajes.RV_ELEGIR_TIPO


def test_error_de_guardado_permite_reintentar_con_el_mismo_token() -> None:
    fake = Fake()
    bot = Bot(fake)
    hasta_resumen(bot)
    boton = bot.boton_con(teclados.CB_RV_OK)
    for exc in (ErrorGuardado("x"), RuntimeError("bd caida")):
        fake.err["confirmar"] = exc
        assert bot.enviar(boton) == PASO
        assert bot.texto == mensajes.RV_ERROR_GUARDADO and bot.botones[0] == boton
        assert "Traceback" not in bot.texto and "bd caida" not in bot.texto
    del fake.err["confirmar"]
    bot.enviar(boton)
    assert bot.texto.startswith("✅ Reserva confirmada") and fake.tokens == 1


# ---------------------------------------------------------------- rol (DEC-037) y sesion
@pytest.mark.ac("AC-003-12")
@pytest.mark.parametrize("rol", [Rol.EMPLEADO, Rol.ADMINISTRADOR])
def test_solo_el_cliente_reserva(rol) -> None:
    fake = Fake()
    fake.rol = rol
    bot = Bot(fake)
    assert hasta_tipo(bot) == ConversationHandler.END
    assert bot.texto == errores.NO_AUTORIZADO
    assert fake.veces("exigir") == 1 and fake.ultimo("exigir")[1] == (Rol.CLIENTE,)
    assert fake.veces("tipos_activos") == 0 and fake.veces("confirmar") == 0


@pytest.mark.ac("AC-003-12")
def test_rol_se_revalida_al_confirmar() -> None:
    fake = Fake()
    bot = Bot(fake)
    hasta_resumen(bot)
    fake.rol = Rol.EMPLEADO  # p. ej. el administrador cambio el rol con /demo_rol a mitad del flujo
    bot.enviar(bot.boton_con(teclados.CB_RV_OK))
    assert bot.texto == errores.NO_AUTORIZADO and fake.veces("confirmar") == 0


@pytest.mark.parametrize(
    "boton",
    [
        f"{teclados.CB_RV_OK}{'a' * 32}",
        f"{teclados.CB_RV_SERV}{uuid4()}",
        f"{teclados.CB_RV_FECHA}2026-11-23",
        f"{teclados.CB_RV_HORA}0930",
        teclados.CB_RV_OMITIR,
        f"{teclados.CB_RV_ALT}0",
        f"{teclados.CB_RV_TIPO}{uuid4()}",
        f"{teclados.CB_RV_TIPO_PAG}1",
    ],
)
def test_sesion_perdida_avisa_y_vuelve_al_menu_del_cliente(boton) -> None:
    fake = Fake()
    bot = Bot(fake, data={})  # user_data vacio (reinicio del bot)
    assert bot.enviar(boton) == ConversationHandler.END
    assert bot.textos[0] == mensajes.RV_SESION_EXPIRADA
    assert bot.texto == mensajes.MENU_PRINCIPAL and teclados.CB_RV_MENU in bot.botones
    assert fake.veces("confirmar") == 0 and fake.veces("preparar") == 0


def test_token_viejo_no_confirma() -> None:
    fake = Fake()
    bot = Bot(fake)
    hasta_resumen(bot)
    bot.enviar(f"{teclados.CB_RV_OK}{'b' * 32}")
    assert bot.textos[0] == mensajes.RV_SESION_EXPIRADA and fake.veces("confirmar") == 0


# ---------------------------------------------------------------- cancelar sube un nivel
def test_cancelar_sube_un_nivel_en_cada_paso() -> None:
    bot = Bot(Fake())
    hasta_hora(bot)
    esperado = [
        ("hora", lambda: bot.botones[0].startswith(teclados.CB_RV_FECHA)),
        ("fecha", lambda: bot.texto.startswith("🚗 Vehículo: Tipo 0\n🧽 ¿Qué servicio")),
        ("srv", lambda: bot.texto == mensajes.RV_ELEGIR_TIPO),
    ]
    for paso, comprobar in esperado:
        assert bot.data[FLUJO]["paso"] == paso
        assert bot.enviar(teclados.CB_CANCELAR) == PASO
        assert comprobar()
    # primer nivel: sale al menu del cliente sin crear nada
    assert bot.enviar(teclados.CB_CANCELAR) == ConversationHandler.END
    assert bot.textos[0] == mensajes.RV_CANCELADO and bot.texto == mensajes.MENU_PRINCIPAL
    assert FLUJO not in bot.data and bot.fake.veces("confirmar") == 0


def test_cancelar_en_observaciones_vuelve_a_las_horas() -> None:
    bot = Bot(Fake())
    hasta_obs(bot)
    assert bot.enviar(teclados.CB_CANCELAR) == PASO
    assert bot.botones[0].startswith(teclados.CB_RV_HORA)
    assert "inicio" not in bot.data[FLUJO]


def test_comando_cancelar_hace_lo_mismo_y_sin_estado_va_al_menu() -> None:
    bot = Bot(Fake())
    hasta_servicio(bot)
    bot.enviar(texto="/cancelar")
    assert bot.texto == mensajes.RV_ELEGIR_TIPO
    sin_estado = Bot(Fake(), data={})
    sin_estado.enviar(teclados.CB_CANCELAR)
    assert sin_estado.texto == mensajes.MENU_PRINCIPAL


def test_cancelar_despues_de_confirmar_vuelve_al_menu() -> None:
    bot = Bot(Fake())
    hasta_resumen(bot)
    bot.enviar(bot.boton_con(teclados.CB_RV_OK))
    assert bot.enviar(teclados.CB_RV_FIN) == ConversationHandler.END
    assert bot.texto == mensajes.MENU_PRINCIPAL and FLUJO not in bot.data


# ---------------------------------------------------------------- texto y codificacion
def test_textos_en_utf8_sin_caracteres_rotos_y_dentro_de_limites() -> None:
    bot = Bot(Fake())
    hasta_resumen(bot, "a" * 300)
    todo = [bot.texto, mensajes.RV_SESION_EXPIRADA, mensajes.RV_OBSERVACIONES, mensajes.RV_SIN_CUPO_ALTERNATIVAS]
    for t in todo:
        assert "�" not in t and "Ã" not in t and "â€" not in t and len(t) <= 4096
    assert "sesión expiró" in mensajes.RV_SESION_EXPIRADA
    flechas = teclados.rv_lista([("a", "x")], 1, "rv:tp:", 1, True, True)
    assert [b.text for b in flechas.inline_keyboard[1]] == ["◀️ Anterior", "Siguiente ▶️"]
    for p in ("handlers/reservas.py", "mensajes.py", "teclados.py"):
        base = pathlib.Path(__file__).parents[2] / "src" / "interfaces" / "telegram" / p
        contenido = base.read_bytes().decode("utf-8")  # falla si no es UTF-8 valido
        assert "�" not in contenido and "Ã" not in contenido and "â€" not in contenido


def test_errores_de_reservas_tienen_mensaje_claro_sin_ids() -> None:
    for exc in (
        SinCupo(()), InicioEnElPasado("x"), FueraDeVentana("x"), InicioNoAlineado("x"), FueraDeHorario("x"),
        ServicioInactivo("x"), TipoVehiculoInactivo("x"), SinTarifa("x"), ObservacionesInvalidas("x"),
        SolicitudInvalida("x"),
    ):
        m = errores.mensaje_de_error(exc)
        assert m != mensajes.SERVICIO_NO_DISPONIBLE and "Traceback" not in m
