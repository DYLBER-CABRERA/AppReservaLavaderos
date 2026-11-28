"""Arnes e2e del lote C (SPEC-008, SPEC-005, SPEC-014 y SPEC-002).

Extiende el arnes del lote B (`tests/lote_b_helpers.py`): handlers REALES de Telegram con Update falso, casos de uso
reales y PostgreSQL real. `BotC` registra TODOS los handlers de `app.py` en su mismo orden y con las mismas
dependencias que `crear_aplicacion` (reservar, mis reservas y agenda con `configuracion`, `reloj` y
`notificaciones`; Ver disponibilidad; Reportes con `consultas`), de modo que los avisos de SPEC-005 se programan
de verdad en la tabla `recordatorio` y el job los envia con `EnviadorTelegram` sobre un bot de Telegram falso.
Las comprobaciones transversales de `Bot._enviar` (sin UUID, callback_data <= 64 bytes, mensajes <= 4096, sin
mojibake) aplican a TODAS las pruebas.

Reloj falso: lunes 2030-03-04 08:00 Bogota (`spec003_helpers.AHORA`); horario 08:00-18:00 todos los dias.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any
from uuid import UUID

from sqlalchemy import text
from telegram.ext import ConversationHandler

from src.bootstrap.container import componer_consultas, componer_notificaciones
from src.interfaces.telegram.avisos import EnviadorTelegram
from src.interfaces.telegram.handlers.admin import crear_handlers_admin
from src.interfaces.telegram.handlers.agenda import crear_handlers_agenda
from src.interfaces.telegram.handlers.consulta_tarifas import crear_handlers_consulta_tarifas
from src.interfaces.telegram.handlers.disponibilidad import crear_handlers_disponibilidad
from src.interfaces.telegram.handlers.empleados import crear_handlers_empleados
from src.interfaces.telegram.handlers.horarios_puestos import crear_handlers_horarios_puestos
from src.interfaces.telegram.handlers.mis_reservas import crear_handlers_mis_reservas
from src.interfaces.telegram.handlers.navegacion import crear_handlers_navegacion
from src.interfaces.telegram.handlers.reportes import crear_handlers_reportes
from src.interfaces.telegram.handlers.reservas import crear_handlers_reservas
from src.interfaces.telegram.handlers.servicios import crear_handlers_servicios
from src.interfaces.telegram.handlers.tipos_tarifas import crear_handlers_tipos_tarifas
from src.shared.contexto import Contexto
from tests.helpers_telegram import TextoVisible
from tests.lote_a_helpers import _Estados, tg_de
from tests.lote_b_helpers import BotB
from tests.spec003_helpers import Escenario

_SIN = object()  # "no compuesto" (None es un valor valido: la app sin notificaciones)


def notificaciones_de(esc: Escenario) -> Any:
    """`NotificacionesApi` real (misma composicion que `bootstrap.container.componer`), una por escenario."""
    if "_notif" not in esc.__dict__:
        esc.__dict__["_notif"] = componer_notificaciones(
            esc.sf, esc.identidad, esc.configuracion, esc.reservas, esc.reloj)  # type: ignore[arg-type]
    return esc.__dict__["_notif"]


def consultas_de(esc: Escenario) -> Any:
    if "_cons" not in esc.__dict__:
        esc.__dict__["_cons"] = componer_consultas(
            esc.sf, esc.identidad, esc.configuracion, esc.reloj)  # type: ignore[arg-type]
    return esc.__dict__["_cons"]


class BotC(BotB):
    """Un usuario de Telegram contra la aplicacion completa del lote C (mismo orden de registro que `app.py`)."""

    def __init__(self, esc: Escenario, tid: int, data: dict | None = None, *, reservas: Any = None,
                 lav: UUID | None = None, notificaciones: Any = _SIN, consultas: Any = None,
                 catalogo: Any = None) -> None:
        super().__init__(esc, tid, data, reservas=reservas, lav=lav)
        res = reservas or esc.reservas
        cat = catalogo or esc.catalogo
        notif = notificaciones_de(esc) if notificaciones is _SIN else notificaciones
        cons = consultas or consultas_de(esc)
        self.notificaciones = notif
        hs: list[Any] = [
            *crear_handlers_admin(esc.identidad, esc.configuracion),
            *crear_handlers_empleados(esc.identidad),
            *crear_handlers_servicios(esc.identidad, cat),
            *crear_handlers_tipos_tarifas(esc.identidad, cat),
            *crear_handlers_reservas(esc.identidad, cat, esc.configuracion, res, esc.reloj, notif),
            *crear_handlers_disponibilidad(esc.identidad, cat, esc.configuracion, res, esc.reloj),
            *crear_handlers_horarios_puestos(esc.identidad, esc.configuracion, res),
            *crear_handlers_consulta_tarifas(esc.identidad, cat),
            *crear_handlers_mis_reservas(esc.identidad, res, esc.configuracion, esc.reloj, notif),
            *crear_handlers_agenda(esc.identidad, res, esc.configuracion, esc.reloj, notif),
            *crear_handlers_reportes(esc.identidad, cons),
            *crear_handlers_navegacion(esc.identidad),
        ]
        self.handlers = hs
        convs = [h for h in hs if isinstance(h, ConversationHandler)]
        self.estados = _Estados(convs, (tid, tid))
        self.application = SimpleNamespace(handlers={0: hs})


def bot_c(esc: Escenario, ctx: Contexto, **kw: Any) -> BotC:
    if "data" not in kw:
        kw.setdefault("lav", ctx.lavadero_id)
    return BotC(esc, tg_de(esc, ctx), **kw)


# ------------------------------------------------------------------ bot de Telegram falso para el job de avisos
class TelegramFalso:
    """Sustituye a `telegram.Bot` dentro de `EnviadorTelegram`: guarda cada `send_message` y, si se le
    programan, lanza las excepciones reales de python-telegram-bot (Forbidden, TimedOut, NetworkError...)."""

    def __init__(self) -> None:
        self.enviados: list[tuple[int, str]] = []
        self.fallos: dict[int, list[Exception]] = {}
        self.intentos = 0

    def fallar(self, chat_id: int, *excepciones: Exception) -> None:
        self.fallos.setdefault(chat_id, []).extend(excepciones)

    async def send_message(self, chat_id: int, text: str, **_: Any) -> None:
        self.intentos += 1
        cola = self.fallos.get(chat_id)
        if cola:
            raise cola.pop(0)
        self.enviados.append((chat_id, TextoVisible(text)))

    def a(self, chat_id: int) -> list[str]:
        return [t for c, t in self.enviados if c == chat_id]


def tick(notificaciones: Any, telegram: TelegramFalso) -> Any:
    """Un tick del job de avisos (el mismo `procesador` que arranca `iniciar_avisos`)."""
    return asyncio.run(notificaciones.procesador(EnviadorTelegram(telegram))())


# ------------------------------------------------------------------ consultas SQL de la outbox `recordatorio`
def avisos(esc: Escenario, rid: UUID | str) -> list[tuple]:
    """Filas de `recordatorio` de la reserva como (tipo, estado, programado_para, intentos, enviado_en)."""
    with esc.engine.connect() as cx:
        filas = cx.execute(text(
            "SELECT tipo, estado, programado_para, intentos, enviado_en FROM recordatorio WHERE reserva_id = :r "
            "ORDER BY programado_para, tipo, estado"), {"r": rid}).all()
    return [tuple(f) for f in filas]


def tipos(esc: Escenario, rid: UUID | str, estado: str | None = None) -> list[str]:
    return sorted(t for t, e, *_ in avisos(esc, rid) if estado is None or e == estado)


def pendientes(esc: Escenario, rid: UUID | str) -> dict[str, Any]:
    """tipo -> programado_para de las filas `pendiente` (falla si hay dos pendientes del mismo tipo)."""
    out: dict[str, Any] = {}
    for t, e, p, *_ in avisos(esc, rid):
        if e == "pendiente":
            assert t not in out, f"dos avisos pendientes de tipo {t}"
            out[t] = p
    return out


def total_avisos(esc: Escenario, lav: UUID | None = None) -> int:
    return int(esc.escalar(  # type: ignore[arg-type]
        "SELECT count(*) FROM recordatorio WHERE lavadero_id = :l", l=lav or esc.lav))
