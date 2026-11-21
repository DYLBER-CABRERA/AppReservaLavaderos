"""Casos de uso de SPEC-003 (creacion de reserva). API publica del modulo (junto con dto/puertos).

Flujo HU-C04: `consultar_franjas_libres` -> `preparar_reserva` (valida, no persiste, devuelve resumen + token)
-> `confirmar_reserva` (una transaccion corta con SELECT ... FOR UPDATE del lavadero, ADR-002).
Los datos de catalogo y configuracion se leen solo por su `application` (lectura). Todo el acceso a datos
lleva `lavadero_id` y se verifica que servicio y tipo sean de ese lavadero (P0-07).
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from src.modules.catalogo.application import ConsultarCatalogo
from src.modules.configuracion.application import ConfiguracionDto, LecturaConfiguracionApi
from src.modules.identidad_acceso.application import Autorizacion
from src.modules.reservas.application.dto import (
    ConfirmarReservaCmd,
    ConsultarFranjasCmd,
    FranjasLibresDto,
    PrepararReservaCmd,
    ReservaDto,
    ResultadoConfirmacionDto,
    ResumenReservaDto,
)
from src.modules.reservas.application.puertos import ReservasUoW
from src.modules.reservas.domain.errores import (
    ServicioInactivo,
    SinCupo,
    SinTarifa,
    SolicitudInvalida,
    TipoVehiculoInactivo,
)
from src.modules.reservas.domain.franjas import (
    Horario,
    Ocupacion,
    fin_de_reserva,
    franjas_ocupadas,
    hay_cupo,
    inicios_libres,
    mas_cercanos,
    validar_inicio,
)
from src.modules.reservas.domain.modelo import (
    Reserva,
    construir_reserva,
    normalizar_observaciones,
    validar_token,
)
from src.shared.clock import Clock
from src.shared.contexto import Contexto, Rol
from src.shared.errores import ErrorDominio, NoEncontrado

UowFactory = Callable[[], ReservasUoW]
GeneradorToken = Callable[[], str]


def _token_nuevo() -> str:
    return uuid4().hex


@dataclass(frozen=True, slots=True)
class _Par:
    """Servicio + tipo + tarifa del lavadero, ya verificados (P0-07, BR-24, DEC-016) y la configuracion."""

    servicio_id: UUID
    servicio_nombre: str
    duracion_min: int
    tipo_id: UUID
    tipo_nombre: str
    precio: Decimal
    config: ConfiguracionDto
    zona: ZoneInfo
    horario: Horario

    @property
    def franjas(self) -> int:
        return franjas_ocupadas(self.duracion_min)


def _horario(config: ConfiguracionDto) -> Horario:
    return {
        d.dia_semana: [
            (t.apertura, t.cierre) for t in d.tramos if t.apertura is not None and t.cierre is not None
        ]
        for d in config.horario.dias
    }


def _rango_del_dia(fecha: date, zona: ZoneInfo) -> tuple[datetime, datetime]:
    ini = datetime.combine(fecha, time.min, tzinfo=zona)
    return ini, datetime.combine(fecha + timedelta(days=1), time.min, tzinfo=zona)


class _Base:
    def __init__(
        self, uow: UowFactory, catalogo: ConsultarCatalogo, config: LecturaConfiguracionApi,
        autz: Autorizacion, reloj: Clock,
    ) -> None:
        self._uow, self._catalogo, self._config, self._autz, self._reloj = uow, catalogo, config, autz, reloj

    def _resolver_par(self, ctx: Contexto, servicio_id: UUID, tipo_id: UUID) -> _Par:
        """NoEncontrado (otro lavadero o inexistente), ServicioInactivo, TipoVehiculoInactivo, SinTarifa."""
        par = self._catalogo.par(ctx.lavadero_id, servicio_id, tipo_id)
        servicio, tipo, tarifa = par.servicio, par.tipo, par.tarifa
        self._autz.exigir_recurso(ctx, servicio.lavadero_id)
        self._autz.exigir_recurso(ctx, tipo.lavadero_id)
        if not servicio.activo:
            raise ServicioInactivo("El servicio ya no esta disponible para nuevas reservas")
        if not tipo.activo:
            raise TipoVehiculoInactivo("El tipo de vehiculo ya no esta disponible para nuevas reservas")
        if tarifa.precio is None:
            raise SinTarifa("Ese servicio no tiene tarifa para ese tipo de vehiculo")
        config = self._config.consultar(ctx.lavadero_id)
        return _Par(
            servicio.id, servicio.nombre, servicio.duracion_min, tipo.id, tipo.nombre, tarifa.precio,
            config, ZoneInfo(config.zona_horaria), _horario(config),
        )

    def _validar_inicio(self, par: _Par, inicio: datetime, ahora: datetime) -> None:
        r = par.config.reglas
        validar_inicio(
            inicio, par.franjas, ahora, par.zona, par.horario,
            r.min_anticipacion_horas, r.max_anticipacion_dias,
        )

    @staticmethod
    def _verificar_cupo(
        ocupaciones: list[Ocupacion], par: _Par, inicio: datetime, ahora: datetime
    ) -> None:
        """BR-16: en cada franja las activas deben ser menos que los puestos; si no, SinCupo."""
        if hay_cupo(inicio, par.franjas, ocupaciones, par.config.puestos):
            return
        r = par.config.reglas
        libres = inicios_libres(
            inicio.astimezone(par.zona).date(), par.franjas, par.horario, par.zona, ocupaciones,
            par.config.puestos, ahora, r.min_anticipacion_horas, r.max_anticipacion_dias,
        )
        pedido = inicio.astimezone(par.zona)
        alternativas = tuple(x.astimezone(par.zona) for x in mas_cercanos(pedido, libres))
        raise SinCupo(alternativas, "Franja no disponible")


class ConsultarFranjasLibres(_Base):
    """Nucleo reutilizable de SPEC-002 (DEC-038): inicios libres de un dia para servicio + tipo.

    Solo rol cliente. Errores: NoAutorizado/SinPerfilEnLavadero/MembresiaDesactivada, NoEncontrado (servicio o
    tipo inexistente o de otro lavadero), ServicioInactivo, TipoVehiculoInactivo, SinTarifa.
    """

    def __call__(self, cmd: ConsultarFranjasCmd, ctx: Contexto) -> FranjasLibresDto:
        self._autz.exigir(ctx, Rol.CLIENTE)
        ahora = self._reloj.ahora()
        par = self._resolver_par(ctx, cmd.servicio_id, cmd.tipo_vehiculo_id)
        desde, hasta = _rango_del_dia(cmd.fecha, par.zona)
        with self._uow() as uow:
            ocupaciones = uow.repo.ocupaciones(ctx.lavadero_id, desde, hasta)
        r = par.config.reglas
        libres = inicios_libres(
            cmd.fecha, par.franjas, par.horario, par.zona, ocupaciones, par.config.puestos, ahora,
            r.min_anticipacion_horas, r.max_anticipacion_dias,
        )
        return FranjasLibresDto(
            cmd.fecha, par.config.zona_horaria, par.servicio_nombre, par.tipo_nombre, par.duracion_min,
            par.precio, tuple(libres),
        )


class PrepararReserva(_Base):
    """Valida todo sin persistir y devuelve el resumen con un token nuevo (AC-003-09, BR-08).

    Solo rol cliente, para si mismo (DEC-037). Errores: los de `ConsultarFranjasLibres` mas
    ObservacionesInvalidas,
    SolicitudInvalida (fecha sin zona), InicioEnElPasado, FueraDeVentana, InicioNoAlineado, FueraDeHorario y
    SinCupo (con `alternativas`).
    """

    def __init__(
        self, uow: UowFactory, catalogo: ConsultarCatalogo, config: LecturaConfiguracionApi,
        autz: Autorizacion, reloj: Clock, nuevo_token: GeneradorToken = _token_nuevo,
    ) -> None:
        super().__init__(uow, catalogo, config, autz, reloj)
        self._nuevo_token = nuevo_token

    def __call__(self, cmd: PrepararReservaCmd, ctx: Contexto) -> ResumenReservaDto:
        self._autz.exigir(ctx, Rol.CLIENTE)
        observaciones = normalizar_observaciones(cmd.observaciones)
        ahora = self._reloj.ahora()
        par = self._resolver_par(ctx, cmd.servicio_id, cmd.tipo_vehiculo_id)
        self._validar_inicio(par, cmd.inicio, ahora)
        desde, hasta = _rango_del_dia(cmd.inicio.astimezone(par.zona).date(), par.zona)
        with self._uow() as uow:
            ocupaciones = uow.repo.ocupaciones(ctx.lavadero_id, desde, hasta)
        self._verificar_cupo(ocupaciones, par, cmd.inicio, ahora)
        return ResumenReservaDto(
            self._nuevo_token(), par.tipo_id, par.tipo_nombre, par.servicio_id, par.servicio_nombre,
            cmd.inicio.astimezone(par.zona), fin_de_reserva(cmd.inicio, par.franjas).astimezone(par.zona),
            par.config.zona_horaria, par.precio, par.duracion_min, observaciones,
        )


class ConfirmarReserva(_Base):
    """Crea la reserva confirmada (BR-12) en una transaccion corta con bloqueo del lavadero (ADR-002).

    Revalida TODO al confirmar (P03-13). Idempotente por `token` (ADR-007): el segundo envio devuelve la misma
    reserva con `ya_registrada=True`; un token usado por otro cliente responde NoEncontrado (P03-14).
    Solo rol cliente, para si mismo (DEC-037). No emite eventos ni crea recordatorios (DEC-040).
    Errores: los de `PrepararReserva`; SinCupo lleva hasta 5 inicios libres del mismo dia; ErrorGuardado.
    """

    def __call__(self, cmd: ConfirmarReservaCmd, ctx: Contexto) -> ResultadoConfirmacionDto:
        membresia_id = self._autz.exigir(ctx, Rol.CLIENTE)
        token = validar_token(cmd.token)
        observaciones = normalizar_observaciones(cmd.observaciones)
        if cmd.inicio.tzinfo is None:
            raise SolicitudInvalida("La fecha y hora deben incluir zona horaria")

        ahora = self._reloj.ahora()
        try:
            par = self._resolver_par(ctx, cmd.servicio_id, cmd.tipo_vehiculo_id)
            self._validar_inicio(par, cmd.inicio, ahora)
        except ErrorDominio:
            # Un reenvio tardio no se revalida (AC-003-02): si el token ya tiene reserva, es esa misma.
            with self._uow() as uow:
                previa = uow.repo.por_clave(ctx.lavadero_id, token)
            if previa is None:
                raise
            return self._ya_registrada(previa, membresia_id, ctx)
        nueva = construir_reserva(
            ctx.lavadero_id, membresia_id, par.servicio_id, par.tipo_id, cmd.inicio, par.duracion_min,
            par.precio, observaciones, token,
        )
        desde, hasta = _rango_del_dia(cmd.inicio.astimezone(par.zona).date(), par.zona)
        with self._uow() as uow:
            uow.repo.bloquear_lavadero(ctx.lavadero_id)
            existente = uow.repo.por_clave(ctx.lavadero_id, token)  # reenvio o doble envio simultaneo
            if existente is None:
                ocupaciones = uow.repo.ocupaciones(ctx.lavadero_id, desde, hasta)
                self._verificar_cupo(ocupaciones, par, cmd.inicio, ahora)
                creada = uow.repo.insertar(nueva, membresia_id, ahora)
                uow.commit()
        if existente is not None:
            return self._ya_registrada(existente, membresia_id, ctx, par)
        dto = _dto(creada, par.servicio_nombre, par.tipo_nombre, par.config.zona_horaria)
        return ResultadoConfirmacionDto(dto, False)

    def _ya_registrada(
        self, reserva: Reserva, membresia_id: UUID, ctx: Contexto, par: _Par | None = None
    ) -> ResultadoConfirmacionDto:
        if reserva.cliente_membresia_id != membresia_id:
            raise NoEncontrado("Solicitud no encontrada")
        mismo_par = par is not None and (par.servicio_id, par.tipo_id) == (
            reserva.servicio_id, reserva.tipo_vehiculo_id,
        )
        if par is not None and mismo_par:
            nombres, zona = (par.servicio_nombre, par.tipo_nombre), par.config.zona_horaria
        else:
            en_catalogo = self._catalogo.par(ctx.lavadero_id, reserva.servicio_id, reserva.tipo_vehiculo_id)
            nombres = (en_catalogo.servicio.nombre, en_catalogo.tipo.nombre)
            zona = self._config.consultar(ctx.lavadero_id).zona_horaria
        return ResultadoConfirmacionDto(_dto(reserva, nombres[0], nombres[1], zona), True)


def _dto(r: Reserva, servicio_nombre: str, tipo_nombre: str, zona: str) -> ReservaDto:
    z = ZoneInfo(zona)
    return ReservaDto(
        r.id, r.lavadero_id, r.servicio_id, servicio_nombre, r.tipo_vehiculo_id, tipo_nombre,
        r.inicio.astimezone(z), r.fin.astimezone(z), zona, r.precio, r.duracion_minutos, str(r.estado),
        r.observaciones,
    )
