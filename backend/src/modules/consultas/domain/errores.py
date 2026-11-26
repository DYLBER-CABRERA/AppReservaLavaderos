"""Errores de dominio de consultas (SPEC-014)."""
from __future__ import annotations

from src.shared.errores import ErrorDominio


class ErrorReporte(ErrorDominio):
    """Fallo tecnico al leer los datos del reporte: no se devuelven datos parciales (AC-014-16)."""

    codigo = "error_reporte"
