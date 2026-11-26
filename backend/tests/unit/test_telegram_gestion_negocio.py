"""Gestion de reservas por el negocio (SPEC-008) desde la agenda, con Update simulado y casos de uso falsos."""
from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import pytest

from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.handlers.agenda import MOD, crear_handlers_agenda
from src.interfaces.telegram.handlers.navegacion import crear_handlers_navegacion
from src.modules.configuracion.application import (
    ConfiguracionDto,
    DiaHorarioDto,
    HorarioDto,
    ReglasDto,
    TramoDto,
)
from src.modules.identidad_acceso.application import EstadoInicio, IdentidadApi, ResultadoInicio
from src.modules.reservas.application import (
    AgendaDto,
    DetalleAgendaDto,
    ErrorGuardado,
    EstadoReserva,
    FranjasLibresDto,
    FueraDeHorario,
    InicioEnElPasado,
    ReservaDto,
    ReservaNoActiva,
    ReservaNoModificable,
    ReservasApi,
    ResultadoCancelacionDto,
    ResultadoModificacionDto,
    ResumenModificacionDto,
    SinCambios,
    SinCupo,
)
from src.shared.clock import RelojFalso
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado, NoEncontrado
from src.shared.paginacion import Pagina
from tests.helpers_telegram import Bot as BotBase

LAV = uuid4()
ZONA = "America/Bogota"
BOG = ZoneInfo(ZONA)
AHORA = datetime(2026, 11, 23, 9, 0, tzinfo=BOG)  # lunes
HOY = AHORA.date()
CONF, ATEN = EstadoReserva.CONFIRMADA.value, EstadoReserva.EN_ATENCION.value
FIN, CANC = EstadoReserva.FINALIZADA.value, EstadoReserva.CANCELADA.value


class Fake:
    def __init__(self) -> None:
        self.rol = Rol.ADMINISTRADOR
        self.rid = uuid4()
        self.estado = CONF
        self.inicio = datetime(2026, 11, 23, 9, 30, tzinfo=BOG)  # a 30 min: el administrador si puede (AC-008-07)
        self.err: dict[str, Exception] = {}
        self.err_una_vez: dict[str, Exception] = {}
        self.llamadas: list[tuple] = []
        self.historial: list[tuple[str, str]] = []
        self.libres = [time(10, 0), time(10, 30), time(11, 0)]
        tramo = (TramoDto(time(8, 0), time(18, 0)),)
        self.horario = HorarioDto(LAV, ZONA, tuple(DiaHorarioDto(d, tramo) for d in range(6)))  # domingo cerrado

    def veces(self, nombre: str) -> int:
        return sum(1 for ll in self.llamadas if ll[0] == nombre)

    def _falla(self, clave: str) -> None:
        if clave in self.err_una_vez:
            raise self.err_una_vez.pop(clave)
        if clave in self.err:
            raise self.err[clave]

    def dto(self) -> ReservaDto:
        return ReservaDto(
            self.rid, LAV, uuid4(), "Lavado completo", uuid4(), "Auto", self.inicio,
            self.inicio + timedelta(minutes=60), ZONA, Decimal("15000"), 60, self.estado, None,
        )

    def _admin(self, ctx: Contexto, rid: UUID) -> None:
        if ctx.rol is not Rol.ADMINISTRADOR:
            raise NoAutorizado("no")
        if rid != self.rid:
            raise NoEncontrado("x")

    def apis(self):  # type: ignore[no-untyped-def]
        def resolver(tid, lav):
            return Contexto(uuid4(), lav, self.rol)

        def iniciar(cmd):
            return ResultadoInicio(EstadoInicio.RECONOCIDO, LAV, uuid4(), "Ana", self.rol)

        def exigir(ctx, *roles):
            self.llamadas.append(("exigir", roles))
            if ctx.rol not in roles:
                raise NoAutorizado("no")

        def ver(ctx, rid):
            self.llamadas.append(("ver", rid))
            self._falla("ver")
            if ctx.rol not in (Rol.EMPLEADO, Rol.ADMINISTRADOR):
                raise NoAutorizado("no")
            if rid != self.rid:
                raise NoEncontrado("x")
            if self.estado == CANC:
                raise ReservaNoActiva("cancelada")
            emp, adm = ctx.rol is Rol.EMPLEADO, ctx.rol is Rol.ADMINISTRADOR
            return DetalleAgendaDto(
                self.dto(), "Carla Pérez", emp and self.estado == CONF, emp and self.estado == ATEN,
                adm and self.estado == CONF,
            )

        def franjas(cmd, ctx):
            self.llamadas.append(("franjas", cmd))
            self._falla("franjas")
            self._admin(ctx, cmd.reserva_id)
            inicios = tuple(datetime.combine(cmd.fecha, h, tzinfo=BOG).astimezone(UTC) for h in self.libres)
            return FranjasLibresDto(cmd.fecha, ZONA, "Lavado completo", "Auto", 60, Decimal("15000"), inicios)

        def preparar_mod(cmd, ctx):
            self.llamadas.append(("preparar_mod", cmd))
            self._falla("preparar_mod")
            self._admin(ctx, cmd.reserva_id)
            if cmd.nuevo_inicio == self.inicio:
                raise SinCambios("igual")
            return ResumenModificacionDto(self.dto(), cmd.nuevo_inicio, cmd.nuevo_inicio + timedelta(minutes=60))

        def confirmar_mod(cmd, ctx):
            self.llamadas.append(("confirmar_mod", cmd))
            self._falla("confirmar_mod")
            self._admin(ctx, cmd.reserva_id)
            if cmd.nuevo_inicio == self.inicio:
                return ResultadoModificacionDto(self.dto(), True)
            if self.estado != CONF:
                raise ReservaNoModificable(self.estado)
            self.inicio = cmd.nuevo_inicio
            self.historial.append((CONF, CONF))
            return ResultadoModificacionDto(self.dto(), False)

        def preparar_cx(rid, ctx):
            self.llamadas.append(("preparar_cx", rid))
            self._falla("preparar_cx")
            self._admin(ctx, rid)
            if self.estado != CONF:
                raise ReservaNoModificable(self.estado)
            return self.dto()

        def confirmar_cx(rid, ctx):
            self.llamadas.append(("confirmar_cx", rid))
            self._falla("confirmar_cx")
            self._admin(ctx, rid)
            if self.estado == CANC:
                return ResultadoCancelacionDto(self.dto(), True)
            if self.estado != CONF:
                raise ReservaNoModificable(self.estado)
            self.estado = CANC
            self.historial.append((CONF, CANC))
            return ResultadoCancelacionDto(self.dto(), False)

        ident = IdentidadApi(iniciar, None, resolver, lambda t: t, SimpleNamespace(exigir=exigir))  # type: ignore[arg-type]
        cfg = SimpleNamespace(
            lectura=SimpleNamespace(
                consultar=lambda lav: ConfiguracionDto(
                    LAV, "Lavadero", ZONA, ReglasDto(LAV, 2, 30, 2, 24, 1), self.horario
                )
            )
        )
        def agenda(ctx, fecha=None, pagina=0, tamano=8):
            self.llamadas.append(("agenda", fecha))
            return AgendaDto(fecha or HOY, ZONA, Pagina((), 0, 1, 0))

        res = ReservasApi(  # type: ignore[arg-type]
            *([None] * 10), consultar_agenda=agenda, obtener_reserva_de_agenda=ver,
            consultar_franjas_para_modificar_negocio=franjas, preparar_modificacion_negocio=preparar_mod,
            confirmar_modificacion_negocio=confirmar_mod, preparar_cancelacion_negocio=preparar_cx,
            confirmar_cancelacion_negocio=confirmar_cx,
        )
        return ident, cfg, res


class Bot(BotBase):
    def __init__(self, fake: Fake) -> None:
        ident, cfg, res = fake.apis()
        super().__init__(
            [*crear_handlers_agenda(ident, res, cfg, RelojFalso(AHORA)), *crear_handlers_navegacion(ident)],
            data={"lavadero_activo": str(LAV), "ag_lista": f"ag:d:{HOY.isoformat()}:0"},
        )
        self.fake = fake

    def alerta(self) -> str | None:
        args = self.query.answer.call_args
        return args.args[0] if args and args.args else None

    def detalle(self) -> None:
        self.toca(f"{teclados.CB_AG_VER}{self.fake.rid}")

    def hasta_horas(self, dia: date = HOY + timedelta(days=1)) -> None:
        self.detalle()
        self.toca(f"{teclados.CB_AG_MOD}{self.fake.rid}")
        self.toca(f"{teclados.CB_AG_MFECHA}{dia.isoformat()}")

    def hasta_resumen(self, hhmm: str = "1030", dia: date = HOY + timedelta(days=1)) -> None:
        self.hasta_horas(dia)
        self.toca(f"{teclados.CB_AG_HORA}{hhmm}")


MANANA = HOY + timedelta(days=1)


def mok(f: Fake, h: int, m: int = 0, dia: date = MANANA) -> str:
    return teclados.ag_mok_callback(str(f.rid), datetime.combine(dia, time(h, m), tzinfo=BOG))


# ---------------------------------------------------------------- botones del detalle (AC-008-18, AC-008-15)
@pytest.mark.ac("AC-008-18")
def test_el_detalle_confirmada_del_administrador_ofrece_modificar_y_cancelar() -> None:
    f = Fake()
    bot = Bot(f)
    bot.detalle()
    assert "Cliente: Carla Pérez" in bot.texto
    assert bot.etiquetas == ["📆 Modificar fecha", "🚫 Cancelar esta reserva", "◀️ Volver a la agenda", "❌ Cancelar"]
    assert bot.botones[:2] == [f"ag:mod:{f.rid}", f"ag:cx:{f.rid}"]
    assert len(f"ag:mod:{f.rid}".encode()) == 43 and len(f"ag:cx:{f.rid}".encode()) == 42
    assert len(f"ag:cok:{f.rid}".encode()) == 43 and len(mok(f, 10).encode()) <= 64
    bot.verificar_pantallas()


@pytest.mark.ac("AC-008-18")
@pytest.mark.parametrize("estado", [ATEN, FIN])
def test_sin_botones_de_gestion_fuera_de_confirmada(estado: str) -> None:
    f = Fake()
    f.estado = estado
    bot = Bot(f)
    bot.detalle()
    assert not [b for b in bot.botones if b.startswith(("ag:mod:", "ag:cx:"))]


@pytest.mark.ac("AC-008-15")
def test_el_empleado_no_ve_los_botones_de_gestion() -> None:
    f = Fake()
    f.rol = Rol.EMPLEADO
    bot = Bot(f)
    bot.detalle()
    assert not [b for b in bot.botones if b.startswith(("ag:mod:", "ag:cx:"))]
    assert f"ag:ini:{f.rid}" in bot.botones


# ---------------------------------------------------------------- cancelar (AC-008-01, AC-008-12, AC-008-14)
@pytest.mark.ac("AC-008-01")
@pytest.mark.ac("AC-008-14")
def test_cancelar_muestra_resumen_con_el_cliente_y_cancela_al_confirmar() -> None:
    f = Fake()
    bot = Bot(f)
    bot.detalle()
    bot.toca(f"ag:cx:{f.rid}")
    assert "Vas a cancelar la reserva de Carla Pérez" in bot.texto and "23/11/2026 09:30" in bot.texto
    assert "$15.000" in bot.texto
    assert bot.botones == [f"ag:cok:{f.rid}", teclados.CB_CANCELAR]
    assert f.estado == CONF and f.veces("confirmar_cx") == 0  # nada cambia hasta confirmar
    bot.verificar_pantallas()
    bot.toca(f"ag:cok:{f.rid}")
    assert bot.texto.startswith(mensajes.AG_CX_HECHA)
    assert f.estado == CANC and f.historial == [(CONF, CANC)]
    assert bot.botones == [f"ag:d:{HOY.isoformat()}:0"]  # Volver a la agenda


@pytest.mark.ac("AC-008-12")
def test_doble_toque_en_cancelar_responde_ya_estaba_cancelada_sin_historial_extra() -> None:
    f = Fake()
    bot = Bot(f)
    bot.detalle()
    bot.toca(f"ag:cx:{f.rid}")
    bot.toca(f"ag:cok:{f.rid}")
    bot.toca(f"ag:cok:{f.rid}")
    assert bot.texto.startswith(mensajes.AG_CX_YA)
    assert f.historial == [(CONF, CANC)]


@pytest.mark.ac("AC-008-14")
def test_cancelar_navegacion_en_el_resumen_de_cancelacion_vuelve_al_detalle_sin_cambios() -> None:
    f = Fake()
    bot = Bot(f)
    bot.detalle()
    bot.toca(f"ag:cx:{f.rid}")
    bot.toca(teclados.CB_CANCELAR)
    assert bot.textos[0] == mensajes.CANCELADO_SIN_CAMBIOS
    assert "Cliente: Carla Pérez" in bot.texto and f"ag:mod:{f.rid}" in bot.botones  # de nuevo el detalle
    assert f.estado == CONF and f.veces("confirmar_cx") == 0


# ---------------------------------------------------------------- modificar (AC-008-02, AC-008-07, AC-008-14)
@pytest.mark.ac("AC-008-07")
def test_las_fechas_del_administrador_empiezan_hoy_y_pasan_los_30_dias() -> None:
    f = Fake()
    bot = Bot(f)
    bot.detalle()
    bot.toca(f"ag:mod:{f.rid}")
    assert "Cliente: Carla Pérez" in bot.texto and "Reserva actual: 23/11/2026 09:30" in bot.texto
    assert bot.botones[0] == f"ag:md:{HOY.isoformat()}"  # hoy (sin el minimo de 2 h)
    assert "ag:mdp:1" in bot.botones
    fechas: list[str] = []
    pagina = 0
    while True:
        fechas += [b.removeprefix("ag:md:") for b in bot.botones if b.startswith("ag:md:")]
        siguiente = f"ag:mdp:{pagina + 1}"
        if siguiente not in bot.botones:
            break
        bot.toca(siguiente)
        pagina += 1
    dias = [date.fromisoformat(x) for x in fechas]
    assert max(dias) > HOY + timedelta(days=30)  # sin el maximo de 30 dias (DEC-019)
    assert all(d.weekday() != 6 for d in dias)  # solo dias con atencion
    assert max(dias) < HOY + timedelta(days=mensajes.AG_DIAS_MODIFICAR)
    bot.verificar_pantallas()


@pytest.mark.ac("AC-008-02")
@pytest.mark.ac("AC-008-14")
def test_modificar_muestra_antes_y_despues_y_mueve_al_confirmar() -> None:
    f = Fake()
    bot = Bot(f)
    bot.hasta_horas()
    assert [e for e in bot.etiquetas if e in ("10:00", "10:30", "11:00")] == ["10:00", "10:30", "11:00"]
    bot.toca("ag:h:1030")
    assert "Vas a mover la reserva de Carla Pérez" in bot.texto
    assert "Antes: 23/11/2026 09:30" in bot.texto and "Después: 24/11/2026 10:30" in bot.texto
    assert bot.botones == [mok(f, 10, 30), teclados.CB_CANCELAR]
    assert f.veces("confirmar_mod") == 0  # nada cambia hasta confirmar (BR-08)
    bot.verificar_pantallas()
    bot.toca(mok(f, 10, 30))
    assert bot.texto.startswith(mensajes.AG_MOD_HECHA) and "Inicio: 24/11/2026 10:30" in bot.texto
    cmd = [ll for ll in f.llamadas if ll[0] == "confirmar_mod"][-1][1]
    assert cmd.reserva_id == f.rid and cmd.nuevo_inicio == datetime(2026, 11, 24, 10, 30, tzinfo=BOG)
    assert f.historial == [(CONF, CONF)]


@pytest.mark.ac("AC-008-12")
def test_doble_toque_en_confirmar_modificacion_responde_ya_estaba_modificada() -> None:
    f = Fake()
    bot = Bot(f)
    bot.hasta_resumen()
    bot.toca(mok(f, 10, 30))
    bot.toca(mok(f, 10, 30))
    assert bot.texto.startswith(mensajes.AG_MOD_YA)
    assert f.historial == [(CONF, CONF)] and f.veces("confirmar_mod") == 2


@pytest.mark.ac("AC-008-14")
def test_un_resumen_viejo_nunca_ejecuta_otra_hora() -> None:
    f = Fake()
    bot = Bot(f)
    bot.hasta_resumen("1030")
    viejo = mok(f, 10, 30)
    bot.toca("ag:h:1100")  # el administrador eligio otra hora: el resumen vigente es el de las 11:00
    bot.toca(viejo)
    assert bot.alerta() == mensajes.AG_NO_VIGENTE and f.veces("confirmar_mod") == 0
    bot.toca(mok(f, 10, 0))  # una hora que nunca se mostro
    assert bot.alerta() == mensajes.AG_NO_VIGENTE and f.veces("confirmar_mod") == 0


@pytest.mark.ac("AC-008-14")
@pytest.mark.parametrize("paso", ["fechas", "horas", "resumen"])
def test_cancelar_en_cualquier_paso_de_modificar_vuelve_al_detalle_sin_cambios(paso: str) -> None:
    f = Fake()
    bot = Bot(f)
    if paso == "fechas":
        bot.detalle()
        bot.toca(f"ag:mod:{f.rid}")
    elif paso == "horas":
        bot.hasta_horas()
    else:
        bot.hasta_resumen()
    bot.toca(teclados.CB_CANCELAR)
    assert bot.textos[0] == mensajes.CANCELADO_SIN_CAMBIOS
    assert "Cliente: Carla Pérez" in bot.texto and f"ag:mod:{f.rid}" in bot.botones
    assert MOD not in bot.data and f.veces("confirmar_mod") == 0
    bot.toca(mok(f, 10, 30))  # el resumen abortado ya no esta vigente
    assert bot.alerta() == mensajes.AG_NO_VIGENTE and f.veces("confirmar_mod") == 0


# ---------------------------------------------------------------- errores (AC-008-04, 06, 09, 03, 05, 16)
@pytest.mark.ac("AC-008-04")
def test_sin_cupo_ofrece_alternativas_del_mismo_dia_y_conserva_la_original() -> None:
    f = Fake()
    alts = (datetime(2026, 11, 24, 11, 0, tzinfo=BOG), datetime(2026, 11, 24, 12, 0, tzinfo=BOG))
    f.err_una_vez["preparar_mod"] = SinCupo(alts, "Franja no disponible")
    bot = Bot(f)
    bot.hasta_resumen()
    assert bot.texto == mensajes.RV_SIN_CUPO_ALTERNATIVAS
    assert bot.etiquetas == ["11:00", "12:00", "🔁 Elegir otra hora", "❌ Cancelar"]
    assert f.inicio == datetime(2026, 11, 23, 9, 30, tzinfo=BOG) and not f.historial
    bot.toca("ag:a:1")
    assert "Después: 24/11/2026 12:00" in bot.texto and bot.botones[0] == mok(f, 12)
    bot.toca("ag:a:9")  # indice inexistente
    assert bot.alerta() == mensajes.AG_NO_VIGENTE


@pytest.mark.ac("AC-008-04")
def test_sin_cupo_al_confirmar_sin_alternativas() -> None:
    f = Fake()
    bot = Bot(f)
    bot.hasta_resumen()
    f.err_una_vez["confirmar_mod"] = SinCupo((), "Franja no disponible")
    bot.toca(mok(f, 10, 30))
    assert bot.texto == mensajes.RV_SIN_CUPO_SIN_ALTERNATIVAS
    assert bot.botones == ["ag:hp:0", teclados.CB_CANCELAR] and not f.historial


@pytest.mark.ac("AC-008-06")
def test_fecha_pasada_se_rechaza_y_vuelve_a_las_fechas() -> None:
    f = Fake()
    f.err_una_vez["preparar_mod"] = InicioEnElPasado("pasado")
    bot = Bot(f)
    bot.hasta_resumen()
    assert bot.textos[0] == mensajes.RV_EN_EL_PASADO
    assert bot.botones[0].startswith("ag:md:") and not f.historial


@pytest.mark.ac("AC-008-09")
def test_franja_que_cruza_el_cierre_se_rechaza_y_vuelve_a_las_horas() -> None:
    f = Fake()
    f.err_una_vez["preparar_mod"] = FueraDeHorario("cierre")
    bot = Bot(f)
    bot.hasta_resumen()
    assert bot.textos[0] == mensajes.RV_FUERA_DE_HORARIO
    assert "ag:h:1000" in bot.botones and not f.historial


@pytest.mark.ac("AC-008-03")
def test_si_paso_a_en_atencion_antes_de_confirmar_se_impide_y_se_muestra_el_detalle() -> None:
    f = Fake()
    bot = Bot(f)
    bot.hasta_resumen()
    f.estado = ATEN
    bot.toca(mok(f, 10, 30))
    assert bot.textos[0] == mensajes.RESERVA_NO_MODIFICABLE
    assert "Estado: 🟡 En atención" in bot.texto and not [b for b in bot.botones if b.startswith("ag:mod:")]
    assert f.inicio == datetime(2026, 11, 23, 9, 30, tzinfo=BOG) and MOD not in bot.data


@pytest.mark.ac("AC-008-03")
@pytest.mark.ac("AC-008-05")
@pytest.mark.parametrize("estado", [ATEN, FIN])
def test_botones_viejos_sobre_una_reserva_no_confirmada_no_cambian_nada(estado: str) -> None:
    f = Fake()
    f.estado = estado
    bot = Bot(f)
    bot.toca(f"ag:mod:{f.rid}")
    assert bot.textos[0] == mensajes.RESERVA_NO_MODIFICABLE and f.veces("franjas") == 0
    bot.toca(f"ag:cx:{f.rid}")
    assert bot.texto == mensajes.RESERVA_NO_MODIFICABLE
    bot.toca(f"ag:cok:{f.rid}")
    assert bot.texto == mensajes.RESERVA_NO_MODIFICABLE
    assert f.estado == estado and not f.historial


@pytest.mark.ac("AC-008-05")
def test_cancelada_preparar_dice_que_no_es_modificable_y_confirmar_dice_ya_estaba() -> None:
    f = Fake()
    f.estado = CANC
    bot = Bot(f)
    bot.toca(f"ag:cx:{f.rid}")
    assert bot.texto == mensajes.RESERVA_NO_MODIFICABLE  # P08-07
    bot.toca(f"ag:cok:{f.rid}")
    assert bot.texto.startswith(mensajes.AG_CX_YA) and not f.historial
    bot.toca(f"ag:mod:{f.rid}")
    assert bot.textos[0] == mensajes.RESERVA_NO_ACTIVA


@pytest.mark.ac("AC-008-16")
def test_fallo_tecnico_al_modificar_ofrece_reintentar_y_la_reserva_queda_intacta() -> None:
    f = Fake()
    bot = Bot(f)
    bot.hasta_resumen()
    f.err_una_vez["confirmar_mod"] = ErrorGuardado("bd")
    bot.toca(mok(f, 10, 30))
    assert bot.texto == mensajes.AG_MOD_ERROR_GUARDADO
    assert bot.botones == [mok(f, 10, 30), teclados.CB_CANCELAR] and bot.etiquetas[0] == "🔁 Reintentar"
    assert f.inicio == datetime(2026, 11, 23, 9, 30, tzinfo=BOG) and not f.historial
    bot.toca(mok(f, 10, 30))  # Reintentar
    assert bot.texto.startswith(mensajes.AG_MOD_HECHA) and f.historial == [(CONF, CONF)]


@pytest.mark.ac("AC-008-16")
def test_fallo_tecnico_al_cancelar_ofrece_reintentar() -> None:
    f = Fake()
    bot = Bot(f)
    bot.detalle()
    bot.toca(f"ag:cx:{f.rid}")
    f.err_una_vez["confirmar_cx"] = RuntimeError("bd caida")
    bot.toca(f"ag:cok:{f.rid}")
    assert bot.texto == mensajes.AG_CX_ERROR_GUARDADO and bot.botones[0] == f"ag:cok:{f.rid}"
    assert f.estado == CONF
    bot.toca(f"ag:cok:{f.rid}")
    assert bot.texto.startswith(mensajes.AG_CX_HECHA) and f.estado == CANC


@pytest.mark.ac("AC-008-16")
def test_fallo_tecnico_al_abrir_modificar_ofrece_reintentar() -> None:
    f = Fake()
    f.err_una_vez["ver"] = ErrorGuardado("bd")
    bot = Bot(f)
    bot.toca(f"ag:mod:{f.rid}")
    assert bot.texto == mensajes.AG_ERROR_GUARDADO and bot.botones[0] == f"ag:mod:{f.rid}"
    bot.toca(f"ag:mod:{f.rid}")
    assert bot.botones[0].startswith("ag:md:")


# ---------------------------------------------------------------- permisos y aislamiento (AC-008-10, AC-008-13)
@pytest.mark.ac("AC-008-10")
@pytest.mark.parametrize("rol", [Rol.EMPLEADO, Rol.CLIENTE])
def test_cliente_o_empleado_con_callbacks_conocidos_son_denegados(rol: Rol) -> None:
    f = Fake()
    f.rol = rol
    bot = Bot(f)
    for cb in (f"ag:mod:{f.rid}", f"ag:cx:{f.rid}", f"ag:cok:{f.rid}"):
        bot.toca(cb)
        assert bot.texto == errores.NO_AUTORIZADO, cb
    assert f.estado == CONF and not f.historial
    assert f.veces("confirmar_mod") == 0


@pytest.mark.ac("AC-008-13")
def test_id_de_otro_lavadero_o_inexistente_da_la_misma_respuesta() -> None:
    f = Fake()
    bot = Bot(f)
    respuestas = []
    for rid in (uuid4(), UUID("00000000-0000-4000-8000-000000000001")):
        for cb in (f"ag:mod:{rid}", f"ag:cx:{rid}", f"ag:cok:{rid}"):
            bot.toca(cb)
            respuestas.append(bot.textos[0])
    assert set(respuestas) == {errores.NO_ENCONTRADO}
    assert f.estado == CONF and not f.historial


@pytest.mark.ac("AC-008-18")
@pytest.mark.parametrize(
    "cb", ["ag:mdp:1", "ag:md:2026-11-24", "ag:hp:0", "ag:h:1030", "ag:a:0", "ag:mok:{rid}:202611241030"]
)
def test_pasos_sin_estado_responden_con_aviso_y_no_llaman_al_backend(cb: str) -> None:
    f = Fake()
    bot = Bot(f)
    bot.toca(cb.format(rid=f.rid))
    assert bot.alerta() == mensajes.AG_NO_VIGENTE
    assert not bot.textos and len(f.llamadas) == 0


@pytest.mark.ac("AC-008-07")
def test_sin_configuracion_se_ofrecen_los_dias_sin_filtrar() -> None:
    f = Fake()
    ident, _, res = f.apis()
    bot = BotBase(
        [*crear_handlers_agenda(ident, res, None, RelojFalso(AHORA)), *crear_handlers_navegacion(ident)],
        data={"lavadero_activo": str(LAV)},
    )
    bot.toca(f"ag:mod:{f.rid}")
    assert bot.botones[0] == f"ag:md:{HOY.isoformat()}"


@pytest.mark.ac("AC-008-09")
def test_misma_hora_que_la_actual_pide_elegir_otra() -> None:
    f = Fake()
    bot = Bot(f)
    bot.hasta_horas(HOY)
    bot.toca("ag:h:0930")
    assert bot.textos[0] == mensajes.SIN_CAMBIOS and "ag:h:1000" in bot.botones
