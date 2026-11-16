"""Configuracion desde .env / variables de entorno (nunca commitear .env)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from uuid import UUID

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

RAIZ = Path(__file__).resolve().parents[3]  # raiz del repo


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=RAIZ / ".env", extra="ignore")

    database_url: str
    telegram_bot_token: SecretStr = SecretStr("")
    recordatorios_poll_segundos: int = 30
    # Pool dimensionado para RNF-05 (50 usuarios concurrentes): 20 permanentes + 30 de rebalse = 50 maximo.
    # El valor por defecto de SQLAlchemy (5+10) hace que las operaciones esperen conexion (BUG-009-01).
    db_pool_size: int = 20
    db_max_overflow: int = 30
    demo_mode: bool = False
    demo_lavadero_id: UUID | None = None


@lru_cache
def cargar_config() -> Config:
    return Config()  # type: ignore[call-arg]
