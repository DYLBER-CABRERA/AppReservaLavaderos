"""Puertos de reservas (implementados en infrastructure)."""
from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Literal, Protocol, Self
from uuid import UUID

from src.modules.reservas.domain.estado import EstadoReserva
from src.modules.reservas.domain.franjas import Ocupacion
from src.modules.reservas.domain.modelo import NuevaReserva, Reserva


class ReservaRepo(Protocol):
    """Todo se filtra por lavadero_id (BR-17). Las escrituras lanzan ErrorGuardado ante fallo tecnico."""

    def bloquear_lavadero(self, lavadero_id: UUID) -> None:
        """SELECT ... FOR UPDATE de la fila del lavadero (ADR-002). NoEncontrado si no existe."""
        ...

    def por_clave(self, lavadero_id: UUID, clave: str) -> Reserva | None:
        """Reserva con esa clave de idempotencia en ESE lavadero (ADR-007)."""
        ...

    def ocupaciones(
        self, lavadero_id: UUID, desde: datetime, hasta: datetime, excluir_reserva_id: UUID | None = None
    ) -> list[Ocupacion]:
        """Reservas activas (DEC-035) cuyo intervalo se solapa con [desde, hasta). `excluir_reserva_id`: la
        reserva que se esta modificando no cuenta como ocupacion (DEC-059)."""
        ...

    def insertar(self, nueva: NuevaReserva, responsable_membresia_id: UUID, ahora: datetime) -> Reserva:
        """Inserta la reserva y su primer `historial_estado` (None -> estado) en la transaccion actual."""
        ...

    def ocupaciones_futuras(self, lavadero_id: UUID, desde: datetime) -> list[Ocupacion]:
        """Reservas activas (DEC-035) del lavadero cuyo `fin` es posterior a `desde` (SPEC-012, sobrecupo)."""
        ...

    def obtener(self, lavadero_id: UUID, reserva_id: UUID, bloquear: bool = False) -> Reserva | None:
        """None si no existe en ESE lavadero. `bloquear` hace SELECT ... FOR UPDATE de la reserva."""
        ...

    def listar_por_cliente(
        self, lavadero_id: UUID, membresia_id: UUID, *, estados: Sequence[EstadoReserva] | None = None,
        fin_despues_de: datetime | None = None, orden: Literal["asc", "desc"] = "desc",
        offset: int = 0, limite: int = 5,
    ) -> list[Reserva]:
        """Reservas de ESA membresia en ESE lavadero (BR-01, P0-07), por `inicio` segun `orden` (empate por
        id), paginadas en SQL. `estados=None`: todos; `fin_despues_de`: solo las que terminan despues."""
        ...

    def contar_por_cliente(
        self, lavadero_id: UUID, membresia_id: UUID, *, estados: Sequence[EstadoReserva] | None = None,
        fin_despues_de: datetime | None = None,
    ) -> int:
        """Total con los mismos filtros que `listar_por_cliente` (para paginar y acotar la pagina)."""
        ...

    def actualizar_inicio(
        self, lavadero_id: UUID, reserva_id: UUID, inicio: datetime, fin: datetime
    ) -> Reserva:
        """Cambia `inicio` y `fin` (SPEC-004). ErrorGuardado ante fallo tecnico; NoEncontrado si no existe en
        ESE lavadero. Se espera haber bloqueado el lavadero y la reserva antes (ADR-002)."""
        ...

    def actualizar_estado(self, lavadero_id: UUID, reserva_id: UUID, nuevo: EstadoReserva) -> Reserva:
        """Cambia el estado (SPEC-004, SPEC-007). Mismos errores que `actualizar_inicio`."""
        ...

    def registrar_historial(
        self, lavadero_id: UUID, reserva_id: UUID, anterior: EstadoReserva | None, nuevo: EstadoReserva,
        responsable_membresia_id: UUID, fecha: datetime,
    ) -> None:
        """Inserta una fila de `historial_estado` en la transaccion actual (BR-07, DEC-061)."""
        ...

    def listar_agenda(
        self, lavadero_id: UUID, desde: datetime, hasta: datetime, *, offset: int = 0, limite: int = 8
    ) -> list[Reserva]:
        """Reservas ACTIVAS (confirmada o en atencion, BR-20) con `inicio` en [desde, hasta), por inicio
        ascendente (empate por id), paginadas en SQL (SPEC-007)."""
        ...

    def contar_agenda(self, lavadero_id: UUID, desde: datetime, hasta: datetime) -> int:
        """Total con el mismo filtro que `listar_agenda`."""
        ...


class ReservasUoW(Protocol):
    """Unidad de trabajo: una transaccion corta."""

    repo: ReservaRepo

    def __enter__(self) -> Self: ...

    def __exit__(self, *exc: object) -> None: ...

    def commit(self) -> None: ...
