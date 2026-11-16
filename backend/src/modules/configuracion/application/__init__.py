"""API publica de configuracion."""
from dataclasses import dataclass

from src.modules.configuracion.application.casos_uso import (
    ActualizarDatosLavadero,
    ConfigurarHorario,
    ConfigurarReglas,
    ConsultarConfiguracion,
    ExisteLavadero,
    VerConfiguracion,
)
from src.modules.configuracion.application.dto import (
    ActualizarDatosCmd,
    ConfiguracionDto,
    ConfigurarHorarioCmd,
    ConfigurarReglasCmd,
    DatosLavaderoDto,
    DiaHorarioDto,
    HorarioDto,
    ReglasDto,
    TramoDto,
)


@dataclass(frozen=True)
class LecturaConfiguracionApi:
    """Lo que otros modulos (identidad, reservas, catalogo...) pueden leer; sin SQL propio."""

    existe_lavadero: ExisteLavadero
    consultar: ConsultarConfiguracion


@dataclass(frozen=True)
class ConfiguracionApi:
    lectura: LecturaConfiguracionApi
    ver_configuracion: VerConfiguracion
    actualizar_datos: ActualizarDatosLavadero
    configurar_horario: ConfigurarHorario
    configurar_reglas: ConfigurarReglas


__all__ = [
    "ActualizarDatosCmd", "ActualizarDatosLavadero", "ConfiguracionApi", "ConfiguracionDto",
    "ConfigurarHorario", "ConfigurarHorarioCmd", "ConfigurarReglas", "ConfigurarReglasCmd",
    "ConsultarConfiguracion", "DatosLavaderoDto", "DiaHorarioDto", "ExisteLavadero", "HorarioDto",
    "LecturaConfiguracionApi", "ReglasDto", "TramoDto", "VerConfiguracion",
]
