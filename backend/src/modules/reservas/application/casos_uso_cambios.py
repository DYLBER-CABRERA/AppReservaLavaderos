"""SPEC-004: modificacion y cancelacion de reservas por el cliente (HU-C05, HU-C06).

Modificar es en dos pasos (DEC-058): `PrepararModificacion` valida sin persistir; `ConfirmarModificacion` y
`ConfirmarCancelacion` abren UNA transaccion corta con `FOR UPDATE` del lavadero y luego de la reserva
(orden global lavadero -> reserva, ADR-002) y revalidan todo. La reserva de otro cliente o de otro
lavadero responde NoEncontrado (BR-01, P0-07). Estos casos de uso no envian mensajes: el handler pide el
aviso a SPEC-005 salvo cuando el resultado es "ya estaba ..." (DEC-063, AC-004-19).

La regla de quien puede cambiar y con que limites vive en `PoliticaCambio`. SPEC-008 reutiliza el MISMO
nucleo con `POLITICA_ADMINISTRADOR` (DEC-074): cualquier reserva `confirmada` del lavadero (sin dueno), sin el
limite de cambio sobre la cita original (aunque ya haya pasado, DEC-075) y, para la nueva fecha, solo
`inicio > ahora`, alineada, dentro del horario y con cupo (sin ventana minima ni maxima, DEC-019, P08-03).
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from src.modules.catalogo.application import ConsultarCatalogo
from src.modules.configuracion.application import ConfiguracionDto, LecturaConfiguracionApi
from src.modules.identidad_acceso.application import Autorizacion
from src.modules.reservas.application.casos_uso import _dto, _horario, _rango_del_dia
from src.modules.reservas.application.dto import (
    ConsultarFranjasModificarCmd,
    FranjasLibresDto,
    ModificarReservaCmd,
    ReservaDto,
    ResultadoCancelacionDto,
    ResultadoModificacionDto,
    ResumenModificacionDto,
)
from src.modules.reservas.application.puertos import ReservasUoW
from src.modules.reservas.domain.errores import (
    FueraDeLimiteCambio,
    ReservaNoModificable,
    SinCambios,
    SinCupo,
    SolicitudInvalida,
)
from src.modules.reservas.domain.estado import EstadoReserva, puede_cambiar
from src.modules.reservas.domain.franjas import (
    Ocupacion,
    cambio_en_plazo,
    fin_de_reserva,
    hay_cupo,
    inicios_libres,
    inicios_libres_futuros,
    mas_cercanos,
    validar_inicio,
    validar_inicio_futuro,
)
from src.modules.reservas.domain.modelo import Reserva
from src.shared.clock import Clock
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoEncontrado

UowFactory = Callable[[], ReservasUoW]


@dataclass(frozen=True, slots=True)
class PoliticaCambio:
    """Quien cambia la reserva y bajo que limites (BR-01, BR-14, DEC-019)."""

    rol: Rol
    solo_propias: bool  # el cliente solo toca sus reservas (BR-01)
    aplica_limite: bool  # limite_cambio_horas sobre la cita original (el administrador no lo tiene, DEC-019)
    # ventana min/max de reservar sobre la NUEVA fecha (BR-14); sin ella basta `inicio > ahora` (DEC-019)
    aplica_ventana: bool = True


POLITICA_CLIENTE = PoliticaCambio(Rol.CLIENTE, solo_propias=True, aplica_limite=True)
# SPEC-008 (BR-18, DEC-019, DEC-074, DEC-075): el administrador gestiona cualquier reserva confirmada.
POLITICA_ADMINISTRADOR = PoliticaCambio(
    Rol.ADMINISTRADOR, solo_propias=False, aplica_limite=False, aplica_ventana=False
)


@dataclass(frozen=True, slots=True)
class _Entorno:
    config: ConfiguracionDto
    zona: ZoneInfo


class _BaseCambio:
    def __init__(
        self, uow: UowFactory, catalogo: ConsultarCatalogo, config: LecturaConfiguracionApi,
        autz: Autorizacion, reloj: Clock, politica: PoliticaCambio = POLITICA_CLIENTE,
    ) -> None:
        self._uow, self._catalogo, self._config = uow, catalogo, config
        self._autz, self._reloj, self._politica = autz, reloj, politica

    def _entorno(self, ctx: Contexto) -> _Entorno:
        cfg = self._config.consultar(ctx.lavadero_id)
        return _Entorno(cfg, ZoneInfo(cfg.zona_horaria))

    def _cargar(
        self, uow: ReservasUoW, ctx: Contexto, membresia_id: UUID, reserva_id: UUID, bloquear: bool = False
    ) -> Reserva:
        """NoEncontrado si no existe, es de otro lavadero o (politica cliente) de otro cliente."""
        r = uow.repo.obtener(ctx.lavadero_id, reserva_id, bloquear)
        if r is None:
            raise NoEncontrado("Reserva no encontrada")
        self._autz.exigir_recurso(ctx, r.lavadero_id)
        if self._politica.solo_propias and r.cliente_membresia_id != membresia_id:
            raise NoEncontrado("Reserva no encontrada")
        return r

    def _exigir_cambiable(self, r: Reserva, env: _Entorno, ahora: datetime) -> None:
        """BR-13: solo `confirmada`; BR-14: limite sobre la cita ORIGINAL, inclusivo (P04-06)."""
        if not puede_cambiar(r.estado):
            raise ReservaNoModificable(str(r.estado))
        limite = env.config.reglas.limite_cambio_horas
        if self._politica.aplica_limite and not cambio_en_plazo(r.inicio, ahora, limite):
            raise FueraDeLimiteCambio(limite)

    def _dto(self, r: Reserva, env: _Entorno) -> ReservaDto:
        # DEC-065: nombres aunque el servicio o el tipo esten desactivados (sin exigir tarifa ni actividad)
        servicio = self._catalogo.servicio(r.lavadero_id, r.servicio_id)
        tipo = self._catalogo.tipo_vehiculo(r.lavadero_id, r.tipo_vehiculo_id)
        return _dto(r, servicio.nombre, tipo.nombre, env.config.zona_horaria)

    def _validar_nuevo_inicio(
        self, uow: ReservasUoW, r: Reserva, nuevo: datetime, env: _Entorno, ahora: datetime
    ) -> None:
        """BR-14 (ventana sobre la NUEVA fecha), BR-16, BR-22 y cupo sin contar la propia reserva (DEC-059).
        Sin ventana (administrador): `inicio > ahora` estricto (DEC-019).
        Errores: InicioEnElPasado, FueraDeVentana, InicioNoAlineado, FueraDeHorario, SinCupo."""
        reglas, horario = env.config.reglas, _horario(env.config)
        if self._politica.aplica_ventana:
            validar_inicio(
                nuevo, r.franjas, ahora, env.zona, horario, reglas.min_anticipacion_horas,
                reglas.max_anticipacion_dias,
            )
        else:
            validar_inicio_futuro(nuevo, r.franjas, ahora, env.zona, horario)
        desde, hasta = _rango_del_dia(nuevo.astimezone(env.zona).date(), env.zona)
        ocupaciones = uow.repo.ocupaciones(r.lavadero_id, desde, hasta, excluir_reserva_id=r.id)
        if hay_cupo(nuevo, r.franjas, ocupaciones, env.config.puestos):
            return
        libres = self._libres(r, nuevo.astimezone(env.zona).date(), ocupaciones, env, ahora)
        pedido = nuevo.astimezone(env.zona)
        alternativas = tuple(x.astimezone(env.zona) for x in mas_cercanos(pedido, libres))
        raise SinCupo(alternativas, "Franja no disponible")

    def _libres(
        self, r: Reserva, fecha: date, ocupaciones: list[Ocupacion], env: _Entorno, ahora: datetime
    ) -> list[datetime]:
        reglas = env.config.reglas
        if not self._politica.aplica_ventana:  # administrador: cualquier inicio futuro (DEC-019)
            return inicios_libres_futuros(
                fecha, r.franjas, _horario(env.config), env.zona, ocupaciones, env.config.puestos, ahora
            )
        return inicios_libres(
            fecha, r.franjas, _horario(env.config), env.zona, ocupaciones,
            env.config.puestos, ahora, reglas.min_anticipacion_horas, reglas.max_anticipacion_dias,
        )


def _exigir_con_zona(nuevo: datetime) -> None:
    if nuevo.tzinfo is None or nuevo.utcoffset() is None:
        raise SolicitudInvalida("La fecha y hora deben incluir zona horaria")


class ConsultarFranjasParaModificar(_BaseCambio):
    """Inicios libres de una fecha para MOVER una reserva: la propia reserva no ocupa cupo (DEC-059).

    Politica cliente: solo rol cliente y solo reservas propias. Politica administrador (SPEC-008): cualquier
    reserva del lavadero, inicios futuros sin ventana.
    Errores: NoAutorizado/SinPerfilEnLavadero/MembresiaDesactivada,
    NoEncontrado (reserva inexistente, ajena o de otro lavadero), ReservaNoModificable (no `confirmada`),
    FueraDeLimiteCambio. Usa duracion y franjas guardadas (DEC-065): no exige servicio activo ni tarifa.
    """

    def __call__(self, cmd: ConsultarFranjasModificarCmd, ctx: Contexto) -> FranjasLibresDto:
        membresia_id = self._autz.exigir(ctx, self._politica.rol)
        ahora = self._reloj.ahora()
        env = self._entorno(ctx)
        with self._uow() as uow:
            r = self._cargar(uow, ctx, membresia_id, cmd.reserva_id)
            self._exigir_cambiable(r, env, ahora)
            desde, hasta = _rango_del_dia(cmd.fecha, env.zona)
            ocupaciones = uow.repo.ocupaciones(ctx.lavadero_id, desde, hasta, excluir_reserva_id=r.id)
        libres = self._libres(r, cmd.fecha, ocupaciones, env, ahora)
        dto = self._dto(r, env)
        return FranjasLibresDto(
            cmd.fecha, env.config.zona_horaria, dto.servicio_nombre, dto.tipo_vehiculo_nombre,
            r.duracion_minutos, r.precio, tuple(libres),
        )


class PrepararModificacion(_BaseCambio):
    """Valida todo sin persistir y devuelve el resumen "antes -> despues" (AC-004-15, BR-08).

    Errores: los de `ConsultarFranjasParaModificar` mas SolicitudInvalida (fecha sin zona), SinCambios (misma
    fecha, DEC-060), InicioEnElPasado, FueraDeVentana, InicioNoAlineado, FueraDeHorario y SinCupo (con
    `alternativas`: hasta 5 inicios libres del mismo dia).
    """

    def __call__(self, cmd: ModificarReservaCmd, ctx: Contexto) -> ResumenModificacionDto:
        membresia_id = self._autz.exigir(ctx, self._politica.rol)
        _exigir_con_zona(cmd.nuevo_inicio)
        ahora = self._reloj.ahora()
        env = self._entorno(ctx)
        with self._uow() as uow:
            r = self._cargar(uow, ctx, membresia_id, cmd.reserva_id)
            if puede_cambiar(r.estado) and r.inicio == cmd.nuevo_inicio:
                raise SinCambios("La nueva fecha es igual a la actual")
            self._exigir_cambiable(r, env, ahora)
            self._validar_nuevo_inicio(uow, r, cmd.nuevo_inicio, env, ahora)
        fin = fin_de_reserva(cmd.nuevo_inicio, r.franjas)
        return ResumenModificacionDto(
            self._dto(r, env), cmd.nuevo_inicio.astimezone(env.zona), fin.astimezone(env.zona)
        )


class ConfirmarModificacion(_BaseCambio):
    """Mueve la reserva en UNA transaccion con `FOR UPDATE` del lavadero y luego de la reserva (ADR-002).

    Revalida estado, limite sobre la original, ventana, alineacion, horario y cupo sobre la nueva. Conserva
    servicio, tipo, precio y duracion (DEC-057, AC-004-16); actualiza `inicio` y
    `fin = inicio + franjas x 30 min` y escribe una fila de `historial_estado` (confirmada -> confirmada,
    responsable = su membresia, DEC-061).
    Doble toque: si la reserva ya esta en esa fecha devuelve `ya_modificada=True` sin escribir (DEC-060).
    Errores: los de `PrepararModificacion` salvo SinCambios; ErrorGuardado (rollback completo, AC-004-17).
    """

    def __call__(self, cmd: ModificarReservaCmd, ctx: Contexto) -> ResultadoModificacionDto:
        membresia_id = self._autz.exigir(ctx, self._politica.rol)
        _exigir_con_zona(cmd.nuevo_inicio)
        env = self._entorno(ctx)
        with self._uow() as uow:
            uow.repo.bloquear_lavadero(ctx.lavadero_id)
            r = self._cargar(uow, ctx, membresia_id, cmd.reserva_id, bloquear=True)
            ahora = self._reloj.ahora()  # tras tomar los bloqueos: la espera no corre el limite de 2 h
            if puede_cambiar(r.estado) and r.inicio == cmd.nuevo_inicio:
                return ResultadoModificacionDto(self._dto(r, env), True)
            self._exigir_cambiable(r, env, ahora)
            self._validar_nuevo_inicio(uow, r, cmd.nuevo_inicio, env, ahora)
            fin = fin_de_reserva(cmd.nuevo_inicio, r.franjas)
            nueva = uow.repo.actualizar_inicio(ctx.lavadero_id, r.id, cmd.nuevo_inicio, fin)
            uow.repo.registrar_historial(
                ctx.lavadero_id, r.id, EstadoReserva.CONFIRMADA, EstadoReserva.CONFIRMADA, membresia_id, ahora
            )
            uow.commit()
        return ResultadoModificacionDto(self._dto(nueva, env), False)


class PrepararCancelacion(_BaseCambio):
    """Resumen de la reserva por cancelar (BR-08); no persiste. Devuelve la reserva vigente.

    Errores: NoAutorizado/SinPerfilEnLavadero/MembresiaDesactivada, NoEncontrado, ReservaNoModificable (no
    `confirmada`, incluida la ya cancelada), FueraDeLimiteCambio.
    """

    def __call__(self, reserva_id: UUID, ctx: Contexto) -> ReservaDto:
        membresia_id = self._autz.exigir(ctx, self._politica.rol)
        ahora = self._reloj.ahora()
        env = self._entorno(ctx)
        with self._uow() as uow:
            r = self._cargar(uow, ctx, membresia_id, reserva_id)
        self._exigir_cambiable(r, env, ahora)
        return self._dto(r, env)


class ConfirmarCancelacion(_BaseCambio):
    """Pasa la reserva a `cancelada` con el mismo bloqueo (lavadero -> reserva); el cupo queda libre (DEC-064)
    y se escribe una fila de historial (confirmada -> cancelada, responsable = su membresia).

    Doble toque: si ya estaba `cancelada` devuelve `ya_cancelada=True`, sin error ni nueva fila (DEC-060).
    Errores: NoAutorizado/SinPerfilEnLavadero/MembresiaDesactivada, NoEncontrado, ReservaNoModificable (`en
    atencion` o `finalizada`), FueraDeLimiteCambio, ErrorGuardado (rollback completo, AC-004-17).
    """

    def __call__(self, reserva_id: UUID, ctx: Contexto) -> ResultadoCancelacionDto:
        membresia_id = self._autz.exigir(ctx, self._politica.rol)
        env = self._entorno(ctx)
        with self._uow() as uow:
            uow.repo.bloquear_lavadero(ctx.lavadero_id)
            r = self._cargar(uow, ctx, membresia_id, reserva_id, bloquear=True)
            ahora = self._reloj.ahora()
            if r.estado is EstadoReserva.CANCELADA:
                return ResultadoCancelacionDto(self._dto(r, env), True)
            self._exigir_cambiable(r, env, ahora)
            nueva = uow.repo.actualizar_estado(ctx.lavadero_id, r.id, EstadoReserva.CANCELADA)
            uow.repo.registrar_historial(
                ctx.lavadero_id, r.id, EstadoReserva.CONFIRMADA, EstadoReserva.CANCELADA, membresia_id, ahora
            )
            uow.commit()
        return ResultadoCancelacionDto(self._dto(nueva, env), False)
