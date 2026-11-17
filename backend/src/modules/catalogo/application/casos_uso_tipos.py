"""Casos de uso de SPEC-011: tipos de vehiculo y tarifas (administrador)."""
from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from src.modules.catalogo.application.dto import (
    CrearTipoVehiculoCmd,
    DefinirTarifaCmd,
    EditarTipoVehiculoCmd,
    TarifaDto,
    TarifaTipoDto,
    TipoVehiculoDto,
)
from src.modules.catalogo.application.puertos import CatalogoUoW
from src.modules.catalogo.domain.modelo import (
    Servicio,
    TipoVehiculo,
    normalizar_nombre_tipo,
    validar_precio,
)
from src.modules.identidad_acceso.application import Autorizacion
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoEncontrado
from src.shared.paginacion import Pagina, paginar

UowFactory = Callable[[], CatalogoUoW]


def dto_tipo(t: TipoVehiculo) -> TipoVehiculoDto:
    return TipoVehiculoDto(t.id, t.lavadero_id, t.nombre, t.activo)


def cargar_tipo(uow: CatalogoUoW, ctx: Contexto, tipo_id: UUID, bloquear: bool = False) -> TipoVehiculo:
    t = uow.tipos.obtener(ctx.lavadero_id, tipo_id, bloquear)
    if t is None:  # inexistente o de otro lavadero (P0-07)
        raise NoEncontrado("Tipo de vehiculo no encontrado")
    Autorizacion.exigir_recurso(ctx, t.lavadero_id)
    return t


def _cargar_servicio(uow: CatalogoUoW, ctx: Contexto, servicio_id: UUID) -> Servicio:
    s = uow.servicios.obtener(ctx.lavadero_id, servicio_id)
    if s is None:
        raise NoEncontrado("Servicio no encontrado")
    Autorizacion.exigir_recurso(ctx, s.lavadero_id)
    return s


class CrearTipoVehiculo:
    """HU-A03: crea un tipo ACTIVO (nombre normalizado, 1..120; repetidos permitidos, DEC-025/030).
    Errores: TipoVehiculoInvalido, ErrorGuardado, SinPerfilEnLavadero/MembresiaDesactivada/NoAutorizado."""

    def __init__(self, uow: UowFactory, autz: Autorizacion) -> None:
        self._uow, self._autz = uow, autz

    def __call__(self, cmd: CrearTipoVehiculoCmd, ctx: Contexto) -> TipoVehiculoDto:
        self._autz.exigir(ctx, Rol.ADMINISTRADOR)
        nombre = normalizar_nombre_tipo(cmd.nombre)
        with self._uow() as uow:
            t = uow.tipos.crear(ctx.lavadero_id, nombre)
            uow.commit()
        return dto_tipo(t)


class EditarTipoVehiculo:
    """HU-A03: reemplaza el nombre; no toca `activo` ni reservas ya hechas. Errores: NoEncontrado
    (inexistente u otro lavadero), TipoVehiculoInvalido (no guarda), ErrorGuardado, autorizacion."""

    def __init__(self, uow: UowFactory, autz: Autorizacion) -> None:
        self._uow, self._autz = uow, autz

    def __call__(self, cmd: EditarTipoVehiculoCmd, ctx: Contexto) -> TipoVehiculoDto:
        self._autz.exigir(ctx, Rol.ADMINISTRADOR)
        nombre = normalizar_nombre_tipo(cmd.nombre)
        with self._uow() as uow:
            cargar_tipo(uow, ctx, cmd.tipo_id, bloquear=True)
            t = uow.tipos.actualizar_nombre(ctx.lavadero_id, cmd.tipo_id, nombre)
            uow.commit()
        return dto_tipo(t)


class _CambiarActivoTipo:
    activo: bool

    def __init__(self, uow: UowFactory, autz: Autorizacion) -> None:
        self._uow, self._autz = uow, autz

    def __call__(self, tipo_id: UUID, ctx: Contexto) -> TipoVehiculoDto:
        self._autz.exigir(ctx, Rol.ADMINISTRADOR)
        with self._uow() as uow:
            t = cargar_tipo(uow, ctx, tipo_id, bloquear=True)
            if t.activo != self.activo:  # idempotente
                t = uow.tipos.establecer_activo(ctx.lavadero_id, tipo_id, self.activo)
                uow.commit()
        return dto_tipo(t)


class DesactivarTipoVehiculo(_CambiarActivoTipo):
    """AC-011-01/07: deja de ofrecerse para nuevas reservas SIN consultar ni tocar las existentes
    (DEC-016; catalogo no lee `reserva`). Las tarifas se conservan. Idempotente y reversible.
    Errores: NoEncontrado, ErrorGuardado, autorizacion."""

    activo = False


class ActivarTipoVehiculo(_CambiarActivoTipo):
    """AC-011-07: vuelve a ofrecer el tipo (el par solo se ofrece si tiene tarifa y el servicio esta
    activo). Idempotente. Errores: NoEncontrado, ErrorGuardado, autorizacion."""

    activo = True


class VerTipoVehiculo:
    """Detalle para el administrador (activo o no). Errores: NoEncontrado, autorizacion."""

    def __init__(self, uow: UowFactory, autz: Autorizacion) -> None:
        self._uow, self._autz = uow, autz

    def __call__(self, tipo_id: UUID, ctx: Contexto) -> TipoVehiculoDto:
        self._autz.exigir(ctx, Rol.ADMINISTRADOR)
        with self._uow() as uow:
            return dto_tipo(cargar_tipo(uow, ctx, tipo_id))


class ListarTiposVehiculo:
    """Tipos del lavadero del ctx, activos e inactivos, paginados (BR-21, pagina base 0)."""

    def __init__(self, uow: UowFactory, autz: Autorizacion) -> None:
        self._uow, self._autz = uow, autz

    def __call__(self, ctx: Contexto, pagina: int = 0, tamano: int = 10) -> Pagina[TipoVehiculoDto]:
        self._autz.exigir(ctx, Rol.ADMINISTRADOR)
        with self._uow() as uow:
            tipos = uow.tipos.listar(ctx.lavadero_id)
        return paginar([dto_tipo(t) for t in tipos], pagina, tamano)


class DefinirTarifa:
    """HU-A04: crea o reemplaza el precio del par servicio + tipo (upsert atomico; DEC-027). Permitido
    con servicio o tipo inactivo (DEC-028); no toca reservas ya hechas. Precio: `validar_precio`.
    Errores: PrecioInvalido, NoEncontrado (servicio o tipo inexistente o de otro lavadero; no cambia
    nada), ErrorGuardado, autorizacion."""

    def __init__(self, uow: UowFactory, autz: Autorizacion) -> None:
        self._uow, self._autz = uow, autz

    def __call__(self, cmd: DefinirTarifaCmd, ctx: Contexto) -> TarifaDto:
        self._autz.exigir(ctx, Rol.ADMINISTRADOR)
        precio = validar_precio(cmd.precio)
        with self._uow() as uow:
            _cargar_servicio(uow, ctx, cmd.servicio_id)
            cargar_tipo(uow, ctx, cmd.tipo_vehiculo_id)
            t = uow.tarifas.guardar(ctx.lavadero_id, cmd.servicio_id, cmd.tipo_vehiculo_id, precio)
            uow.commit()
        return TarifaDto(t.servicio_id, t.tipo_vehiculo_id, t.precio)


class ConsultarTarifasServicio:
    """AC-011-09: tarifas de un servicio para el administrador; una fila por tipo del lavadero (activo
    o no) con su precio o None ("sin tarifa"). Paginada. Errores: NoEncontrado, autorizacion."""

    def __init__(self, uow: UowFactory, autz: Autorizacion) -> None:
        self._uow, self._autz = uow, autz

    def __call__(
        self, servicio_id: UUID, ctx: Contexto, pagina: int = 0, tamano: int = 10
    ) -> Pagina[TarifaTipoDto]:
        self._autz.exigir(ctx, Rol.ADMINISTRADOR)
        with self._uow() as uow:
            _cargar_servicio(uow, ctx, servicio_id)
            tipos = uow.tipos.listar(ctx.lavadero_id)
            tarifas = uow.tarifas.listar_por_servicio(ctx.lavadero_id, servicio_id)
        precios = {t.tipo_vehiculo_id: t.precio for t in tarifas}
        filas = [TarifaTipoDto(dto_tipo(t), precios.get(t.id)) for t in tipos]
        return paginar(filas, pagina, tamano)
