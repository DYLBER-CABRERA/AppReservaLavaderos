"""Ver disponibilidad (SPEC-002) con Update simulado y casos de uso falsos."""
from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import pytest

from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.handlers.disponibilidad import crear_handlers_disponibilidad
from src.interfaces.telegram.handlers.navegacion import crear_handlers_navegacion
from src.modules.catalogo.application import ServicioDto
from src.modules.configuracion.application import (
    ConfiguracionDto,
    DiaHorarioDto,
    HorarioDto,
    ReglasDto,
    TramoDto,
)
from src.modules.identidad_acceso.application import EstadoInicio, IdentidadApi, ResultadoInicio
from src.modules.reservas.application import (
    DisponibilidadDto,
    ErrorGuardado,
    FechasConCupoDto,
    FueraDeHorario,
    FueraDeVentana,
    ReservasApi,
    ServicioInactivo,
)
from src.shared.clock import RelojFalso
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado, NoEncontrado
from tests.helpers_telegram import Bot as BotBase

LAV = uuid4()
OTRO_LAV = uuid4()
ZONA = "America/Bogota"
BOG = ZoneInfo(ZONA)
AHORA = datetime(2026, 11, 21, 10, 0, tzinfo=BOG)  # sabado
LUNES = date(2026, 11, 23)


class Fake:
    def __init__(self, n_servicios: int = 2) -> None:
        self.rol = Rol.CLIENTE
        self.servicios = [
            ServicioDto(uuid4(), LAV, f"Lavado {i:02d}", None, 60 + 15 * i, True) for i in range(n_servicios)
        ]
        self.inactivo = ServicioDto(uuid4(), LAV, "Encerado", None, 30, False)
        self.ajeno = ServicioDto(uuid4(), OTRO_LAV, "De otro lavadero", None, 30, True)
        self.libres: dict[date, list[time]] = {LUNES: [time(8, 0), time(10, 0), time(10, 30), time(11, 0)]}
        self.con_cupo: tuple[date, ...] = ()
        self.err: dict[str, Exception] = {}
        self.llamadas: list[tuple] = []
        tramo = (TramoDto(time(8, 0), time(18, 0)),)
        self.horario = HorarioDto(LAV, ZONA, tuple(DiaHorarioDto(d, tramo) for d in range(6)))  # domingo cerrado

    def veces(self, nombre: str) -> int:
        return sum(1 for ll in self.llamadas if ll[0] == nombre)

    def _falla(self, clave: str) -> None:
        if clave in self.err:
            raise self.err.pop(clave)

    def _servicio(self, ctx: Contexto, sid: UUID) -> ServicioDto:
        if ctx.rol is not Rol.CLIENTE:
            raise NoAutorizado("no")
        s = next((x for x in [*self.servicios, self.inactivo] if x.id == sid), None)
        if s is None:  # inexistente o de otro lavadero
            raise NoEncontrado("x")
        if not s.activo:
            raise ServicioInactivo("inactivo")
        return s

    def apis(self):  # type: ignore[no-untyped-def]
        def resolver(tid, lav):
            return Contexto(uuid4(), lav, self.rol)

        def iniciar(cmd):
            return ResultadoInicio(EstadoInicio.RECONOCIDO, LAV, uuid4(), "Ana", self.rol)

        def exigir(ctx, *roles):
            self.llamadas.append(("exigir", roles))
            if ctx.rol not in roles:
                raise NoAutorizado("no")

        def activos(lav):
            self.llamadas.append(("activos", lav))
            self._falla("activos")
            return [s for s in self.servicios if s.lavadero_id == lav]

        def servicio(lav, sid):
            self.llamadas.append(("servicio", lav, sid))
            todos = [*self.servicios, self.inactivo]
            s = next((x for x in todos if x.id == sid and x.lavadero_id == lav), None)
            if s is None:
                raise NoEncontrado("x")
            return s

        def consultar(ctx, sid, fecha):
            self.llamadas.append(("consultar", sid, fecha))
            self._falla("consultar")
            s = self._servicio(ctx, sid)
            if fecha.weekday() == 6:
                raise FueraDeHorario("cerrado")
            if fecha > AHORA.date() + timedelta(days=30):
                raise FueraDeVentana("fuera")
            inicios = tuple(datetime.combine(fecha, h, tzinfo=BOG).astimezone(UTC) for h in self.libres.get(fecha, []))
            return DisponibilidadDto(fecha, ZONA, s.id, s.nombre, s.duracion_min, inicios)

        def sugerir(ctx, sid, fecha):
            self.llamadas.append(("sugerir", sid, fecha))
            self._falla("sugerir")
            s = self._servicio(ctx, sid)
            return FechasConCupoDto(s.id, s.nombre, fecha, self.con_cupo, 30)

        ident = IdentidadApi(iniciar, None, resolver, lambda t: t, SimpleNamespace(exigir=exigir))  # type: ignore[arg-type]
        cat = SimpleNamespace(lectura=SimpleNamespace(servicios_activos=activos, servicio=servicio))
        cfg = SimpleNamespace(
            lectura=SimpleNamespace(
                consultar=lambda lav: ConfiguracionDto(LAV, "Lavadero", ZONA, ReglasDto(LAV, 2, 30, 2, 24, 1), self.horario)
            )
        )
        res = ReservasApi(  # type: ignore[arg-type]
            *([None] * 3), consultar_disponibilidad=consultar, sugerir_fechas_con_cupo=sugerir,
        )
        return ident, cat, cfg, res


class Bot(BotBase):
    def __init__(self, fake: Fake) -> None:
        ident, cat, cfg, res = fake.apis()
        super().__init__(
            [*crear_handlers_disponibilidad(ident, cat, cfg, res, RelojFalso(AHORA)), *crear_handlers_navegacion(ident)],
            data={"lavadero_activo": str(LAV)},
        )
        self.fake = fake

    def alerta(self) -> str | None:
        args = self.query.answer.call_args
        return args.args[0] if args and args.args else None


def dia(s: ServicioDto | UUID, fecha: date) -> str:
    return teclados.dp_dia_callback(str(getattr(s, "id", s)), fecha)


def fechas(s: ServicioDto | UUID, pagina: int = 0) -> str:
    return teclados.dp_fechas_callback(str(getattr(s, "id", s)), pagina)


# ---------------------------------------------------------------- menu y flujo feliz (AC-002-01, AC-002-15)
@pytest.mark.ac("AC-002-15")
def test_el_menu_del_cliente_ofrece_ver_disponibilidad_y_el_del_personal_no() -> None:
    cli = {b.text: b.callback_data for f in teclados.menu_por_rol(Rol.CLIENTE).inline_keyboard for b in f}
    assert cli["🔎 Ver disponibilidad"] == "dp:menu"
    for rol in (Rol.EMPLEADO, Rol.ADMINISTRADOR):
        assert "dp:menu" not in [b.callback_data for f in teclados.menu_por_rol(rol).inline_keyboard for b in f]


@pytest.mark.ac("AC-002-01")
@pytest.mark.ac("AC-002-15")
def test_servicio_fecha_y_horas_libres_en_lineas_de_seis() -> None:
    f = Fake()
    s = f.servicios[0]
    bot = Bot(f)
    bot.toca("dp:menu")
    assert bot.texto.startswith(mensajes.DP_ELEGIR_SERVICIO) and "1. Lavado 00 - 1 h" in bot.texto
    assert bot.botones[:2] == [fechas(s), fechas(f.servicios[1])]
    assert fechas(f.inactivo) not in bot.botones  # solo servicios activos
    bot.verificar_pantallas()
    bot.toca(fechas(s))
    assert "Servicio: Lavado 00" in bot.texto and "Duración: 1 h" in bot.texto
    assert bot.botones[0] == dia(s, AHORA.date())  # hoy a las 12:00 sigue dentro de la ventana
    assert dia(s, date(2026, 11, 22)) not in bot.botones  # domingo sin atencion
    bot.verificar_pantallas()
    bot.toca(dia(s, LUNES))
    assert f.llamadas[-1] == ("consultar", s.id, LUNES)
    assert "Lavado 00, lun 23/11/2026" in bot.texto and "08:00  10:00  10:30  11:00" in bot.texto
    assert mensajes.DP_AVISO in bot.texto
    assert bot.etiquetas == ["🔄 Actualizar", "🔁 Otra fecha", "🚗 Reservar este servicio", "❌ Cancelar"]
    assert bot.botones == [dia(s, LUNES), fechas(s), teclados.CB_RV_MENU, teclados.CB_CANCELAR]
    assert len(dia(s, LUNES).encode()) == 52 and len(fechas(s, 999999).encode()) <= 64
    bot.verificar_pantallas()


@pytest.mark.ac("AC-002-15")
def test_un_dia_lleno_de_horas_se_muestra_en_lineas_de_seis_y_cabe_en_un_mensaje() -> None:
    f = Fake()
    f.libres[LUNES] = [time(h, m) for h in range(24) for m in (0, 30)]  # 48 inicios
    f.servicios[0] = ServicioDto(f.servicios[0].id, LAV, "S" * 5000, None, 30, True)
    bot = Bot(f)
    bot.toca(dia(f.servicios[0], LUNES))
    lineas = [x for x in bot.texto.splitlines() if x[:2].isdigit()]
    assert len(lineas) == 8 and all(len(x.split("  ")) == 6 for x in lineas)
    bot.verificar_pantallas()


@pytest.mark.ac("AC-002-06")
def test_las_fechas_son_los_dias_con_atencion_de_la_ventana_paginados() -> None:
    f = Fake()
    s = f.servicios[0]
    bot = Bot(f)
    bot.toca(fechas(s))
    vistos: list[date] = []
    pagina = 0
    while True:
        vistos += [date.fromisoformat(b.rsplit(":", 1)[1]) for b in bot.botones if b.startswith("dp:d:")]
        siguiente = fechas(s, pagina + 1)
        if siguiente not in bot.botones:
            break
        bot.toca(siguiente)
        pagina += 1
    assert vistos[0] == AHORA.date() and vistos[-1] == date(2026, 12, 21)
    assert all(d.weekday() != 6 for d in vistos) and len(vistos) == len(set(vistos))


# ---------------------------------------------------------------- sin cupo (AC-002-02, AC-002-03)
@pytest.mark.ac("AC-002-02")
def test_sin_cupo_sugiere_otras_fechas_como_botones_que_abren_esa_fecha() -> None:
    f = Fake()
    s = f.servicios[0]
    martes = date(2026, 11, 24)
    f.con_cupo = (LUNES - timedelta(days=2), LUNES, date(2026, 11, 25), date(2026, 11, 26), date(2026, 11, 27))
    bot = Bot(f)
    bot.toca(dia(s, martes))
    assert f.llamadas[-1] == ("sugerir", s.id, martes)
    assert bot.texto == mensajes.dp_sin_cupo("Lavado 00", martes)
    sugeridas = [b for b in bot.botones if b.startswith("dp:d:")]
    assert sugeridas == [dia(s, x) for x in f.con_cupo]
    assert bot.etiquetas[:2] == ["sáb 21/11", "lun 23/11"]
    assert fechas(s) in bot.botones
    bot.verificar_pantallas()
    bot.toca(sugeridas[1])
    assert "08:00  10:00  10:30  11:00" in bot.texto


@pytest.mark.ac("AC-002-03")
def test_sin_ningun_dia_con_cupo_informa_los_n_dias_sin_botones_de_fecha() -> None:
    f = Fake()
    s = f.servicios[0]
    bot = Bot(f)
    martes = date(2026, 11, 24)
    bot.toca(dia(s, martes))
    assert "No hay disponibilidad en los próximos 30 días." in bot.texto
    assert bot.etiquetas == ["🔄 Actualizar", "❌ Cancelar"] and bot.botones[0] == dia(s, martes)


# ---------------------------------------------------------------- servicio no disponible (AC-002-09)
@pytest.mark.ac("AC-002-09")
def test_servicio_inactivo_informa_y_vuelve_a_la_lista() -> None:
    f = Fake()
    bot = Bot(f)
    bot.toca(fechas(f.inactivo))
    assert bot.textos[0] == mensajes.RV_SERVICIO_INACTIVO and bot.texto.startswith(mensajes.DP_ELEGIR_SERVICIO)
    bot.toca(dia(f.inactivo, LUNES))
    assert bot.textos[0] == mensajes.RV_SERVICIO_INACTIVO


@pytest.mark.ac("AC-002-09")
@pytest.mark.parametrize("cual", ["ajeno", "inexistente"])
def test_servicio_de_otro_lavadero_o_inexistente_da_no_encontrado(cual: str) -> None:
    f = Fake()
    sid = f.ajeno.id if cual == "ajeno" else UUID("00000000-0000-4000-8000-000000000001")
    bot = Bot(f)
    bot.toca(fechas(sid))
    assert bot.textos[0] == errores.NO_ENCONTRADO and bot.texto.startswith(mensajes.DP_ELEGIR_SERVICIO)
    bot.toca(dia(sid, LUNES))
    assert bot.textos[0] == errores.NO_ENCONTRADO


@pytest.mark.ac("AC-002-09")
def test_la_consulta_no_pide_tipo_de_vehiculo() -> None:
    f = Fake()
    bot = Bot(f)
    bot.toca("dp:menu")
    bot.toca(fechas(f.servicios[0]))
    bot.toca(dia(f.servicios[0], LUNES))
    assert not [b for b in bot.botones if b.startswith(("rv:t:", "tf:t:"))]
    assert "Vehículo" not in bot.texto


# ---------------------------------------------------------------- permisos (AC-002-10)
@pytest.mark.ac("AC-002-10")
@pytest.mark.parametrize("rol", [Rol.EMPLEADO, Rol.ADMINISTRADOR])
def test_empleado_o_administrador_son_denegados_incluso_con_callbacks(rol: Rol) -> None:
    f = Fake()
    f.rol = rol
    bot = Bot(f)
    for cb in ("dp:menu", "dp:sp:1", fechas(f.servicios[0]), dia(f.servicios[0], LUNES)):
        bot.toca(cb)
        assert bot.texto == errores.NO_AUTORIZADO, cb
        assert bot.botones == []
    assert f.veces("activos") == 0 and f.veces("servicio") == 0


# ---------------------------------------------------------------- fecha vieja (AC-002-06)
@pytest.mark.ac("AC-002-06")
def test_una_fecha_fuera_de_la_ventana_o_sin_atencion_se_rechaza_y_vuelve_a_las_fechas() -> None:
    f = Fake()
    s = f.servicios[0]
    bot = Bot(f)
    bot.toca(dia(s, date(2027, 1, 30)))
    assert bot.textos[0] == mensajes.RV_FUERA_DE_VENTANA and bot.botones[0].startswith("dp:d:")
    bot.toca(dia(s, date(2026, 11, 22)))  # domingo
    assert bot.textos[0] == mensajes.DP_DIA_SIN_ATENCION and bot.botones[0].startswith("dp:d:")
    bot.toca(f"dp:d:{s.id}:2026-02-31")  # fecha inexistente en un boton forjado
    assert bot.alerta() == mensajes.DP_NO_VIGENTE


# ---------------------------------------------------------------- Actualizar (AC-002-12)
@pytest.mark.ac("AC-002-12")
def test_actualizar_relee_la_base_y_un_cupo_ocupado_ya_no_se_ofrece() -> None:
    f = Fake()
    s = f.servicios[0]
    bot = Bot(f)
    bot.toca(dia(s, LUNES))
    assert "10:00" in bot.texto
    f.libres[LUNES] = [time(8, 0), time(11, 0)]  # otro cliente reservo 10:00
    bot.toca(bot.botones[bot.etiquetas.index("🔄 Actualizar")])
    assert "08:00  11:00" in bot.texto and "10:00" not in bot.texto
    assert f.veces("consultar") == 2


# ---------------------------------------------------------------- errores (AC-002-13)
@pytest.mark.ac("AC-002-13")
@pytest.mark.parametrize("exc", [RuntimeError("Traceback: psycopg.OperationalError"), ErrorGuardado("bd")])
@pytest.mark.parametrize("donde", ["consultar", "sugerir"])
def test_error_del_backend_da_mensaje_claro_con_reintentar(exc: Exception, donde: str) -> None:
    f = Fake()
    s = f.servicios[0]
    fecha = LUNES if donde == "consultar" else date(2026, 11, 24)
    f.err[donde] = exc
    bot = Bot(f)
    bot.toca(dia(s, fecha))
    assert bot.textos == [mensajes.DP_ERROR] and "Traceback" not in bot.texto
    assert bot.etiquetas == ["🔁 Reintentar", "❌ Cancelar"] and bot.botones[0] == dia(s, fecha)
    bot.toca(bot.botones[0])
    assert bot.texto != mensajes.DP_ERROR


@pytest.mark.ac("AC-002-13")
def test_error_al_listar_servicios_ofrece_reintentar() -> None:
    f = Fake()
    f.err["activos"] = RuntimeError("bd")
    bot = Bot(f)
    bot.toca("dp:menu")
    assert bot.texto == mensajes.DP_ERROR and bot.botones[0] == "dp:sp:0"
    bot.toca("dp:sp:0")
    assert bot.texto.startswith(mensajes.DP_ELEGIR_SERVICIO)


# ---------------------------------------------------------------- navegacion (AC-002-15)
@pytest.mark.ac("AC-002-15")
def test_cancelar_sube_de_horas_a_fechas_a_servicios_y_al_menu() -> None:
    f = Fake()
    s = f.servicios[0]
    bot = Bot(f)
    bot.toca("dp:menu")
    bot.toca(fechas(s))
    bot.toca(dia(s, LUNES))
    bot.toca(teclados.CB_CANCELAR)
    assert bot.texto.startswith("🧽 Servicio: Lavado 00") and bot.botones[0].startswith(f"dp:d:{s.id}:")
    bot.toca(teclados.CB_CANCELAR)
    assert bot.texto.startswith(mensajes.DP_ELEGIR_SERVICIO)
    bot.toca(teclados.CB_CANCELAR)
    assert bot.texto == mensajes.MENU_PRINCIPAL and "dp:menu" in bot.botones


@pytest.mark.ac("AC-002-15")
def test_los_servicios_se_paginan_de_a_ocho() -> None:
    f = Fake(n_servicios=10)
    bot = Bot(f)
    bot.toca("dp:menu")
    assert len([b for b in bot.botones if b.startswith("dp:f:")]) == 8 and "dp:sp:1" in bot.botones
    assert "Página 1 de 2." in bot.texto
    bot.toca("dp:sp:1")
    assert len([b for b in bot.botones if b.startswith("dp:f:")]) == 2 and "dp:sp:0" in bot.botones


@pytest.mark.ac("AC-002-15")
def test_sin_servicios_activos_lo_informa() -> None:
    f = Fake(n_servicios=0)
    bot = Bot(f)
    bot.toca("dp:menu")
    assert bot.texto == mensajes.DP_SIN_SERVICIOS and bot.etiquetas == ["◀️ Volver"]
