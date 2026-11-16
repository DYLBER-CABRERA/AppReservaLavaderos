"""Errores de dominio del modo demo (fuera de las SPEC)."""
from __future__ import annotations

from src.shared.errores import ErrorDominio, NoEncontrado, ValidacionError


class ModoDemoDesactivado(ErrorDominio):
    codigo = "demo_desactivado"


class LavaderoDemoNoConfigurado(ErrorDominio):
    codigo = "demo_lavadero_no_configurado"


class RolInvalido(ValidacionError):
    codigo = "rol_invalido"


class SinMembresiaDemo(NoEncontrado):
    """El usuario no tiene membresia activa en el lavadero demo."""

    codigo = "sin_membresia_demo"
