"""Errores de dominio -> mensajes en espanol. Nunca trazas ni ids internos."""
from __future__ import annotations

import logging

from src.interfaces.telegram import emojis as E
from src.interfaces.telegram import mensajes
from src.shared.errores import ErrorDominio

log = logging.getLogger(__name__)

ENLACE_INVALIDO = f"{E.ERROR} El enlace no es válido. Usa el enlace del lavadero para empezar."
SIN_PERFIL = f"{E.ERROR} No tienes acceso a este lavadero. Usa el enlace del lavadero para registrarte."
DESACTIVADO = f"{E.ERROR} Tu acceso a este lavadero está desactivado. Habla con el administrador."
NO_AUTORIZADO = f"{E.ERROR} No puedes hacer esto con tu rol."
NO_ENCONTRADO = f"{E.ERROR} No encontramos lo que buscas."

YA_VINCULADO = (
    f"{E.ERROR} Ese usuario ya está vinculado como {mensajes.ROL_EMPLEADO}. No se hizo ningún "
    "cambio."
)
VINCULACION_NO_PERMITIDA = (
    f"{E.ERROR} No se puede vincular a ese usuario como {mensajes.ROL_EMPLEADO}: es "
    f"{mensajes.ROL_ADMINISTRADOR} de este lavadero o su cuenta de {mensajes.ROL_CLIENTE} está desactivada."
)

_VALIDACION_CONFIG = {
    "datos_lavadero_invalidos": f"{E.ERROR} Datos no válidos: ",
    "horario_invalido": f"{E.ERROR} Horario no válido: ",
    "reglas_invalidas": f"{E.ERROR} Reglas no válidas: ",
}

_RESERVAS = {
    "sin_cupo": mensajes.RV_SIN_CUPO,
    "inicio_en_el_pasado": mensajes.RV_EN_EL_PASADO,
    "fuera_de_ventana": mensajes.RV_FUERA_DE_VENTANA,
    "inicio_no_alineado": mensajes.RV_NO_ALINEADO,
    "fuera_de_horario": mensajes.RV_FUERA_DE_HORARIO,
    "servicio_inactivo": mensajes.RV_SERVICIO_INACTIVO,
    "tipo_vehiculo_inactivo": mensajes.RV_TIPO_INACTIVO,
    "sin_tarifa": mensajes.RV_SIN_TARIFA,
    "observaciones_invalidas": mensajes.RV_OBSERVACIONES_LARGA,
    "solicitud_invalida": mensajes.RV_SOLICITUD_INVALIDA,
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
        if codigo in (
            "validacion", "servicio_invalido", "tipo_vehiculo_invalido", "precio_invalido",
            "puestos_invalidos",
        ):
            return exc.mensaje
        if codigo in _RESERVAS:  # SPEC-003
            return _RESERVAS[codigo]
        if codigo == "fuera_de_limite_cambio":  # SPEC-004
            return mensajes.fuera_de_limite(getattr(exc, "limite_horas", 2))
        if codigo == "reserva_no_modificable":
            return mensajes.RESERVA_NO_MODIFICABLE
        if codigo == "sin_cambios":
            return mensajes.SIN_CAMBIOS
        if codigo == "transicion_invalida":  # SPEC-007
            return mensajes.TRANSICION_INVALIDA
        if codigo == "reserva_no_activa":
            return mensajes.RESERVA_NO_ACTIVA
        if codigo == "periodo_invalido":  # SPEC-014: el dominio da el motivo
            return mensajes.rp_periodo_invalido(exc.mensaje)
        if codigo == "error_reporte":
            return mensajes.RP_ERROR
        if codigo == "no_autorizado":
            return NO_AUTORIZADO
        if codigo == "no_encontrado":
            return NO_ENCONTRADO
    log.error("error no previsto: %s", type(exc).__name__)
    return mensajes.SERVICIO_NO_DISPONIBLE
