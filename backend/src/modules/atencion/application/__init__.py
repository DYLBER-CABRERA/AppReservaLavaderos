"""API publica de atencion (SPEC-007): agenda del dia y atencion del servicio.

Fachada sobre `reservas.application`: el dominio de la reserva (estados y transiciones, BR-13) vive en
`reservas`; este modulo solo expone la operacion del empleado con sus nombres de negocio. La autorizacion
(rol, lavadero, membresia activa) la hacen los casos de uso de `reservas`.
"""
from dataclasses import dataclass
from uuid import UUID

from src.modules.reservas.application import (
    TAMANO_AGENDA,
    AgendaDto,
    CambiarEstadoReserva,
    ConsultarAgenda,
    DetalleAgendaDto,
    EstadoReserva,
    ObtenerReservaDeAgenda,
    ReservaNoActiva,
    ResultadoCambioEstadoDto,
    TransicionInvalida,
)
from src.shared.contexto import Contexto


class IniciarAtencion:
    """`confirmada` -> `en atencion` (AC-007-03). Mismos errores que `CambiarEstadoReserva`."""

    def __init__(self, cambiar: CambiarEstadoReserva) -> None:
        self._cambiar = cambiar

    def __call__(self, ctx: Contexto, reserva_id: UUID) -> ResultadoCambioEstadoDto:
        return self._cambiar(ctx, reserva_id, EstadoReserva.EN_ATENCION)


class FinalizarAtencion:
    """`en atencion` -> `finalizada` (AC-007-04). Mismos errores que `CambiarEstadoReserva`."""

    def __init__(self, cambiar: CambiarEstadoReserva) -> None:
        self._cambiar = cambiar

    def __call__(self, ctx: Contexto, reserva_id: UUID) -> ResultadoCambioEstadoDto:
        return self._cambiar(ctx, reserva_id, EstadoReserva.FINALIZADA)


@dataclass(frozen=True)
class AtencionApi:
    consultar_agenda: ConsultarAgenda  # (ctx, fecha=None, pagina=0, tamano=8) -> AgendaDto
    ver_reserva: ObtenerReservaDeAgenda  # (ctx, reserva_id) -> DetalleAgendaDto
    iniciar_atencion: IniciarAtencion  # (ctx, reserva_id) -> ResultadoCambioEstadoDto
    finalizar_atencion: FinalizarAtencion  # (ctx, reserva_id) -> ResultadoCambioEstadoDto


__all__ = [
    "TAMANO_AGENDA", "AgendaDto", "AtencionApi", "DetalleAgendaDto", "FinalizarAtencion", "IniciarAtencion",
    "ReservaNoActiva", "ResultadoCambioEstadoDto", "TransicionInvalida",
]
