"""Handler /demo_rol (fuera de SPEC): sin marca AC. Cliente de Telegram simulado."""
import asyncio
from types import SimpleNamespace
from uuid import uuid4

import pytest
from telegram.ext import CommandHandler

from src.interfaces.telegram.handlers.demo import (
    USO,
    comandos_demo,
    crear_handler_demo,
    registrar_demo,
)
from src.modules.identidad_acceso.application.demo import CambioRolDemoDto
from src.modules.identidad_acceso.domain.errores_demo import (
    LavaderoDemoNoConfigurado,
    ModoDemoDesactivado,
    RolInvalido,
    SinMembresiaDemo,
)
from src.shared.contexto import Rol


class AppFalsa:
    def __init__(self) -> None:
        self.handlers: list = []

    def add_handler(self, h) -> None:
        self.handlers.append(h)


class CasoUsoFalso:
    def __init__(self, error: Exception | None = None) -> None:
        self.llamadas: list[tuple[int, str]] = []
        self.error = error

    def __call__(self, telegram_id: int, rol: str) -> CambioRolDemoDto:
        self.llamadas.append((telegram_id, rol))
        if self.error:
            raise self.error
        return CambioRolDemoDto(uuid4(), uuid4(), Rol.CLIENTE, Rol.ADMINISTRADOR)


def _escribir(caso, args, user_id=111) -> list[str]:
    respuestas: list[str] = []

    async def reply_text(texto, **_):
        respuestas.append(texto)

    update = SimpleNamespace(
        effective_user=SimpleNamespace(id=user_id), message=SimpleNamespace(reply_text=reply_text)
    )
    handler = crear_handler_demo(caso)
    asyncio.run(handler.callback(update, SimpleNamespace(args=args)))
    return respuestas


def test_modo_apagado_no_registra_comando():
    app = AppFalsa()
    assert registrar_demo(app, None) is False
    assert app.handlers == []
    assert comandos_demo(None) == []


def test_modo_encendido_registra_comando():
    app = AppFalsa()
    assert registrar_demo(app, CasoUsoFalso()) is True
    assert len(app.handlers) == 1 and isinstance(app.handlers[0], CommandHandler)
    assert "demo_rol" in app.handlers[0].commands
    assert [c.command for c in comandos_demo(CasoUsoFalso())] == ["demo_rol"]


def test_usa_telegram_id_de_quien_escribe_y_no_ids_ajenos():
    caso = CasoUsoFalso()
    resp = _escribir(caso, ["administrador"], user_id=42)
    assert caso.llamadas == [(42, "administrador")]
    assert "cliente" in resp[0] and "administrador" in resp[0]
    # Un segundo argumento (id ajeno) no se acepta ni se reenvia.
    caso2 = CasoUsoFalso()
    assert _escribir(caso2, ["999", "empleado"]) == [USO]
    assert caso2.llamadas == []


@pytest.mark.parametrize("args", [[], None, ["a", "b"]])
def test_sin_argumento_o_de_mas_responde_uso(args):
    caso = CasoUsoFalso()
    assert _escribir(caso, args) == [USO]
    assert caso.llamadas == []


@pytest.mark.parametrize(
    "error,fragmento",
    [
        (RolInvalido("detalle interno"), "Rol no valido"),
        (SinMembresiaDemo("detalle interno"), "No tienes perfil activo"),
        (ModoDemoDesactivado("detalle interno"), "no esta activo"),
        (LavaderoDemoNoConfigurado("detalle interno"), "no esta configurado"),
    ],
)
def test_errores_se_traducen_sin_detalle_tecnico(error, fragmento):
    resp = _escribir(CasoUsoFalso(error), ["cliente"])
    assert fragmento in resp[0]
    assert "detalle interno" not in resp[0]
