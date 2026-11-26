"""API publica de notificaciones (SPEC-005).

Uso desde la interfaz de Telegram (telegram-dev):
- Tras el commit de una reserva y SOLO si hubo cambio real (`ya_registrada`, `ya_modificada`, `ya_cancelada`
  en False), el handler llama en un hilo a `avisar_sin_fallar(api.al_confirmar | al_modificar | al_cancelar,
  ctx, reserva.id)`; nunca revierte la reserva ni muestra error al usuario (DEC-079, AC-005-16).
- Job (DEC-078, P05-05): en `post_init`, `asyncio.create_task(ejecutar_periodicamente(api.procesador(
  EnviadorTelegram(bot)), INTERVALO_SEGUNDOS))`; cancelar la tarea al cerrar. `EnviadorTelegram` implementa
  `EnviadorMensajes` y compone el texto con `mensajes.py` desde `AvisoDto`.
"""
from dataclasses import dataclass

from src.modules.notificaciones.application.bucle import (
    INTERVALO_SEGUNDOS,
    PRIMERA_ESPERA_SEGUNDOS,
    ProcesarPendientes,
    ejecutar_periodicamente,
)
from src.modules.notificaciones.application.casos_uso import (
    AlCancelar,
    AlConfirmar,
    AlModificar,
    ReclamarPendientes,
    RegistrarResultado,
    avisar_sin_fallar,
)
from src.modules.notificaciones.application.dto import AvisoDto, ProgramacionDto, ResumenTickDto
from src.modules.notificaciones.application.puertos import EnviadorMensajes
from src.modules.notificaciones.domain.errores import AvisoNoAplicable, ErrorGuardado
from src.modules.notificaciones.domain.modelo import (
    LOTE,
    MAX_INTENTOS,
    EstadoAviso,
    ResultadoEnvio,
    TipoAviso,
)


@dataclass(frozen=True)
class NotificacionesApi:
    al_confirmar: AlConfirmar  # (ctx, reserva_id) -> ProgramacionDto
    al_modificar: AlModificar  # (ctx, reserva_id) -> ProgramacionDto
    al_cancelar: AlCancelar  # (ctx, reserva_id) -> ProgramacionDto
    reclamar_pendientes: ReclamarPendientes  # (limite=20) -> list[AvisoDto]
    registrar_resultado: RegistrarResultado  # (aviso, ResultadoEnvio) -> EstadoAviso

    def procesador(self, enviador: EnviadorMensajes, limite: int = LOTE) -> ProcesarPendientes:
        """Un tick del job con el adaptador de envio dado (async: `await procesador()`)."""
        return ProcesarPendientes(self.reclamar_pendientes, self.registrar_resultado, enviador, limite)


__all__ = [
    "INTERVALO_SEGUNDOS", "LOTE", "MAX_INTENTOS", "PRIMERA_ESPERA_SEGUNDOS", "AlCancelar", "AlConfirmar",
    "AlModificar", "AvisoDto", "AvisoNoAplicable", "EnviadorMensajes", "ErrorGuardado", "EstadoAviso",
    "NotificacionesApi", "ProcesarPendientes", "ProgramacionDto", "ReclamarPendientes", "RegistrarResultado",
    "ResultadoEnvio", "ResumenTickDto", "TipoAviso", "avisar_sin_fallar", "ejecutar_periodicamente",
]
