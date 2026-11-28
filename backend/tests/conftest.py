"""Sondeo unico de PostgreSQL por sesion; compartido por integration y e2e."""
from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError

from src.bootstrap.config import cargar_config

CONNECT_TIMEOUT_S = 2
_resultado: dict[str, str | None] = {}  # "error": None si disponible; texto si fallo


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers", "interfaz: prueba de presentacion en Telegram fuera de SPEC (sin AC; rama feat/ui-emojis)")


def url_pruebas() -> str:
    """Misma base que la config, con 127.0.0.1 en lugar de localhost (evita demoras IPv6)."""
    url = make_url(cargar_config().database_url)
    if url.host == "localhost":
        url = url.set(host="127.0.0.1")
    return url.render_as_string(hide_password=False)


@pytest.fixture(scope="session")
def pg_url() -> str:
    """Sondea una sola vez; si fallo, todas las pruebas que la usen se omiten sin reintentar."""
    if "error" not in _resultado:
        eng = create_engine(url_pruebas(), connect_args={"connect_timeout": CONNECT_TIMEOUT_S})
        try:
            eng.connect().close()
            _resultado["error"] = None
        except OperationalError as exc:
            _resultado["error"] = type(exc).__name__
        finally:
            eng.dispose()
    if _resultado["error"] is not None:
        pytest.skip(f"PostgreSQL no disponible ({_resultado['error']})")
    return url_pruebas()


@pytest.fixture
def engine(pg_url: str):
    eng = create_engine(pg_url, connect_args={"connect_timeout": CONNECT_TIMEOUT_S})
    yield eng
    eng.dispose()
