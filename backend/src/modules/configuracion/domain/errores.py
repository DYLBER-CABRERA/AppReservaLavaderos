"""Errores de dominio de configuracion (SPEC-009). Telegram los traduce a mensajes."""
from __future__ import annotations

from src.shared.errores import ErrorDominio, ValidacionError


class DatosLavaderoInvalidos(ValidacionError):
    """Faltan datos obligatorios o son invalidos (AC-009-02)."""

    codigo = "datos_lavadero_invalidos"


class HorarioInvalido(ValidacionError):
    """Cierre <= apertura, tramos solapados, dia fuera de rango o datos faltantes (AC-009-01, P0-05)."""

    codigo = "horario_invalido"


class ReglasInvalidas(ValidacionError):
    """Minimo >= maximo, valores no positivos o recordatorio posterior a la cita (AC-009-03, AC-009-04)."""

    codigo = "reglas_invalidas"


class PuestosInvalidos(ValidacionError):
    """Capacidad vacia, no numerica, decimal, menor que 1 o mayor que 50 (AC-012-04, DEC-043)."""

    codigo = "puestos_invalidos"


class ErrorGuardado(ErrorDominio):
    """Fallo tecnico al persistir; el usuario puede reintentar (HU-A01 y HU-A07, flujo de excepcion)."""

    codigo = "error_guardado"
