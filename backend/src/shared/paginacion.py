"""Paginacion (ADR-006, BR-21): por cantidad y por limite de caracteres de Telegram."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

LIMITE_TELEGRAM = 4096


@dataclass(frozen=True, slots=True)
class Pagina[T]:
    items: tuple[T, ...]
    pagina: int  # base 0
    total_paginas: int
    total_items: int

    @property
    def hay_anterior(self) -> bool:
        return self.pagina > 0

    @property
    def hay_siguiente(self) -> bool:
        return self.pagina + 1 < self.total_paginas


def paginar[T](items: Sequence[T], pagina: int = 0, tamano: int = 10) -> Pagina[T]:
    if tamano < 1:
        raise ValueError("tamano debe ser >= 1")
    total = len(items)
    total_paginas = max(1, -(-total // tamano))
    pagina = min(max(pagina, 0), total_paginas - 1)
    ini = pagina * tamano
    return Pagina(tuple(items[ini : ini + tamano]), pagina, total_paginas, total)


def paginar_texto(lineas: Sequence[str], limite: int = LIMITE_TELEGRAM, sep: str = "\n") -> list[str]:
    """Agrupa lineas en bloques que no superan `limite` caracteres; una linea
    demasiado larga se trunca para no exceder el limite."""
    paginas: list[str] = []
    actual = ""
    for linea in lineas:
        if len(linea) > limite:
            linea = linea[: limite - 1] + "…"
        candidato = linea if not actual else actual + sep + linea
        if len(candidato) > limite:
            paginas.append(actual)
            actual = linea
        else:
            actual = candidato
    if actual or not paginas:
        paginas.append(actual)
    return paginas
