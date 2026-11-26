"""DTOs de reservas (entrada y salida de los casos de uso de SPEC-003). Las fechas salen con la zona
horaria del lavadero; las que entran deben traer zona horaria (aware)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from src.shared.paginacion import Pagina


@dataclass(frozen=True, slots=True)
class ConsultarFranjasCmd:
    servicio_id: UUID
    tipo_vehiculo_id: UUID
    fecha: date  # fecha local del lavadero


@dataclass(frozen=True, slots=True)
class FranjasLibresDto:
    """Inicios libres de un dia para el par servicio + tipo (nucleo de SPEC-002)."""

    fecha: date
    zona_horaria: str
    servicio_nombre: str
    tipo_vehiculo_nombre: str
    duracion_minutos: int
    precio: Decimal
    inicios: tuple[datetime, ...]


@dataclass(frozen=True, slots=True)
class PrepararReservaCmd:
    servicio_id: UUID
    tipo_vehiculo_id: UUID
    inicio: datetime
    observaciones: str | None = None


@dataclass(frozen=True, slots=True)
class ResumenReservaDto:
    """Pantalla de confirmacion (AC-003-09). No se crea nada hasta `confirmar_reserva(token, ...)`."""

    token: str  # uuid4 hex de 32 caracteres, sin estado en el servidor (DEC-031)
    tipo_vehiculo_id: UUID
    tipo_vehiculo_nombre: str
    servicio_id: UUID
    servicio_nombre: str
    inicio: datetime
    fin: datetime
    zona_horaria: str
    precio: Decimal
    duracion_minutos: int
    observaciones: str | None


@dataclass(frozen=True, slots=True)
class ConfirmarReservaCmd:
    """Repite los datos del resumen; `token` es la clave de idempotencia."""

    token: str
    servicio_id: UUID
    tipo_vehiculo_id: UUID
    inicio: datetime
    observaciones: str | None = None


@dataclass(frozen=True, slots=True)
class ReservaDto:
    id: UUID
    lavadero_id: UUID
    servicio_id: UUID
    servicio_nombre: str
    tipo_vehiculo_id: UUID
    tipo_vehiculo_nombre: str
    inicio: datetime
    fin: datetime
    zona_horaria: str
    precio: Decimal
    duracion_minutos: int
    estado: str
    observaciones: str | None


@dataclass(frozen=True, slots=True)
class DisponibilidadDto:
    """SPEC-002: inicios libres de un dia para un servicio (sin tipo ni tarifa, DEC-094), en la zona del
    lavadero. `sin_cupo`: la interfaz pide `sugerir_fechas_con_cupo` (AC-002-02)."""

    fecha: date
    zona_horaria: str
    servicio_id: UUID
    servicio_nombre: str
    duracion_minutos: int
    inicios: tuple[datetime, ...]

    @property
    def sin_cupo(self) -> bool:
        return not self.inicios


@dataclass(frozen=True, slots=True)
class FechasConCupoDto:
    """SPEC-002: hasta 5 otras fechas con cupo, en orden cronologico (AC-002-02). Sin fechas: "No hay
    disponibilidad en los proximos N dias" con N = `dias_ventana` (AC-002-03)."""

    servicio_id: UUID
    servicio_nombre: str
    fecha_referencia: date
    fechas: tuple[date, ...]
    dias_ventana: int

    @property
    def sin_disponibilidad(self) -> bool:
        return not self.fechas


class VistaReservas(StrEnum):
    """Vistas de "Mis reservas" (SPEC-006, DEC-052, DEC-053)."""

    PROXIMAS = "proximas"  # confirmada o en atencion con fin posterior a ahora, inicio ascendente
    HISTORIAL = "historial"  # todos los estados, inicio descendente
    REALIZADAS = "realizadas"  # historial filtrado a finalizada ("Solo realizadas")


@dataclass(frozen=True, slots=True)
class FranjaSobrecupoDto:
    inicio: datetime  # en la zona del lavadero
    activas: int  # reservas activas en la franja de 30 min [inicio, inicio + 30 min)


@dataclass(frozen=True, slots=True)
class SobrecupoDto:
    """Resultado de `ConsultarSobrecupo` (DEC-044): todas las franjas, en orden cronologico."""

    puestos_nuevos: int
    zona_horaria: str
    franjas: tuple[FranjaSobrecupoDto, ...]

    @property
    def hay_sobrecupo(self) -> bool:
        return bool(self.franjas)


@dataclass(frozen=True, slots=True)
class ReservaParaAvisoDto:
    """Lectura interna para `notificaciones` (SPEC-005, DEC-084/085): la reserva con nombres actuales y su
    cliente dueno. Sin autorizacion de rol; quien la usa ya autorizo o es el job."""

    reserva: ReservaDto
    cliente_membresia_id: UUID


@dataclass(frozen=True, slots=True)
class ResultadoConfirmacionDto:
    reserva: ReservaDto
    ya_registrada: bool  # True: doble envio del mismo token; es la misma reserva (AC-003-02)


# ---- SPEC-004: modificacion y cancelacion por el cliente


@dataclass(frozen=True, slots=True)
class ConsultarFranjasModificarCmd:
    reserva_id: UUID
    fecha: date  # fecha local del lavadero


@dataclass(frozen=True, slots=True)
class ModificarReservaCmd:
    """Entrada de `preparar_modificacion` y `confirmar_modificacion` (solo cambia fecha y hora, DEC-057)."""

    reserva_id: UUID
    nuevo_inicio: datetime  # con zona horaria


@dataclass(frozen=True, slots=True)
class ResumenModificacionDto:
    """Pantalla "antes -> despues" (AC-004-15). `preparar_modificacion` no persiste nada."""

    reserva: ReservaDto  # la reserva vigente (inicio y fin "antes")
    inicio_nuevo: datetime
    fin_nuevo: datetime


@dataclass(frozen=True, slots=True)
class ResultadoModificacionDto:
    reserva: ReservaDto
    ya_modificada: bool  # True: doble toque, la reserva ya estaba en esa fecha (DEC-060); no avisar (DEC-063)


@dataclass(frozen=True, slots=True)
class ResultadoCancelacionDto:
    reserva: ReservaDto
    ya_cancelada: bool  # True: doble toque, ya estaba cancelada (DEC-060); no avisar (DEC-063)


# ---- SPEC-007: agenda y atencion del servicio


@dataclass(frozen=True, slots=True)
class ItemAgendaDto:
    reserva_id: UUID
    inicio: datetime  # zona del lavadero
    fin: datetime
    servicio_nombre: str
    tipo_vehiculo_nombre: str
    cliente_nombre: str
    estado: str


@dataclass(frozen=True, slots=True)
class AgendaDto:
    fecha: date
    zona_horaria: str
    pagina: Pagina[ItemAgendaDto]

    @property
    def vacia(self) -> bool:
        return self.pagina.total_items == 0


@dataclass(frozen=True, slots=True)
class DetalleAgendaDto:
    """Detalle para el empleado (DEC-068). `puede_iniciar`/`puede_finalizar` ya consideran el rol del actor
    (el administrador solo lee) y el estado; el backend decide igualmente al ejecutar (BR-11)."""

    reserva: ReservaDto
    cliente_nombre: str
    puede_iniciar: bool
    puede_finalizar: bool
    # SPEC-008 (DEC-073, AC-008-18): botones "Modificar fecha" y "Cancelar esta reserva"; solo el
    # administrador y solo en reservas `confirmada` (aunque su hora ya haya pasado, DEC-075).
    puede_gestionar: bool = False


@dataclass(frozen=True, slots=True)
class ResultadoCambioEstadoDto:
    reserva: ReservaDto
    ya_estaba: bool  # True: doble toque, la reserva ya estaba en el estado pedido (DEC-069)
