"""DTOs de configuracion (entrada y salida de los casos de uso)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import time
from uuid import UUID


@dataclass(frozen=True, slots=True)
class TramoDto:
    apertura: time | None
    cierre: time | None


@dataclass(frozen=True, slots=True)
class DiaHorarioDto:
    dia_semana: int  # 0 = lunes ... 6 = domingo
    tramos: tuple[TramoDto, ...]


@dataclass(frozen=True, slots=True)
class HorarioDto:
    lavadero_id: UUID
    zona_horaria: str
    dias: tuple[DiaHorarioDto, ...]  # solo dias con atencion, ordenados; los ausentes estan cerrados

    def tramos_del_dia(self, dia_semana: int) -> tuple[TramoDto, ...]:
        for d in self.dias:
            if d.dia_semana == dia_semana:
                return d.tramos
        return ()


@dataclass(frozen=True, slots=True)
class ReglasDto:
    lavadero_id: UUID
    min_anticipacion_horas: int
    max_anticipacion_dias: int
    limite_cambio_horas: int
    aviso_1_horas: int
    aviso_2_horas: int


@dataclass(frozen=True, slots=True)
class ConfiguracionDto:
    lavadero_id: UUID
    nombre: str
    zona_horaria: str
    reglas: ReglasDto
    horario: HorarioDto
    puestos: int = 1  # DEC-039: lectura para reservas (capacidad por franja)


@dataclass(frozen=True, slots=True)
class DatosLavaderoDto:
    lavadero_id: UUID
    nombre: str
    zona_horaria: str


@dataclass(frozen=True, slots=True)
class ActualizarDatosCmd:
    nombre: str | None
    zona_horaria: str | None


@dataclass(frozen=True, slots=True)
class ConfigurarHorarioCmd:
    """Reemplaza el horario semanal completo; los dias que no se envian quedan cerrados."""

    dias: tuple[DiaHorarioDto, ...]


@dataclass(frozen=True, slots=True)
class ConfigurarPuestosCmd:
    """`puestos`: entero o texto de solo digitos; se valida con `validar_puestos` (1 a 50)."""

    puestos: int | str | None


@dataclass(frozen=True, slots=True)
class PuestosDto:
    lavadero_id: UUID
    puestos: int  # valor vigente tras la operacion
    anterior: int  # valor vigente antes de la operacion

    @property
    def cambio(self) -> bool:
        """False: mismo valor, no se escribio nada ("sin cambios", AC-012-05)."""
        return self.puestos != self.anterior

    @property
    def reducido(self) -> bool:
        """True: la capacidad bajo; la interfaz debe consultar el sobrecupo (BR-23)."""
        return self.puestos < self.anterior


@dataclass(frozen=True, slots=True)
class ConfigurarReglasCmd:
    min_anticipacion_horas: int | None
    max_anticipacion_dias: int | None
    limite_cambio_horas: int | None
    aviso_1_horas: int | None
    aviso_2_horas: int | None
