"""SPEC-005: reglas puras de los avisos (plan de recordatorios, vigencia al enviar, reintentos)."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from src.modules.notificaciones.domain.modelo import (
    ESPERA_REINTENTO,
    MAX_INTENTOS,
    Aviso,
    EstadoAviso,
    ResultadoEnvio,
    SituacionReserva,
    TipoAviso,
    debe_enviarse,
    estado_tras_envio,
    plan_recordatorios,
)

AHORA = datetime(2030, 3, 4, 13, 0, tzinfo=UTC)


def _aviso(tipo: TipoAviso, programado: datetime = AHORA, intentos: int = 0) -> Aviso:
    return Aviso(uuid4(), uuid4(), uuid4(), tipo, programado, EstadoAviso.PENDIENTE, intentos)


def _vigente(inicio: datetime = AHORA + timedelta(hours=5), confirmada: bool = True) -> SituacionReserva:
    return SituacionReserva(confirmada, inicio, True)


@pytest.mark.ac("AC-005-02")
def test_plan_de_recordatorios_24_y_1_hora_antes() -> None:
    inicio = AHORA + timedelta(days=3)
    plan = plan_recordatorios(inicio, AHORA, 24, 1)
    assert [(p.tipo, p.programado_para) for p in plan] == [
        (TipoAviso.RECORDATORIO_1, inicio - timedelta(hours=24)),
        (TipoAviso.RECORDATORIO_2, inicio - timedelta(hours=1)),
    ]


@pytest.mark.ac("AC-005-05")
def test_cita_cercana_solo_programa_los_recordatorios_futuros_y_el_limite_es_inclusivo() -> None:
    plan = plan_recordatorios(AHORA + timedelta(hours=1, minutes=30), AHORA, 24, 1)
    assert [p.tipo for p in plan] == [TipoAviso.RECORDATORIO_2]
    plan = plan_recordatorios(AHORA + timedelta(hours=24), AHORA, 24, 1)
    assert plan[0].tipo is TipoAviso.RECORDATORIO_1 and plan[0].programado_para == AHORA
    assert plan_recordatorios(AHORA + timedelta(minutes=30), AHORA, 24, 1) == []


@pytest.mark.ac("AC-005-06")
def test_plan_usa_los_avisos_configurados() -> None:
    inicio = AHORA + timedelta(days=5)
    plan = plan_recordatorios(inicio, AHORA, 48, 3)
    assert [p.programado_para for p in plan] == [inicio - timedelta(hours=48), inicio - timedelta(hours=3)]


@pytest.mark.ac("AC-005-07")
@pytest.mark.parametrize("tipo", [TipoAviso.RECORDATORIO_1, TipoAviso.RECORDATORIO_2])
def test_recordatorio_de_reserva_no_vigente_no_se_envia(tipo: TipoAviso) -> None:
    a = _aviso(tipo)
    assert debe_enviarse(a, _vigente(), AHORA) is True
    assert debe_enviarse(a, _vigente(confirmada=False), AHORA) is False  # cancelada, finalizada, en atencion
    assert debe_enviarse(a, None, AHORA) is False  # inexistente
    assert debe_enviarse(a, _vigente(inicio=AHORA), AHORA) is False  # la cita ya llego
    assert debe_enviarse(a, _vigente(inicio=AHORA - timedelta(hours=1)), AHORA) is False


@pytest.mark.ac("AC-005-11")
def test_recordatorio_con_mas_de_15_min_de_retraso_se_anula_y_los_demas_avisos_se_envian() -> None:
    tarde = AHORA - timedelta(minutes=15, seconds=1)
    assert debe_enviarse(_aviso(TipoAviso.RECORDATORIO_1, AHORA - timedelta(minutes=15)), _vigente(), AHORA)
    assert not debe_enviarse(_aviso(TipoAviso.RECORDATORIO_1, tarde), _vigente(), AHORA)
    assert debe_enviarse(_aviso(TipoAviso.RECORDATORIO_1, tarde, intentos=1), _vigente(), AHORA)  # reintento
    for tipo in (TipoAviso.CONFIRMACION, TipoAviso.CAMBIO, TipoAviso.CANCELACION):
        assert debe_enviarse(_aviso(tipo, AHORA - timedelta(hours=6)), _vigente(confirmada=False), AHORA)


@pytest.mark.ac("AC-005-13")
def test_reserva_inexistente_o_sin_destinatario_anula_cualquier_aviso() -> None:
    for tipo in TipoAviso:
        assert debe_enviarse(_aviso(tipo), None, AHORA) is False
        assert debe_enviarse(_aviso(tipo), SituacionReserva(True, AHORA + timedelta(days=1), False), AHORA) is False


@pytest.mark.ac("AC-005-08")
def test_envio_correcto_queda_enviado_con_fecha() -> None:
    t = estado_tras_envio(ResultadoEnvio.ENVIADO, 1, AHORA)
    assert (t.estado, t.enviado_en, t.reintentar_en) == (EstadoAviso.ENVIADO, AHORA, None)


@pytest.mark.ac("AC-005-09")
def test_bot_bloqueado_queda_fallido_sin_reintentos() -> None:
    t = estado_tras_envio(ResultadoEnvio.BLOQUEADO, 1, AHORA)
    assert (t.estado, t.reintentar_en) == (EstadoAviso.FALLIDO, None)


@pytest.mark.ac("AC-005-10")
def test_error_transitorio_reintenta_a_los_60_s_hasta_3_intentos() -> None:
    assert MAX_INTENTOS == 3 and ESPERA_REINTENTO == timedelta(seconds=60)
    for intentos in (1, 2):
        t = estado_tras_envio(ResultadoEnvio.ERROR_TRANSITORIO, intentos, AHORA)
        assert (t.estado, t.reintentar_en) == (EstadoAviso.PENDIENTE, AHORA + timedelta(seconds=60))
    assert estado_tras_envio(ResultadoEnvio.ERROR_TRANSITORIO, 3, AHORA).estado is EstadoAviso.FALLIDO


@pytest.mark.ac("AC-005-17")
def test_tipos_y_estados_del_aviso() -> None:
    assert [t.value for t in TipoAviso] == ["confirmacion", "recordatorio_1", "recordatorio_2", "cambio", "cancelacion"]
    assert [e.value for e in EstadoAviso] == ["pendiente", "enviado", "fallido", "anulado"]
