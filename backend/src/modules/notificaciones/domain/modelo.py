"""Dominio de notificaciones (SPEC-005): tipos y estados del aviso, plan de recordatorios y reglas de envio.
Puro: sin frameworks, sin reloj propio (la hora entra como argumento)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from uuid import UUID


class TipoAviso(StrEnum):
    """Valores de `recordatorio.tipo` (DEC-080). Unico lugar donde se escriben estas cadenas."""

    CONFIRMACION = "confirmacion"
    RECORDATORIO_1 = "recordatorio_1"
    RECORDATORIO_2 = "recordatorio_2"
    CAMBIO = "cambio"
    CANCELACION = "cancelacion"


class EstadoAviso(StrEnum):
    """Valores de `recordatorio.estado` (DEC-080)."""

    PENDIENTE = "pendiente"
    ENVIADO = "enviado"
    FALLIDO = "fallido"
    ANULADO = "anulado"


class ResultadoEnvio(StrEnum):
    """Lo que el puerto `EnviadorMensajes` informa tras intentar un envio (DEC-083)."""

    ENVIADO = "enviado"
    BLOQUEADO = "bloqueado"  # Forbidden: el cliente bloqueo el bot; sin reintentos (AC-005-09)
    ERROR_TRANSITORIO = "error_transitorio"  # red, TimedOut, RetryAfter, 5xx: reintento (AC-005-10)


RECORDATORIOS: tuple[TipoAviso, ...] = (TipoAviso.RECORDATORIO_1, TipoAviso.RECORDATORIO_2)
MAX_INTENTOS = 3  # DEC-083: 3 intentos en total
ESPERA_REINTENTO = timedelta(seconds=60)  # DEC-083
RETRASO_MAXIMO_RECORDATORIO = timedelta(minutes=15)  # DEC-081
LOTE = 20  # DEC-083: filas por tick


def es_recordatorio(tipo: TipoAviso) -> bool:
    return tipo in RECORDATORIOS


@dataclass(frozen=True, slots=True)
class AvisoProgramado:
    tipo: TipoAviso
    programado_para: datetime


def plan_recordatorios(
    inicio: datetime, ahora: datetime, aviso_1_horas: int, aviso_2_horas: int
) -> list[AvisoProgramado]:
    """BR-15, DEC-081, AC-005-05: `programado_para = inicio - aviso_N_horas`, solo si es ahora o futuro
    (inclusivo). Los valores se toman al programar; cambiar la configuracion despues no reprograma
    (AC-005-06)."""
    plan = []
    for tipo, horas in ((TipoAviso.RECORDATORIO_1, aviso_1_horas), (TipoAviso.RECORDATORIO_2, aviso_2_horas)):
        cuando = inicio - timedelta(hours=horas)
        if cuando >= ahora:
            plan.append(AvisoProgramado(tipo, cuando))
    return plan


@dataclass(frozen=True, slots=True)
class Aviso:
    """Fila de la outbox `recordatorio` (con su `lavadero_id`, BR-17)."""

    id: UUID
    lavadero_id: UUID
    reserva_id: UUID
    tipo: TipoAviso
    programado_para: datetime
    estado: EstadoAviso
    intentos: int
    enviado_en: datetime | None = None


@dataclass(frozen=True, slots=True)
class SituacionReserva:
    """Lo que el job sabe de la reserva al enviar (leido con el `lavadero_id` de la fila, DEC-085)."""

    confirmada: bool
    inicio: datetime
    tiene_destinatario: bool  # el cliente dueno tiene telegram_id


def debe_enviarse(aviso: Aviso, reserva: SituacionReserva | None, ahora: datetime) -> bool:
    """DEC-081, DEC-085, AC-005-07, AC-005-11, AC-005-13. False -> la fila se marca `anulado` sin enviar.

    - Reserva inexistente en el lavadero de la fila o sin destinatario: no se envia.
    - Recordatorio: exige reserva `confirmada` con cita futura; en su primer intento, mas de 15 min de retraso
      sobre su hora lo anula (en los reintentos la hora ya se corrio por la espera de 60 s).
    - Confirmacion, cambio y cancelacion: se envian siempre, aunque lleguen tarde.
    """
    if reserva is None or not reserva.tiene_destinatario:
        return False
    if not es_recordatorio(aviso.tipo):
        return True
    if not reserva.confirmada or reserva.inicio <= ahora:
        return False
    return not (aviso.intentos == 0 and ahora - aviso.programado_para > RETRASO_MAXIMO_RECORDATORIO)


@dataclass(frozen=True, slots=True)
class TrasEnvio:
    estado: EstadoAviso
    reintentar_en: datetime | None = None  # solo si sigue `pendiente`
    enviado_en: datetime | None = None


def estado_tras_envio(resultado: ResultadoEnvio, intentos: int, ahora: datetime) -> TrasEnvio:
    """DEC-083: `intentos` ya incluye el intento actual (se suma al reclamar). Enviado -> `enviado`;
    bloqueado -> `fallido` sin reintento; error transitorio -> reintento a los 60 s hasta 3 intentos y luego
    `fallido`."""
    if resultado is ResultadoEnvio.ENVIADO:
        return TrasEnvio(EstadoAviso.ENVIADO, enviado_en=ahora)
    if resultado is ResultadoEnvio.BLOQUEADO or intentos >= MAX_INTENTOS:
        return TrasEnvio(EstadoAviso.FALLIDO)
    return TrasEnvio(EstadoAviso.PENDIENTE, reintentar_en=ahora + ESPERA_REINTENTO)
