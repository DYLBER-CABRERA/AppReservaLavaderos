"""Errores de dominio tipados. Telegram los traduce a mensajes; los casos de uso los lanzan."""
from __future__ import annotations


class ErrorDominio(Exception):
    codigo: str = "error_dominio"

    def __init__(self, mensaje: str = "") -> None:
        super().__init__(mensaje or self.codigo)
        self.mensaje = mensaje or self.codigo


class NoAutorizado(ErrorDominio):
    """Usuario sin membresia activa, rol insuficiente o lavadero ajeno (BR-06)."""

    codigo = "no_autorizado"


class NoEncontrado(ErrorDominio):
    codigo = "no_encontrado"


class ValidacionError(ErrorDominio):
    codigo = "validacion"


class ReglaNegocioViolada(ErrorDominio):
    """Violacion de una BR-* (mensaje debe citar la regla)."""

    codigo = "regla_negocio"


class Conflicto(ErrorDominio):
    """Duplicados o estado incompatible (p. ej. sin cupo, transicion invalida)."""

    codigo = "conflicto"
