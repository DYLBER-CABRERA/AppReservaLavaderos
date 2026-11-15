"""Errores de dominio -> mensajes en espanol. Nunca trazas ni ids internos."""
from __future__ import annotations

import logging

from src.interfaces.telegram import mensajes
from src.shared.errores import ErrorDominio

log = logging.getLogger(__name__)

ENLACE_INVALIDO = "El enlace no es valido. Usa el enlace del lavadero para empezar."
SIN_PERFIL = "No tienes acceso a este lavadero. Usa el enlace del lavadero para registrarte."
DESACTIVADO = "Tu acceso a este lavadero esta desactivado. Habla con el administrador."
NO_AUTORIZADO = "No puedes hacer esto con tu rol."
NO_ENCONTRADO = "No encontramos lo que buscas."


def mensaje_de_error(exc: Exception, *, en_inicio: bool = False) -> str:
    """Distingue por `.codigo`.

    `SinPerfilEnLavadero` lleva el mismo codigo para "sin perfil" y "desactivada". IniciarBot y
    RegistrarCliente solo la lanzan cuando la membresia existe y esta inactiva (si no hay perfil
    piden el nombre), asi que en el flujo de inicio (`en_inicio=True`) significa desactivada.
    Ver docs/PREGUNTAS.md (P15-06).
    """
    if isinstance(exc, ErrorDominio):
        codigo = exc.codigo
        if codigo == "enlace_invalido":
            return ENLACE_INVALIDO
        if codigo == "sin_perfil_en_lavadero":
            return DESACTIVADO if en_inicio else SIN_PERFIL
        if codigo == "validacion":
            return exc.mensaje
        if codigo == "no_autorizado":
            return NO_AUTORIZADO
        if codigo == "no_encontrado":
            return NO_ENCONTRADO
    log.error("error no previsto: %s", type(exc).__name__)
    return mensajes.SERVICIO_NO_DISPONIBLE
