"""Cableado de /demo_rol en la app (fuera de SPEC): con el modo apagado no existe."""
from telegram.ext import CommandHandler

from src.interfaces.telegram.app import comandos_menu, crear_aplicacion


def _comandos_registrados(app) -> set[str]:
    return {
        c
        for hs in app.handlers.values()
        for h in hs
        if isinstance(h, CommandHandler)
        for c in h.commands
    }


class _Identidad:
    pass


def _fn(telegram_id: int, rol: str):
    raise NotImplementedError


def test_modo_apagado_no_registra_handler_ni_menu() -> None:
    app = crear_aplicacion("123:ABC", _Identidad(), None)  # type: ignore[arg-type]
    assert "demo_rol" not in _comandos_registrados(app)
    assert "demo_rol" not in [c.command for c in comandos_menu(None)]


def test_modo_encendido_registra_handler_y_menu() -> None:
    app = crear_aplicacion("123:ABC", _Identidad(), _fn)  # type: ignore[arg-type]
    assert "demo_rol" in _comandos_registrados(app)
    assert "demo_rol" in [c.command for c in comandos_menu(_fn)]
