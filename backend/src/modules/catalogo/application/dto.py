"""DTOs de catalogo (entrada y salida de los casos de uso)."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ServicioDto:
    id: UUID
    lavadero_id: UUID
    nombre: str
    descripcion: str | None
    duracion_min: int
    activo: bool


@dataclass(frozen=True, slots=True)
class CrearServicioCmd:
    nombre: str | None
    duracion_min: int | str | None
    descripcion: str | None = None


@dataclass(frozen=True, slots=True)
class EditarServicioCmd:
    """Reemplazo completo de los tres campos (el borde envia los valores vigentes que no cambian)."""

    servicio_id: UUID
    nombre: str | None
    duracion_min: int | str | None
    descripcion: str | None = None


@dataclass(frozen=True, slots=True)
class TipoVehiculoDto:
    id: UUID
    lavadero_id: UUID
    nombre: str
    activo: bool


@dataclass(frozen=True, slots=True)
class CrearTipoVehiculoCmd:
    nombre: str | None


@dataclass(frozen=True, slots=True)
class EditarTipoVehiculoCmd:
    tipo_id: UUID
    nombre: str | None


@dataclass(frozen=True, slots=True)
class DefinirTarifaCmd:
    """`precio`: entero en COP (int o texto de solo digitos); se valida con `validar_precio`."""

    servicio_id: UUID
    tipo_vehiculo_id: UUID
    precio: int | str | None


@dataclass(frozen=True, slots=True)
class TarifaDto:
    servicio_id: UUID
    tipo_vehiculo_id: UUID
    precio: Decimal  # entero en COP guardado como NUMERIC(12,2)


@dataclass(frozen=True, slots=True)
class TarifaParDto:
    """Resultado explicito de consultar un par: `precio is None` significa "sin tarifa" (BR-24)."""

    servicio_id: UUID
    tipo_vehiculo_id: UUID
    precio: Decimal | None

    @property
    def definida(self) -> bool:
        return self.precio is not None


@dataclass(frozen=True, slots=True)
class ParCatalogoDto:
    """Servicio + tipo + tarifa del par leidos en una sola transaccion (lectura para reservas)."""

    servicio: ServicioDto
    tipo: TipoVehiculoDto
    tarifa: TarifaParDto


@dataclass(frozen=True, slots=True)
class TarifaTipoDto:
    """Fila de la consulta de tarifas de un servicio: cada tipo con su precio o None ("sin tarifa")."""

    tipo: TipoVehiculoDto
    precio: Decimal | None
