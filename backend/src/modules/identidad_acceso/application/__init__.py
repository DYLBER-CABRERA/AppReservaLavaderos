"""API publica de identidad_acceso."""
from dataclasses import dataclass

from src.modules.identidad_acceso.application.casos_uso import (
    Autorizacion,
    DesactivarEmpleado,
    IniciarBot,
    ListarEmpleados,
    ObtenerMiId,
    RegistrarCliente,
    ResolverContexto,
    VincularEmpleado,
)
from src.modules.identidad_acceso.application.dto import (
    DesactivarEmpleadoCmd,
    EmpleadoDto,
    EstadoInicio,
    IniciarBotCmd,
    PerfilDto,
    RegistrarClienteCmd,
    ResultadoInicio,
    ResultadoVinculacion,
    VincularEmpleadoCmd,
)


@dataclass(frozen=True)
class IdentidadApi:
    iniciar_bot: IniciarBot
    registrar_cliente: RegistrarCliente
    resolver_contexto: ResolverContexto
    obtener_mi_id: ObtenerMiId
    autorizacion: Autorizacion
    # SPEC-013 (con valor por defecto para no romper constructores previos de pruebas del borde)
    vincular_empleado: VincularEmpleado = None  # type: ignore[assignment]
    desactivar_empleado: DesactivarEmpleado = None  # type: ignore[assignment]
    listar_empleados: ListarEmpleados = None  # type: ignore[assignment]


__all__ = [
    "Autorizacion", "DesactivarEmpleado", "DesactivarEmpleadoCmd", "EmpleadoDto", "EstadoInicio",
    "IdentidadApi", "IniciarBot", "IniciarBotCmd", "ListarEmpleados", "ObtenerMiId", "PerfilDto",
    "RegistrarCliente", "RegistrarClienteCmd", "ResolverContexto", "ResultadoInicio",
    "ResultadoVinculacion", "VincularEmpleado", "VincularEmpleadoCmd",
]
