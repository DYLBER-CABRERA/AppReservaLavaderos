"""API publica de consultas (SPEC-014, reportes del administrador). Modulo de solo lectura (DEC-091)."""
from dataclasses import dataclass

from src.modules.consultas.application.dto import (
    CancelacionesDto,
    ConteoDiaDto,
    ConteoEstadoDto,
    OcupacionDto,
    PeriodoDto,
    ReporteDto,
    ServicioSolicitadoDto,
)
from src.modules.consultas.application.reportes import GenerarReporte, PeriodoRapido
from src.modules.consultas.domain.errores import ErrorReporte
from src.modules.consultas.domain.reportes import (  # el borde valida el texto con las mismas reglas
    FORMATO_PERIODO,
    MAX_DIAS_PERIODO,
    TOP_SERVICIOS,
    OpcionPeriodo,
    PeriodoInvalido,
    parsear_periodo,
    validar_periodo,
)


@dataclass(frozen=True)
class ConsultasApi:
    generar_reporte: GenerarReporte  # (ctx, desde, hasta) -> ReporteDto
    periodo_rapido: PeriodoRapido  # (ctx, OpcionPeriodo) -> PeriodoDto


__all__ = [
    "FORMATO_PERIODO", "MAX_DIAS_PERIODO", "TOP_SERVICIOS", "CancelacionesDto", "ConsultasApi",
    "ConteoDiaDto", "ConteoEstadoDto", "ErrorReporte", "GenerarReporte", "OcupacionDto", "OpcionPeriodo",
    "PeriodoDto", "PeriodoInvalido", "PeriodoRapido", "ReporteDto", "ServicioSolicitadoDto",
    "parsear_periodo", "validar_periodo",
]
