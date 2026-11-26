"""Adaptador SQL de los reportes (SPEC-014). Lectura transversal de solo lectura sobre `reserva`,
`historial_estado`, `servicio` y `membresia` (aceptada para el modulo de lectura, P14-01, DEC-091); siempre
filtrada por `lavadero_id` (tambien en cada JOIN, P0-07). Los estados se toman del Enum de `reservas`
(P0-02)."""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from functools import wraps
from typing import Any, Self
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from src.modules.consultas.application.puertos import FilaDiaEstado, FilaServicio
from src.modules.consultas.domain.errores import ErrorReporte
from src.modules.reservas.application import EstadoReserva
from src.shared.contexto import Rol

_CANCELADA = EstadoReserva.CANCELADA.value
_RANGO = "r.lavadero_id = :l AND r.inicio >= :d AND r.inicio < :h"


def _traducir_fallo[**P, R](f: Callable[P, R]) -> Callable[P, R]:
    @wraps(f)
    def interior(*a: P.args, **k: P.kwargs) -> R:
        try:
            return f(*a, **k)
        except SQLAlchemyError as exc:
            raise ErrorReporte("No se pudo generar el reporte; intenta de nuevo") from exc

    return interior


class ReportesSql:
    def __init__(self, s: Session) -> None:
        self._s = s

    @_traducir_fallo
    def conteo_por_dia_y_estado(
        self, lavadero_id: UUID, desde: datetime, hasta: datetime, zona_horaria: str
    ) -> list[FilaDiaEstado]:
        filas: Any = self._s.execute(
            text(
                "SELECT (r.inicio AT TIME ZONE :z)::date AS dia, r.estado, count(*) AS n FROM reserva r "
                f"WHERE {_RANGO} GROUP BY 1, 2 ORDER BY 1, 2"
            ),
            {"l": lavadero_id, "d": desde, "h": hasta, "z": zona_horaria},
        ).all()
        return [FilaDiaEstado(f.dia, f.estado, int(f.n)) for f in filas]

    @_traducir_fallo
    def franjas_no_canceladas(self, lavadero_id: UUID, desde: datetime, hasta: datetime) -> int:
        return int(
            self._s.execute(
                text(f"SELECT COALESCE(sum(r.franjas), 0) FROM reserva r WHERE {_RANGO} AND r.estado <> :c"),
                {"l": lavadero_id, "d": desde, "h": hasta, "c": _CANCELADA},
            ).scalar_one()
        )

    @_traducir_fallo
    def servicios_mas_solicitados(
        self, lavadero_id: UUID, desde: datetime, hasta: datetime, limite: int
    ) -> list[FilaServicio]:
        filas: Any = self._s.execute(
            text(
                "SELECT s.nombre, count(*) AS n FROM reserva r "
                "JOIN servicio s ON s.id = r.servicio_id AND s.lavadero_id = r.lavadero_id "
                f"WHERE {_RANGO} AND r.estado <> :c GROUP BY s.id, s.nombre "
                "ORDER BY n DESC, s.nombre ASC, s.id LIMIT :k"
            ),
            {"l": lavadero_id, "d": desde, "h": hasta, "c": _CANCELADA, "k": limite},
        ).all()
        return [FilaServicio(f.nombre, int(f.n)) for f in filas]

    @_traducir_fallo
    def cancelaciones_por_rol(self, lavadero_id: UUID, desde: datetime, hasta: datetime) -> dict[Rol, int]:
        # Una reserva cuenta una sola vez: la primera fila de historial que la paso a `cancelada`.
        filas: Any = self._s.execute(
            text(
                "SELECT rol, count(*) AS n FROM ("
                "SELECT DISTINCT ON (r.id) r.id, m.rol FROM reserva r "
                "JOIN historial_estado h ON h.reserva_id = r.id AND h.lavadero_id = r.lavadero_id "
                "AND h.estado_nuevo = :c "
                "JOIN membresia m ON m.id = h.responsable_membresia_id AND m.lavadero_id = r.lavadero_id "
                f"WHERE {_RANGO} AND r.estado = :c ORDER BY r.id, h.fecha) x GROUP BY rol"
            ),
            {"l": lavadero_id, "d": desde, "h": hasta, "c": _CANCELADA},
        ).all()
        return {Rol(f.rol): int(f.n) for f in filas}


class ReportesUowSql:
    """Una transaccion de solo lectura REPEATABLE READ: las cuatro secciones ven la misma instantanea."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sf = session_factory

    @_traducir_fallo
    def __enter__(self) -> Self:
        self._s = self._sf()
        try:
            self._s.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"))
        except Exception:
            self._s.close()
            raise
        self.repo = ReportesSql(self._s)
        return self

    def __exit__(self, *exc: object) -> None:
        self._s.rollback()
        self._s.close()
