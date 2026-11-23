"""API publica de reservas (SPEC-003)."""
from dataclasses import dataclass, field

from src.modules.reservas.application.casos_uso import (
    ConfirmarReserva,
    ConsultarFranjasLibres,
    PrepararReserva,
)
from src.modules.reservas.application.casos_uso_cambios import (
    POLITICA_CLIENTE,
    ConfirmarCancelacion,
    ConfirmarModificacion,
    ConsultarFranjasParaModificar,
    PoliticaCambio,
    PrepararCancelacion,
    PrepararModificacion,
)
from src.modules.reservas.application.casos_uso_historial import ListarMisReservas, ObtenerMiReserva
from src.modules.reservas.application.casos_uso_sobrecupo import ConsultarSobrecupo
from src.modules.reservas.application.dto import (
    ConfirmarReservaCmd,
    ConsultarFranjasCmd,
    ConsultarFranjasModificarCmd,
    FranjasLibresDto,
    FranjaSobrecupoDto,
    ModificarReservaCmd,
    PrepararReservaCmd,
    ReservaDto,
    ResultadoCancelacionDto,
    ResultadoConfirmacionDto,
    ResultadoModificacionDto,
    ResumenModificacionDto,
    ResumenReservaDto,
    SobrecupoDto,
    VistaReservas,
)
from src.modules.reservas.domain.errores import (
    ErrorGuardado,
    FueraDeHorario,
    FueraDeLimiteCambio,
    FueraDeVentana,
    InicioEnElPasado,
    InicioNoAlineado,
    ObservacionesInvalidas,
    ReservaNoModificable,
    ServicioInactivo,
    SinCambios,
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
    # SPEC-012 y SPEC-006: siempre presentes en la composicion real; el default solo mantiene compatibles las
    # pruebas que construyen la API de forma posicional.
    consultar_sobrecupo: ConsultarSobrecupo = field(default=None)  # type: ignore[assignment]
    listar_mis_reservas: ListarMisReservas = field(default=None)  # type: ignore[assignment]
    obtener_mi_reserva: ObtenerMiReserva = field(default=None)  # type: ignore[assignment]
    # SPEC-004
    consultar_franjas_para_modificar: ConsultarFranjasParaModificar = field(default=None)  # type: ignore[assignment]
    preparar_modificacion: PrepararModificacion = field(default=None)  # type: ignore[assignment]
    confirmar_modificacion: ConfirmarModificacion = field(default=None)  # type: ignore[assignment]
    preparar_cancelacion: PrepararCancelacion = field(default=None)  # type: ignore[assignment]
    confirmar_cancelacion: ConfirmarCancelacion = field(default=None)  # type: ignore[assignment]


__all__ = [
    "ESTADOS_ACTIVOS", "OBSERVACIONES_MAX", "POLITICA_CLIENTE", "ConfirmarCancelacion",
    "ConfirmarModificacion",
    "ConfirmarReserva", "ConfirmarReservaCmd", "ConsultarFranjasCmd", "ConsultarFranjasLibres",
    "ConsultarFranjasModificarCmd", "ConsultarFranjasParaModificar", "ConsultarSobrecupo", "ErrorGuardado",
    "EstadoReserva", "FranjaSobrecupoDto", "FranjasLibresDto", "FueraDeHorario", "FueraDeLimiteCambio",
    "FueraDeVentana", "InicioEnElPasado", "InicioNoAlineado", "ListarMisReservas", "ModificarReservaCmd",
    "ObservacionesInvalidas", "ObtenerMiReserva", "PoliticaCambio", "PrepararCancelacion",
    "PrepararModificacion", "PrepararReserva", "PrepararReservaCmd", "ReservaDto", "ReservaNoModificable",
    "ReservasApi", "ResultadoCancelacionDto", "ResultadoConfirmacionDto", "ResultadoModificacionDto",
    "ResumenModificacionDto", "ResumenReservaDto", "ServicioInactivo", "SinCambios", "SinCupo", "SinTarifa",
    "SobrecupoDto", "SolicitudInvalida", "TipoVehiculoInactivo", "VistaReservas",
]
