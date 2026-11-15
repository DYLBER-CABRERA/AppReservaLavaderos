"""API publica de identidad_acceso."""
from dataclasses import dataclass

from src.modules.identidad_acceso.application.casos_uso import (
    Autorizacion,
    IniciarBot,
    ObtenerMiId,
    RegistrarCliente,
    ResolverContexto,
)
from src.modules.identidad_acceso.application.dto import (
    EstadoInicio,
    IniciarBotCmd,
    PerfilDto,
    RegistrarClienteCmd,
    ResultadoInicio,
)


@dataclass(frozen=True)
class IdentidadApi:
    iniciar_bot: IniciarBot
    registrar_cliente: RegistrarCliente
    resolver_contexto: ResolverContexto
    obtener_mi_id: ObtenerMiId
    autorizacion: Autorizacion


__all__ = [
    "Autorizacion", "EstadoInicio", "IdentidadApi", "IniciarBot", "IniciarBotCmd", "ObtenerMiId",
    "PerfilDto", "RegistrarCliente", "RegistrarClienteCmd", "ResolverContexto", "ResultadoInicio",
]
