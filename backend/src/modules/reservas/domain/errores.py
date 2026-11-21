"""Errores de dominio de reservas (SPEC-003). Los mensajes no incluyen UUIDs; Telegram los traduce."""
from __future__ import annotations

from datetime import datetime

from src.shared.errores import Conflicto, ErrorDominio, ReglaNegocioViolada, ValidacionError


class SolicitudInvalida(ValidacionError):
    """Token con formato invalido o fecha sin zona horaria."""

    codigo = "solicitud_invalida"


class ObservacionesInvalidas(ValidacionError):
    """Observaciones de mas de 300 caracteres (DEC-036, AC-003-12)."""

    codigo = "observaciones_invalidas"


class InicioNoAlineado(ReglaNegocioViolada):
    """El inicio no cae en una franja de 30 minutos (BR-16, AC-003-08)."""

    codigo = "inicio_no_alineado"


class InicioEnElPasado(ReglaNegocioViolada):
    codigo = "inicio_en_el_pasado"


class FueraDeHorario(ReglaNegocioViolada):
    """Las franjas ocupadas no caben en el horario de atencion del dia (BR-22, AC-003-08)."""

    codigo = "fuera_de_horario"


class FueraDeVentana(ReglaNegocioViolada):
    """Menos de la anticipacion minima o mas de la maxima (BR-14, AC-003-04)."""

    codigo = "fuera_de_ventana"


class ServicioInactivo(ReglaNegocioViolada):
    codigo = "servicio_inactivo"


class TipoVehiculoInactivo(ReglaNegocioViolada):
    codigo = "tipo_vehiculo_inactivo"


class SinTarifa(ReglaNegocioViolada):
    """El par servicio + tipo de vehiculo no tiene tarifa (BR-24, AC-003-05)."""

    codigo = "sin_tarifa"


class SinCupo(Conflicto):
    """Franja no disponible (AC-003-03, AC-003-06). `alternativas`: hasta 5 inicios libres del mismo dia."""

    codigo = "sin_cupo"

    def __init__(self, alternativas: tuple[datetime, ...] = (), mensaje: str = "") -> None:
        super().__init__(mensaje or "Franja no disponible")
        self.alternativas = alternativas


class ErrorGuardado(ErrorDominio):
    codigo = "error_guardado"
