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

YA_VINCULADO = "Ese usuario ya esta vinculado como empleado. No se hizo ningun cambio."
VINCULACION_NO_PERMITIDA = (
    "No se puede vincular a ese usuario como empleado: es administrador de este lavadero "
    "o su cuenta de cliente esta desactivada."
)

_VALIDACION_CONFIG = {
    "datos_lavadero_invalidos": "Datos no validos: ",
    "horario_invalido": "Horario no valido: ",
    "reglas_invalidas": "Reglas no validas: ",
}


def mensaje_de_error(exc: Exception) -> str:
    """Distingue por `.codigo` (P15-06: `membresia_desactivada` es distinto de sin perfil)."""
    if isinstance(exc, ErrorDominio):
        codigo = exc.codigo
        if codigo == "enlace_invalido":
            return ENLACE_INVALIDO
        if codigo == "membresia_desactivada":
            return DESACTIVADO
        if codigo == "sin_perfil_en_lavadero":
            return SIN_PERFIL
        if codigo in _VALIDACION_CONFIG:  # SPEC-009: el mensaje del dominio es claro y en espanol
            return f"{_VALIDACION_CONFIG[codigo]}{exc.mensaje}"
        if codigo == "empleado_ya_vinculado":
            return YA_VINCULADO
        if codigo == "vinculacion_no_permitida":
            return VINCULACION_NO_PERMITIDA
        if codigo == "error_guardado":
            return mensajes.CFG_ERROR_GUARDADO
        if codigo in ("validacion", "servicio_invalido", "tipo_vehiculo_invalido", "precio_invalido"):
            return exc.mensaje
        if codigo == "no_autorizado":
            return NO_AUTORIZADO
        if codigo == "no_encontrado":
            return NO_ENCONTRADO
    log.error("error no previsto: %s", type(exc).__name__)
    return mensajes.SERVICIO_NO_DISPONIBLE
