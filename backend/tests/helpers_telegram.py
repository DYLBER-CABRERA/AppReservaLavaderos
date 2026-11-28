"""Simulador de usuario de Telegram para pruebas unitarias de handlers (sin red ni PostgreSQL).

Toca botones y escribe texto contra los handlers REALES (ConversationHandler y CallbackQueryHandler), con
casos de uso falsos. Cada ConversationHandler lleva su propio estado, como en la aplicacion real.
"""
from __future__ import annotations

import asyncio
import re
import unicodedata
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

from telegram.ext import CommandHandler, ConversationHandler

UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


# ------------------------------------------------------------------ comparacion de textos visibles (ui-emojis)
# Desde la rama feat/ui-emojis los textos y botones llevan emoji de titulo, de estado y de rol, y tildes. Las pruebas
# que citan los literales de la SPEC (sin adorno y a veces sin tilde) comparan con `TextoVisible`: si el texto ESPERADO
# no trae emoji, ambos lados se normalizan (sin emojis ni selectores de variacion, sin acentos, sin el espacio que
# deja el emoji); si el esperado SI trae emoji (p. ej. una constante de `mensajes`), la comparacion es exacta.
_ADORNOS = {0xFE0E, 0xFE0F, 0x200D, 0x20E3}  # selectores de variacion, union de ancho cero y tecla


def es_adorno(c: str) -> bool:
    """Emoji o simbolo grafico (categoria So), selector de variacion, ZWJ, tecla o tono de piel."""
    o = ord(c)
    return unicodedata.category(c) == "So" or o in _ADORNOS or 0x1F3FB <= o <= 0x1F3FF


def tiene_adorno(s: str) -> bool:
    return any(es_adorno(c) for c in s)


def _quitar_marca(m: re.Match[str]) -> str:
    return " " if m.group(1) or m.group(2) else ""


def normalizar_texto(s: str) -> str:
    """Texto visible sin emojis, sin selectores de variacion, sin acentos (NFD) y sin el espacio que deja el emoji
    al inicio o al final de cada linea. '🟢 Confirmada' -> 'Confirmada'; 'Estado: 🟢 En atención' ->
    'Estado: En atencion'; 'Mañana ▶️' -> 'Manana'."""
    t = "".join("\x00" if es_adorno(c) else c for c in str(s))
    t = re.sub(r"(?m)^\x00+ ?", "", t)
    t = re.sub(r"(?m) ?\x00+$", "", t)
    t = re.sub(r"( ?)\x00+( ?)", _quitar_marca, t)
    t = "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")
    return unicodedata.normalize("NFC", t).lstrip(" ")


def _exacta(esperado: object) -> bool:
    return not isinstance(esperado, str) or isinstance(esperado, TextoVisible) or tiene_adorno(esperado)


class TextoVisible(str):
    """Texto (o etiqueta de boton) que el bot mostro. `==`, `!=`, `in`, `startswith`, `endswith`, `count` e `in` /
    `index` sobre listas ignoran emojis y acentos SOLO cuando el texto esperado no trae emoji (literal de la SPEC);
    con un esperado que trae emoji la comparacion es exacta. `split`, `splitlines`, `strip`, `lower`... devuelven
    `TextoVisible`, para que las comparaciones por linea sigan la misma regla. El hash es el del texto crudo (no hay
    un hash coherente con las dos reglas): para comparar CONJUNTOS contra literales sin emoji, normalizar ambos
    lados con `normalizar_texto`."""

    def __eq__(self, otro: object) -> bool:
        if _exacta(otro):
            return str.__eq__(self, otro)
        return normalizar_texto(self) == normalizar_texto(otro)  # type: ignore[arg-type]

    def __ne__(self, otro: object) -> bool:
        return not self.__eq__(otro)

    __hash__ = str.__hash__  # hash del texto crudo (coherente con la igualdad exacta)

    def __contains__(self, aguja: object) -> bool:
        if _exacta(aguja):
            return str.__contains__(self, aguja)  # type: ignore[operator]
        return normalizar_texto(aguja) in normalizar_texto(self)  # type: ignore[arg-type]

    def _bordes(self, metodo: str, afijo: Any, *resto: Any) -> bool:
        if resto:
            return bool(getattr(str, metodo)(self, afijo, *resto))
        afijos = afijo if isinstance(afijo, tuple) else (afijo,)
        for a in afijos:
            if _exacta(a):
                if getattr(str, metodo)(self, a):
                    return True
            elif getattr(str, metodo)(normalizar_texto(self), normalizar_texto(a)):
                return True
        return False

    def startswith(self, prefijo: Any, *resto: Any) -> bool:  # type: ignore[override]
        return self._bordes("startswith", prefijo, *resto)

    def endswith(self, sufijo: Any, *resto: Any) -> bool:  # type: ignore[override]
        return self._bordes("endswith", sufijo, *resto)

    def count(self, aguja: Any, *resto: Any) -> int:  # type: ignore[override]
        if resto or _exacta(aguja):
            return str.count(self, aguja, *resto)
        return normalizar_texto(self).count(normalizar_texto(aguja))

    def __getitem__(self, i: Any) -> TextoVisible:  # type: ignore[override]
        return TextoVisible(str.__getitem__(self, i))

    def split(self, *a: Any, **k: Any) -> list[TextoVisible]:  # type: ignore[override]
        return visibles(str.split(self, *a, **k))

    def rsplit(self, *a: Any, **k: Any) -> list[TextoVisible]:  # type: ignore[override]
        return visibles(str.rsplit(self, *a, **k))

    def splitlines(self, *a: Any, **k: Any) -> list[TextoVisible]:  # type: ignore[override]
        return visibles(str.splitlines(self, *a, **k))

    def partition(self, sep: str) -> tuple[TextoVisible, TextoVisible, TextoVisible]:  # type: ignore[override]
        a, b, c = str.partition(self, sep)
        return TextoVisible(a), TextoVisible(b), TextoVisible(c)

    def strip(self, *a: Any) -> TextoVisible:  # type: ignore[override]
        return TextoVisible(str.strip(self, *a))

    def lstrip(self, *a: Any) -> TextoVisible:  # type: ignore[override]
        return TextoVisible(str.lstrip(self, *a))

    def rstrip(self, *a: Any) -> TextoVisible:  # type: ignore[override]
        return TextoVisible(str.rstrip(self, *a))

    def lower(self) -> TextoVisible:  # type: ignore[override]
        return TextoVisible(str.lower(self))

    def upper(self) -> TextoVisible:  # type: ignore[override]
        return TextoVisible(str.upper(self))

    def removeprefix(self, prefijo: str) -> TextoVisible:  # type: ignore[override]
        return TextoVisible(str.removeprefix(self, prefijo))


def visibles(textos: Any) -> list[TextoVisible]:
    return [TextoVisible(t) for t in textos]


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
        return visibles(c.args[0] for c in self.msg.reply_text.call_args_list)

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
        return visibles(b.text for f in kb.inline_keyboard for b in f) if kb else []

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
