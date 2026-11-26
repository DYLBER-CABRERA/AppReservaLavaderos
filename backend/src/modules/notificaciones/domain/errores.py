"""Errores de dominio de notificaciones (SPEC-005). Los handlers no los muestran al usuario: el aviso es de
mejor esfuerzo (`avisar_sin_fallar`, P05-02)."""
from __future__ import annotations

from src.shared.errores import Conflicto, ErrorDominio


class AvisoNoAplicable(Conflicto):
    """Se pidio un aviso que no corresponde al estado de la reserva (p. ej. `al_cancelar` de una reserva que
    no esta cancelada)."""

    codigo = "aviso_no_aplicable"


class ErrorGuardado(ErrorDominio):
    """Fallo tecnico al leer o escribir la outbox `recordatorio`."""

    codigo = "error_avisos"
