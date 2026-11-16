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
from src.modules.catalogo.application.dto import CrearServicioCmd, EditarServicioCmd, ServicioDto
from src.modules.catalogo.domain.modelo import (  # P10-08: el borde valida cada paso con las mismas reglas
    normalizar_descripcion,
    normalizar_nombre,
    validar_duracion,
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


__all__ = [
    "ActivarServicio", "CatalogoApi", "ConsultarCatalogo", "CrearServicio", "CrearServicioCmd",
    "DesactivarServicio", "EditarServicio", "EditarServicioCmd", "ListarServicios", "ServicioDto",
    "VerServicio", "normalizar_descripcion", "normalizar_nombre", "validar_duracion",
]
