"""Modo demo: el usuario cambia SU PROPIO rol en el lavadero demo (no es parte de las SPEC).

Solo se compone si DEMO_MODE=true (ver bootstrap.container). Nunca toca a otro usuario ni a otro lavadero.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from src.modules.identidad_acceso.domain.errores_demo import (
    LavaderoDemoNoConfigurado,
    ModoDemoDesactivado,
    RolInvalido,
    SinMembresiaDemo,
)
from src.shared.contexto import Rol

log = logging.getLogger("demo.rol")


@dataclass(frozen=True, slots=True)
class CambioRolDemoDto:
    usuario_id: UUID
    lavadero_id: UUID
    rol_anterior: Rol
    rol_nuevo: Rol


@dataclass(frozen=True, slots=True)
class CambioAplicado:
    usuario_id: UUID
    rol_anterior: Rol


class MembresiaDemoRepo(Protocol):
    def cambiar_rol_propio(self, telegram_id: int, lavadero_id: UUID, rol: Rol) -> CambioAplicado | None:
        """Actualiza la membresia ACTIVA (telegram_id, lavadero_id) en una transaccion.
        None si no existe. No crea membresias (DEC-018)."""
        ...


class CambiarRolDemo:
    def __init__(self, repo: MembresiaDemoRepo, habilitado: bool, lavadero_id: UUID | None) -> None:
        self._repo = repo
        self._habilitado = habilitado
        self._lavadero_id = lavadero_id

    def __call__(self, telegram_id: int, rol: str) -> CambioRolDemoDto:
        if not self._habilitado:
            raise ModoDemoDesactivado("El modo demo esta desactivado.")
        if self._lavadero_id is None:
            raise LavaderoDemoNoConfigurado("Falta DEMO_LAVADERO_ID.")
        try:
            rol_nuevo = Rol(str(rol).strip().lower())
        except ValueError:
            raise RolInvalido("Rol invalido: use cliente, empleado o administrador.") from None
        cambio = self._repo.cambiar_rol_propio(telegram_id, self._lavadero_id, rol_nuevo)
        if cambio is None:
            raise SinMembresiaDemo("No tienes membresia activa en el lavadero demo.")
        log.info(
            "demo cambio de rol usuario=%s lavadero=%s rol_anterior=%s rol_nuevo=%s",
            cambio.usuario_id, self._lavadero_id, cambio.rol_anterior, rol_nuevo,
        )
        return CambioRolDemoDto(cambio.usuario_id, self._lavadero_id, cambio.rol_anterior, rol_nuevo)
