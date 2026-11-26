"""SPEC-002: consulta de disponibilidad (HU-C03). Consulta informativa del cliente, independiente del flujo de
reservar (DEC-093): depende de la duracion del servicio y no del tipo de vehiculo; no exige tarifa (DEC-094).
Reutiliza las funciones puras de `reservas/domain/franjas.py` (DEC-038, DEC-098), asi que todo inicio ofrecido
es aceptado por `preparar_reserva` si nada cambio (AC-002-14). Lee la base en cada llamada, sin cache ni
bloqueo (DEC-097); la reserva revalida al confirmar (RNF-02)."""
from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from src.modules.catalogo.application import ConsultarCatalogo, ServicioDto
from src.modules.configuracion.application import ConfiguracionDto, LecturaConfiguracionApi
from src.modules.identidad_acceso.application import Autorizacion
from src.modules.reservas.application.casos_uso import _horario, _rango_del_dia
from src.modules.reservas.application.dto import DisponibilidadDto, FechasConCupoDto
from src.modules.reservas.application.puertos import ReservasUoW
from src.modules.reservas.domain.errores import FueraDeHorario, FueraDeVentana, ServicioInactivo
from src.modules.reservas.domain.franjas import (
    fechas_con_atencion,
    fechas_mas_cercanas,
    franjas_ocupadas,
    inicios_libres,
)
from src.shared.clock import Clock
from src.shared.contexto import Contexto, Rol

UowFactory = Callable[[], ReservasUoW]


class _Disponibilidad:
    def __init__(
        self, uow: UowFactory, catalogo: ConsultarCatalogo, config: LecturaConfiguracionApi,
        autz: Autorizacion, reloj: Clock,
    ) -> None:
        self._uow, self._catalogo, self._config, self._autz, self._reloj = uow, catalogo, config, autz, reloj

    def _servicio(self, ctx: Contexto, servicio_id: UUID) -> ServicioDto:
        """NoEncontrado (inexistente o de otro lavadero) o ServicioInactivo (DEC-016)."""
        s = self._catalogo.servicio(ctx.lavadero_id, servicio_id)
        self._autz.exigir_recurso(ctx, s.lavadero_id)
        if not s.activo:
            raise ServicioInactivo("El servicio ya no esta disponible")
        return s

    @staticmethod
    def _fechas(cfg: ConfiguracionDto, ahora: datetime) -> list[date]:
        r = cfg.reglas
        return fechas_con_atencion(
            ahora, ZoneInfo(cfg.zona_horaria), _horario(cfg), r.min_anticipacion_horas,
            r.max_anticipacion_dias,
        )


class ConsultarDisponibilidadServicio(_Disponibilidad):
    """Inicios libres de un dia para un servicio (AC-002-01): dentro del horario (terminan al cierre o antes,
    BR-22), de la ventana de reservar (BR-14, inclusiva) y con cupo en CADA franja (BR-16). Solo reservas
    `confirmada` y `en atencion` del lavadero del contexto ocupan cupo (AC-002-07, AC-002-11); puestos,
    horario y zona vigentes (AC-002-08). Un dia sin inicios libres devuelve `inicios = ()` (`sin_cupo`): la
    interfaz pide entonces `sugerir_fechas_con_cupo` (AC-002-02).

    Solo rol cliente (AC-002-10). Errores: NoAutorizado/SinPerfilEnLavadero/MembresiaDesactivada, NoEncontrado
    (servicio inexistente o de otro lavadero), ServicioInactivo, FueraDeVentana (fecha fuera de la ventana de
    reservar) y FueraDeHorario (dia sin atencion), AC-002-06, AC-002-09.
    """

    def __call__(self, ctx: Contexto, servicio_id: UUID, fecha: date) -> DisponibilidadDto:
        self._autz.exigir(ctx, Rol.CLIENTE)
        ahora = self._reloj.ahora()
        s = self._servicio(ctx, servicio_id)
        cfg = self._config.consultar(ctx.lavadero_id)
        zona, horario, reglas = ZoneInfo(cfg.zona_horaria), _horario(cfg), cfg.reglas
        if not horario.get(fecha.weekday()):
            raise FueraDeHorario("Ese dia no hay atencion")
        if fecha not in self._fechas(cfg, ahora):
            raise FueraDeVentana(
                f"Solo se puede consultar desde {reglas.min_anticipacion_horas} h y hasta "
                f"{reglas.max_anticipacion_dias} dias de anticipacion"
            )
        franjas = franjas_ocupadas(s.duracion_min)
        desde, hasta = _rango_del_dia(fecha, zona)
        with self._uow() as uow:
            ocupaciones = uow.repo.ocupaciones(ctx.lavadero_id, desde, hasta)
        libres = inicios_libres(
            fecha, franjas, horario, zona, ocupaciones, cfg.puestos, ahora, reglas.min_anticipacion_horas,
            reglas.max_anticipacion_dias,
        )
        return DisponibilidadDto(fecha, cfg.zona_horaria, s.id, s.nombre, s.duracion_min, tuple(libres))


class SugerirFechasConCupo(_Disponibilidad):
    """Hasta 5 OTRAS fechas de la ventana con al menos un inicio libre, las mas cercanas a la de referencia
    (empate: la mas temprana), en orden cronologico (AC-002-02, DEC-095). Una sola lectura de ocupaciones para
    toda la ventana y la funcion pura `inicios_libres` por dia (P02-04). Sin fechas: "No hay disponibilidad en
    los proximos N dias" con N = `dias_ventana` (AC-002-03).

    Solo rol cliente. Errores: NoAutorizado/SinPerfilEnLavadero/MembresiaDesactivada, NoEncontrado,
    ServicioInactivo.
    """

    def __call__(self, ctx: Contexto, servicio_id: UUID, fecha_referencia: date) -> FechasConCupoDto:
        self._autz.exigir(ctx, Rol.CLIENTE)
        ahora = self._reloj.ahora()
        s = self._servicio(ctx, servicio_id)
        cfg = self._config.consultar(ctx.lavadero_id)
        zona, horario, reglas = ZoneInfo(cfg.zona_horaria), _horario(cfg), cfg.reglas
        candidatas = [f for f in self._fechas(cfg, ahora) if f != fecha_referencia]
        if not candidatas:
            return FechasConCupoDto(s.id, s.nombre, fecha_referencia, (), reglas.max_anticipacion_dias)
        desde, _ = _rango_del_dia(candidatas[0], zona)
        _, hasta = _rango_del_dia(candidatas[-1], zona)
        with self._uow() as uow:
            ocupaciones = uow.repo.ocupaciones(ctx.lavadero_id, desde, hasta)
        franjas = franjas_ocupadas(s.duracion_min)
        con_cupo = []
        for f in candidatas:
            ini, fin = _rango_del_dia(f, zona)
            del_dia = [o for o in ocupaciones if o.inicio < fin and o.fin > ini]  # acota el calculo por dia
            if inicios_libres(
                f, franjas, horario, zona, del_dia, cfg.puestos, ahora, reglas.min_anticipacion_horas,
                reglas.max_anticipacion_dias,
            ):
                con_cupo.append(f)
        return FechasConCupoDto(
            s.id, s.nombre, fecha_referencia, fechas_mas_cercanas(fecha_referencia, con_cupo),
            reglas.max_anticipacion_dias,
        )
