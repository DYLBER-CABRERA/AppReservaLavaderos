"""Arnes e2e del lote B (SPEC-004 modificar/cancelar y SPEC-007 agenda y atencion).

Extiende el arnes del lote A (`tests/lote_a_helpers.py`): handlers REALES de Telegram con Update falso, casos de uso
reales y PostgreSQL real. Aqui el despacho incluye TODOS los handlers que registra `app.py` y en su mismo orden
(admin, empleados, servicios, tipos y tarifas, reservar, horarios y puestos, consulta de tarifas, mis reservas con
modificar y cancelar, agenda `ag` y navegacion), de modo que `navegacion.abrir_pantalla` / `entrada` y
`navegacion.CONVERSACIONES` actuan sobre las conversaciones reales (`rv`, `ag`, `hp`...) igual que en
python-telegram-bot. Las comprobaciones transversales de `Bot._enviar` (sin UUID, callback_data <= 64 bytes,
mensajes <= 4096, sin mojibake) aplican a TODAS las pruebas.

Reloj falso: lunes 2030-03-04 08:00 Bogota (`spec003_helpers.AHORA`); horario 08:00-18:00 todos los dias.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from types import SimpleNamespace
from typing import Any
from uuid import UUID

from sqlalchemy import text
from telegram.ext import ConversationHandler

from src.interfaces.telegram import teclados
from src.interfaces.telegram.handlers.admin import crear_handlers_admin
from src.interfaces.telegram.handlers.agenda import crear_handlers_agenda
from src.interfaces.telegram.handlers.consulta_tarifas import crear_handlers_consulta_tarifas
from src.interfaces.telegram.handlers.empleados import crear_handlers_empleados
from src.interfaces.telegram.handlers.horarios_puestos import crear_handlers_horarios_puestos
from src.interfaces.telegram.handlers.mis_reservas import crear_handlers_mis_reservas
from src.interfaces.telegram.handlers.navegacion import crear_handlers_navegacion
from src.interfaces.telegram.handlers.reservas import crear_handlers_reservas
from src.interfaces.telegram.handlers.servicios import crear_handlers_servicios
from src.interfaces.telegram.handlers.tipos_tarifas import crear_handlers_tipos_tarifas
from src.shared.contexto import Contexto
from tests.lote_a_helpers import Bot, _Estados, membresia_de, tg_de
from tests.spec003_helpers import Escenario


class BotB(Bot):
    """Un usuario de Telegram contra la aplicacion completa del lote B (mismo orden de registro que `app.py`)."""

    def __init__(self, esc: Escenario, tid: int, data: dict | None = None, *, reservas: Any = None,
                 lav: UUID | None = None) -> None:
        super().__init__(esc, tid, data, reservas=reservas, lav=lav)
        res = reservas or esc.reservas
        hs: list[Any] = [
            *crear_handlers_admin(esc.identidad, esc.configuracion),
            *crear_handlers_empleados(esc.identidad),
            *crear_handlers_servicios(esc.identidad, esc.catalogo),
            *crear_handlers_tipos_tarifas(esc.identidad, esc.catalogo),
            *crear_handlers_reservas(esc.identidad, esc.catalogo, esc.configuracion, res, esc.reloj),
            *crear_handlers_horarios_puestos(esc.identidad, esc.configuracion, res),
            *crear_handlers_consulta_tarifas(esc.identidad, esc.catalogo),
            *crear_handlers_mis_reservas(esc.identidad, res, esc.configuracion, esc.reloj),
            *crear_handlers_agenda(esc.identidad, res),
            *crear_handlers_navegacion(esc.identidad),
        ]
        self.handlers = hs
        convs = [h for h in hs if isinstance(h, ConversationHandler)]
        self.estados = _Estados(convs, (tid, tid))
        self.application = SimpleNamespace(handlers={0: hs})


def bot_b(esc: Escenario, ctx: Contexto, **kw: Any) -> BotB:
    if "data" not in kw:
        kw.setdefault("lav", ctx.lavadero_id)
    return BotB(esc, tg_de(esc, ctx), **kw)


def con_fallas(esc: Escenario, **fallas: Any) -> Any:
    """`ReservasApi` real con algunos casos de uso reemplazados (inyeccion de fallos del backend)."""
    return replace(esc.reservas, **fallas)  # type: ignore[type-var]


class Inestable:
    """Envuelve un caso de uso: mientras `roto` sea True lanza un error con una traza secreta."""

    def __init__(self, real: Any) -> None:
        self.real, self.roto = real, False

    def __call__(self, *a: Any, **k: Any) -> Any:
        if self.roto:
            raise RuntimeError("TRAZA-SECRETA db caida")
        return self.real(*a, **k)


# ------------------------------------------------------------------ siembra y consultas SQL
def nombrar(esc: Escenario, ctx: Contexto, nombre: str) -> Contexto:
    esc.sql("UPDATE usuario SET nombre = :n WHERE id = :u", n=nombre, u=ctx.usuario_id)
    return ctx


def fila(esc: Escenario, rid: UUID | str) -> tuple:
    """(estado, inicio, fin, franjas, duracion_minutos, precio, servicio_id, tipo_vehiculo_id, membresia, lavadero)."""
    with esc.engine.connect() as cx:
        return tuple(cx.execute(text(
            "SELECT estado, inicio, fin, franjas, duracion_minutos, precio, servicio_id, tipo_vehiculo_id, "
            "cliente_membresia_id, lavadero_id FROM reserva WHERE id = :r"), {"r": rid}).one())


def estado_de(esc: Escenario, rid: UUID | str) -> str:
    return str(esc.escalar("SELECT estado FROM reserva WHERE id = :r", r=rid))


def historial(esc: Escenario, rid: UUID | str) -> list[tuple]:
    """Filas de `historial_estado` de la reserva como (anterior, nuevo, responsable, fecha), ordenadas."""
    with esc.engine.connect() as cx:
        filas = cx.execute(text(
            "SELECT estado_anterior, estado_nuevo, responsable_membresia_id, fecha FROM historial_estado "
            "WHERE reserva_id = :r"), {"r": rid}).all()
    return sorted((tuple(f) for f in filas), key=lambda t: (str(t[0]), str(t[1]), str(t[2])))


def n_historial(esc: Escenario, rid: UUID | str) -> int:
    return int(esc.escalar("SELECT count(*) FROM historial_estado WHERE reserva_id = :r", r=rid))  # type: ignore[arg-type]


def total_historial(esc: Escenario, lav: UUID | None = None) -> int:
    return int(esc.escalar(  # type: ignore[arg-type]
        "SELECT count(*) FROM historial_estado WHERE lavadero_id = :l", l=lav or esc.lav))


def reserva_uc(esc: Escenario, cli: Contexto, inicio: datetime, obs: str | None = None) -> UUID:
    """Reserva creada con los casos de uso reales (estado `confirmada`, historial de alta, recordatorios)."""
    return esc.confirmar(inicio, ctx=cli, observaciones=obs).reserva.id  # type: ignore[no-any-return]


def membresia(esc: Escenario, ctx: Contexto) -> UUID:
    return membresia_de(esc, ctx)


def mok(bot: Bot, rid: UUID | str) -> str:
    """Callback real de "Si, mover reserva": el del resumen en pantalla (lleva la hora, BUG-004-01); si ya no esta en
    pantalla (doble toque tras confirmar) usa el ultimo visto; sin ninguno, uno forjado."""
    base = f"{teclados.CB_MR_MOK}{rid}:"
    memoria: dict[str, str] = bot.__dict__.setdefault("_mok", {})
    en_pantalla = [b for b in bot.botones if b.startswith(base)]
    if en_pantalla:
        memoria[str(rid)] = en_pantalla[0]
    return memoria.get(str(rid), f"{base}000000000000")
