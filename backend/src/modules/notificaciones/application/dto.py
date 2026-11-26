"""DTOs de notificaciones (SPEC-005)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from src.modules.notificaciones.domain.modelo import EstadoAviso, TipoAviso


@dataclass(frozen=True, slots=True)
class AvisoDto:
    """Aviso listo para enviar (DEC-084). Datos ACTUALES de la reserva, leidos con el `lavadero_id` de la fila
    (DEC-085). `aviso_id` y `lavadero_id` solo sirven para registrar el resultado: nunca se muestran
    (AC-005-14). `inicio`/`fin` vienen en la zona del lavadero; `precio` solo se muestra en la
    confirmacion."""

    aviso_id: UUID
    lavadero_id: UUID
    tipo: TipoAviso
    intentos: int  # incluye el intento en curso (DEC-083)
    telegram_id: int  # el cliente dueno de la reserva, unico destinatario (DEC-084)
    lavadero_nombre: str
    servicio_nombre: str
    tipo_vehiculo_nombre: str
    inicio: datetime
    fin: datetime
    zona_horaria: str
    precio: Decimal
    duracion_minutos: int


@dataclass(frozen=True, slots=True)
class ProgramacionDto:
    """Resultado de `al_confirmar`, `al_modificar` y `al_cancelar`: tipos insertados y pendientes anulados."""

    creados: tuple[TipoAviso, ...]
    anulados: int = 0


@dataclass(frozen=True, slots=True)
class ResumenTickDto:
    """Lo que hizo un tick del job (para el log; sin datos personales)."""

    reclamados: int = 0
    enviados: int = 0
    fallidos: int = 0
    reintentos: int = 0

    def con(self, estado: EstadoAviso) -> ResumenTickDto:
        return ResumenTickDto(
            self.reclamados,
            self.enviados + (estado is EstadoAviso.ENVIADO),
            self.fallidos + (estado is EstadoAviso.FALLIDO),
            self.reintentos + (estado is EstadoAviso.PENDIENTE),
        )
