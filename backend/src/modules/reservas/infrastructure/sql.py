"""Adaptadores SQL (SQLAlchemy Core) de los puertos de reservas. Dueno de `reserva` e `historial_estado`.
El bloqueo ADR-002 toma la fila de `lavadero` (solo `FOR UPDATE`; sus datos son de configuracion)."""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from functools import wraps
from typing import Any, Self
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from src.modules.reservas.domain.errores import ErrorGuardado
from src.modules.reservas.domain.estado import ESTADOS_ACTIVOS, EstadoReserva
from src.modules.reservas.domain.franjas import Ocupacion
from src.modules.reservas.domain.modelo import NuevaReserva, Reserva
from src.shared.errores import NoEncontrado

_COLS = (
    "id, lavadero_id, cliente_membresia_id, servicio_id, tipo_vehiculo_id, inicio, fin, franjas, "
    "COALESCE(duracion_minutos, franjas * 30) AS duracion_minutos, precio, estado, observaciones, "
    "clave_idempotencia"
)
_ACTIVOS = [e.value for e in ESTADOS_ACTIVOS]


def _traducir_fallo[**P, R](f: Callable[P, R]) -> Callable[P, R]:
    @wraps(f)
    def interior(*a: P.args, **k: P.kwargs) -> R:
        try:
            return f(*a, **k)
        except SQLAlchemyError as exc:
            raise ErrorGuardado("No se pudo guardar la reserva; intenta de nuevo") from exc

    return interior


def _reserva(r: Any) -> Reserva:
    return Reserva(
        r.id, r.lavadero_id, r.cliente_membresia_id, r.servicio_id, r.tipo_vehiculo_id, r.inicio, r.fin,
        r.franjas, r.duracion_minutos, r.precio, EstadoReserva(r.estado), r.observaciones,
        r.clave_idempotencia,
    )


class ReservaSql:
    def __init__(self, s: Session) -> None:
        self._s = s

    @_traducir_fallo
    def bloquear_lavadero(self, lavadero_id: UUID) -> None:
        fila = self._s.execute(
            text("SELECT id FROM lavadero WHERE id = :l FOR UPDATE"), {"l": lavadero_id}
        ).first()
        if fila is None:
            raise NoEncontrado("Lavadero no encontrado")

    def por_clave(self, lavadero_id: UUID, clave: str) -> Reserva | None:
        r = self._s.execute(
            text(f"SELECT {_COLS} FROM reserva WHERE lavadero_id = :l AND clave_idempotencia = :c"),
            {"l": lavadero_id, "c": clave},
        ).first()
        return None if r is None else _reserva(r)

    def ocupaciones(self, lavadero_id: UUID, desde: datetime, hasta: datetime) -> list[Ocupacion]:
        filas: Any = self._s.execute(
            text(
                "SELECT inicio, fin FROM reserva WHERE lavadero_id = :l AND estado = ANY(:e) "
                "AND inicio < :h AND fin > :d"
            ),
            {"l": lavadero_id, "e": _ACTIVOS, "d": desde, "h": hasta},
        ).all()
        return [Ocupacion(f.inicio, f.fin) for f in filas]

    def ocupaciones_futuras(self, lavadero_id: UUID, desde: datetime) -> list[Ocupacion]:
        filas: Any = self._s.execute(
            text("SELECT inicio, fin FROM reserva WHERE lavadero_id = :l AND estado = ANY(:e) AND fin > :d"),
            {"l": lavadero_id, "e": _ACTIVOS, "d": desde},
        ).all()
        return [Ocupacion(f.inicio, f.fin) for f in filas]

    @_traducir_fallo
    def insertar(self, nueva: NuevaReserva, responsable_membresia_id: UUID, ahora: datetime) -> Reserva:
        """Reserva + primer `historial_estado` en UN solo viaje (la fila del lavadero esta bloqueada)."""
        r = self._s.execute(
            text(
                "WITH r AS (INSERT INTO reserva (lavadero_id, cliente_membresia_id, servicio_id, "
                "tipo_vehiculo_id, inicio, fin, franjas, duracion_minutos, precio, estado, observaciones, "
                "clave_idempotencia) VALUES (:l, :m, :s, :t, :i, :f, :n, :d, :p, :e, :o, :c) RETURNING *), "
                "h AS (INSERT INTO historial_estado (reserva_id, lavadero_id, estado_anterior, estado_nuevo, "
                "responsable_membresia_id, fecha) SELECT id, lavadero_id, NULL, estado, :rm, :a FROM r) "
                f"SELECT {_COLS} FROM r"
            ),
            {
                "l": nueva.lavadero_id, "m": nueva.cliente_membresia_id, "s": nueva.servicio_id,
                "t": nueva.tipo_vehiculo_id, "i": nueva.inicio, "f": nueva.fin, "n": nueva.franjas,
                "d": nueva.duracion_minutos, "p": nueva.precio, "e": nueva.estado.value,
                "o": nueva.observaciones, "c": nueva.clave_idempotencia, "a": ahora,
                "rm": responsable_membresia_id,
            },
        ).one()
        return _reserva(r)


class ReservasUowSql:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sf = session_factory

    def __enter__(self) -> Self:
        self._s = self._sf()
        self.repo = ReservaSql(self._s)
        return self

    def __exit__(self, *exc: object) -> None:
        self._s.rollback()  # no-op si ya hubo commit
        self._s.close()

    @_traducir_fallo
    def commit(self) -> None:
        self._s.commit()
