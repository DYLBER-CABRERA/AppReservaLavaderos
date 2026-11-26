"""Handlers de Horarios y puestos (SPEC-012) con Update simulado y casos de uso falsos."""
from __future__ import annotations

from datetime import datetime, time
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.handlers.admin import crear_handlers_admin
from src.interfaces.telegram.handlers.horarios_puestos import P_CONF, P_VALOR, crear_handlers_horarios_puestos
from src.interfaces.telegram.handlers.navegacion import crear_handlers_navegacion
from src.interfaces.telegram.handlers.servicios import crear_handlers_servicios
from src.modules.configuracion.application import (
    ConfiguracionApi,
    ConfiguracionDto,
    DiaHorarioDto,
    ErrorGuardado,
    HorarioDto,
    PuestosDto,
    PuestosInvalidos,
    ReglasDto,
    TramoDto,
)
from src.modules.identidad_acceso.application import EstadoInicio, IdentidadApi, ResultadoInicio
from src.modules.reservas.application import FranjaSobrecupoDto, ReservasApi, SobrecupoDto
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado
from tests.helpers_telegram import Bot as BotBase

LAV = uuid4()
ZONA = "America/Bogota"
BOG = ZoneInfo(ZONA)
T = TramoDto


class Fake:
    def __init__(self, puestos: int = 3) -> None:
        self.puestos = puestos
        self.rol = Rol.ADMINISTRADOR
        self.ctx = Contexto(uuid4(), LAV, Rol.ADMINISTRADOR)
        self.franjas: list[FranjaSobrecupoDto] = []
        self.err: dict[str, Exception] = {}
        self.llamadas: list[tuple] = []

    def _falla(self, k: str) -> None:
        if k in self.err:
            raise self.err[k]

    def veces(self, nombre: str) -> int:
        return sum(1 for ll in self.llamadas if ll[0] == nombre)

    def apis(self):  # type: ignore[no-untyped-def]
        def ver(ctx):
            self.llamadas.append(("ver", ctx))
            if self.rol != Rol.ADMINISTRADOR:
                raise NoAutorizado("no")
            self._falla("ver")
            dias = (DiaHorarioDto(0, (T(time(8), time(18)),)),)
            return ConfiguracionDto(
                LAV, "Lavadero Sol", ZONA, ReglasDto(LAV, 2, 30, 2, 24, 1), HorarioDto(LAV, ZONA, dias),
                self.puestos,
            )

        def configurar(cmd, ctx):
            self.llamadas.append(("puestos", cmd, ctx))
            self._falla("puestos")
            anterior, self.puestos = self.puestos, int(cmd.puestos)
            return PuestosDto(LAV, self.puestos, anterior)

        def horario(cmd, ctx):
            self.llamadas.append(("horario", cmd, ctx))
            return HorarioDto(LAV, ZONA, cmd.dias)

        def sobrecupo(ctx, puestos):
            self.llamadas.append(("sobrecupo", ctx, puestos))
            self._falla("sobrecupo")
            fr = tuple(f for f in self.franjas if f.activas > puestos)
            return SobrecupoDto(puestos, ZONA, fr)

        ident = IdentidadApi(
            lambda cmd: ResultadoInicio(EstadoInicio.RECONOCIDO, LAV, self.ctx.usuario_id, "Ana", self.rol),
            None, lambda tid, lav: self.ctx, lambda t: t, None,  # type: ignore[arg-type]
        )
        cfg = ConfiguracionApi(None, ver, None, horario, None, configurar)  # type: ignore[arg-type]
        res = ReservasApi(None, None, None, consultar_sobrecupo=sobrecupo)  # type: ignore[arg-type]
        return ident, cfg, res


class Bot(BotBase):
    def __init__(self, fake: Fake, con_admin: bool = False) -> None:
        ident, cfg, res = fake.apis()
        hs = list(crear_handlers_horarios_puestos(ident, cfg, res))
        if con_admin:
            hs += crear_handlers_admin(ident, cfg)
        hs += crear_handlers_navegacion(ident)
        super().__init__(hs)
        self.fake = fake
        self.conv_hp = hs[0]

    @property
    def estado_hp(self) -> int | None:
        return self.estados.get(id(self.conv_hp))


def franja(dia: int, hora: int, activas: int) -> FranjaSobrecupoDto:
    return FranjaSobrecupoDto(datetime(2026, 11, 23 + dia, hora, 0, tzinfo=BOG), activas)


def hasta_resumen(bot: Bot, valor: str) -> None:
    bot.toca(teclados.CB_HP_MENU)
    assert bot.toca(teclados.CB_HP_PUESTOS) == P_VALOR
    assert bot.escribe(valor) == P_CONF


# ---------------------------------------------------------------- menu
@pytest.mark.ac("AC-012-07")
def test_horarios_y_puestos_solo_en_el_menu_del_administrador() -> None:
    admin = [b for f in teclados.menu_por_rol(Rol.ADMINISTRADOR).inline_keyboard for b in f]
    boton = next(b for b in admin if b.text == "🕒 Horarios y puestos")
    assert boton.callback_data == teclados.CB_HP_MENU and "proximamente" not in boton.text
    for rol in (Rol.CLIENTE, Rol.EMPLEADO):
        assert "horarios" not in [c for c, _ in mensajes.MENU[rol]]
        assert not any(
            b.callback_data == teclados.CB_HP_MENU for f in teclados.menu_por_rol(rol).inline_keyboard for b in f
        )


def test_menu_tiene_puestos_horario_y_duracion() -> None:
    bot = Bot(Fake(puestos=4))
    bot.toca(teclados.CB_HP_MENU)
    assert "Puestos actuales: 4" in bot.texto
    assert bot.etiquetas == ["🔢 Puestos", "🕒 Horario de atención", "⏱️ Duración de servicios", "❌ Cancelar"]
    assert bot.botones == [teclados.CB_HP_PUESTOS, teclados.CB_CFG_HORARIO, teclados.CB_SRV_LISTA, "cancelar"]
    bot.verificar_pantallas()


def test_duracion_de_servicios_abre_la_lista_de_servicios_de_spec010() -> None:
    """El atajo usa el callback que ya es entrada del flujo de servicios (no se duplica la edicion)."""
    ident, _, _ = Fake().apis()
    (conv,) = crear_handlers_servicios(ident, None)  # type: ignore[arg-type]
    assert any(h.pattern.match(teclados.CB_SRV_LISTA) for h in conv.entry_points if getattr(h, "pattern", None))


# ---------------------------------------------------------------- puestos: guardar
@pytest.mark.ac("AC-012-05")
def test_aumentar_puestos_guarda_sin_advertencia() -> None:
    fake = Fake(puestos=2)
    bot = Bot(fake)
    bot.toca(teclados.CB_HP_MENU)
    bot.toca(teclados.CB_HP_PUESTOS)
    assert "Puestos actuales: 2" in bot.texto and "1 a 50" in bot.texto
    assert bot.escribe(" 5 ") == P_CONF
    assert "Antes: 2" in bot.texto and "Ahora: 5" in bot.texto and "Atención" not in bot.texto
    assert bot.etiquetas == ["✅ Guardar", "❌ Cancelar"]
    assert fake.veces("sobrecupo") == 0 and fake.veces("puestos") == 0  # nada se guarda sin confirmar
    bot.toca(teclados.CB_HP_OK)
    cmd, ctx = fake.llamadas[-1][1], fake.llamadas[-1][2]
    assert cmd.puestos == 5 and ctx.lavadero_id == LAV
    assert "pasaron de 2 a 5" in bot.texto and "Atención" not in bot.texto
    assert fake.veces("sobrecupo") == 0
    assert bot.estado_hp is None and bot.botones[0] == teclados.CB_HP_PUESTOS  # vuelve al menu
    bot.verificar_pantallas()


@pytest.mark.ac("AC-012-05")
def test_mismo_valor_es_sin_cambios() -> None:
    fake = Fake(puestos=3)
    bot = Bot(fake)
    hasta_resumen(bot, "3")
    assert "no habrá cambios" in bot.texto
    bot.toca(teclados.CB_HP_OK)
    assert bot.texto == "↩️ Sin cambios: el lavadero ya tiene 3 puestos."
    assert fake.veces("sobrecupo") == 0


# ---------------------------------------------------------------- puestos: sobrecupo
@pytest.mark.ac("AC-012-03")
def test_reducir_puestos_advierte_antes_y_despues_de_guardar() -> None:
    fake = Fake(puestos=3)
    fake.franjas = [franja(0, 9, 3), franja(1, 14, 2)]
    bot = Bot(fake)
    hasta_resumen(bot, "1")
    assert "Antes: 3" in bot.texto and "Ahora: 1" in bot.texto
    assert "quedarían en sobrecupo" in bot.texto
    assert "- 23/11/2026 09:00: 3 reservas" in bot.texto and "- 24/11/2026 14:00: 2 reservas" in bot.texto
    assert "no se cancelan" in bot.texto
    assert fake.llamadas[-1][:1] == ("sobrecupo",) and fake.llamadas[-1][2] == 1
    assert fake.veces("puestos") == 0  # antes de guardar no se toca nada
    bot.toca(teclados.CB_HP_OK)
    assert "pasaron de 3 a 1" in bot.texto and "quedaron en sobrecupo" in bot.texto
    assert "- 23/11/2026 09:00: 3 reservas" in bot.texto
    assert fake.veces("sobrecupo") == 2
    # el caso de uso de reservas es de solo lectura: la interfaz no cancela ni modifica nada
    assert {ll[0] for ll in fake.llamadas} <= {"ver", "sobrecupo", "puestos"}
    bot.verificar_pantallas()


@pytest.mark.ac("AC-012-03")
def test_sobrecupo_muestra_como_maximo_10_franjas_y_resume_el_resto() -> None:
    fake = Fake(puestos=5)
    fake.franjas = [franja(d, h, 4) for d in range(2) for h in range(8, 15)][:13]
    bot = Bot(fake)
    hasta_resumen(bot, "2")
    lineas = [x for x in bot.texto.splitlines() if x.startswith("- ")]
    assert len(lineas) == 10
    assert "... y 3 más." in bot.texto
    assert len(bot.texto) <= 4096
    bot.toca(teclados.CB_HP_OK)
    assert len([x for x in bot.texto.splitlines() if x.startswith("- ")]) == 10 and "y 3 más" in bot.texto


@pytest.mark.ac("AC-012-06")
def test_reducir_sin_franjas_en_sobrecupo_no_advierte() -> None:
    fake = Fake(puestos=3)
    fake.franjas = [franja(0, 9, 1)]  # una reserva activa cabe en 2 puestos
    bot = Bot(fake)
    hasta_resumen(bot, "2")
    assert "Atención" not in bot.texto and "sobrecupo" not in bot.texto
    bot.toca(teclados.CB_HP_OK)
    assert "pasaron de 3 a 2" in bot.texto and "sobrecupo" not in bot.texto


def test_fallo_al_revisar_sobrecupo_tras_guardar_no_oculta_el_guardado() -> None:
    fake = Fake(puestos=3)
    bot = Bot(fake)
    hasta_resumen(bot, "2")
    fake.err["sobrecupo"] = RuntimeError("bd caida")
    bot.toca(teclados.CB_HP_OK)
    assert "pasaron de 3 a 2" in bot.texto and "No pudimos revisar" in bot.texto
    assert fake.puestos == 2 and "bd caida" not in bot.texto


# ---------------------------------------------------------------- puestos: validacion inmediata
@pytest.mark.ac("AC-012-04")
@pytest.mark.parametrize("valor", ["0", "-3", "2.5", "2,5", "abc", "51", "100", "", "  ", "٣"])
def test_valor_invalido_se_rechaza_y_se_vuelve_a_pedir(valor: str) -> None:
    fake = Fake(puestos=3)
    bot = Bot(fake)
    bot.toca(teclados.CB_HP_MENU)
    bot.toca(teclados.CB_HP_PUESTOS)
    assert bot.escribe(valor) == P_VALOR
    assert "entero de 1 a 50" in bot.texto and bot.etiquetas == ["❌ Cancelar"]
    assert fake.veces("puestos") == 0 and fake.veces("sobrecupo") == 0
    assert bot.escribe("4") == P_CONF  # el flujo sigue vivo con un valor valido
    bot.toca(teclados.CB_HP_OK)
    assert fake.puestos == 4


@pytest.mark.ac("AC-012-04")
def test_limites_1_y_50_son_validos() -> None:
    fake = Fake(puestos=3)
    bot = Bot(fake)
    hasta_resumen(bot, "50")
    bot.toca(teclados.CB_HP_OK)
    hasta_resumen(bot, "1")
    assert fake.llamadas[-1][0] == "sobrecupo"


def test_puestos_invalidos_del_backend_tambien_se_traducen() -> None:
    fake = Fake(puestos=3)
    bot = Bot(fake)
    hasta_resumen(bot, "4")
    fake.err["puestos"] = PuestosInvalidos("Los puestos admiten como maximo 50")
    assert bot.toca(teclados.CB_HP_OK) == P_VALOR
    assert "maximo 50" in bot.texto and "Traceback" not in bot.texto


# ---------------------------------------------------------------- errores y reintento
@pytest.mark.ac("AC-012-09")
def test_error_al_guardar_conserva_el_valor_y_permite_reintentar() -> None:
    fake = Fake(puestos=3)
    bot = Bot(fake)
    hasta_resumen(bot, "6")
    fake.err["puestos"] = ErrorGuardado("fallo")
    assert bot.toca(teclados.CB_HP_OK) == P_CONF
    assert bot.texto == mensajes.HP_ERROR_GUARDADO and bot.etiquetas == ["✅ Guardar", "❌ Cancelar"]
    assert fake.puestos == 3
    del fake.err["puestos"]
    bot.toca(teclados.CB_HP_OK)  # reintento: no vuelve a pedir el dato
    assert fake.puestos == 6 and "pasaron de 3 a 6" in bot.texto


@pytest.mark.ac("AC-012-09")
def test_fallo_tecnico_inesperado_tambien_ofrece_reintentar_sin_traza() -> None:
    fake = Fake(puestos=3)
    bot = Bot(fake)
    hasta_resumen(bot, "6")
    fake.err["puestos"] = RuntimeError("password=secreto")
    assert bot.toca(teclados.CB_HP_OK) == P_CONF
    assert bot.texto == mensajes.HP_ERROR_GUARDADO and "secreto" not in bot.texto


# ---------------------------------------------------------------- permisos y aislamiento
@pytest.mark.ac("AC-012-07")
@pytest.mark.parametrize("rol", [Rol.CLIENTE, Rol.EMPLEADO])
def test_cliente_y_empleado_no_pueden_usar_los_callbacks_hp(rol: Rol) -> None:
    fake = Fake()
    fake.rol = rol
    bot = Bot(fake)
    bot.toca(teclados.CB_HP_MENU)
    assert bot.texto == errores.NO_AUTORIZADO
    bot.toca(teclados.CB_HP_PUESTOS)
    assert bot.texto == errores.NO_AUTORIZADO and bot.estado_hp is None
    with pytest.raises(AssertionError):  # callback forjado: fuera del flujo no hay handler que lo atienda
        bot.toca(teclados.CB_HP_OK)
    assert fake.veces("puestos") == 0


@pytest.mark.ac("AC-012-07")
def test_confirmar_sin_estado_no_guarda() -> None:
    fake = Fake()
    bot = Bot(fake)
    hasta_resumen(bot, "5")
    bot.data.clear()  # se pierde el estado en memoria (p. ej. reinicio del bot)
    bot.toca(teclados.CB_HP_OK)
    assert bot.texto == mensajes.HP_SESION_PERDIDA and fake.veces("puestos") == 0


@pytest.mark.ac("AC-012-08")
def test_solo_se_usa_el_lavadero_del_contexto_resuelto_y_no_hay_ids_en_pantalla() -> None:
    fake = Fake(puestos=3)
    fake.franjas = [franja(0, 9, 3)]
    bot = Bot(fake)
    hasta_resumen(bot, "1")
    bot.toca(teclados.CB_HP_OK)
    for ll in fake.llamadas:
        if ll[0] in ("sobrecupo", "puestos"):
            ctx = ll[1] if ll[0] == "sobrecupo" else ll[2]
            assert ctx.lavadero_id == LAV and ctx is fake.ctx
    bot.verificar_pantallas()
    assert not any(c.startswith("hp:") and len(c) > len("hp:menu") + 1 for c in bot.botones)


# ---------------------------------------------------------------- Cancelar
@pytest.mark.ac("AC-012-11")
def test_cancelar_en_pedir_valor_no_guarda_y_vuelve_al_menu() -> None:
    fake = Fake(puestos=3)
    bot = Bot(fake)
    bot.toca(teclados.CB_HP_MENU)
    bot.toca(teclados.CB_HP_PUESTOS)
    bot.toca(teclados.CB_CANCELAR)
    assert bot.textos[0] == mensajes.CANCELADO_SIN_CAMBIOS
    assert "Horarios y puestos" in bot.texto and bot.botones[0] == teclados.CB_HP_PUESTOS
    assert bot.estado_hp is None and fake.veces("puestos") == 0


@pytest.mark.ac("AC-012-11")
def test_cancelar_en_la_confirmacion_no_guarda_y_vuelve_al_menu() -> None:
    fake = Fake(puestos=3)
    fake.franjas = [franja(0, 9, 3)]
    bot = Bot(fake)
    hasta_resumen(bot, "1")
    bot.toca(teclados.CB_CANCELAR)
    assert bot.textos[0] == mensajes.CANCELADO_SIN_CAMBIOS and "Horarios y puestos" in bot.texto
    assert fake.veces("puestos") == 0 and fake.puestos == 3 and bot.estado_hp is None


@pytest.mark.ac("AC-012-11")
def test_cancelar_por_comando_en_cada_paso() -> None:
    for paso in ("valor", "conf"):
        fake = Fake(puestos=3)
        bot = Bot(fake)
        bot.toca(teclados.CB_HP_MENU)
        bot.toca(teclados.CB_HP_PUESTOS)
        if paso == "conf":
            bot.escribe("5")
        bot.escribe("/cancelar")
        assert bot.textos[0] == mensajes.CANCELADO_SIN_CAMBIOS and fake.veces("puestos") == 0


@pytest.mark.ac("AC-012-11")
def test_cancelar_desde_el_menu_sube_al_menu_principal() -> None:
    bot = Bot(Fake())
    bot.toca(teclados.CB_HP_MENU)
    bot.toca(teclados.CB_CANCELAR)
    assert bot.texto == mensajes.MENU_PRINCIPAL
    assert "🕒 Horarios y puestos" in bot.etiquetas


@pytest.mark.ac("AC-012-11")
def test_texto_tras_cancelar_no_sigue_un_paso_viejo() -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.toca(teclados.CB_HP_MENU)
    bot.toca(teclados.CB_HP_PUESTOS)
    bot.toca(teclados.CB_CANCELAR)
    with pytest.raises(AssertionError):  # el conversation ya no espera texto
        bot.escribe("5")
    assert fake.veces("puestos") == 0


# ---------------------------------------------------------------- horario (SPEC-009) desde este menu
@pytest.mark.ac("AC-012-12")
def test_horario_de_atencion_abre_y_guarda_con_el_flujo_de_spec009() -> None:
    fake = Fake()
    bot = Bot(fake, con_admin=True)
    bot.toca(teclados.CB_HP_MENU)
    bot.toca(teclados.CB_CFG_HORARIO)
    assert "Horario actual" in bot.texto and teclados.CB_CFG_DIA + "0" in bot.botones
    bot.toca(f"{teclados.CB_CFG_DIA}0")
    bot.escribe("08:00-12:00, 14:00-18:00")
    assert "quedara el horario" in bot.texto
    bot.toca(teclados.CB_CFG_GUARDAR)
    assert fake.veces("horario") == 1
    cmd = next(ll for ll in fake.llamadas if ll[0] == "horario")[1]
    assert cmd.dias[0].tramos == (T(time(8), time(12)), T(time(14), time(18)))


@pytest.mark.ac("AC-012-11")
def test_cancelar_el_horario_iniciado_desde_aqui_vuelve_a_horarios_y_puestos() -> None:
    fake = Fake()
    bot = Bot(fake, con_admin=True)
    bot.toca(teclados.CB_HP_MENU)
    bot.toca(teclados.CB_CFG_HORARIO)
    bot.toca(teclados.CB_CANCELAR)
    assert bot.textos[0] == mensajes.HORARIO_CANCELADO == "↩️ Listo, no se hizo ningún cambio."  # literal de AC-012-11 + emoji
    assert "Horarios y puestos" in bot.texto and bot.botones[0] == teclados.CB_HP_PUESTOS
    assert fake.veces("horario") == 0


def test_cancelar_el_horario_iniciado_desde_configuracion_vuelve_a_configuracion() -> None:
    fake = Fake()
    bot = Bot(fake, con_admin=True)
    bot.toca(teclados.CB_CFG_MENU)
    bot.toca(teclados.CB_CFG_HORARIO)
    bot.toca(teclados.CB_CANCELAR)
    assert mensajes.CFG_MENU in bot.texto
