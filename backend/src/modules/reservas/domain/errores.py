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


class ReservaNoModificable(Conflicto):
    """La reserva no esta `confirmada`: no se puede modificar ni cancelar (BR-13, AC-004-02, AC-004-07)."""

    codigo = "reserva_no_modificable"

    def __init__(self, estado: str = "", mensaje: str = "") -> None:
        super().__init__(mensaje or "Solo una reserva confirmada se puede modificar o cancelar")
        self.estado = estado


class FueraDeLimiteCambio(ReglaNegocioViolada):
    """Faltan menos de `limite_cambio_horas` para la cita original (BR-14, AC-004-04, AC-004-08)."""

    codigo = "fuera_de_limite_cambio"

    def __init__(self, limite_horas: int = 2, mensaje: str = "") -> None:
        super().__init__(
            mensaje or f"Solo se puede cambiar o cancelar con al menos {limite_horas} h de anticipacion"
        )
        self.limite_horas = limite_horas


class SinCambios(ValidacionError):
    """La nueva fecha es igual a la actual (DEC-060, AC-004-12)."""

    codigo = "sin_cambios"


class TransicionInvalida(Conflicto):
    """Transicion de estado fuera de BR-13 (AC-007-05). `actual` y `nuevo` son los estados implicados."""

    codigo = "transicion_invalida"

    def __init__(self, mensaje: str = "", actual: str = "", nuevo: str = "") -> None:
        super().__init__(mensaje or "Transicion de estado no permitida")
        self.actual, self.nuevo = actual, nuevo


class ReservaNoActiva(Conflicto):
    """La reserva esta cancelada: la agenda no muestra sus datos (DEC-068, AC-007-08)."""

    codigo = "reserva_no_activa"


class ErrorGuardado(ErrorDominio):
    codigo = "error_guardado"
