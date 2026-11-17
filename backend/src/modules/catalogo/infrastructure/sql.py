"""Adaptadores SQL (SQLAlchemy Core) de los puertos de catalogo. Dueno de servicio, tipo_vehiculo y tarifa."""
from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from functools import wraps
from typing import Any, Self
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from src.modules.catalogo.domain.errores import ErrorGuardado
from src.modules.catalogo.domain.modelo import Servicio, Tarifa, TipoVehiculo

_COLS = "id, lavadero_id, nombre, descripcion, duracion_min, activo"


def _traducir_fallo[**P, R](f: Callable[P, R]) -> Callable[P, R]:
    @wraps(f)
    def interior(*a: P.args, **k: P.kwargs) -> R:
        try:
            return f(*a, **k)
        except SQLAlchemyError as exc:
            raise ErrorGuardado("No se pudo guardar el dato; intenta de nuevo") from exc

    return interior


def _servicio(r: Any) -> Servicio:
    return Servicio(r.id, r.lavadero_id, r.nombre, r.descripcion, r.duracion_min, r.activo)


class ServicioSql:
    def __init__(self, s: Session) -> None:
        self._s = s

    def obtener(self, lavadero_id: UUID, servicio_id: UUID, bloquear: bool = False) -> Servicio | None:
        r = self._s.execute(
            text(
                f"SELECT {_COLS} FROM servicio WHERE id = :i AND lavadero_id = :l"
                + (" FOR UPDATE" if bloquear else "")
            ),
            {"i": servicio_id, "l": lavadero_id},
        ).first()
        return None if r is None else _servicio(r)

    def listar(self, lavadero_id: UUID, solo_activos: bool = False) -> list[Servicio]:
        filas: Any = self._s.execute(
            text(
                f"SELECT {_COLS} FROM servicio WHERE lavadero_id = :l"
                + (" AND activo" if solo_activos else "")
                + " ORDER BY lower(nombre), id"
            ),
            {"l": lavadero_id},
        ).all()
        return [_servicio(f) for f in filas]

    @_traducir_fallo
    def crear(self, lavadero_id: UUID, nombre: str, descripcion: str | None, duracion_min: int) -> Servicio:
        r = self._s.execute(
            text(
                "INSERT INTO servicio (lavadero_id, nombre, descripcion, duracion_min) "
                f"VALUES (:l, :n, :d, :m) RETURNING {_COLS}"
            ),
            {"l": lavadero_id, "n": nombre, "d": descripcion, "m": duracion_min},
        ).one()
        return _servicio(r)

    @_traducir_fallo
    def actualizar(
        self, lavadero_id: UUID, servicio_id: UUID, nombre: str, descripcion: str | None, duracion_min: int
    ) -> Servicio:
        r = self._s.execute(
            text(
                "UPDATE servicio SET nombre = :n, descripcion = :d, duracion_min = :m "
                f"WHERE id = :i AND lavadero_id = :l RETURNING {_COLS}"
            ),
            {"n": nombre, "d": descripcion, "m": duracion_min, "i": servicio_id, "l": lavadero_id},
        ).one()
        return _servicio(r)

    @_traducir_fallo
    def establecer_activo(self, lavadero_id: UUID, servicio_id: UUID, activo: bool) -> Servicio:
        r = self._s.execute(
            text(f"UPDATE servicio SET activo = :a WHERE id = :i AND lavadero_id = :l RETURNING {_COLS}"),
            {"a": activo, "i": servicio_id, "l": lavadero_id},
        ).one()
        return _servicio(r)


_COLS_TIPO = "id, lavadero_id, nombre, activo"
_COLS_TARIFA = "lavadero_id, servicio_id, tipo_vehiculo_id, precio"


def _tipo(r: Any) -> TipoVehiculo:
    return TipoVehiculo(r.id, r.lavadero_id, r.nombre, r.activo)


def _tarifa(r: Any) -> Tarifa:
    return Tarifa(r.lavadero_id, r.servicio_id, r.tipo_vehiculo_id, Decimal(r.precio))


class TipoVehiculoSql:
    def __init__(self, s: Session) -> None:
        self._s = s

    def obtener(self, lavadero_id: UUID, tipo_id: UUID, bloquear: bool = False) -> TipoVehiculo | None:
        r = self._s.execute(
            text(
                f"SELECT {_COLS_TIPO} FROM tipo_vehiculo WHERE id = :i AND lavadero_id = :l"
                + (" FOR UPDATE" if bloquear else "")
            ),
            {"i": tipo_id, "l": lavadero_id},
        ).first()
        return None if r is None else _tipo(r)

    def listar(self, lavadero_id: UUID, solo_activos: bool = False) -> list[TipoVehiculo]:
        filas: Any = self._s.execute(
            text(
                f"SELECT {_COLS_TIPO} FROM tipo_vehiculo WHERE lavadero_id = :l"
                + (" AND activo" if solo_activos else "")
                + " ORDER BY lower(nombre), id"
            ),
            {"l": lavadero_id},
        ).all()
        return [_tipo(f) for f in filas]

    @_traducir_fallo
    def crear(self, lavadero_id: UUID, nombre: str) -> TipoVehiculo:
        r = self._s.execute(
            text(f"INSERT INTO tipo_vehiculo (lavadero_id, nombre) VALUES (:l, :n) RETURNING {_COLS_TIPO}"),
            {"l": lavadero_id, "n": nombre},
        ).one()
        return _tipo(r)

    @_traducir_fallo
    def actualizar_nombre(self, lavadero_id: UUID, tipo_id: UUID, nombre: str) -> TipoVehiculo:
        r = self._s.execute(
            text(
                "UPDATE tipo_vehiculo SET nombre = :n WHERE id = :i AND lavadero_id = :l "
                f"RETURNING {_COLS_TIPO}"
            ),
            {"n": nombre, "i": tipo_id, "l": lavadero_id},
        ).one()
        return _tipo(r)

    @_traducir_fallo
    def establecer_activo(self, lavadero_id: UUID, tipo_id: UUID, activo: bool) -> TipoVehiculo:
        r = self._s.execute(
            text(
                "UPDATE tipo_vehiculo SET activo = :a WHERE id = :i AND lavadero_id = :l "
                f"RETURNING {_COLS_TIPO}"
            ),
            {"a": activo, "i": tipo_id, "l": lavadero_id},
        ).one()
        return _tipo(r)


class TarifaSql:
    def __init__(self, s: Session) -> None:
        self._s = s

    def obtener(self, lavadero_id: UUID, servicio_id: UUID, tipo_id: UUID) -> Tarifa | None:
        r = self._s.execute(
            text(
                f"SELECT {_COLS_TARIFA} FROM tarifa "
                "WHERE lavadero_id = :l AND servicio_id = :s AND tipo_vehiculo_id = :t"
            ),
            {"l": lavadero_id, "s": servicio_id, "t": tipo_id},
        ).first()
        return None if r is None else _tarifa(r)

    def listar_por_servicio(self, lavadero_id: UUID, servicio_id: UUID) -> list[Tarifa]:
        filas: Any = self._s.execute(
            text(f"SELECT {_COLS_TARIFA} FROM tarifa WHERE lavadero_id = :l AND servicio_id = :s"),
            {"l": lavadero_id, "s": servicio_id},
        ).all()
        return [_tarifa(f) for f in filas]

    @_traducir_fallo
    def guardar(self, lavadero_id: UUID, servicio_id: UUID, tipo_id: UUID, precio: Decimal) -> Tarifa:
        """Upsert atomico sobre uq_tarifa_servicio_tipo (DEC-027). El WHERE del DO UPDATE impide pisar
        una tarifa de otro lavadero (defensa extra; el caso de uso ya lo verifico)."""
        r = self._s.execute(
            text(
                "INSERT INTO tarifa (lavadero_id, servicio_id, tipo_vehiculo_id, precio) "
                "VALUES (:l, :s, :t, :p) "
                "ON CONFLICT ON CONSTRAINT uq_tarifa_servicio_tipo "
                "DO UPDATE SET precio = EXCLUDED.precio WHERE tarifa.lavadero_id = EXCLUDED.lavadero_id "
                f"RETURNING {_COLS_TARIFA}"
            ),
            {"l": lavadero_id, "s": servicio_id, "t": tipo_id, "p": precio},
        ).first()
        if r is None:
            raise ErrorGuardado("No se pudo guardar el dato; intenta de nuevo")
        return _tarifa(r)


class CatalogoUowSql:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sf = session_factory

    def __enter__(self) -> Self:
        self._s = self._sf()
        self.servicios = ServicioSql(self._s)
        self.tipos = TipoVehiculoSql(self._s)
        self.tarifas = TarifaSql(self._s)
        return self

    def __exit__(self, *exc: object) -> None:
        self._s.rollback()  # no-op si ya hubo commit
        self._s.close()

    @_traducir_fallo
    def commit(self) -> None:
        self._s.commit()
