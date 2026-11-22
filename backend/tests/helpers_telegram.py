"""Simulador de usuario de Telegram para pruebas unitarias de handlers (sin red ni PostgreSQL).

Toca botones y escribe texto contra los handlers REALES (ConversationHandler y CallbackQueryHandler), con
casos de uso falsos. Cada ConversationHandler lleva su propio estado, como en la aplicacion real.
"""
from __future__ import annotations

import asyncio
import re
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

from telegram.ext import CommandHandler, ConversationHandler

UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


class Bot:
    def __init__(self, handlers: list[Any], telegram_id: int = 5, data: dict | None = None) -> None:
        self.handlers = handlers
        self.telegram_id = telegram_id
        self.data: dict = data if data is not None else {}
        self.estados: dict[int, int | None] = {}
        self.msg: Any = None
        self.todos_callbacks: list[str] = []

    @staticmethod
    def _coincide(h: Any, data: str | None, texto: str | None) -> bool:
        if data is not None:
            return getattr(h, "pattern", None) is not None and h.pattern.match(data) is not None
        if texto == "/cancelar":
            return isinstance(h, CommandHandler)
        return texto is not None and type(h).__name__ == "MessageHandler"

    def _buscar(self, data: str | None, texto: str | None) -> tuple[Any, Any]:
        for h in self.handlers:
            if isinstance(h, ConversationHandler):
                est = self.estados.get(id(h))
                grupos = [h.entry_points] if est is None else [h.states[est], h.fallbacks]
                for g in grupos:
                    for hh in g:
                        if self._coincide(hh, data, texto):
                            return h, hh
            elif self._coincide(h, data, texto):
                return None, h
        raise AssertionError(f"sin handler para {data!r}/{texto!r}; estados={self.estados}")

    def _enviar(self, data: str | None = None, texto: str | None = None) -> Any:
        conv, h = self._buscar(data, texto)
        msg = SimpleNamespace(text=texto, reply_text=AsyncMock())
        query = SimpleNamespace(answer=AsyncMock(), data=data)
        upd = SimpleNamespace(
            effective_user=SimpleNamespace(id=self.telegram_id), effective_message=msg,
            callback_query=query if data else None,
        )
        self.msg = msg
        self.query = query
        res = asyncio.run(h.callback(upd, SimpleNamespace(args=[], user_data=self.data)))
        if conv is not None:
            self.estados[id(conv)] = None if res is None or res == ConversationHandler.END else res
        return res

    def toca(self, data: str) -> Any:
        return self._enviar(data=data)

    def escribe(self, texto: str) -> Any:
        return self._enviar(texto=texto)

    @property
    def textos(self) -> list[str]:
        return [c.args[0] for c in self.msg.reply_text.call_args_list]

    @property
    def texto(self) -> str:
        return self.textos[-1]

    def _kb(self, i: int = -1) -> Any:
        return self.msg.reply_text.call_args_list[i].kwargs.get("reply_markup")

    @property
    def botones(self) -> list[str]:
        """callback_data del ultimo mensaje."""
        kb = self._kb()
        return [b.callback_data for f in kb.inline_keyboard for b in f] if kb else []

    @property
    def etiquetas(self) -> list[str]:
        kb = self._kb()
        return [b.text for f in kb.inline_keyboard for b in f] if kb else []

    def verificar_pantallas(self) -> None:
        """AC-xxx-12: ningun mensaje de la ultima accion muestra UUID, supera 4096 caracteres ni tiene un
        callback_data de mas de 64 bytes."""
        for i, t in enumerate(self.textos):
            assert UUID_RE.search(t) is None, t
            assert len(t) <= 4096
            kb = self._kb(i)
            for fila in (kb.inline_keyboard if kb else []):
                for b in fila:
                    assert len(b.callback_data.encode()) <= 64, b.callback_data
