"""API publica de reservas (SPEC-003)."""
from dataclasses import dataclass, field

from src.modules.reservas.application.casos_uso import (
    ConfirmarReserva,
    ConsultarFranjasLibres,
    PrepararReserva,
)
from src.modules.reservas.application.casos_uso_sobrecupo import ConsultarSobrecupo
from src.modules.reservas.application.dto import (
    ConfirmarReservaCmd,
    ConsultarFranjasCmd,
    FranjasLibresDto,
    FranjaSobrecupoDto,
    PrepararReservaCmd,
    ReservaDto,
    ResultadoConfirmacionDto,
    ResumenReservaDto,
    SobrecupoDto,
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
    # SPEC-012: siempre presente en la composicion real; el default solo mantiene compatibles las pruebas
    # que construyen la API de forma posicional.
    consultar_sobrecupo: ConsultarSobrecupo = field(default=None)  # type: ignore[assignment]


__all__ = [
    "ESTADOS_ACTIVOS", "OBSERVACIONES_MAX", "ConfirmarReserva", "ConfirmarReservaCmd", "ConsultarFranjasCmd",
    "ConsultarFranjasLibres", "ConsultarSobrecupo", "ErrorGuardado", "EstadoReserva", "FranjaSobrecupoDto",
    "FranjasLibresDto", "FueraDeHorario", "FueraDeVentana", "InicioEnElPasado", "InicioNoAlineado",
    "ObservacionesInvalidas", "PrepararReserva", "PrepararReservaCmd", "ReservaDto", "ReservasApi",
    "ResultadoConfirmacionDto", "ResumenReservaDto", "ServicioInactivo", "SinCupo", "SinTarifa",
    "SobrecupoDto", "SolicitudInvalida", "TipoVehiculoInactivo",
]
