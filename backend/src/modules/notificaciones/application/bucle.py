"""Job de avisos (DEC-078, P05-05): un bucle `asyncio` sin APScheduler. La interfaz de Telegram lo arranca en
`post_init` con `asyncio.create_task(ejecutar_periodicamente(procesar, 30))` y lo cancela al cerrar.

Este modulo no importa telegram: el envio real entra por el puerto `EnviadorMensajes`."""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable

from src.modules.notificaciones.application.casos_uso import ReclamarPendientes, RegistrarResultado
from src.modules.notificaciones.application.dto import ResumenTickDto
from src.modules.notificaciones.application.puertos import EnviadorMensajes
from src.modules.notificaciones.domain.modelo import LOTE, ResultadoEnvio

log = logging.getLogger(__name__)

INTERVALO_SEGUNDOS = 30.0  # DEC-078 (RNF-005-03: entrega en 1 minuto como maximo)
PRIMERA_ESPERA_SEGUNDOS = 5.0


class ProcesarPendientes:
    """Un tick: reclama (en un hilo), envia cada aviso por el puerto y registra el resultado (en un hilo).
    Un fallo con un aviso no detiene a los demas (AC-005-09)."""

    def __init__(
        self, reclamar: ReclamarPendientes, registrar: RegistrarResultado, enviador: EnviadorMensajes,
        limite: int = LOTE,
    ) -> None:
        self._reclamar, self._registrar, self._enviador, self._limite = reclamar, registrar, enviador, limite

    async def __call__(self) -> ResumenTickDto:
        avisos = await asyncio.to_thread(self._reclamar, self._limite)
        resumen = ResumenTickDto(reclamados=len(avisos))
        for aviso in avisos:
            try:
                resultado = await self._enviador.enviar(aviso)
            except Exception as exc:  # noqa: BLE001 - excepcion no traducida por el adaptador: transitoria
                log.warning("Aviso %s: error al enviar (%s)", aviso.aviso_id, type(exc).__name__)
                resultado = ResultadoEnvio.ERROR_TRANSITORIO
            try:
                estado = await asyncio.to_thread(self._registrar, aviso, resultado)
            except Exception as exc:  # noqa: BLE001 - la fila arrendada se reintentara (al menos una vez)
                log.warning(
                    "Aviso %s: no se pudo registrar el resultado (%s)", aviso.aviso_id, type(exc).__name__
                )
                continue
            resumen = resumen.con(estado)
        return resumen


async def ejecutar_periodicamente(
    tarea: Callable[[], Awaitable[object]],
    intervalo: float = INTERVALO_SEGUNDOS,
    primera_espera: float = PRIMERA_ESPERA_SEGUNDOS,
    ciclos: int | None = None,
) -> None:
    """Ejecuta `tarea` cada `intervalo` segundos (primero tras `primera_espera`). Un error dentro de un tick
    se registra y NO detiene los siguientes (AC-005-15); `asyncio.CancelledError` si lo detiene (cierre del
    bot). `ciclos` limita las vueltas (pruebas); None = para siempre."""
    await asyncio.sleep(primera_espera)
    hechos = 0
    while ciclos is None or hechos < ciclos:
        try:
            await tarea()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - sin traza: los parametros SQL podrian traer datos personales
            log.error("Error inesperado en el job de avisos (%s); sigue en el proximo tick",
            type(exc).__name__)
        hechos += 1
        if ciclos is None or hechos < ciclos:
            await asyncio.sleep(intervalo)
