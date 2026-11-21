"""API publica de catalogo."""
from dataclasses import dataclass

from src.modules.catalogo.application.casos_uso import (
    ActivarServicio,
    ConsultarCatalogo,
    CrearServicio,
    DesactivarServicio,
    EditarServicio,
    ListarServicios,
    VerServicio,
)
from src.modules.catalogo.application.casos_uso_tipos import (
    ActivarTipoVehiculo,
    ConsultarTarifasServicio,
    CrearTipoVehiculo,
    DefinirTarifa,
    DesactivarTipoVehiculo,
    EditarTipoVehiculo,
    ListarTiposVehiculo,
    VerTipoVehiculo,
)
from src.modules.catalogo.application.dto import (
    CrearServicioCmd,
    CrearTipoVehiculoCmd,
    DefinirTarifaCmd,
    EditarServicioCmd,
    EditarTipoVehiculoCmd,
    ParCatalogoDto,
    ServicioDto,
    TarifaDto,
    TarifaParDto,
    TarifaTipoDto,
    TipoVehiculoDto,
)
from src.modules.catalogo.domain.modelo import (  # P10-08: el borde valida cada paso con las mismas reglas
    normalizar_descripcion,
    normalizar_nombre,
    normalizar_nombre_tipo,
    validar_duracion,
    validar_precio,
)


@dataclass(frozen=True)
class CatalogoApi:
    lectura: ConsultarCatalogo
    crear_servicio: CrearServicio
    editar_servicio: EditarServicio
    desactivar_servicio: DesactivarServicio
    activar_servicio: ActivarServicio
    ver_servicio: VerServicio
    listar_servicios: ListarServicios
    crear_tipo: CrearTipoVehiculo
    editar_tipo: EditarTipoVehiculo
    desactivar_tipo: DesactivarTipoVehiculo
    activar_tipo: ActivarTipoVehiculo
    ver_tipo: VerTipoVehiculo
    listar_tipos: ListarTiposVehiculo
    definir_tarifa: DefinirTarifa
    consultar_tarifas_servicio: ConsultarTarifasServicio


__all__ = [
    "ActivarServicio", "ActivarTipoVehiculo", "CatalogoApi", "ConsultarCatalogo", "ConsultarTarifasServicio",
    "CrearServicio", "CrearServicioCmd", "CrearTipoVehiculo", "CrearTipoVehiculoCmd", "DefinirTarifa",
    "DefinirTarifaCmd", "DesactivarServicio", "DesactivarTipoVehiculo", "EditarServicio",
    "EditarServicioCmd", "EditarTipoVehiculo", "EditarTipoVehiculoCmd", "ListarServicios",
    "ListarTiposVehiculo", "ParCatalogoDto", "ServicioDto", "TarifaDto", "TarifaParDto", "TarifaTipoDto",
    "TipoVehiculoDto",
    "VerServicio", "VerTipoVehiculo", "normalizar_descripcion", "normalizar_nombre",
    "normalizar_nombre_tipo", "validar_duracion", "validar_precio",
]
