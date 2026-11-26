"""API publica de reservas (SPEC-003)."""
from dataclasses import dataclass, field

from src.modules.reservas.application.casos_uso import (
    ConfirmarReserva,
    ConsultarFranjasLibres,
    PrepararReserva,
)
from src.modules.reservas.application.casos_uso_agenda import (
    TAMANO_AGENDA,
    CambiarEstadoReserva,
    ConsultarAgenda,
    ObtenerReservaDeAgenda,
)
from src.modules.reservas.application.casos_uso_cambios import (
    POLITICA_ADMINISTRADOR,
    POLITICA_CLIENTE,
    ConfirmarCancelacion,
    ConfirmarModificacion,
    ConsultarFranjasParaModificar,
    PoliticaCambio,
    PrepararCancelacion,
    PrepararModificacion,
)
from src.modules.reservas.application.casos_uso_disponibilidad import (
    ConsultarDisponibilidadServicio,
    SugerirFechasConCupo,
)
from src.modules.reservas.application.casos_uso_historial import (
    ListarMisReservas,
    ObtenerMiReserva,
    ObtenerReservaParaAviso,
)
from src.modules.reservas.application.casos_uso_sobrecupo import ConsultarSobrecupo
from src.modules.reservas.application.dto import (
    AgendaDto,
    ConfirmarReservaCmd,
    ConsultarFranjasCmd,
    ConsultarFranjasModificarCmd,
    DetalleAgendaDto,
    DisponibilidadDto,
    FechasConCupoDto,
    FranjasLibresDto,
    FranjaSobrecupoDto,
    ItemAgendaDto,
    ModificarReservaCmd,
    PrepararReservaCmd,
    ReservaDto,
    ReservaParaAvisoDto,
    ResultadoCambioEstadoDto,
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
    ReservaNoActiva,
    ReservaNoModificable,
    ServicioInactivo,
    SinCambios,
    SinCupo,
    SinTarifa,
    SolicitudInvalida,
    TipoVehiculoInactivo,
    TransicionInvalida,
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
    # SPEC-007
    consultar_agenda: ConsultarAgenda = field(default=None)  # type: ignore[assignment]
    obtener_reserva_de_agenda: ObtenerReservaDeAgenda = field(default=None)  # type: ignore[assignment]
    cambiar_estado_reserva: CambiarEstadoReserva = field(default=None)  # type: ignore[assignment]
    # SPEC-008: el mismo nucleo de SPEC-004 con POLITICA_ADMINISTRADOR (DEC-074). Mismas firmas y errores que
    # las variantes del cliente; solo rol administrador, cualquier reserva confirmada del lavadero.
    consultar_franjas_para_modificar_negocio: ConsultarFranjasParaModificar = field(default=None)  # type: ignore[assignment]
    preparar_modificacion_negocio: PrepararModificacion = field(default=None)  # type: ignore[assignment]
    confirmar_modificacion_negocio: ConfirmarModificacion = field(default=None)  # type: ignore[assignment]
    preparar_cancelacion_negocio: PrepararCancelacion = field(default=None)  # type: ignore[assignment]
    confirmar_cancelacion_negocio: ConfirmarCancelacion = field(default=None)  # type: ignore[assignment]
    # SPEC-005: lectura interna para notificaciones (sin autorizacion de rol)
    obtener_para_aviso: ObtenerReservaParaAviso = field(default=None)  # type: ignore[assignment]
    # SPEC-002: consulta de disponibilidad del cliente (sin tipo ni tarifa) y fechas sugeridas
    consultar_disponibilidad: ConsultarDisponibilidadServicio = field(default=None)  # type: ignore[assignment]
    sugerir_fechas_con_cupo: SugerirFechasConCupo = field(default=None)  # type: ignore[assignment]


__all__ = [
    "ESTADOS_ACTIVOS", "OBSERVACIONES_MAX", "POLITICA_ADMINISTRADOR", "POLITICA_CLIENTE", "TAMANO_AGENDA",
    "AgendaDto", "CambiarEstadoReserva", "ConfirmarCancelacion", "ConfirmarModificacion", "ConfirmarReserva",
    "ConfirmarReservaCmd", "ConsultarAgenda", "ConsultarDisponibilidadServicio", "ConsultarFranjasCmd",
    "ConsultarFranjasLibres", "ConsultarFranjasModificarCmd", "ConsultarFranjasParaModificar",
    "ConsultarSobrecupo", "DetalleAgendaDto", "DisponibilidadDto", "ErrorGuardado", "EstadoReserva",
    "FechasConCupoDto", "FranjaSobrecupoDto", "FranjasLibresDto", "FueraDeHorario", "FueraDeLimiteCambio",
    "FueraDeVentana", "InicioEnElPasado", "InicioNoAlineado", "ItemAgendaDto", "ListarMisReservas",
    "ModificarReservaCmd", "ObservacionesInvalidas", "ObtenerMiReserva", "ObtenerReservaDeAgenda",
    "ObtenerReservaParaAviso", "PoliticaCambio", "PrepararCancelacion", "PrepararModificacion",
    "PrepararReserva", "PrepararReservaCmd", "ReservaDto", "ReservaNoActiva", "ReservaNoModificable",
    "ReservaParaAvisoDto", "ReservasApi", "ResultadoCambioEstadoDto", "ResultadoCancelacionDto",
    "ResultadoConfirmacionDto", "ResultadoModificacionDto", "ResumenModificacionDto", "ResumenReservaDto",
    "ServicioInactivo", "SinCambios", "SinCupo", "SinTarifa", "SobrecupoDto", "SolicitudInvalida",
    "SugerirFechasConCupo", "TipoVehiculoInactivo", "TransicionInvalida", "VistaReservas",
]
