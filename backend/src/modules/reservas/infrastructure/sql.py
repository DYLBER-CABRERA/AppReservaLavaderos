"""Adaptadores SQL (SQLAlchemy Core) de los puertos de reservas. Dueno de `reserva` e `historial_estado`.
El bloqueo ADR-002 toma la fila de `lavadero` (solo `FOR UPDATE`; sus datos son de configuracion)."""
from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime
from functools import wraps
from typing import Any, Literal, Self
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

    def ocupaciones(
        self, lavadero_id: UUID, desde: datetime, hasta: datetime, excluir_reserva_id: UUID | None = None
    ) -> list[Ocupacion]:
        params: dict[str, Any] = {"l": lavadero_id, "e": _ACTIVOS, "d": desde, "h": hasta}
        if excluir_reserva_id is not None:
            params["x"] = excluir_reserva_id
        filas: Any = self._s.execute(
            text(
                "SELECT inicio, fin FROM reserva WHERE lavadero_id = :l AND estado = ANY(:e) "
                "AND inicio < :h AND fin > :d" + ("" if excluir_reserva_id is None else " AND id <> :x")
            ),
            params,
        ).all()
        return [Ocupacion(f.inicio, f.fin) for f in filas]

    def ocupaciones_futuras(self, lavadero_id: UUID, desde: datetime) -> list[Ocupacion]:
        filas: Any = self._s.execute(
            text("SELECT inicio, fin FROM reserva WHERE lavadero_id = :l AND estado = ANY(:e) AND fin > :d"),
            {"l": lavadero_id, "e": _ACTIVOS, "d": desde},
        ).all()
        return [Ocupacion(f.inicio, f.fin) for f in filas]

    def obtener(self, lavadero_id: UUID, reserva_id: UUID, bloquear: bool = False) -> Reserva | None:
        r = self._s.execute(
            text(
                f"SELECT {_COLS} FROM reserva WHERE lavadero_id = :l AND id = :r"
                + (" FOR UPDATE" if bloquear else "")
            ),
            {"l": lavadero_id, "r": reserva_id},
        ).first()
        return None if r is None else _reserva(r)

    @staticmethod
    def _filtro_cliente(estados: Sequence[EstadoReserva] | None, fin_despues_de: datetime | None) -> str:
        return (
            "WHERE lavadero_id = :l AND cliente_membresia_id = :m"
            + ("" if estados is None else " AND estado = ANY(:e)")
            + ("" if fin_despues_de is None else " AND fin > :f")
        )

    @staticmethod
    def _params_cliente(
        lavadero_id: UUID, membresia_id: UUID, estados: Sequence[EstadoReserva] | None,
        fin_despues_de: datetime | None,
    ) -> dict[str, Any]:
        p: dict[str, Any] = {"l": lavadero_id, "m": membresia_id}
        if estados is not None:
            p["e"] = [e.value for e in estados]
        if fin_despues_de is not None:
            p["f"] = fin_despues_de
        return p

    def listar_por_cliente(
        self, lavadero_id: UUID, membresia_id: UUID, *, estados: Sequence[EstadoReserva] | None = None,
        fin_despues_de: datetime | None = None, orden: Literal["asc", "desc"] = "desc",
        offset: int = 0, limite: int = 5,
    ) -> list[Reserva]:
        direccion = "ASC" if orden == "asc" else "DESC"  # nunca se interpola texto del usuario
        params = self._params_cliente(lavadero_id, membresia_id, estados, fin_despues_de)
        filas: Any = self._s.execute(
            text(
                f"SELECT {_COLS} FROM reserva {self._filtro_cliente(estados, fin_despues_de)} "
                f"ORDER BY inicio {direccion}, id LIMIT :n OFFSET :o"
            ),
            {**params, "n": limite, "o": offset},
        ).all()
        return [_reserva(f) for f in filas]

    def contar_por_cliente(
        self, lavadero_id: UUID, membresia_id: UUID, *, estados: Sequence[EstadoReserva] | None = None,
        fin_despues_de: datetime | None = None,
    ) -> int:
        return int(
            self._s.execute(
                text(f"SELECT count(*) FROM reserva {self._filtro_cliente(estados, fin_despues_de)}"),
                self._params_cliente(lavadero_id, membresia_id, estados, fin_despues_de),
            ).scalar_one()
        )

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

    @_traducir_fallo
    def actualizar_inicio(
        self, lavadero_id: UUID, reserva_id: UUID, inicio: datetime, fin: datetime
    ) -> Reserva:
        r = self._s.execute(
            text(
                "UPDATE reserva SET inicio = :i, fin = :f WHERE lavadero_id = :l AND id = :r "
                f"RETURNING {_COLS}"
            ),
            {"i": inicio, "f": fin, "l": lavadero_id, "r": reserva_id},
        ).first()
        if r is None:
            raise NoEncontrado("Reserva no encontrada")
        return _reserva(r)

    @_traducir_fallo
    def actualizar_estado(self, lavadero_id: UUID, reserva_id: UUID, nuevo: EstadoReserva) -> Reserva:
        r = self._s.execute(
            text(f"UPDATE reserva SET estado = :e WHERE lavadero_id = :l AND id = :r RETURNING {_COLS}"),
            {"e": nuevo.value, "l": lavadero_id, "r": reserva_id},
        ).first()
        if r is None:
            raise NoEncontrado("Reserva no encontrada")
        return _reserva(r)

    @_traducir_fallo
    def registrar_historial(
        self, lavadero_id: UUID, reserva_id: UUID, anterior: EstadoReserva | None, nuevo: EstadoReserva,
        responsable_membresia_id: UUID, fecha: datetime,
    ) -> None:
        self._s.execute(
            text(
                "INSERT INTO historial_estado (reserva_id, lavadero_id, estado_anterior, estado_nuevo, "
                "responsable_membresia_id, fecha) VALUES (:r, :l, :a, :n, :m, :f)"
            ),
            {
                "r": reserva_id, "l": lavadero_id, "a": None if anterior is None else anterior.value,
                "n": nuevo.value, "m": responsable_membresia_id, "f": fecha,
            },
        )

    def listar_agenda(
        self, lavadero_id: UUID, desde: datetime, hasta: datetime, *, offset: int = 0, limite: int = 8
    ) -> list[Reserva]:
        filas: Any = self._s.execute(
            text(
                f"SELECT {_COLS} FROM reserva WHERE lavadero_id = :l AND estado = ANY(:e) "
                "AND inicio >= :d AND inicio < :h ORDER BY inicio, id LIMIT :n OFFSET :o"
            ),
            {"l": lavadero_id, "e": _ACTIVOS, "d": desde, "h": hasta, "n": limite, "o": offset},
        ).all()
        return [_reserva(f) for f in filas]

    def contar_agenda(self, lavadero_id: UUID, desde: datetime, hasta: datetime) -> int:
        return int(
            self._s.execute(
                text(
                    "SELECT count(*) FROM reserva WHERE lavadero_id = :l AND estado = ANY(:e) "
                    "AND inicio >= :d AND inicio < :h"
                ),
                {"l": lavadero_id, "e": _ACTIVOS, "d": desde, "h": hasta},
            ).scalar_one()
        )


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
