"""Adaptador SQL del modo demo."""
from __future__ import annotations

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from src.modules.identidad_acceso.application.demo import CambioAplicado
from src.shared.contexto import Rol


class MembresiaDemoSql:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sf = session_factory

    def cambiar_rol_propio(self, telegram_id: int, lavadero_id: UUID, rol: Rol) -> CambioAplicado | None:
        with self._sf() as s, s.begin():
            fila = s.execute(
                text(
                    "SELECT m.id, m.usuario_id, m.rol FROM membresia m JOIN usuario u ON u.id = m.usuario_id "
                    "WHERE u.telegram_id = :t AND m.lavadero_id = :l AND m.activo FOR UPDATE OF m"
                ),
                {"t": telegram_id, "l": lavadero_id},
            ).first()
            if fila is None:
                return None
            s.execute(
                text("UPDATE membresia SET rol = :r WHERE id = :id AND lavadero_id = :l"),
                {"r": rol.value, "id": fila.id, "l": lavadero_id},
            )
            return CambioAplicado(fila.usuario_id, Rol(fila.rol))
