"""Adaptadores SQL (SQLAlchemy Core) de los puertos de configuracion. Unico dueno de `lavadero`
(datos y reglas) y `horario_atencion`."""
from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from typing import Any, Self
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from src.modules.configuracion.domain.errores import ErrorGuardado
from src.modules.configuracion.domain.modelo import DatosLavadero, ReglasReserva, Tramo


def _traducir_fallo[**P, R](f: Callable[P, R]) -> Callable[P, R]:
    @wraps(f)
    def interior(*a: P.args, **k: P.kwargs) -> R:
        try:
            return f(*a, **k)
        except SQLAlchemyError as exc:
            raise ErrorGuardado("No se pudo guardar la configuracion; intenta de nuevo") from exc

    return interior


class ConfiguracionSql:
    def __init__(self, s: Session) -> None:
        self._s = s

    def obtener(
        self, lavadero_id: UUID, bloquear: bool = False
    ) -> tuple[DatosLavadero, ReglasReserva] | None:
        r = self._s.execute(
            text(
                "SELECT id, nombre, zona_horaria, puestos, min_anticipacion_horas, max_anticipacion_dias, "
                "limite_cambio_horas, aviso_1_horas, aviso_2_horas FROM lavadero WHERE id = :l"
                + (" FOR UPDATE" if bloquear else "")
            ),
            {"l": lavadero_id},
        ).first()
        if r is None:
            return None
        return (
            DatosLavadero(r.id, r.nombre, r.zona_horaria, r.puestos),
            ReglasReserva(
                r.min_anticipacion_horas, r.max_anticipacion_dias, r.limite_cambio_horas,
                r.aviso_1_horas, r.aviso_2_horas,
            ),
        )

    def listar_horario(self, lavadero_id: UUID) -> list[Tramo]:
        filas: Any = self._s.execute(
            text(
                "SELECT dia_semana, apertura, cierre FROM horario_atencion WHERE lavadero_id = :l "
                "ORDER BY dia_semana, apertura"
            ),
            {"l": lavadero_id},
        ).all()
        return [Tramo(f.dia_semana, f.apertura, f.cierre) for f in filas]

    @_traducir_fallo
    def guardar_datos(self, lavadero_id: UUID, nombre: str, zona_horaria: str) -> None:
        self._s.execute(
            text("UPDATE lavadero SET nombre = :n, zona_horaria = :z WHERE id = :l"),
            {"n": nombre, "z": zona_horaria, "l": lavadero_id},
        )

    @_traducir_fallo
    def guardar_reglas(self, lavadero_id: UUID, reglas: ReglasReserva) -> None:
        self._s.execute(
            text(
                "UPDATE lavadero SET min_anticipacion_horas = :a, max_anticipacion_dias = :b, "
                "limite_cambio_horas = :c, aviso_1_horas = :d, aviso_2_horas = :e WHERE id = :l"
            ),
            {
                "a": reglas.min_anticipacion_horas, "b": reglas.max_anticipacion_dias,
                "c": reglas.limite_cambio_horas, "d": reglas.aviso_1_horas, "e": reglas.aviso_2_horas,
                "l": lavadero_id,
            },
        )

    @_traducir_fallo
    def guardar_puestos(self, lavadero_id: UUID, puestos: int) -> None:
        self._s.execute(
            text("UPDATE lavadero SET puestos = :p WHERE id = :l"), {"p": puestos, "l": lavadero_id}
        )

    @_traducir_fallo
    def reemplazar_horario(self, lavadero_id: UUID, tramos: list[Tramo]) -> None:
        self._s.execute(text("DELETE FROM horario_atencion WHERE lavadero_id = :l"), {"l": lavadero_id})
        for t in tramos:
            self._s.execute(
                text(
                    "INSERT INTO horario_atencion (lavadero_id, dia_semana, apertura, cierre) "
                    "VALUES (:l, :d, :a, :c)"
                ),
                {"l": lavadero_id, "d": t.dia_semana, "a": t.apertura, "c": t.cierre},
            )


class ConfiguracionUowSql:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sf = session_factory

    def __enter__(self) -> Self:
        self._s = self._sf()
        self.repo = ConfiguracionSql(self._s)
        return self

    def __exit__(self, *exc: object) -> None:
        self._s.rollback()  # no-op si ya hubo commit
        self._s.close()

    @_traducir_fallo
    def commit(self) -> None:
        self._s.commit()
