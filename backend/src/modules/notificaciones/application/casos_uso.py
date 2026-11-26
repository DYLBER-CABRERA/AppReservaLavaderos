"""Casos de uso de notificaciones (SPEC-005, HU-C07).

Programacion (DEC-079): los handlers de reservar, modificar y cancelar (SPEC-003, 004 y 008) llaman a
`al_confirmar`, `al_modificar` o `al_cancelar` DESPUES del commit de la reserva y solo cuando hubo un cambio
real (no en los "ya estaba ..."); asi `reservas` no depende de `notificaciones` (DEC-040). Cada llamada es una
transaccion corta de `notificaciones` (DEC-082). El aviso es de mejor esfuerzo (P05-02): `avisar_sin_fallar`
registra el fallo y nunca revierte la reserva (AC-005-16).

Envio (DEC-078, DEC-083): un tick reclama hasta 20 filas vencidas con `FOR UPDATE SKIP LOCKED`, decide si
siguen vigentes, las arrienda (`intentos + 1`, `programado_para = ahora + 60 s`) y las entrega al puerto
`EnviadorMensajes`; luego registra el resultado. El bucle asincrono vive en `bucle.py` y lo arranca la
interfaz en `post_init` (P05-05: sin APScheduler).
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime
from uuid import UUID

from src.modules.configuracion.application import LecturaConfiguracionApi
from src.modules.identidad_acceso.application import Autorizacion, LecturaIdentidad
from src.modules.notificaciones.application.dto import AvisoDto, ProgramacionDto
from src.modules.notificaciones.application.puertos import NotificacionesUoW
from src.modules.notificaciones.domain.errores import AvisoNoAplicable
from src.modules.notificaciones.domain.modelo import (
    ESPERA_REINTENTO,
    LOTE,
    MAX_INTENTOS,
    RECORDATORIOS,
    Aviso,
    EstadoAviso,
    ResultadoEnvio,
    SituacionReserva,
    TipoAviso,
    debe_enviarse,
    estado_tras_envio,
    plan_recordatorios,
)
from src.modules.reservas.application import (
    EstadoReserva,
    ObtenerReservaParaAviso,
    ReservaParaAvisoDto,
)
from src.shared.clock import Clock
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoEncontrado

log = logging.getLogger(__name__)

UowFactory = Callable[[], NotificacionesUoW]


class _Programar:
    def __init__(
        self, uow: UowFactory, reservas: ObtenerReservaParaAviso, config: LecturaConfiguracionApi,
        autz: Autorizacion, reloj: Clock,
    ) -> None:
        self._uow, self._reservas, self._config, self._autz, self._reloj = uow, reservas, config, autz, reloj

    def _reserva(self, ctx: Contexto, reserva_id: UUID, *roles: Rol) -> ReservaParaAvisoDto:
        """Autoriza al actor y relee la reserva de SU lavadero (P0-07): NoEncontrado si no existe, es de otro
        lavadero o (cliente) no es suya. No se confia en datos que traiga el handler."""
        membresia_id = self._autz.exigir(ctx, *roles)
        r = self._reservas(ctx.lavadero_id, reserva_id)
        if r is None:
            raise NoEncontrado("Reserva no encontrada")
        self._autz.exigir_recurso(ctx, r.reserva.lavadero_id)
        if ctx.rol is Rol.CLIENTE and r.cliente_membresia_id != membresia_id:
            raise NoEncontrado("Reserva no encontrada")
        return r

    def _programar_recordatorios(self, uow: NotificacionesUoW, r: ReservaParaAvisoDto) -> list[TipoAviso]:
        """Solo para una reserva `confirmada`; con los avisos configurados AHORA (AC-005-06)."""
        if EstadoReserva(r.reserva.estado) is not EstadoReserva.CONFIRMADA:
            return []
        reglas = self._config.consultar(r.reserva.lavadero_id).reglas
        plan = plan_recordatorios(
            r.reserva.inicio, self._reloj.ahora(), reglas.aviso_1_horas, reglas.aviso_2_horas
        )
        for p in plan:
            uow.repo.insertar(r.reserva.lavadero_id, r.reserva.id, p.tipo, p.programado_para)
        return [p.tipo for p in plan]


class AlConfirmar(_Programar):
    """Tras crear una reserva (`ya_registrada = False`): un aviso `confirmacion` para ahora y los
    recordatorios cuya hora sea ahora o futura (AC-005-01, AC-005-02, AC-005-05). Idempotente: si la reserva
    ya tiene su `confirmacion`, no hace nada (doble envio, AC-005-01).

    Solo el cliente dueno. Errores: NoAutorizado/SinPerfilEnLavadero/MembresiaDesactivada, NoEncontrado,
    ErrorGuardado.
    """

    def __call__(self, ctx: Contexto, reserva_id: UUID) -> ProgramacionDto:
        r = self._reserva(ctx, reserva_id, Rol.CLIENTE)
        lav = r.reserva.lavadero_id
        with self._uow() as uow:
            uow.repo.bloquear_reserva(lav, r.reserva.id)
            if uow.repo.existe(lav, r.reserva.id, TipoAviso.CONFIRMACION):
                return ProgramacionDto(())
            uow.repo.insertar(lav, r.reserva.id, TipoAviso.CONFIRMACION, self._reloj.ahora())
            creados = [TipoAviso.CONFIRMACION, *self._programar_recordatorios(uow, r)]
            uow.commit()
        return ProgramacionDto(tuple(creados))


class AlModificar(_Programar):
    """Tras modificar (`ya_modificada = False`), por el cliente (SPEC-004) o el administrador (SPEC-008):
    anula los recordatorios pendientes, crea los nuevos con el nuevo inicio y un aviso `cambio` (AC-005-03,
    AC-005-04). Nunca quedan dos pendientes del mismo tipo para la reserva; los ya enviados no se tocan.

    Cliente (solo su reserva) o administrador. Errores: los de `AlConfirmar`.
    """

    def __call__(self, ctx: Contexto, reserva_id: UUID) -> ProgramacionDto:
        r = self._reserva(ctx, reserva_id, Rol.CLIENTE, Rol.ADMINISTRADOR)
        lav = r.reserva.lavadero_id
        with self._uow() as uow:
            uow.repo.bloquear_reserva(lav, r.reserva.id)
            anulados = uow.repo.anular_pendientes(lav, r.reserva.id, RECORDATORIOS)
            creados = self._programar_recordatorios(uow, r)
            uow.repo.insertar(lav, r.reserva.id, TipoAviso.CAMBIO, self._reloj.ahora())
            uow.commit()
        return ProgramacionDto((*creados, TipoAviso.CAMBIO), anulados)


class AlCancelar(_Programar):
    """Tras cancelar (`ya_cancelada = False`), por el cliente o el administrador: anula los recordatorios
    pendientes e inserta un aviso `cancelacion` (AC-005-03, AC-005-04). Idempotente: una sola `cancelacion`
    por reserva.

    Cliente (solo su reserva) o administrador. Errores: los de `AlConfirmar` y AvisoNoAplicable (la reserva no
    esta cancelada).
    """

    def __call__(self, ctx: Contexto, reserva_id: UUID) -> ProgramacionDto:
        r = self._reserva(ctx, reserva_id, Rol.CLIENTE, Rol.ADMINISTRADOR)
        if EstadoReserva(r.reserva.estado) is not EstadoReserva.CANCELADA:
            raise AvisoNoAplicable("La reserva no esta cancelada")
        lav = r.reserva.lavadero_id
        with self._uow() as uow:
            uow.repo.bloquear_reserva(lav, r.reserva.id)
            anulados = uow.repo.anular_pendientes(lav, r.reserva.id, RECORDATORIOS)
            creados: tuple[TipoAviso, ...] = ()
            if not uow.repo.existe(lav, r.reserva.id, TipoAviso.CANCELACION):
                uow.repo.insertar(lav, r.reserva.id, TipoAviso.CANCELACION, self._reloj.ahora())
                creados = (TipoAviso.CANCELACION,)
            uow.commit()
        return ProgramacionDto(creados, anulados)


def avisar_sin_fallar(
    programar: Callable[[Contexto, UUID], ProgramacionDto], ctx: Contexto, reserva_id: UUID
) -> bool:
    """Mejor esfuerzo (P05-02, AC-005-16): ejecuta `al_*` y, si falla por cualquier motivo, lo registra sin
    datos personales y devuelve False. La reserva ya quedo guardada y el usuario ve el resultado exitoso."""
    try:
        programar(ctx, reserva_id)
    except Exception as exc:  # noqa: BLE001 - el aviso nunca debe romper el flujo del usuario
        log.warning("No se pudieron programar los avisos de una reserva (%s)", type(exc).__name__)
        return False
    return True


class ReclamarPendientes:
    """Primer paso del tick (sincrono, se ejecuta en un hilo): reclama hasta `limite` filas vencidas
    (`FOR UPDATE SKIP LOCKED`, AC-005-12), anula las que ya no corresponden (AC-005-07, AC-005-11, AC-005-13)
    y arrienda las demas (`intentos + 1`, reintento posible a los 60 s) en UNA transaccion corta. Devuelve los
    avisos por enviar con los datos actuales de la reserva.

    Lecturas internas sin autorizacion de rol (es el job, no un usuario): cada fila se resuelve con SU
    `lavadero_id` (DEC-085).
    """

    def __init__(
        self, uow: UowFactory, reservas: ObtenerReservaParaAviso, identidad: LecturaIdentidad,
        config: LecturaConfiguracionApi, reloj: Clock,
    ) -> None:
        self._uow, self._reservas, self._identidad = uow, reservas, identidad
        self._config, self._reloj = config, reloj

    def __call__(self, limite: int = LOTE) -> list[AvisoDto]:
        ahora = self._reloj.ahora()
        salida: list[AvisoDto] = []
        nombres: dict[UUID, str] = {}
        with self._uow() as uow:
            for aviso in uow.repo.reclamar(ahora, limite):
                try:
                    dto = self._componer(aviso, nombres, ahora)
                except Exception as exc:  # noqa: BLE001 - una fila con problemas no frena la cola
                    # Cuenta como un intento fallido transitorio: se reintenta a los 60 s, hasta 3 veces.
                    log.warning("Aviso %s: no se pudo leer la reserva (%s)", aviso.id, type(exc).__name__)
                    uow.repo.arrendar(aviso.lavadero_id, aviso.id, ahora + ESPERA_REINTENTO)
                    if aviso.intentos + 1 >= MAX_INTENTOS:
                        uow.repo.marcar(aviso.lavadero_id, aviso.id, EstadoAviso.FALLIDO)
                    continue
                if dto is None:
                    uow.repo.marcar(aviso.lavadero_id, aviso.id, EstadoAviso.ANULADO)
                    continue
                # Reclamo antes de enviar (DEC-083): si el bot cae mientras envia, la fila vuelve a estar
                # disponible a los 60 s (entrega al menos una vez, P05-06).
                uow.repo.arrendar(aviso.lavadero_id, aviso.id, ahora + ESPERA_REINTENTO)
                salida.append(dto)
            uow.commit()
        return salida

    def _componer(self, aviso: Aviso, nombres: dict[UUID, str], ahora: datetime) -> AvisoDto | None:
        """None si el aviso ya no debe enviarse (la fila se anula)."""
        r = self._reservas(aviso.lavadero_id, aviso.reserva_id)
        telegram_id = (
            None if r is None
            else self._identidad.telegram_id_de_membresia(aviso.lavadero_id, r.cliente_membresia_id)
        )
        situacion = None if r is None else SituacionReserva(
            EstadoReserva(r.reserva.estado) is EstadoReserva.CONFIRMADA, r.reserva.inicio,
            telegram_id is not None,
        )
        if r is None or telegram_id is None or not debe_enviarse(aviso, situacion, ahora):
            return None
        if aviso.lavadero_id not in nombres:
            nombres[aviso.lavadero_id] = self._config.consultar(aviso.lavadero_id).nombre
        d = r.reserva
        return AvisoDto(
            aviso.id, aviso.lavadero_id, aviso.tipo, aviso.intentos + 1, telegram_id,
            nombres[aviso.lavadero_id], d.servicio_nombre, d.tipo_vehiculo_nombre, d.inicio, d.fin,
            d.zona_horaria, d.precio, d.duracion_minutos,
        )


class RegistrarResultado:
    """Segundo paso del tick: guarda el resultado del envio (AC-005-08, AC-005-09, AC-005-10). Devuelve el
    estado en que queda la fila. El log no incluye nombre ni `telegram_id` (AC-005-09)."""

    def __init__(self, uow: UowFactory, reloj: Clock) -> None:
        self._uow, self._reloj = uow, reloj

    def __call__(self, aviso: AvisoDto, resultado: ResultadoEnvio) -> EstadoAviso:
        ahora = self._reloj.ahora()
        tras = estado_tras_envio(resultado, aviso.intentos, ahora)
        with self._uow() as uow:
            if tras.estado is EstadoAviso.ENVIADO:
                uow.repo.marcar(aviso.lavadero_id, aviso.aviso_id, EstadoAviso.ENVIADO, enviado_en=ahora)
            else:
                uow.repo.marcar(
                    aviso.lavadero_id, aviso.aviso_id, tras.estado, programado_para=tras.reintentar_en,
                    solo_si_pendiente=True,
                )
            uow.commit()
        if tras.estado is not EstadoAviso.ENVIADO:
            log.info("Aviso %s (%s): %s tras %s intento(s)", aviso.aviso_id, aviso.tipo, tras.estado,
                     aviso.intentos)
        return tras.estado
