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
    demo_mode: bool = False
    demo_lavadero_id: UUID | None = None


@lru_cache
def cargar_config() -> Config:
    return Config()  # type: ignore[call-arg]
