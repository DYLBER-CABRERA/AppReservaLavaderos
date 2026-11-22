"""API publica de configuracion."""
from dataclasses import dataclass, field

from src.modules.configuracion.application.casos_uso import (
    ActualizarDatosLavadero,
    ConfigurarHorario,
    ConfigurarPuestos,
    ConfigurarReglas,
    ConsultarConfiguracion,
    ExisteLavadero,
    VerConfiguracion,
)
from src.modules.configuracion.application.dto import (
    ActualizarDatosCmd,
    ConfiguracionDto,
    ConfigurarHorarioCmd,
    ConfigurarPuestosCmd,
    ConfigurarReglasCmd,
    DatosLavaderoDto,
    DiaHorarioDto,
    HorarioDto,
    PuestosDto,
    ReglasDto,
    TramoDto,
)
from src.modules.configuracion.domain.errores import ErrorGuardado, PuestosInvalidos
from src.modules.configuracion.domain.modelo import PUESTOS_MAX, PUESTOS_MIN, validar_puestos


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
    # SPEC-012: siempre presente en la composicion real; el default solo mantiene compatibles las pruebas
    # que construyen la API de forma posicional.
    configurar_puestos: ConfigurarPuestos = field(default=None)  # type: ignore[assignment]


__all__ = [
    "PUESTOS_MAX", "PUESTOS_MIN", "ActualizarDatosCmd", "ActualizarDatosLavadero", "ConfiguracionApi",
    "ConfiguracionDto", "ConfigurarHorario", "ConfigurarHorarioCmd", "ConfigurarPuestos",
    "ConfigurarPuestosCmd", "ConfigurarReglas", "ConfigurarReglasCmd", "ConsultarConfiguracion",
    "DatosLavaderoDto", "DiaHorarioDto", "ErrorGuardado", "ExisteLavadero", "HorarioDto",
    "LecturaConfiguracionApi", "PuestosDto", "PuestosInvalidos", "ReglasDto", "TramoDto",
    "VerConfiguracion", "validar_puestos",
]
