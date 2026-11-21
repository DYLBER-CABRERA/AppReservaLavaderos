"""API publica de reservas (SPEC-003)."""
from dataclasses import dataclass

from src.modules.reservas.application.casos_uso import (
    ConfirmarReserva,
    ConsultarFranjasLibres,
    PrepararReserva,
)
from src.modules.reservas.application.dto import (
    ConfirmarReservaCmd,
    ConsultarFranjasCmd,
    FranjasLibresDto,
    PrepararReservaCmd,
    ReservaDto,
    ResultadoConfirmacionDto,
    ResumenReservaDto,
)
from src.modules.reservas.domain.errores import (
    ErrorGuardado,
    FueraDeHorario,
    FueraDeVentana,
    InicioEnElPasado,
    InicioNoAlineado,
    ObservacionesInvalidas,
    ServicioInactivo,
    SinCupo,
    SinTarifa,
    SolicitudInvalida,
    TipoVehiculoInactivo,
)
from src.modules.reservas.domain.estado import ESTADOS_ACTIVOS, EstadoReserva
from src.modules.reservas.domain.modelo import OBSERVACIONES_MAX


@dataclass(frozen=True)
class ReservasApi:
    consultar_franjas_libres: ConsultarFranjasLibres
    preparar_reserva: PrepararReserva
    confirmar_reserva: ConfirmarReserva


__all__ = [
    "ESTADOS_ACTIVOS", "OBSERVACIONES_MAX", "ConfirmarReserva", "ConfirmarReservaCmd", "ConsultarFranjasCmd",
    "ConsultarFranjasLibres", "ErrorGuardado", "EstadoReserva", "FranjasLibresDto", "FueraDeHorario",
    "FueraDeVentana", "InicioEnElPasado", "InicioNoAlineado", "ObservacionesInvalidas", "PrepararReserva",
    "PrepararReservaCmd", "ReservaDto", "ReservasApi", "ResultadoConfirmacionDto", "ResumenReservaDto",
    "ServicioInactivo", "SinCupo", "SinTarifa", "SolicitudInvalida", "TipoVehiculoInactivo",
]
