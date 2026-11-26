"""Adaptador SQL (SQLAlchemy Core) de la outbox `recordatorio` (ADR-003). Dueno de la tabla `recordatorio`;
no lee ni bloquea `reserva` (la serializacion por reserva usa un bloqueo de asesoria transaccional)."""
from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime
from functools import wraps
from typing import Any, Self
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from src.modules.notificaciones.domain.errores import ErrorGuardado
from src.modules.notificaciones.domain.modelo import Aviso, EstadoAviso, TipoAviso

_COLS = "id, lavadero_id, reserva_id, tipo, programado_para, estado, intentos, enviado_en"
_TIPOS = [t.value for t in TipoAviso]


def _traducir_fallo[**P, R](f: Callable[P, R]) -> Callable[P, R]:
    @wraps(f)
    def interior(*a: P.args, **k: P.kwargs) -> R:
        try:
            return f(*a, **k)
        except SQLAlchemyError as exc:
            raise ErrorGuardado("No se pudieron guardar los avisos") from exc

    return interior


def _aviso(r: Any) -> Aviso:
    return Aviso(
        r.id, r.lavadero_id, r.reserva_id, TipoAviso(r.tipo), r.programado_para, EstadoAviso(r.estado),
        r.intentos, r.enviado_en,
    )


class RecordatorioSql:
    def __init__(self, s: Session) -> None:
        self._s = s

    @_traducir_fallo
    def bloquear_reserva(self, lavadero_id: UUID, reserva_id: UUID) -> None:
        self._s.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
            {"k": f"recordatorio:{lavadero_id}:{reserva_id}"},
        )

    @_traducir_fallo
    def existe(self, lavadero_id: UUID, reserva_id: UUID, tipo: TipoAviso) -> bool:
        return (
            self._s.execute(
                text(
                    "SELECT 1 FROM recordatorio WHERE lavadero_id = :l AND reserva_id = :r "
                    "AND tipo = :t LIMIT 1"
                ),
                {"l": lavadero_id, "r": reserva_id, "t": tipo.value},
            ).first()
            is not None
        )

    @_traducir_fallo
    def insertar(
        self, lavadero_id: UUID, reserva_id: UUID, tipo: TipoAviso, programado_para: datetime
    ) -> None:
        self._s.execute(
            text(
                "INSERT INTO recordatorio (lavadero_id, reserva_id, tipo, programado_para, estado, intentos) "
                "VALUES (:l, :r, :t, :p, :e, 0)"
            ),
            {"l": lavadero_id, "r": reserva_id, "t": tipo.value, "p": programado_para,
             "e": EstadoAviso.PENDIENTE.value},
        )

    @_traducir_fallo
    def anular_pendientes(self, lavadero_id: UUID, reserva_id: UUID, tipos: Sequence[TipoAviso]) -> int:
        res: Any = self._s.execute(
            text(
                "UPDATE recordatorio SET estado = :a WHERE lavadero_id = :l AND reserva_id = :r "
                "AND estado = :p AND tipo = ANY(:t)"
            ),
            {"a": EstadoAviso.ANULADO.value, "l": lavadero_id, "r": reserva_id,
             "p": EstadoAviso.PENDIENTE.value, "t": [t.value for t in tipos]},
        )
        return int(res.rowcount)

    @_traducir_fallo
    def reclamar(self, ahora: datetime, limite: int) -> list[Aviso]:
        filas: Any = self._s.execute(
            text(
                f"SELECT {_COLS} FROM recordatorio WHERE estado = :p AND programado_para <= :a "
                "AND tipo = ANY(:t) ORDER BY programado_para, id LIMIT :n FOR UPDATE SKIP LOCKED"
            ),
            {"p": EstadoAviso.PENDIENTE.value, "a": ahora, "t": _TIPOS, "n": limite},
        ).all()
        return [_aviso(f) for f in filas]

    @_traducir_fallo
    def arrendar(self, lavadero_id: UUID, aviso_id: UUID, hasta: datetime) -> None:
        self._s.execute(
            text(
                "UPDATE recordatorio SET intentos = intentos + 1, programado_para = :h "
                "WHERE lavadero_id = :l AND id = :i"
            ),
            {"h": hasta, "l": lavadero_id, "i": aviso_id},
        )

    @_traducir_fallo
    def marcar(
        self, lavadero_id: UUID, aviso_id: UUID, estado: EstadoAviso, *,
        enviado_en: datetime | None = None, programado_para: datetime | None = None,
        solo_si_pendiente: bool = False,
    ) -> None:
        self._s.execute(
            text(
                "UPDATE recordatorio SET estado = :e, enviado_en = COALESCE(:en, enviado_en), "
                "programado_para = COALESCE(:pp, programado_para) WHERE lavadero_id = :l AND id = :i"
                + (" AND estado = :p" if solo_si_pendiente else "")
            ),
            {"e": estado.value, "en": enviado_en, "pp": programado_para, "l": lavadero_id, "i": aviso_id,
             "p": EstadoAviso.PENDIENTE.value},
        )

    def por_reserva(self, lavadero_id: UUID, reserva_id: UUID) -> list[Aviso]:
        filas: Any = self._s.execute(
            text(
                f"SELECT {_COLS} FROM recordatorio WHERE lavadero_id = :l AND reserva_id = :r "
                "AND tipo = ANY(:t) ORDER BY programado_para, id"
            ),
            {"l": lavadero_id, "r": reserva_id, "t": _TIPOS},
        ).all()
        return [_aviso(f) for f in filas]


class NotificacionesUowSql:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sf = session_factory

    def __enter__(self) -> Self:
        self._s = self._sf()
        self.repo = RecordatorioSql(self._s)
        return self

    def __exit__(self, *exc: object) -> None:
        self._s.rollback()
        self._s.close()

    @_traducir_fallo
    def commit(self) -> None:
        self._s.commit()
