"""Errores de dominio de catalogo (SPEC-010). Telegram los traduce a mensajes."""
from __future__ import annotations

from src.shared.errores import ErrorDominio, ValidacionError


class ServicioInvalido(ValidacionError):
    """Nombre vacio/largo, descripcion larga o duracion no entera positiva (BR-03, SPEC-012)."""

    codigo = "servicio_invalido"


class ErrorGuardado(ErrorDominio):
    """Fallo tecnico al persistir; el usuario puede reintentar (HU-A02, flujo de excepcion)."""

    codigo = "error_guardado"
