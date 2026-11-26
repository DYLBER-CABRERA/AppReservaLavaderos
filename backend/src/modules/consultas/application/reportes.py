"""SPEC-014: reportes del administrador (HU-A10). `consultas` es un modulo de lectura (DEC-091): SQL de solo
lectura filtrado por `lavadero_id`, en vivo y sin cache; no maneja dinero.

`GenerarReporte(ctx, desde, hasta)` devuelve el Resumen con las cuatro secciones (AC-014-03): reservas por
periodo, servicios mas solicitados, ocupacion y cancelaciones. `PeriodoRapido(ctx, opcion)` calcula los
botones "Hoy", "Ultimos 7 dias", "Ultimos 30 dias" y "Este mes" con la fecha local del lavadero (reloj
inyectable).
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from src.modules.configuracion.application import ConfiguracionDto, LecturaConfiguracionApi
from src.modules.consultas.application.dto import (
    CancelacionesDto,
    ConteoDiaDto,
    ConteoEstadoDto,
    OcupacionDto,
    PeriodoDto,
    ReporteDto,
    ServicioSolicitadoDto,
)
from src.modules.consultas.application.puertos import ReportesUoW
from src.modules.consultas.domain.reportes import (
    TOP_SERVICIOS,
    Horario,
    OpcionPeriodo,
    dias_del_periodo,
    franjas_del_horario,
    periodo_rapido,
    porcentaje,
    validar_periodo,
)
from src.modules.identidad_acceso.application import Autorizacion
from src.modules.reservas.application import EstadoReserva
from src.shared.clock import Clock
from src.shared.contexto import Contexto, Rol

UowFactory = Callable[[], ReportesUoW]


def _horario(config: ConfiguracionDto) -> Horario:
    return {
        d.dia_semana: [(t.apertura, t.cierre) for t in d.tramos if t.apertura is not None and t.cierre is not
        None] for d in config.horario.dias
    }


def _instante(dia: date, zona: ZoneInfo) -> datetime:
    return datetime.combine(dia, time.min, tzinfo=zona)


class PeriodoRapido:
    """Periodo de un boton (AC-014-15) con la fecha local del lavadero. Solo administrador.
    Errores: NoAutorizado/SinPerfilEnLavadero/MembresiaDesactivada, ValueError si la opcion no existe."""

    def __init__(self, config: LecturaConfiguracionApi, autz: Autorizacion, reloj: Clock) -> None:
        self._config, self._autz, self._reloj = config, autz, reloj

    def __call__(self, ctx: Contexto, opcion: OpcionPeriodo | str) -> PeriodoDto:
        self._autz.exigir(ctx, Rol.ADMINISTRADOR)
        zona = ZoneInfo(self._config.consultar(ctx.lavadero_id).zona_horaria)
        desde, hasta = periodo_rapido(opcion, self._reloj.ahora().astimezone(zona).date())
        return PeriodoDto(desde, hasta)


class GenerarReporte:
    """Resumen de un periodo `[desde, hasta]` en fechas locales del lavadero (inclusivo, DEC-086): entran las
    reservas con `inicio >= desde 00:00` e `inicio < (hasta + 1 dia) 00:00` (AC-014-05).

    - Reservas por periodo: total, desglose por los cuatro estados y conteo de CADA dia del periodo (con
      ceros), cuya suma es el total (AC-014-06). El detalle por dia es la lista que se pagina (AC-014-01).
    - Servicios mas solicitados: hasta 5 por reservas no canceladas, empate por nombre, incluidos inactivos
      (AC-014-07).
    - Ocupacion: franjas de reservas no canceladas / (franjas del horario x puestos vigentes) x 100, un
      decimal, sin tope; sin horario, `porcentaje = None` (AC-014-08, AC-014-09).
    - Cancelaciones: total, % sobre el total del periodo y desglose cliente / negocio segun el rol del
      responsable de la fila de historial que la paso a `cancelada` (AC-014-10).

    Lectura en vivo en una transaccion de solo lectura (instantanea coherente; sin cache, AC-014-14). Solo
    administrador (AC-014-12) y solo datos de `ctx.lavadero_id` (AC-014-13). Errores: PeriodoInvalido,
    NoAutorizado/SinPerfilEnLavadero/MembresiaDesactivada, ErrorReporte (fallo tecnico, sin datos parciales,
    AC-014-16).
    """

    def __init__(
        self, uow: UowFactory, config: LecturaConfiguracionApi, autz: Autorizacion, reloj: Clock
    ) -> None:
        self._uow, self._config, self._autz, self._reloj = uow, config, autz, reloj

    def __call__(self, ctx: Contexto, desde: date, hasta: date) -> ReporteDto:
        self._autz.exigir(ctx, Rol.ADMINISTRADOR)
        validar_periodo(desde, hasta)
        cfg = self._config.consultar(ctx.lavadero_id)
        zona = ZoneInfo(cfg.zona_horaria)
        ini, fin = _instante(desde, zona), _instante(hasta + timedelta(days=1), zona)
        with self._uow() as uow:
            por_dia_estado = uow.repo.conteo_por_dia_y_estado(ctx.lavadero_id, ini, fin, cfg.zona_horaria)
            franjas_ocupadas = uow.repo.franjas_no_canceladas(ctx.lavadero_id, ini, fin)
            top = uow.repo.servicios_mas_solicitados(ctx.lavadero_id, ini, fin, TOP_SERVICIOS)
            canceladas = uow.repo.cancelaciones_por_rol(ctx.lavadero_id, ini, fin)

        conteo_estado = {e: 0 for e in EstadoReserva}
        conteo_dia = {d: 0 for d in dias_del_periodo(desde, hasta)}
        for fila in por_dia_estado:
            conteo_estado[EstadoReserva(fila.estado)] += fila.cantidad
            conteo_dia[fila.dia] = conteo_dia.get(fila.dia, 0) + fila.cantidad
        total = sum(conteo_estado.values())

        disponibles = franjas_del_horario(desde, hasta, _horario(cfg)) * cfg.puestos
        total_canceladas = conteo_estado[EstadoReserva.CANCELADA]
        por_cliente = canceladas.get(Rol.CLIENTE, 0)
        por_negocio = sum(n for rol, n in canceladas.items() if rol is not Rol.CLIENTE)
        return ReporteDto(
            periodo=PeriodoDto(desde, hasta),
            zona_horaria=cfg.zona_horaria,
            generado_en=self._reloj.ahora().astimezone(zona),
            total_reservas=total,
            por_estado=tuple(ConteoEstadoDto(str(e), conteo_estado[e]) for e in EstadoReserva),
            por_dia=tuple(ConteoDiaDto(d, n) for d, n in sorted(conteo_dia.items())),
            servicios_mas_solicitados=tuple(ServicioSolicitadoDto(s.nombre, s.cantidad) for s in top),
            ocupacion=OcupacionDto(franjas_ocupadas, disponibles, porcentaje(franjas_ocupadas, disponibles)),
            cancelaciones=CancelacionesDto(
                total_canceladas,
                porcentaje(total_canceladas, total) or Decimal("0.0"),  # 0 si no hay reservas
                por_cliente,
                por_negocio,
                max(0, total_canceladas - por_cliente - por_negocio),
            ),
        )
