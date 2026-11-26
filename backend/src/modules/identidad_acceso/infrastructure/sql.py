"""Adaptadores SQL (SQLAlchemy Core) de los puertos de identidad_acceso."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any, Self
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from src.modules.identidad_acceso.domain.modelo import Membresia, Usuario
from src.shared.contexto import Rol


class UsuarioSql:
    def __init__(self, s: Session) -> None:
        self._s = s

    def por_telegram_id(self, telegram_id: int) -> Usuario | None:
        r = self._s.execute(
            text("SELECT id, telegram_id, nombre FROM usuario WHERE telegram_id = :t"), {"t": telegram_id}
        ).first()
        return Usuario(r.id, r.telegram_id, r.nombre) if r else None

    def obtener_o_crear(self, telegram_id: int, nombre: str) -> Usuario:
        self._s.execute(
            text(
                "INSERT INTO usuario (telegram_id, nombre) VALUES (:t, :n) "
                "ON CONFLICT (telegram_id) DO NOTHING"
            ),
            {"t": telegram_id, "n": nombre},
        )
        u = self.por_telegram_id(telegram_id)
        assert u is not None
        return u


class MembresiaSql:
    def __init__(self, s: Session) -> None:
        self._s = s

    @staticmethod
    def _map(r: Any) -> Membresia:
        return Membresia(r.id, r.usuario_id, r.lavadero_id, Rol(r.rol), r.activo)

    def obtener(self, usuario_id: UUID, lavadero_id: UUID) -> Membresia | None:
        r = self._s.execute(
            text(
                "SELECT id, usuario_id, lavadero_id, rol, activo FROM membresia "
                "WHERE usuario_id = :u AND lavadero_id = :l"
            ),
            {"u": usuario_id, "l": lavadero_id},
        ).first()
        return self._map(r) if r else None

    def listar_activas(self, usuario_id: UUID) -> list[Membresia]:
        filas = self._s.execute(
            text(
                "SELECT id, usuario_id, lavadero_id, rol, activo FROM membresia "
                "WHERE usuario_id = :u AND activo = true"
            ),
            {"u": usuario_id},
        ).all()
        return [self._map(r) for r in filas]

    def obtener_o_crear(self, usuario_id: UUID, lavadero_id: UUID, rol: Rol) -> tuple[Membresia, bool]:
        r = self._s.execute(
            text(
                "INSERT INTO membresia (usuario_id, lavadero_id, rol, activo) VALUES (:u, :l, :r, true) "
                "ON CONFLICT (usuario_id, lavadero_id) DO NOTHING "
                "RETURNING id, usuario_id, lavadero_id, rol, activo"
            ),
            {"u": usuario_id, "l": lavadero_id, "r": rol.value},
        ).first()
        if r:
            return self._map(r), True
        existente = self.obtener(usuario_id, lavadero_id)
        assert existente is not None
        return existente, False

    def obtener_bloqueada(self, usuario_id: UUID, lavadero_id: UUID) -> Membresia | None:
        r = self._s.execute(
            text(
                "SELECT id, usuario_id, lavadero_id, rol, activo FROM membresia "
                "WHERE usuario_id = :u AND lavadero_id = :l FOR UPDATE"
            ),
            {"u": usuario_id, "l": lavadero_id},
        ).first()
        return self._map(r) if r else None

    def actualizar(self, usuario_id: UUID, lavadero_id: UUID, rol: Rol, activo: bool) -> Membresia:
        r = self._s.execute(
            text(
                "UPDATE membresia SET rol = :r, activo = :a WHERE usuario_id = :u AND lavadero_id = :l "
                "RETURNING id, usuario_id, lavadero_id, rol, activo"
            ),
            {"u": usuario_id, "l": lavadero_id, "r": rol.value, "a": activo},
        ).first()
        assert r is not None
        return self._map(r)

    def listar_por_rol(self, lavadero_id: UUID, rol: Rol) -> list[tuple[Membresia, Usuario]]:
        filas = self._s.execute(
            text(
                "SELECT m.id, m.usuario_id, m.lavadero_id, m.rol, m.activo, u.telegram_id, u.nombre "
                "FROM membresia m JOIN usuario u ON u.id = m.usuario_id "
                "WHERE m.lavadero_id = :l AND m.rol = :r ORDER BY lower(u.nombre), u.telegram_id"
            ),
            {"l": lavadero_id, "r": rol.value},
        ).all()
        return [(self._map(r), Usuario(r.usuario_id, r.telegram_id, r.nombre)) for r in filas]

    def nombres_por_ids(self, lavadero_id: UUID, membresia_ids: set[UUID]) -> dict[UUID, str]:
        if not membresia_ids:
            return {}
        filas = self._s.execute(
            text(
                "SELECT m.id, u.nombre FROM membresia m JOIN usuario u ON u.id = m.usuario_id "
                "WHERE m.lavadero_id = :l AND m.id = ANY(:ids)"
            ),
            {"l": lavadero_id, "ids": list(membresia_ids)},
        ).all()
        return {r.id: r.nombre for r in filas}

    def telegram_id_de(self, lavadero_id: UUID, membresia_id: UUID) -> int | None:
        r = self._s.execute(
            text(
                "SELECT u.telegram_id FROM membresia m JOIN usuario u ON u.id = m.usuario_id "
                "WHERE m.lavadero_id = :l AND m.id = :m"
            ),
            {"l": lavadero_id, "m": membresia_id},
        ).first()
        return None if r is None else int(r.telegram_id)


class LavaderoPorApi:
    """Valida el lavadero por la API de `configuracion` (P15-01 resuelta); no lee la tabla `lavadero`."""

    def __init__(self, existe_lavadero: Callable[[UUID], bool]) -> None:
        self._existe = existe_lavadero

    def existe(self, lavadero_id: UUID) -> bool:
        return self._existe(lavadero_id)


class IdentidadUowSql:
    def __init__(
        self, session_factory: sessionmaker[Session], existe_lavadero: Callable[[UUID], bool]
    ) -> None:
        self._sf = session_factory
        self._lavaderos = LavaderoPorApi(existe_lavadero)

    def __enter__(self) -> Self:
        self._s = self._sf()
        self.usuarios = UsuarioSql(self._s)
        self.membresias = MembresiaSql(self._s)
        self.lavaderos = self._lavaderos
        return self

    def __exit__(self, *exc: object) -> None:
        self._s.rollback()  # no-op si ya hubo commit
        self._s.close()

    def commit(self) -> None:
        self._s.commit()
