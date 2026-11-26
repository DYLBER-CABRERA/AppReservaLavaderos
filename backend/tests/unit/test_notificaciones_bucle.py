"""SPEC-005: job de avisos sin APScheduler (P05-05). Bucle asyncio y tick con dobles (sin base de datos)."""
from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from src.modules.notificaciones.application import (
    AvisoDto,
    EstadoAviso,
    ProcesarPendientes,
    ResultadoEnvio,
    TipoAviso,
    ejecutar_periodicamente,
)

AHORA = datetime(2030, 3, 4, 13, 0, tzinfo=UTC)


def _aviso(telegram_id: int) -> AvisoDto:
    return AvisoDto(uuid4(), uuid4(), TipoAviso.CONFIRMACION, 1, telegram_id, "Lav", "Srv", "Tipo", AHORA, AHORA,
                    "America/Bogota", Decimal("1000"), 60)


@pytest.mark.ac("AC-005-15")
def test_un_error_en_un_tick_se_registra_y_no_detiene_los_siguientes(caplog):
    llamadas: list[int] = []

    async def tarea() -> None:
        llamadas.append(1)
        if len(llamadas) == 2:
            raise RuntimeError("telegram_id 555 en el mensaje")

    with caplog.at_level(logging.ERROR):
        asyncio.run(ejecutar_periodicamente(tarea, intervalo=0, primera_espera=0, ciclos=4))
    assert len(llamadas) == 4
    assert "RuntimeError" in caplog.text and "555" not in caplog.text  # sin el mensaje (datos personales)


@pytest.mark.ac("AC-005-15")
def test_el_bucle_se_detiene_al_cancelar_la_tarea():
    async def escenario() -> int:
        n = 0

        async def tarea() -> None:
            nonlocal n
            n += 1

        t = asyncio.create_task(ejecutar_periodicamente(tarea, intervalo=0.01, primera_espera=0))
        await asyncio.sleep(0.05)
        t.cancel()
        with pytest.raises(asyncio.CancelledError):
            await t
        return n

    assert asyncio.run(escenario()) >= 2


@pytest.mark.ac("AC-005-09")
def test_un_aviso_que_falla_no_frena_a_los_demas():
    avisos = [_aviso(1), _aviso(2), _aviso(3)]
    registrados: list[tuple[int, ResultadoEnvio]] = []

    class Enviador:
        async def enviar(self, aviso: AvisoDto) -> ResultadoEnvio:
            if aviso.telegram_id == 1:
                raise ConnectionError("red")  # excepcion no traducida: transitoria
            return ResultadoEnvio.BLOQUEADO if aviso.telegram_id == 2 else ResultadoEnvio.ENVIADO

    def registrar(aviso: AvisoDto, res: ResultadoEnvio) -> EstadoAviso:
        registrados.append((aviso.telegram_id, res))
        return {ResultadoEnvio.ENVIADO: EstadoAviso.ENVIADO, ResultadoEnvio.BLOQUEADO: EstadoAviso.FALLIDO,
                ResultadoEnvio.ERROR_TRANSITORIO: EstadoAviso.PENDIENTE}[res]

    proc = ProcesarPendientes(lambda limite: avisos, registrar, Enviador())  # type: ignore[arg-type]
    resumen = asyncio.run(proc())
    assert registrados == [(1, ResultadoEnvio.ERROR_TRANSITORIO), (2, ResultadoEnvio.BLOQUEADO),
                           (3, ResultadoEnvio.ENVIADO)]
    assert (resumen.reclamados, resumen.enviados, resumen.fallidos, resumen.reintentos) == (3, 1, 1, 1)
