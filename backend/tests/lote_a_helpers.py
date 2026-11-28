"""Arnes e2e del lote A (SPEC-012, SPEC-001, SPEC-006): handlers REALES de Telegram (admin, servicios, Horarios y
puestos, Ver servicios y tarifas, Mis reservas y Cancelar global) con Update falso, casos de uso reales y
PostgreSQL real. Reutiliza el escenario de SPEC-003 (`spec003_helpers`): reloj falso lunes 2030-03-04 08:00 Bogota,
horario 08:00-18:00 todos los dias.

Despacho imitando a python-telegram-bot: cada ConversationHandler lleva su propio estado (entry points sin estado;
estados y fallbacks con estado); si ninguno lo atiende pasa al siguiente handler; el Cancelar global va al final.

Comprobaciones transversales en `Bot._enviar` (aplican a TODAS las pruebas): ningun texto ni boton contiene un UUID
(ids solo en callback_data), todo callback_data cabe en 64 bytes, ningun mensaje supera 4096 caracteres y no hay
mojibake. Cada callback visto se acumula en `Bot.vistos`.
"""
from __future__ import annotations

import asyncio
import re
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

from sqlalchemy import text
from telegram.ext import ConversationHandler

from src.interfaces.telegram.handlers import comun
from src.interfaces.telegram.handlers.admin import crear_handlers_admin
from src.interfaces.telegram.handlers.consulta_tarifas import crear_handlers_consulta_tarifas
from src.interfaces.telegram.handlers.horarios_puestos import crear_handlers_horarios_puestos
from src.interfaces.telegram.handlers.mis_reservas import crear_handlers_mis_reservas
from src.interfaces.telegram.handlers.navegacion import crear_handlers_navegacion
from src.interfaces.telegram.handlers.servicios import crear_handlers_servicios
from src.shared.contexto import Contexto
from tests.helpers_telegram import TextoVisible, visibles
from tests.spec003_helpers import Escenario

END = ConversationHandler.END
UUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
MOJIBAKE = re.compile("[ÃâÂ€�]")


class _Estados:
    """Estado de cada conversacion, guardado en la propia `ConversationHandler` (como python-telegram-bot) para que
    `navegacion.cerrar_conversaciones` pueda terminar las ajenas a traves de `context.application`."""

    def __init__(self, convs: list[Any], clave: tuple[int, int]) -> None:
        self._convs = {id(c): c for c in convs}
        self._clave = clave

    def get(self, cid: int) -> int | None:
        return self._convs[cid]._conversations.get(self._clave)

    def __setitem__(self, cid: int, estado: int | None) -> None:
        if estado is None:
            self._convs[cid]._conversations.pop(self._clave, None)
        else:
            self._convs[cid]._conversations[self._clave] = estado

    def __repr__(self) -> str:
        return repr({c.name: c._conversations.get(self._clave) for c in self._convs.values()})


class Bot:
    """Un usuario de Telegram contra los handlers reales del lote A."""

    def __init__(self, esc: Escenario, tid: int, data: dict | None = None, *, configuracion: Any = None,
                 catalogo: Any = None, reservas: Any = None, lav: UUID | None = None) -> None:
        cfg = configuracion or esc.configuracion
        cat = catalogo or esc.catalogo
        res = reservas or esc.reservas
        self.admin = crear_handlers_admin(esc.identidad, cfg)[0]
        self.srv = crear_handlers_servicios(esc.identidad, cat)[0]
        self.hp = crear_handlers_horarios_puestos(esc.identidad, cfg, res)[0]
        self.tf = crear_handlers_consulta_tarifas(esc.identidad, cat)
        self.mr = crear_handlers_mis_reservas(esc.identidad, res)
        self.globales = crear_handlers_navegacion(esc.identidad)
        self.handlers: list[Any] = [self.admin, self.srv, self.hp, *self.tf, *self.mr, *self.globales]
        self.tid = tid
        self.data: dict = data if data is not None else {comun.LAVADERO_ACTIVO: str(lav or esc.lav)}
        convs = [h for h in self.handlers if isinstance(h, ConversationHandler)]
        self.estados = _Estados(convs, (tid, tid))
        self.application = SimpleNamespace(handlers={0: self.handlers})
        self.msg: Any = None
        self.query: Any = None
        self.vistos: set[str] = set()
        self.enviados = 0

    # ------------------------------------------------------------------ despacho
    @staticmethod
    def _atiende(h: Any, data: str | None, texto: str | None) -> bool:
        if data is not None:
            return getattr(h, "pattern", None) is not None and h.pattern.match(data) is not None
        if texto is not None and texto.startswith("/"):
            return type(h).__name__ == "CommandHandler" and texto[1:] in h.commands
        return texto is not None and type(h).__name__ == "MessageHandler"

    def _buscar(self, data: str | None, texto: str | None) -> tuple[Any, Any] | None:
        for h in self.handlers:
            if isinstance(h, ConversationHandler):
                est = self.estados.get(id(h))
                grupos = [h.entry_points] if est is None else [h.states.get(est, []), h.fallbacks]
                for g in grupos:
                    for hh in g:
                        if self._atiende(hh, data, texto):
                            return h, hh
            elif self._atiende(h, data, texto):
                return None, h
        return None

    def hay_handler(self, data: str | None = None, texto: str | None = None) -> bool:
        return self._buscar(data, texto) is not None

    def forzar(self, conv: Any, estado: int | None) -> None:
        """Pone una conversacion en un estado (simula una confirmacion forjada o un estado anterior)."""
        self.estados[id(conv)] = estado

    def estado_de(self, conv: Any) -> int | None:
        return self.estados.get(id(conv))

    def _enviar(self, data: str | None = None, texto: str | None = None) -> int | None:
        hallado = self._buscar(data, texto)
        assert hallado is not None, f"sin handler para {data!r}/{texto!r}; estados={self.estados}"
        conv, h = hallado
        msg = SimpleNamespace(text=texto, reply_text=AsyncMock())
        query = SimpleNamespace(answer=AsyncMock(), data=data)
        upd = SimpleNamespace(
            effective_user=SimpleNamespace(id=self.tid), effective_chat=SimpleNamespace(id=self.tid),
            effective_message=msg,
            callback_query=query if data else None,
        )
        self.msg, self.query = msg, query
        self.enviados += 1
        res = asyncio.run(h.callback(upd, SimpleNamespace(args=[], user_data=self.data, application=self.application)))
        if conv is not None and res is not None:  # como PTB: None conserva el estado vigente
            self.estados[id(conv)] = None if res == END else res
        for c in msg.reply_text.call_args_list:  # transversales
            t = c.args[0]
            assert not UUID_RE.search(t), f"UUID en texto al usuario: {t!r}"
            assert len(t) <= 4096, f"mensaje de {len(t)} caracteres"
            assert not MOJIBAKE.search(t), f"mojibake en texto: {t!r}"
            mk = c.kwargs.get("reply_markup")
            for fila in (mk.inline_keyboard if mk else []):
                for b in fila:
                    assert not UUID_RE.search(b.text), f"UUID en boton: {b.text!r}"
                    assert not MOJIBAKE.search(b.text), f"mojibake en boton: {b.text!r}"
                    assert len(b.callback_data.encode()) <= 64, b.callback_data
                    self.vistos.add(b.callback_data)
        return res

    def toca(self, data: str) -> int | None:
        return self._enviar(data=data)

    def escribe(self, texto: str) -> int | None:
        return self._enviar(texto=texto)

    # ------------------------------------------------------------------ lectura de la ultima interaccion
    @property
    def texto(self) -> str:
        return TextoVisible(self.msg.reply_text.call_args.args[0])

    @property
    def textos(self) -> list[str]:
        return visibles(c.args[0] for c in self.msg.reply_text.call_args_list)

    def _mk(self) -> Any:
        return self.msg.reply_text.call_args.kwargs.get("reply_markup")

    @property
    def botones(self) -> list[str]:
        mk = self._mk()
        return [b.callback_data for f in mk.inline_keyboard for b in f] if mk else []

    @property
    def etiquetas(self) -> list[str]:
        mk = self._mk()
        return visibles(b.text for f in mk.inline_keyboard for b in f) if mk else []

    @property
    def respondio(self) -> bool:
        return self.msg.reply_text.call_count > 0

    @property
    def aviso(self) -> Any:
        """Ultimo `query.answer(...)` (texto del aviso y show_alert), o None si no hubo aviso."""
        llamadas = self.query.answer.call_args_list
        for c in reversed(llamadas):
            if c.args:
                return c
        return None


# ------------------------------------------------------------------ siembra y consultas SQL
def tg_de(esc: Escenario, ctx: Contexto) -> int:
    return int(esc.escalar("SELECT telegram_id FROM usuario WHERE id = :u", u=ctx.usuario_id))  # type: ignore[arg-type]


def membresia_de(esc: Escenario, ctx: Contexto) -> UUID:
    return esc.escalar(  # type: ignore[return-value]
        "SELECT id FROM membresia WHERE usuario_id = :u AND lavadero_id = :l", u=ctx.usuario_id, l=ctx.lavadero_id)


def bot_de(esc: Escenario, ctx: Contexto, **kw: Any) -> Bot:
    if "data" not in kw:
        kw.setdefault("lav", ctx.lavadero_id)  # sesion del bot: el lavadero del propio usuario
    return Bot(esc, tg_de(esc, ctx), **kw)


def insertar(esc: Escenario, sql: str, **p: Any) -> UUID:
    with esc.engine.begin() as cx:
        return cx.execute(text(sql), p).scalar_one()


def servicio(esc: Escenario, nombre: str = "Lavado", dur: int = 60, desc: str | None = None, activo: bool = True,
             lav: UUID | None = None) -> UUID:
    return insertar(
        esc, "INSERT INTO servicio (lavadero_id, nombre, descripcion, duracion_min, activo) "
        "VALUES (:l, :n, :d, :m, :a) RETURNING id", l=lav or esc.lav, n=nombre, d=desc, m=dur, a=activo)


def tipo(esc: Escenario, nombre: str = "Auto", activo: bool = True, lav: UUID | None = None) -> UUID:
    return insertar(
        esc, "INSERT INTO tipo_vehiculo (lavadero_id, nombre, activo) VALUES (:l, :n, :a) RETURNING id",
        l=lav or esc.lav, n=nombre, a=activo)


def catalogo_de(esc: Escenario, lav: UUID) -> tuple[UUID, UUID]:
    """(servicio, tipo) por omision de otro lavadero; se crean una vez por prueba."""
    cache = esc.__dict__.setdefault("_catalogo_lote_a", {})
    if lav not in cache:
        cache[lav] = (servicio(esc, "Srv B", 60, lav=lav), tipo(esc, "Tipo B", lav=lav))
    return cache[lav]


def reserva(esc: Escenario, cli: Contexto, inicio: datetime, *, estado: str = "confirmada",
            srv: UUID | None = None, tip: UUID | None = None, precio: int = 50000, dur: int = 60,
            obs: str | None = None, lav: UUID | None = None) -> UUID:
    """Reserva insertada por SQL (no pasa por los casos de uso): `franjas` = ceil(dur / 30) y, como en SPEC-003
    (DEC-041), `fin` = inicio + franjas x 30 min."""
    franjas = -(-dur // 30)
    if lav is not None and lav != esc.lav and (srv is None or tip is None):
        srv, tip = catalogo_de(esc, lav)  # un servicio y un tipo del PROPIO lavadero (las FK no son compuestas)
    return insertar(
        esc, "INSERT INTO reserva (lavadero_id, cliente_membresia_id, servicio_id, tipo_vehiculo_id, inicio, fin, "
        "franjas, duracion_minutos, precio, estado, observaciones, clave_idempotencia) VALUES (:l, :m, :s, :t, :i, "
        ":f, :n, :d, :p, :e, :o, :c) RETURNING id",
        l=lav or cli.lavadero_id, m=membresia_de(esc, cli), s=srv or esc.servicio, t=tip or esc.tipo, i=inicio,
        f=inicio + timedelta(minutes=30 * franjas), n=franjas, d=dur, p=precio, e=estado, o=obs, c="e2e-" + uuid4().hex)


def foto_reservas(esc: Escenario, lav: UUID | None = None) -> list[tuple]:
    """Todas las filas de reserva del lavadero (ordenadas) para comparar antes y despues."""
    with esc.engine.connect() as cx:
        return [tuple(r) for r in cx.execute(text(
            "SELECT id, cliente_membresia_id, servicio_id, tipo_vehiculo_id, inicio, fin, franjas, duracion_minutos, "
            "precio, estado, observaciones, clave_idempotencia FROM reserva WHERE lavadero_id = :l ORDER BY id"),
            {"l": lav or esc.lav}).all()]


def puestos_en_bd(esc: Escenario, lav: UUID | None = None) -> int:
    return int(esc.escalar("SELECT puestos FROM lavadero WHERE id = :l", l=lav or esc.lav))  # type: ignore[arg-type]


def duracion_en_bd(esc: Escenario, sid: UUID) -> int:
    return int(esc.escalar("SELECT duracion_min FROM servicio WHERE id = :s", s=sid))  # type: ignore[arg-type]
