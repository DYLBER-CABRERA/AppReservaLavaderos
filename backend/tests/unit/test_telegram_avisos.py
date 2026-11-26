"""Avisos al cliente del lado de Telegram (SPEC-005): adaptador EnviadorTelegram, textos, arranque y cierre del
job y el pedido de avisos desde los handlers de reservar (SPEC-003), modificar/cancelar (SPEC-004) y la gestion
del administrador (SPEC-008). Nunca se usa el API real de Telegram: un bot falso registra los envios."""
from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from telegram.error import BadRequest, Forbidden, NetworkError, RetryAfter, TimedOut

from src.interfaces.telegram import mensajes, teclados
from src.interfaces.telegram.app import crear_aplicacion
from src.interfaces.telegram.avisos import (
    TAREA,
    EnviadorTelegram,
    detener_avisos,
    iniciar_avisos,
    pedir_aviso,
    texto_aviso,
)
from src.interfaces.telegram.handlers.agenda import crear_handlers_agenda
from src.interfaces.telegram.handlers.mis_reservas import crear_handlers_mis_reservas
from src.interfaces.telegram.handlers.navegacion import crear_handlers_navegacion
from src.interfaces.telegram.handlers.reservas import crear_handlers_reservas
from src.modules.notificaciones.application import AvisoDto, ResultadoEnvio, TipoAviso
from src.shared.clock import RelojFalso
from src.shared.contexto import Contexto, Rol
from tests.helpers_telegram import UUID_RE
from tests.helpers_telegram import Bot as BotBase
from tests.unit import test_telegram_cambios_reservas as t004
from tests.unit import test_telegram_gestion_negocio as t008
from tests.unit import test_telegram_reservas as t003

TID = 987654321


def aviso(tipo: TipoAviso, **kw: Any) -> AvisoDto:
    datos: dict[str, Any] = {
        "aviso_id": uuid4(), "lavadero_id": uuid4(), "tipo": tipo, "intentos": 1, "telegram_id": TID,
        "lavadero_nombre": "Lavadero Centro", "servicio_nombre": "Lavado completo",
        "tipo_vehiculo_nombre": "Auto", "inicio": datetime(2026, 11, 24, 15, 0, tzinfo=UTC),  # 10:00 Bogota
        "fin": datetime(2026, 11, 24, 16, 0, tzinfo=UTC), "zona_horaria": "America/Bogota",
        "precio": Decimal("15000"), "duracion_minutos": 60,
    }
    datos.update(kw)
    return AvisoDto(**datos)


class BotFalso:
    """Sustituto del `Bot` de python-telegram-bot: registra los envios o lanza el error indicado."""

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.enviados: list[tuple[int, str]] = []

    async def send_message(self, chat_id: int, text: str) -> None:
        if self.error is not None:
            raise self.error
        self.enviados.append((chat_id, text))


def enviar(a: AvisoDto, error: Exception | None = None) -> tuple[ResultadoEnvio, BotFalso]:
    bot = BotFalso(error)
    return asyncio.run(EnviadorTelegram(bot).enviar(a)), bot


# ---------------------------------------------------------------- textos (AC-005-01, 02, 03, 14)
@pytest.mark.ac("AC-005-01")
def test_la_confirmacion_lleva_servicio_tipo_fecha_hora_local_y_precio() -> None:
    texto = texto_aviso(aviso(TipoAviso.CONFIRMACION))
    assert texto.startswith("✅ Tu reserva quedó confirmada.")
    for parte in ("Lavadero Centro", "Servicio: Lavado completo", "Vehículo: Auto", "24/11/2026 10:00", "$15.000"):
        assert parte in texto


@pytest.mark.ac("AC-005-02")
@pytest.mark.parametrize("tipo", [TipoAviso.RECORDATORIO_1, TipoAviso.RECORDATORIO_2])
def test_los_recordatorios_llevan_la_cita_sin_precio(tipo: TipoAviso) -> None:
    texto = texto_aviso(aviso(tipo))
    assert texto.startswith("⏰ Recordatorio de tu reserva.") and "24/11/2026 10:00" in texto
    assert "$" not in texto


@pytest.mark.ac("AC-005-03")
def test_cambio_y_cancelacion_tienen_su_texto_con_la_fecha_vigente() -> None:
    cambio = texto_aviso(aviso(TipoAviso.CAMBIO))
    cancelacion = texto_aviso(aviso(TipoAviso.CANCELACION))
    assert cambio.startswith("🔄 Tu reserva cambió de fecha.") and "Nueva fecha: 24/11/2026 10:00" in cambio
    assert cancelacion.startswith("❌ Tu reserva fue cancelada.") and "Fecha: 24/11/2026 10:00" in cancelacion
    assert "$" not in cambio and "$" not in cancelacion


@pytest.mark.ac("AC-005-14")
@pytest.mark.parametrize("tipo", list(TipoAviso))
def test_ningun_aviso_lleva_uuid_ni_supera_4096_y_usa_la_zona_del_lavadero(tipo: TipoAviso) -> None:
    largo = "x" * 5000
    a = aviso(tipo, lavadero_nombre=largo, servicio_nombre=largo, tipo_vehiculo_nombre=largo,
              zona_horaria="Asia/Tokyo")
    texto = texto_aviso(a)
    assert UUID_RE.search(texto) is None and str(a.aviso_id) not in texto and str(a.lavadero_id) not in texto
    assert len(texto) <= 4096
    assert "25/11/2026 00:00" in texto  # 15:00 UTC en Tokio
    assert texto.encode("utf-8").decode("utf-8") == texto and "Ã" not in texto  # sin mojibake


# ---------------------------------------------------------------- envio (AC-005-08, 09, 10, 14)
@pytest.mark.ac("AC-005-08")
@pytest.mark.ac("AC-005-14")
def test_el_enviador_manda_un_solo_mensaje_y_solo_al_cliente_dueno() -> None:
    resultado, bot = enviar(aviso(TipoAviso.CONFIRMACION))
    assert resultado is ResultadoEnvio.ENVIADO
    assert len(bot.enviados) == 1 and bot.enviados[0][0] == TID


@pytest.mark.ac("AC-005-09")
def test_bot_bloqueado_se_informa_como_bloqueado_sin_datos_personales(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    resultado, _ = enviar(aviso(TipoAviso.RECORDATORIO_1), Forbidden("Forbidden: bot was blocked by the user"))
    assert resultado is ResultadoEnvio.BLOQUEADO
    assert str(TID) not in caplog.text and "Lavado completo" not in caplog.text


@pytest.mark.ac("AC-005-10")
@pytest.mark.parametrize(
    "error", [TimedOut(), NetworkError("red"), RetryAfter(5), BadRequest("Bad Gateway")],
)
def test_errores_de_red_o_de_telegram_son_transitorios(error: Exception, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    resultado, bot = enviar(aviso(TipoAviso.CAMBIO), error)
    assert resultado is ResultadoEnvio.ERROR_TRANSITORIO and not bot.enviados
    assert str(TID) not in caplog.text


# ---------------------------------------------------------------- job (AC-005-15)
class NotificacionesFalsas:
    def __init__(self, falla_en: int | None = None) -> None:
        self.ticks = 0
        self.enviadores: list[Any] = []
        self.falla_en = falla_en
        self.llamadas: list[tuple[str, Contexto, UUID]] = []
        self.fallar_programacion = False

    def procesador(self, enviador: Any) -> Any:
        self.enviadores.append(enviador)

        async def tick() -> None:
            self.ticks += 1
            if self.ticks == self.falla_en:
                raise RuntimeError("tick roto")

        return tick

    def _programar(self, nombre: str) -> Any:
        def fn(ctx: Contexto, rid: UUID) -> None:
            self.llamadas.append((nombre, ctx, rid))
            if self.fallar_programacion:
                raise RuntimeError("bd caida")

        return fn

    @property
    def al_confirmar(self) -> Any:
        return self._programar("al_confirmar")

    @property
    def al_modificar(self) -> Any:
        return self._programar("al_modificar")

    @property
    def al_cancelar(self) -> Any:
        return self._programar("al_cancelar")

    def veces(self, nombre: str) -> int:
        return sum(1 for ll in self.llamadas if ll[0] == nombre)


def _aplicacion() -> Any:
    return SimpleNamespace(bot=SimpleNamespace(set_my_commands=AsyncMock()), bot_data={})


@pytest.mark.ac("AC-005-15")
def test_el_job_arranca_con_el_enviador_de_telegram_sigue_tras_un_error_y_se_cancela_limpio() -> None:
    notif = NotificacionesFalsas(falla_en=2)
    app = _aplicacion()

    async def escenario() -> asyncio.Task[None]:
        tarea = iniciar_avisos(app, notif, intervalo=0.01, primera_espera=0)  # type: ignore[arg-type]
        await asyncio.sleep(0.1)
        await detener_avisos(app)
        await detener_avisos(app)  # idempotente
        return tarea

    tarea = asyncio.run(escenario())
    assert notif.ticks >= 3  # el error del segundo tick no detuvo los siguientes
    assert isinstance(notif.enviadores[0], EnviadorTelegram) and notif.enviadores[0]._bot is app.bot
    assert tarea.cancelled() and TAREA not in app.bot_data


@pytest.mark.ac("AC-005-15")
def test_crear_aplicacion_registra_el_arranque_y_el_cierre_del_job() -> None:
    notif = NotificacionesFalsas()
    tg = crear_aplicacion("123:ABC", t008.Fake().apis()[0], notificaciones=notif)  # type: ignore[arg-type]
    app = _aplicacion()

    async def escenario() -> tuple[bool, bool]:
        await tg.post_init(app)
        corriendo = not app.bot_data[TAREA].done()
        await tg.post_stop(app)
        return corriendo, TAREA in app.bot_data

    corriendo, sigue = asyncio.run(escenario())
    assert corriendo and not sigue
    app.bot.set_my_commands.assert_awaited_once()


def test_sin_notificaciones_no_se_arranca_ningun_job() -> None:
    tg = crear_aplicacion("123:ABC", t008.Fake().apis()[0])  # type: ignore[arg-type]
    app = _aplicacion()
    asyncio.run(tg.post_init(app))
    assert TAREA not in app.bot_data
    asyncio.run(tg.post_stop(app))


@pytest.mark.ac("AC-005-16")
def test_pedir_aviso_nunca_lanza() -> None:
    def rota(ctx: Contexto, rid: UUID) -> None:
        raise RuntimeError("x")

    ctx = Contexto(uuid4(), uuid4(), Rol.CLIENTE)
    assert asyncio.run(pedir_aviso(rota, ctx, uuid4())) is False
    assert asyncio.run(pedir_aviso(None, ctx, uuid4())) is False
    assert asyncio.run(pedir_aviso(lambda c, r: None, ctx, uuid4())) is True


# ---------------------------------------------------------------- reservar (SPEC-003): aviso de confirmacion
class BotReserva(t003.Bot):
    def __init__(self, fake: t003.Fake, notif: NotificacionesFalsas) -> None:
        super().__init__(fake)
        ident, cat, cfg, res = fake.apis()
        (self.conv,) = crear_handlers_reservas(ident, cat, cfg, res, RelojFalso(t003.AHORA), notif)  # type: ignore[arg-type]


def _confirmar(bot: BotReserva) -> str:
    t003.hasta_resumen(bot)
    ok = bot.boton_con(teclados.CB_RV_OK)
    bot.enviar(ok)
    return ok


@pytest.mark.ac("AC-005-01")
def test_reservar_pide_un_solo_aviso_de_confirmacion_y_no_en_el_doble_toque() -> None:
    notif = NotificacionesFalsas()
    fake = t003.Fake()
    bot = BotReserva(fake, notif)
    ok = _confirmar(bot)
    assert bot.texto.startswith("✅ Reserva confirmada")
    assert notif.veces("al_confirmar") == 1
    _, ctx, rid = notif.llamadas[0]
    assert ctx.rol is Rol.CLIENTE and rid == next(iter(fake.token_visto.values())).id
    bot.enviar(ok)  # doble toque: "ya estaba registrada"
    assert bot.texto.startswith("⚠️ Tu reserva ya estaba registrada") and notif.veces("al_confirmar") == 1


@pytest.mark.ac("AC-005-16")
def test_si_falla_el_aviso_la_reserva_se_confirma_igual() -> None:
    notif = NotificacionesFalsas()
    notif.fallar_programacion = True
    bot = BotReserva(t003.Fake(), notif)
    _confirmar(bot)
    assert bot.texto.startswith("✅ Reserva confirmada") and notif.veces("al_confirmar") == 1


# ---------------------------------------------------------------- modificar y cancelar (SPEC-004)
class BotCliente(BotBase):
    def __init__(self, fake: t004.Fake, notif: NotificacionesFalsas) -> None:
        ident, cfg, res = fake.apis()
        super().__init__(
            [*crear_handlers_mis_reservas(ident, res, cfg, RelojFalso(t004.AHORA), notif),  # type: ignore[arg-type]
             *crear_handlers_navegacion(ident)],
            data={"lavadero_activo": str(t004.LAV)},
        )
        self.fake = fake


@pytest.mark.ac("AC-004-19")
@pytest.mark.ac("AC-004-01")
@pytest.mark.ac("AC-005-03")
def test_modificar_del_cliente_pide_el_aviso_de_cambio_una_vez() -> None:
    notif = NotificacionesFalsas()
    f = t004.Fake()
    bot = BotCliente(f, notif)
    bot.toca(f"{teclados.CB_MR_MOD}{f.rid}")
    bot.toca(f"{teclados.CB_MR_MFECHA}{t004.MARTES.isoformat()}")
    bot.toca(f"{teclados.CB_MR_HORA}1100")
    ok = bot.botones[0]
    bot.toca(ok)
    assert bot.texto.startswith(mensajes.MR_MOD_HECHA)
    assert notif.veces("al_modificar") == 1 and notif.llamadas[0][2] == f.rid
    bot.toca(ok)  # doble toque: "ya estaba modificada", sin aviso (DEC-063)
    assert bot.texto.startswith(mensajes.MR_MOD_YA) and notif.veces("al_modificar") == 1


@pytest.mark.ac("AC-004-19")
@pytest.mark.ac("AC-004-06")
@pytest.mark.ac("AC-005-03")
def test_cancelar_del_cliente_pide_el_aviso_de_cancelacion_una_vez_y_un_fallo_no_revierte() -> None:
    notif = NotificacionesFalsas()
    notif.fallar_programacion = True
    f = t004.Fake()
    bot = BotCliente(f, notif)
    bot.toca(f"{teclados.CB_MR_CX}{f.rid}")
    bot.toca(f"{teclados.CB_MR_COK}{f.rid}")
    assert bot.texto.startswith(mensajes.MR_CX_HECHA) and f.estado == t004.EstadoReserva.CANCELADA.value
    assert notif.veces("al_cancelar") == 1
    bot.toca(f"{teclados.CB_MR_COK}{f.rid}")
    assert bot.texto.startswith(mensajes.MR_CX_YA) and notif.veces("al_cancelar") == 1


@pytest.mark.ac("AC-004-19")
def test_sin_cambio_por_error_no_se_pide_aviso() -> None:
    notif = NotificacionesFalsas()
    f = t004.Fake()
    f.err["confirmar_cx"] = t004.ErrorGuardado("bd")
    bot = BotCliente(f, notif)
    bot.toca(f"{teclados.CB_MR_CX}{f.rid}")
    bot.toca(f"{teclados.CB_MR_COK}{f.rid}")
    assert bot.texto == mensajes.MR_CX_ERROR_GUARDADO and not notif.llamadas


# ---------------------------------------------------------------- gestion del administrador (SPEC-008)
class BotAdmin(BotBase):
    def __init__(self, fake: t008.Fake, notif: NotificacionesFalsas) -> None:
        ident, cfg, res = fake.apis()
        super().__init__(
            [*crear_handlers_agenda(ident, res, cfg, RelojFalso(t008.AHORA), notif),  # type: ignore[arg-type]
             *crear_handlers_navegacion(ident)],
            data={"lavadero_activo": str(t008.LAV)},
        )
        self.fake = fake


@pytest.mark.ac("AC-008-17")
@pytest.mark.ac("AC-005-03")
def test_el_administrador_al_modificar_pide_el_aviso_al_cliente_una_vez() -> None:
    notif = NotificacionesFalsas()
    f = t008.Fake()
    bot = BotAdmin(f, notif)
    bot.toca(f"ag:mod:{f.rid}")
    bot.toca(f"ag:md:{t008.MANANA.isoformat()}")
    bot.toca("ag:h:1030")
    bot.toca(t008.mok(f, 10, 30))
    assert bot.texto.startswith(mensajes.AG_MOD_HECHA)
    assert notif.veces("al_modificar") == 1
    _, ctx, rid = notif.llamadas[0]
    assert ctx.rol is Rol.ADMINISTRADOR and rid == f.rid
    bot.toca(t008.mok(f, 10, 30))
    assert bot.texto.startswith(mensajes.AG_MOD_YA) and notif.veces("al_modificar") == 1


@pytest.mark.ac("AC-008-17")
@pytest.mark.ac("AC-008-01")
def test_el_administrador_al_cancelar_pide_el_aviso_y_un_fallo_no_revierte_la_cancelacion() -> None:
    notif = NotificacionesFalsas()
    notif.fallar_programacion = True  # p. ej. el cliente bloqueo el bot o la outbox fallo
    f = t008.Fake()
    bot = BotAdmin(f, notif)
    bot.toca(f"ag:cx:{f.rid}")
    bot.toca(f"ag:cok:{f.rid}")
    assert bot.texto.startswith(mensajes.AG_CX_HECHA) and f.estado == t008.CANC
    assert notif.veces("al_cancelar") == 1
    bot.toca(f"ag:cok:{f.rid}")
    assert bot.texto.startswith(mensajes.AG_CX_YA) and notif.veces("al_cancelar") == 1
