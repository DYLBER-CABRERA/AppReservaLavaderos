"""Puerto Clock: toda la hora entra por aqui (nunca datetime.now() en dominio/casos de uso)."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Protocol


class Clock(Protocol):
    def ahora(self) -> datetime:
        """Instante actual, siempre con zona horaria (UTC)."""
        ...


class RelojSistema:
    def ahora(self) -> datetime:
        return datetime.now(UTC)


class RelojFalso:
    """Reloj controlable para pruebas (limites de 2 h, 30 d, cierre)."""

    def __init__(self, ahora: datetime) -> None:
        if ahora.tzinfo is None:
            raise ValueError("RelojFalso requiere un datetime con zona horaria")
        self._ahora = ahora

    def ahora(self) -> datetime:
        return self._ahora

    def fijar(self, ahora: datetime) -> None:
        if ahora.tzinfo is None:
            raise ValueError("RelojFalso requiere un datetime con zona horaria")
        self._ahora = ahora

    def avanzar(self, delta: timedelta) -> None:
        self._ahora += delta
