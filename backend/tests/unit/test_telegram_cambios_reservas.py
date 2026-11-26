"""Modificar y cancelar reservas desde Mis reservas (SPEC-004) con Update simulado y casos de uso falsos."""
from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.handlers.mis_reservas import MOD, crear_handlers_mis_reservas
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
    ErrorGuardado,
    EstadoReserva,
    FranjasLibresDto,
    FueraDeHorario,
    FueraDeLimiteCambio,
    FueraDeVentana,
    InicioEnElPasado,
    InicioNoAlineado,
    ReservaDto,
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
AHORA = datetime(2026, 11, 21, 10, 0, tzinfo=BOG)  # sabado
MARTES = date(2026, 11, 24)


class Fake:
    def __init__(self) -> None:
        self.rid = uuid4()
        self.estado = EstadoReserva.CONFIRMADA.value
        self.inicio = datetime(2026, 11, 24, 10, 0, tzinfo=BOG)
        self.rol = Rol.CLIENTE
        self.err: dict[str, Exception] = {}
        self.err_una_vez: dict[str, Exception] = {}
        self.llamadas: list[tuple] = []
        self.libres = [time(9, 0), time(10, 0), time(11, 0)]
        self.reglas = ReglasDto(LAV, 2, 30, 2, 24, 2)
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
            self.inicio + timedelta(minutes=60), ZONA, Decimal("15000"), 45, self.estado, None,
        )

    def apis(self):  # type: ignore[no-untyped-def]
        def resolver(tid, lav):
            return Contexto(uuid4(), lav, self.rol)

        def iniciar(cmd):
            return ResultadoInicio(EstadoInicio.RECONOCIDO, LAV, uuid4(), "Ana", self.rol)

        def exigir(ctx, *roles):
            self.llamadas.append(("exigir", roles))
            if ctx.rol not in roles:
                raise NoAutorizado("no")

        ident = IdentidadApi(iniciar, None, resolver, lambda t: t, SimpleNamespace(exigir=exigir))  # type: ignore[arg-type]
        cfg = SimpleNamespace(
            lectura=SimpleNamespace(
                consultar=lambda lav: ConfiguracionDto(LAV, "Lavadero", ZONA, self.reglas, self.horario)
            )
        )

        def listar(ctx, vista, pagina=0, tamano=5):
            self._falla("listar")
            return Pagina((self.dto(),), 0, 1, 1)

        def obtener(ctx, rid):
            self.llamadas.append(("obtener", rid))
            self._falla("obtener")
            if rid != self.rid:
                raise NoEncontrado("x")
            return self.dto()

        def franjas(cmd, ctx):
            self.llamadas.append(("franjas", cmd))
            self._falla("franjas")
            if cmd.reserva_id != self.rid:
                raise NoEncontrado("x")
            inicios = tuple(datetime.combine(cmd.fecha, h, tzinfo=BOG).astimezone(UTC) for h in self.libres)
            return FranjasLibresDto(cmd.fecha, ZONA, "Lavado completo", "Auto", 45, Decimal("15000"), inicios)

        def preparar_mod(cmd, ctx):
            self.llamadas.append(("preparar_mod", cmd))
            self._falla("preparar_mod")
            if cmd.nuevo_inicio == self.inicio:
                raise SinCambios("igual")
            return ResumenModificacionDto(
                self.dto(), cmd.nuevo_inicio, cmd.nuevo_inicio + timedelta(minutes=60)
            )

        def confirmar_mod(cmd, ctx):
            self.llamadas.append(("confirmar_mod", cmd))
            self._falla("confirmar_mod")
            if cmd.nuevo_inicio == self.inicio:
                return ResultadoModificacionDto(self.dto(), True)
            self.inicio = cmd.nuevo_inicio
            return ResultadoModificacionDto(self.dto(), False)

        def preparar_cx(rid, ctx):
            self.llamadas.append(("preparar_cx", rid))
            self._falla("preparar_cx")
            if rid != self.rid:
                raise NoEncontrado("x")
            if self.estado != EstadoReserva.CONFIRMADA.value:
                raise ReservaNoModificable(self.estado)
            return self.dto()

        def confirmar_cx(rid, ctx):
            self.llamadas.append(("confirmar_cx", rid))
            self._falla("confirmar_cx")
            if rid != self.rid:
                raise NoEncontrado("x")
            if self.estado == EstadoReserva.CANCELADA.value:
                return ResultadoCancelacionDto(self.dto(), True)
            if self.estado != EstadoReserva.CONFIRMADA.value:
                raise ReservaNoModificable(self.estado)
            self.estado = EstadoReserva.CANCELADA.value
            return ResultadoCancelacionDto(self.dto(), False)

        res = ReservasApi(
            None, None, None, None, listar, obtener, franjas, preparar_mod, confirmar_mod, preparar_cx,  # type: ignore[arg-type]
            confirmar_cx,
        )
        return ident, cfg, res


class Bot(BotBase):
    def __init__(self, fake: Fake) -> None:
        ident, cfg, res = fake.apis()
        super().__init__(
            [*crear_handlers_mis_reservas(ident, res, cfg, RelojFalso(AHORA)), *crear_handlers_navegacion(ident)],
            data={"lavadero_activo": str(LAV)},
        )
        self.fake = fake

    def detalle(self) -> None:
        self.toca(teclados.CB_MR_MENU)
        self.toca(f"{teclados.CB_MR_PROX}0")
        self.toca(f"{teclados.CB_MR_DET}{self.fake.rid}")

    def hasta_horas(self) -> None:
        self.detalle()
        self.toca(f"{teclados.CB_MR_MOD}{self.fake.rid}")
        self.toca(f"{teclados.CB_MR_MFECHA}{MARTES.isoformat()}")

    def hasta_resumen(self, hhmm: str = "1100") -> None:
        self.hasta_horas()
        self.toca(f"{teclados.CB_MR_HORA}{hhmm}")

    def alerta(self) -> str | None:
        args = self.query.answer.call_args
        return args.args[0] if args and args.args else None


def local(h: int, minuto: int = 0, dia: date = MARTES) -> datetime:
    return datetime.combine(dia, time(h, minuto), tzinfo=BOG)


# ---------------------------------------------------------------- detalle: botones (AC-004-18, DEC-062)
@pytest.mark.ac("AC-004-18")
def test_detalle_confirmada_ofrece_modificar_y_cancelar() -> None:
    f = Fake()
    bot = Bot(f)
    bot.detalle()
    assert bot.botones == [f"mr:mod:{f.rid}", f"mr:cx:{f.rid}", "mr:prox:0", "cancelar"]
    assert bot.etiquetas[:2] == ["📆 Modificar fecha", "🚫 Cancelar esta reserva"]
    bot.verificar_pantallas()


@pytest.mark.ac("AC-004-18")
@pytest.mark.parametrize("estado", ["en atencion", "finalizada", "cancelada"])
def test_detalle_de_otros_estados_no_ofrece_acciones(estado: str) -> None:
    f = Fake()
    f.estado = estado
    bot = Bot(f)
    bot.detalle()
    assert bot.botones == ["mr:prox:0", "cancelar"]


@pytest.mark.ac("AC-004-18")
def test_callbacks_de_la_spec_miden_64_bytes_o_menos() -> None:
    rid = uuid4()
    assert len(f"{teclados.CB_MR_MOD}{rid}".encode()) == 43
    assert len(f"{teclados.CB_MR_CX}{rid}".encode()) == 42
    assert len(f"{teclados.CB_MR_COK}{rid}".encode()) == 43
    assert len(teclados.mr_mok_callback(str(rid), AHORA).encode()) == 56
    assert teclados.CB_MR_HORA + "1030" == "mr:h:1030"


# ---------------------------------------------------------------- modificar: flujo feliz (AC-004-01, AC-004-15)
@pytest.mark.ac("AC-004-01")
@pytest.mark.ac("AC-004-15")
def test_modificar_flujo_feliz_con_resumen_antes_despues_y_confirmacion() -> None:
    f = Fake()
    bot = Bot(f)
    bot.detalle()
    bot.toca(f"mr:mod:{f.rid}")
    assert "Reserva actual: 24/11/2026 10:00" in bot.texto
    fechas = [c for c in bot.botones if c.startswith("mr:md:")]
    assert fechas[0] == "mr:md:2026-11-21"  # hoy sabado: min 2 h antes del cierre; domingo cerrado: no aparece
    assert "mr:md:2026-11-22" not in fechas
    bot.toca("mr:md:2026-11-24")
    assert [c for c in bot.botones if c.startswith("mr:h:")] == ["mr:h:0900", "mr:h:1000", "mr:h:1100"]
    cmd = [ll for ll in f.llamadas if ll[0] == "franjas"][-1][1]
    assert (cmd.reserva_id, cmd.fecha) == (f.rid, MARTES)
    bot.toca("mr:h:1100")
    assert f.veces("confirmar_mod") == 0 and f.inicio == local(10)  # el resumen no cambia nada
    assert "Antes: 24/11/2026 10:00" in bot.texto and "Después: 24/11/2026 11:00" in bot.texto
    assert "$15.000" in bot.texto and bot.botones == [f"mr:mok:{f.rid}:202611241100", "cancelar"]
    bot.toca(f"mr:mok:{f.rid}:202611241100")
    assert f.inicio == local(11)
    assert bot.texto.startswith("✅ Reserva modificada.") and "Inicio: 24/11/2026 11:00" in bot.texto
    assert bot.botones == ["mr:prox:0"]
    bot.verificar_pantallas()


@pytest.mark.ac("AC-004-15")
def test_cancelar_en_el_resumen_aborta_sin_cambios_y_vuelve_al_detalle() -> None:
    f = Fake()
    bot = Bot(f)
    bot.hasta_resumen()
    bot.toca("cancelar")
    assert bot.textos[0] == mensajes.CANCELADO_SIN_CAMBIOS
    assert "Servicio: Lavado completo" in bot.texto and f"mr:mod:{f.rid}" in bot.botones  # detalle de nuevo
    assert f.veces("confirmar_mod") == 0 and f.inicio == local(10)
    bot.toca(f"mr:mok:{f.rid}:202611241100")  # el boton viejo ya no esta vigente: aviso, sin llamar al backend
    assert bot.alerta() == mensajes.MR_NO_VIGENTE and f.veces("confirmar_mod") == 0


@pytest.mark.ac("AC-004-15")
@pytest.mark.parametrize("paso", ["fecha", "hora"])
def test_cancelar_en_los_pasos_de_fecha_y_hora_vuelve_al_detalle(paso: str) -> None:
    f = Fake()
    bot = Bot(f)
    bot.hasta_horas() if paso == "hora" else (bot.detalle(), bot.toca(f"mr:mod:{f.rid}"))
    bot.toca("cancelar")
    assert bot.textos[0] == mensajes.CANCELADO_SIN_CAMBIOS and f"mr:mod:{f.rid}" in bot.botones
    assert MOD not in bot.data


# ---------------------------------------------------------------- errores al elegir hora o resumir
@pytest.mark.ac("AC-004-04")
@pytest.mark.ac("AC-004-02")
@pytest.mark.parametrize(
    ("exc", "texto"),
    [
        (FueraDeLimiteCambio(2), "al menos 2 horas"),
        (FueraDeLimiteCambio(1), "al menos 1 hora "),
        (ReservaNoModificable("en atencion"), mensajes.RESERVA_NO_MODIFICABLE),
    ],
)
def test_modificar_rechazada_por_el_backend_explica_y_cierra(exc: Exception, texto: str) -> None:
    f = Fake()
    bot = Bot(f)
    bot.detalle()
    bot.toca(f"mr:mod:{f.rid}")
    f.err["franjas"] = exc
    bot.toca("mr:md:2026-11-24")
    assert texto in bot.texto and bot.botones == ["mr:prox:0"] and MOD not in bot.data
    bot.verificar_pantallas()


@pytest.mark.ac("AC-004-03")
def test_sin_cupo_muestra_hasta_5_alternativas_y_conserva_la_reserva() -> None:
    f = Fake()
    bot = Bot(f)
    bot.hasta_horas()
    alts = tuple(local(h) for h in (9, 10, 11, 12, 13))
    f.err["preparar_mod"] = SinCupo(alts)
    bot.toca("mr:h:1100")
    assert bot.texto == mensajes.RV_SIN_CUPO_ALTERNATIVAS
    assert bot.botones == [f"mr:a:{i}" for i in range(5)] + ["mr:hp:0", "cancelar"]
    assert f.inicio == local(10) and f.veces("confirmar_mod") == 0
    del f.err["preparar_mod"]
    bot.toca("mr:a:3")  # elegir una alternativa lleva al resumen con esa hora
    assert "Después: 24/11/2026 12:00" in bot.texto


@pytest.mark.ac("AC-004-03")
def test_sin_cupo_sin_alternativas_ofrece_elegir_otra_hora() -> None:
    f = Fake()
    bot = Bot(f)
    bot.hasta_horas()
    f.err["preparar_mod"] = SinCupo(())
    bot.toca("mr:h:1100")
    assert bot.texto == mensajes.RV_SIN_CUPO_SIN_ALTERNATIVAS
    assert bot.botones == ["mr:hp:0", "cancelar"]
    bot.toca("mr:hp:0")  # Elegir otra hora: vuelve a la lista de horas
    assert "mr:h:0900" in bot.botones


@pytest.mark.ac("AC-004-05")
@pytest.mark.parametrize("exc", [InicioEnElPasado("x"), FueraDeVentana("x")])
def test_fecha_fuera_de_plazo_vuelve_a_elegir_fecha(exc: Exception) -> None:
    f = Fake()
    bot = Bot(f)
    bot.hasta_horas()
    f.err["preparar_mod"] = exc
    bot.toca("mr:h:1100")
    assert mensaje_de(exc) in bot.textos[0]
    assert "¿Para qué día quieres moverla?" in bot.texto and f.inicio == local(10)


@pytest.mark.ac("AC-004-09")
@pytest.mark.parametrize("exc", [InicioNoAlineado("x"), FueraDeHorario("x")])
def test_hora_no_alineada_o_fuera_de_horario_vuelve_a_elegir_hora(exc: Exception) -> None:
    f = Fake()
    bot = Bot(f)
    bot.hasta_horas()
    f.err["preparar_mod"] = exc
    bot.toca("mr:h:1100")
    assert mensaje_de(exc) in bot.textos[0]
    assert "¿A qué hora?" in bot.texto and f.inicio == local(10)


def mensaje_de(exc: Exception) -> str:
    return errores.mensaje_de_error(exc)


@pytest.mark.ac("AC-004-12")
def test_misma_fecha_al_preparar_dice_que_es_igual_y_pide_otra_hora() -> None:
    f = Fake()
    bot = Bot(f)
    bot.hasta_horas()
    bot.toca("mr:h:1000")  # la hora actual aparece como libre (DEC-059)
    assert mensajes.SIN_CAMBIOS in bot.textos[0] and "¿A qué hora?" in bot.texto
    assert f.veces("confirmar_mod") == 0


@pytest.mark.ac("AC-004-12")
def test_doble_toque_de_confirmar_modificacion_dice_ya_estaba_modificada() -> None:
    f = Fake()
    bot = Bot(f)
    bot.hasta_resumen()
    bot.toca(f"mr:mok:{f.rid}:202611241100")
    assert bot.texto.startswith("✅ Reserva modificada.")
    bot.toca(f"mr:mok:{f.rid}:202611241100")  # el estado se conserva: llega al backend, que responde "ya estaba"
    assert bot.texto.startswith(mensajes.MR_MOD_YA) and f.veces("confirmar_mod") == 2


@pytest.mark.ac("AC-004-17")
def test_error_tecnico_al_confirmar_modificacion_ofrece_reintentar_y_la_reserva_queda_igual() -> None:
    f = Fake()
    bot = Bot(f)
    bot.hasta_resumen()
    f.err_una_vez["confirmar_mod"] = ErrorGuardado("bd")
    bot.toca(f"mr:mok:{f.rid}:202611241100")
    assert bot.texto == mensajes.MR_MOD_ERROR_GUARDADO and f.inicio == local(10)
    assert bot.botones == [f"mr:mok:{f.rid}:202611241100", "cancelar"] and "🔁 Reintentar" in bot.etiquetas
    bot.toca(f"mr:mok:{f.rid}:202611241100")  # Reintentar
    assert bot.texto.startswith("✅ Reserva modificada.") and f.inicio == local(11)


@pytest.mark.ac("AC-004-17")
def test_caida_del_backend_en_cada_paso_ofrece_reintentar_sin_trazas() -> None:
    f = Fake()
    bot = Bot(f)
    bot.detalle()
    f.err["obtener"] = RuntimeError("conexion perdida: traza interna")
    bot.toca(f"mr:mod:{f.rid}")
    assert bot.texto == mensajes.SERVICIO_NO_DISPONIBLE and f"mr:mod:{f.rid}" in bot.botones
    del f.err["obtener"]
    bot.toca(f"mr:mod:{f.rid}")
    f.err["franjas"] = RuntimeError("traza")
    bot.toca("mr:md:2026-11-24")
    assert "traza" not in bot.texto and "mr:md:2026-11-24" in bot.botones  # Reintentar = la misma fecha


# ---------------------------------------------------------------- aislamiento y roles (AC-004-13, AC-004-14)
@pytest.mark.ac("AC-004-13")
def test_reserva_ajena_o_inexistente_responde_lo_mismo_y_no_cambia_nada() -> None:
    f = Fake()
    bot = Bot(f)
    bot.detalle()
    for cb in (f"mr:mod:{uuid4()}", f"mr:cx:{uuid4()}", f"mr:cok:{uuid4()}"):
        bot.toca(cb)
        assert errores.NO_ENCONTRADO in bot.textos
    assert f.estado == EstadoReserva.CONFIRMADA.value and f.inicio == local(10)
    assert bot.texto.startswith("📋 Próximas reservas")  # se vuelve a la lista


@pytest.mark.ac("AC-004-14")
@pytest.mark.parametrize("rol", [Rol.EMPLEADO, Rol.ADMINISTRADOR])
@pytest.mark.parametrize("cb", ["mr:mod:", "mr:cx:", "mr:cok:"])
def test_empleado_y_administrador_son_denegados_en_cada_entrada(rol: Rol, cb: str) -> None:
    f = Fake()
    f.rol = rol
    bot = Bot(f)
    bot.toca(f"{cb}{f.rid}")
    assert bot.texto == errores.NO_AUTORIZADO
    assert f.veces("preparar_cx") == 0 and f.veces("confirmar_cx") == 0 and f.veces("franjas") == 0


@pytest.mark.ac("AC-004-14")
def test_pasos_de_modificar_sin_estado_responden_con_aviso_y_no_llaman_al_backend() -> None:
    f = Fake()
    bot = Bot(f)
    for cb in ("mr:md:2026-11-24", "mr:mdp:1", "mr:h:1100", "mr:hp:0", "mr:a:0", f"mr:mok:{f.rid}:202611241100"):
        bot.toca(cb)
        assert bot.alerta() == mensajes.MR_NO_VIGENTE, cb
    assert f.llamadas == []


# ---------------------------------------------------------------- cancelar reserva
@pytest.mark.ac("AC-004-06")
@pytest.mark.ac("AC-004-15")
def test_cancelar_reserva_pide_confirmacion_y_solo_cancela_al_confirmar() -> None:
    f = Fake()
    bot = Bot(f)
    bot.detalle()
    bot.toca(f"mr:cx:{f.rid}")
    assert "Vas a cancelar esta reserva" in bot.texto and "Lavado completo" in bot.texto
    assert "24/11/2026 10:00" in bot.texto and "$15.000" in bot.texto
    assert bot.botones == [f"mr:cok:{f.rid}", "cancelar"] and "✅ Sí, cancelar reserva" in bot.etiquetas
    assert f.estado == EstadoReserva.CONFIRMADA.value and f.veces("confirmar_cx") == 0
    bot.toca(f"mr:cok:{f.rid}")
    assert f.estado == EstadoReserva.CANCELADA.value
    assert bot.texto.startswith(mensajes.MR_CX_HECHA) and bot.botones == ["mr:prox:0"]
    bot.verificar_pantallas()


@pytest.mark.ac("AC-004-15")
def test_cancelar_navegacion_en_el_resumen_de_cancelacion_no_cambia_nada() -> None:
    f = Fake()
    bot = Bot(f)
    bot.detalle()
    bot.toca(f"mr:cx:{f.rid}")
    bot.toca("cancelar")
    assert bot.textos[0] == mensajes.CANCELADO_SIN_CAMBIOS and f"mr:cx:{f.rid}" in bot.botones
    assert f.estado == EstadoReserva.CONFIRMADA.value and f.veces("confirmar_cx") == 0


@pytest.mark.ac("AC-004-12")
def test_doble_toque_al_cancelar_dice_ya_estaba_cancelada() -> None:
    f = Fake()
    bot = Bot(f)
    bot.detalle()
    bot.toca(f"mr:cx:{f.rid}")
    bot.toca(f"mr:cok:{f.rid}")
    bot.toca(f"mr:cok:{f.rid}")
    assert bot.texto.startswith(mensajes.MR_CX_YA) and f.veces("confirmar_cx") == 2


@pytest.mark.ac("AC-004-08")
@pytest.mark.ac("AC-004-07")
@pytest.mark.parametrize(
    ("exc", "texto"),
    [
        (FueraDeLimiteCambio(2), "al menos 2 horas"),
        (ReservaNoModificable("finalizada"), mensajes.RESERVA_NO_MODIFICABLE),
    ],
)
def test_cancelar_rechazada_por_el_backend_explica(exc: Exception, texto: str) -> None:
    f = Fake()
    bot = Bot(f)
    bot.detalle()
    f.err["preparar_cx"] = exc
    bot.toca(f"mr:cx:{f.rid}")
    assert texto in bot.texto and f.estado == EstadoReserva.CONFIRMADA.value
    del f.err["preparar_cx"]
    f.err["confirmar_cx"] = exc  # se vencio el plazo entre el resumen y el toque
    bot.toca(f"mr:cok:{f.rid}")
    assert texto in bot.texto and f.estado == EstadoReserva.CONFIRMADA.value


@pytest.mark.ac("AC-004-17")
def test_error_tecnico_al_cancelar_ofrece_reintentar() -> None:
    f = Fake()
    bot = Bot(f)
    bot.detalle()
    bot.toca(f"mr:cx:{f.rid}")
    f.err_una_vez["confirmar_cx"] = ErrorGuardado("bd")
    bot.toca(f"mr:cok:{f.rid}")
    assert bot.texto == mensajes.MR_CX_ERROR_GUARDADO and f.estado == EstadoReserva.CONFIRMADA.value
    assert bot.botones == [f"mr:cok:{f.rid}", "cancelar"]
    f.err_una_vez["confirmar_cx"] = RuntimeError("traza interna")
    bot.toca(f"mr:cok:{f.rid}")
    assert bot.texto == mensajes.MR_CX_ERROR_GUARDADO and "traza" not in bot.texto
    bot.toca(f"mr:cok:{f.rid}")
    assert bot.texto.startswith(mensajes.MR_CX_HECHA)


# ---------------------------------------------------------------- pantallas (AC-004-18)
@pytest.mark.ac("AC-004-18")
def test_ninguna_pantalla_del_flujo_muestra_uuid_ni_pasa_de_64_bytes() -> None:
    f = Fake()
    f.libres = [time(8, 0) if i == 0 else time(8 + i // 2, 30 * (i % 2)) for i in range(20)]
    bot = Bot(f)
    bot.detalle()
    bot.verificar_pantallas()
    bot.toca(f"mr:mod:{f.rid}")
    bot.verificar_pantallas()
    bot.toca("mr:md:2026-11-24")
    bot.verificar_pantallas()
    assert "mr:hp:1" in bot.botones  # 20 horas: paginadas de a 12
    bot.toca("mr:hp:1")
    bot.verificar_pantallas()
    bot.toca("mr:h:0830")
    bot.verificar_pantallas()
    bot.toca(f"mr:mok:{f.rid}:202611241100")
    bot.verificar_pantallas()


@pytest.mark.ac("AC-004-18")
def test_cada_boton_del_flujo_responde_exactamente_una_vez() -> None:
    """Ningun boton queda mudo ni responde dos veces: answer (con o sin alerta) una sola vez por toque."""
    f = Fake()
    bot = Bot(f)
    recorrido = [
        teclados.CB_MR_MENU, "mr:prox:0", f"mr:d:{f.rid}", f"mr:mod:{f.rid}", "mr:mdp:0", "mr:md:2026-11-24",
        "mr:hp:0", "mr:h:1100", f"mr:mok:{f.rid}:202611241100", f"mr:cx:{f.rid}", f"mr:cok:{f.rid}", "mr:h:0900",
        "mr:a:0", "mr:md:2026-11-24", "mr:mdp:0", "mr:hp:0", f"mr:mok:{f.rid}:202611241100",
    ]
    for cb in recorrido:  # los ultimos ya no estan vigentes: deben avisar, no callar
        bot.toca(cb)
        assert bot.query.answer.await_count == 1, cb


@pytest.mark.ac("AC-004-15")
def test_el_boton_de_un_resumen_viejo_no_llama_al_backend_y_el_vigente_confirma_su_hora() -> None:
    """BUG-004-01: el callback lleva la hora del resumen; uno viejo responde "pantalla no vigente"."""
    f = Fake()
    bot = Bot(f)
    bot.hasta_resumen("1100")
    viejo = [c for c in bot.botones if c.startswith("mr:mok:")][0]
    assert viejo == f"mr:mok:{f.rid}:202611241100"
    bot.toca("mr:h:0900")  # el cliente elige otra hora: nuevo resumen
    vigente = [c for c in bot.botones if c.startswith("mr:mok:")][0]
    assert vigente == f"mr:mok:{f.rid}:202611240900"
    bot.toca(viejo)
    assert bot.alerta() == mensajes.MR_NO_VIGENTE and f.veces("confirmar_mod") == 0 and f.inicio == local(10)
    bot.toca(vigente)
    assert f.veces("confirmar_mod") == 1 and f.inicio == local(9)
    bot.toca(vigente)  # P04-14 / DEC-060: el segundo toque del MISMO resumen llega al backend
    assert f.veces("confirmar_mod") == 2 and "ya estaba modificada" in bot.texto
    bot.toca(viejo)  # y el viejo sigue sin actuar
    assert bot.alerta() == mensajes.MR_NO_VIGENTE and f.veces("confirmar_mod") == 2


@pytest.mark.ac("AC-004-15")
@pytest.mark.parametrize("token", ["000000000000", "202611241101", "202711241100"])
def test_un_boton_de_confirmar_con_otra_hora_o_mal_formado_no_actua(token: str) -> None:
    f = Fake()
    bot = Bot(f)
    bot.hasta_resumen("1100")
    bot.toca(f"mr:mok:{f.rid}:{token}")
    assert f.veces("confirmar_mod") == 0 and f.inicio == local(10)
