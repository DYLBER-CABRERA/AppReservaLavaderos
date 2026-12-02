"""Handler /demo_rol (fuera de SPEC): sin marca AC. Cliente de Telegram simulado."""
import asyncio
from types import SimpleNamespace
from uuid import uuid4

import pytest
from telegram.ext import CallbackQueryHandler, CommandHandler

from src.interfaces.telegram import mensajes
from src.interfaces.telegram.handlers.demo import (
    USO,
    comandos_demo,
    crear_handler_demo,
    crear_handler_demo_boton,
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
    assert not any(isinstance(h, CommandHandler) for h in app.handlers)
    assert comandos_demo(None) == []


def test_modo_encendido_registra_comando():
    app = AppFalsa()
    assert registrar_demo(app, CasoUsoFalso()) is True
    comandos = [h for h in app.handlers if isinstance(h, CommandHandler)]
    assert len(comandos) == 1 and "demo_rol" in comandos[0].commands
    assert any(isinstance(h, CallbackQueryHandler) for h in app.handlers)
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


@pytest.mark.parametrize("args", [["a", "b"], ["cliente", "x", "y"]])
def test_argumentos_de_mas_responde_uso(args):
    caso = CasoUsoFalso()
    assert _escribir(caso, args) == [USO]
    assert caso.llamadas == []


def _escribir_con_teclado(caso, args):
    envios: list[tuple[str, object]] = []

    async def reply_text(texto, reply_markup=None, **_):
        envios.append((texto, reply_markup))

    update = SimpleNamespace(
        effective_user=SimpleNamespace(id=7), message=SimpleNamespace(reply_text=reply_text)
    )
    asyncio.run(crear_handler_demo(caso).callback(update, SimpleNamespace(args=args)))
    return envios


@pytest.mark.parametrize("args", [[], None])
def test_sin_argumento_muestra_tres_botones_de_rol_en_orden(args):
    caso = CasoUsoFalso()
    ((texto, kb),) = _escribir_con_teclado(caso, args)
    assert texto == mensajes.DEMO_ELEGIR_ROL
    assert [[(b.text, b.callback_data) for b in fila] for fila in kb.inline_keyboard] == [
        [("🚗 Cliente", "dm:cliente")],
        [("🧽 Empleado", "dm:empleado")],
        [("👑 Administrador", "dm:administrador")],
    ]
    assert caso.llamadas == []
    for fila in kb.inline_keyboard:
        assert len(fila[0].callback_data.encode()) <= 64


class _Query:
    def __init__(self, data: str) -> None:
        self.data = data
        self.respuestas: list[tuple] = []
        self.ediciones: list[str] = []

    async def answer(self, *a, **k):
        self.respuestas.append((a, k))

    async def edit_message_text(self, texto, **_):
        self.ediciones.append(texto)


def _tocar(caso, data, user_id=5):
    q = _Query(data)
    update = SimpleNamespace(effective_user=SimpleNamespace(id=user_id), callback_query=q)
    asyncio.run(crear_handler_demo_boton(caso).callback(update, SimpleNamespace()))
    return q


@pytest.mark.parametrize("rol", ["cliente", "empleado", "administrador"])
def test_tocar_boton_aplica_el_cambio_con_el_mismo_caso_de_uso(rol):
    caso = CasoUsoFalso()
    q = _tocar(caso, f"dm:{rol}", user_id=42)
    assert caso.llamadas == [(42, rol)]
    assert q.ediciones == [mensajes.demo_rol_cambiado(Rol.CLIENTE, Rol.ADMINISTRADOR)]
    assert len(q.respuestas) == 1


def test_boton_del_rol_actual_responde_el_mensaje_normal_sin_error():
    class Mismo(CasoUsoFalso):
        def __call__(self, telegram_id, rol):
            self.llamadas.append((telegram_id, rol))
            return CambioRolDemoDto(uuid4(), uuid4(), Rol.EMPLEADO, Rol.EMPLEADO)

    q = _tocar(Mismo(), "dm:empleado")
    assert q.ediciones == ["✅ Listo. Tu rol pasó de 🧽 empleado a 🧽 empleado."]
    assert len(q.respuestas) == 1


def test_boton_viejo_con_rol_desconocido_avisa():
    q = _tocar(CasoUsoFalso(RolInvalido("detalle interno")), "dm:otro")
    assert q.ediciones == [mensajes.DEMO_BOTON_VIEJO]
    assert len(q.respuestas) == 1


def test_boton_con_modo_desactivado_o_sin_perfil_avisa_sin_detalle():
    q = _tocar(CasoUsoFalso(ModoDemoDesactivado("detalle interno")), "dm:cliente")
    assert q.ediciones == ["El modo demo no está activo."]
    q = _tocar(CasoUsoFalso(SinMembresiaDemo("detalle interno")), "dm:cliente")
    assert "No tienes perfil activo" in q.ediciones[0] and "detalle interno" not in q.ediciones[0]


def test_boton_fuera_de_modo_demo_responde_aviso_y_no_cambia_nada():
    q = _tocar(None, "dm:administrador")
    assert q.respuestas == [((mensajes.DEMO_NO_ACTIVO,), {"show_alert": True})]
    assert q.ediciones == []


@pytest.mark.parametrize(
    "error,fragmento",
    [
        (RolInvalido("detalle interno"), "Rol no válido"),
        (SinMembresiaDemo("detalle interno"), "No tienes perfil activo"),
        (ModoDemoDesactivado("detalle interno"), "no está activo"),
        (LavaderoDemoNoConfigurado("detalle interno"), "no está configurado"),
    ],
)
def test_errores_se_traducen_sin_detalle_tecnico(error, fragmento):
    resp = _escribir(CasoUsoFalso(error), ["cliente"])
    assert fragmento in resp[0]
    assert "detalle interno" not in resp[0]
