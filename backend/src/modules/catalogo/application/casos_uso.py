"""Casos de uso de SPEC-010 y API de lectura del catalogo. API publica del modulo."""
from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from src.modules.catalogo.application.casos_uso_tipos import dto_tipo
from src.modules.catalogo.application.dto import (
    CrearServicioCmd,
    EditarServicioCmd,
    ParCatalogoDto,
    ServicioDto,
    TarifaParDto,
    TipoVehiculoDto,
)
from src.modules.catalogo.application.puertos import CatalogoUoW
from src.modules.catalogo.domain.modelo import (
    Servicio,
    normalizar_descripcion,
    normalizar_nombre,
    validar_duracion,
)
from src.modules.identidad_acceso.application import Autorizacion
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoEncontrado
from src.shared.paginacion import Pagina, paginar

UowFactory = Callable[[], CatalogoUoW]


def _dto(s: Servicio) -> ServicioDto:
    return ServicioDto(s.id, s.lavadero_id, s.nombre, s.descripcion, s.duracion_min, s.activo)


def _cargar(uow: CatalogoUoW, ctx: Contexto, servicio_id: UUID, bloquear: bool = False) -> Servicio:
    s = uow.servicios.obtener(ctx.lavadero_id, servicio_id, bloquear)
    if s is None:  # inexistente o de otro lavadero (P0-07)
        raise NoEncontrado("Servicio no encontrado")
    Autorizacion.exigir_recurso(ctx, s.lavadero_id)
    return s


# ---------------------------------------------------------------- lectura para otros modulos

class ConsultarCatalogo:
    """API interna para reservas (SPEC-002/003/004/008), consultas (SPEC-001/006/014) y tarifas
    (SPEC-011). Sin autorizacion de rol: la invocan casos de uso que ya autorizaron.
    Siempre filtra por `lavadero_id`; nadie mas lee la tabla `servicio`."""

    def __init__(self, uow: UowFactory) -> None:
        self._uow = uow

    def servicios_activos(self, lavadero_id: UUID) -> list[ServicioDto]:
        """Servicios ofrecidos para NUEVAS reservas (DEC-016), ordenados por nombre."""
        with self._uow() as uow:
            return [_dto(s) for s in uow.servicios.listar(lavadero_id, solo_activos=True)]

    def servicio(self, lavadero_id: UUID, servicio_id: UUID) -> ServicioDto:
        """Por id, activo o no (las reservas existentes de un servicio desactivado siguen mostrandose).
        Quien reserva debe comprobar `.activo`. Errores: NoEncontrado (inexistente o de otro lavadero)."""
        with self._uow() as uow:
            s = uow.servicios.obtener(lavadero_id, servicio_id)
        if s is None:
            raise NoEncontrado("Servicio no encontrado")
        return _dto(s)

    def servicios_por_ids(self, lavadero_id: UUID, ids: set[UUID]) -> dict[UUID, ServicioDto]:
        """Para armar historiales/agendas sin N consultas; los ids ajenos o inexistentes se omiten."""
        if not ids:
            return {}
        with self._uow() as uow:
            return {s.id: _dto(s) for s in uow.servicios.listar(lavadero_id) if s.id in ids}

    def tipo_vehiculo(self, lavadero_id: UUID, tipo_id: UUID) -> TipoVehiculoDto:
        """Por id, activo o no (reservas existentes de un tipo desactivado siguen mostrandose). Quien
        reserva debe comprobar `.activo`. Errores: NoEncontrado (inexistente o de otro lavadero)."""
        with self._uow() as uow:
            t = uow.tipos.obtener(lavadero_id, tipo_id)
        if t is None:
            raise NoEncontrado("Tipo de vehiculo no encontrado")
        return dto_tipo(t)

    def tipos_por_ids(self, lavadero_id: UUID, ids: set[UUID]) -> dict[UUID, TipoVehiculoDto]:
        """Para armar historiales/agendas sin N consultas (SPEC-006); incluye tipos inactivos; los ids ajenos
        o inexistentes se omiten (P0-07)."""
        if not ids:
            return {}
        with self._uow() as uow:
            return {t.id: dto_tipo(t) for t in uow.tipos.listar(lavadero_id) if t.id in ids}

    def tipos_activos(self, lavadero_id: UUID) -> list[TipoVehiculoDto]:
        """Tipos ofrecidos para NUEVAS reservas (DEC-016), ordenados por nombre."""
        with self._uow() as uow:
            return [dto_tipo(t) for t in uow.tipos.listar(lavadero_id, solo_activos=True)]

    def par(self, lavadero_id: UUID, servicio_id: UUID, tipo_id: UUID) -> ParCatalogoDto:
        """Servicio, tipo y tarifa del par con UNA sola conexion (menos viajes que tres lecturas sueltas).
        Mismas garantias que `servicio`, `tipo_vehiculo` y `tarifa` (el llamador comprueba `.activo` y
        `.definida`). Errores: NoEncontrado (servicio o tipo inexistente o de otro lavadero)."""
        with self._uow() as uow:
            s = uow.servicios.obtener(lavadero_id, servicio_id)
            t = uow.tipos.obtener(lavadero_id, tipo_id)
            if s is None:
                raise NoEncontrado("Servicio no encontrado")
            if t is None:
                raise NoEncontrado("Tipo de vehiculo no encontrado")
            tarifa = uow.tarifas.obtener(lavadero_id, servicio_id, tipo_id)
        precio = None if tarifa is None else tarifa.precio
        return ParCatalogoDto(_dto(s), dto_tipo(t), TarifaParDto(servicio_id, tipo_id, precio))

    def tarifa(self, lavadero_id: UUID, servicio_id: UUID, tipo_id: UUID) -> TarifaParDto:
        """Tarifa del par; `precio is None` (`.definida` False) = "sin tarifa" y el par no se reserva
        (BR-24). La devuelve AUNQUE servicio o tipo esten inactivos (DEC-028): el llamador DEBE comprobar
        `servicio(...).activo` y `tipo_vehiculo(...).activo`; el par solo se ofrece si ambos estan
        activos. Solo lee tarifas del `lavadero_id` dado."""
        with self._uow() as uow:
            t = uow.tarifas.obtener(lavadero_id, servicio_id, tipo_id)
        return TarifaParDto(servicio_id, tipo_id, None if t is None else t.precio)


# ---------------------------------------------------------------- casos de uso del administrador

class CrearServicio:
    """HU-A02: crea un servicio ACTIVO. Errores: ServicioInvalido (nombre, descripcion, duracion <= 0),
    ErrorGuardado, SinPerfilEnLavadero/MembresiaDesactivada/NoAutorizado (no es administrador)."""

    def __init__(self, uow: UowFactory, autz: Autorizacion) -> None:
        self._uow, self._autz = uow, autz

    def __call__(self, cmd: CrearServicioCmd, ctx: Contexto) -> ServicioDto:
        self._autz.exigir(ctx, Rol.ADMINISTRADOR)
        nombre = normalizar_nombre(cmd.nombre)
        desc = normalizar_descripcion(cmd.descripcion)
        dur = validar_duracion(cmd.duracion_min)
        with self._uow() as uow:
            s = uow.servicios.crear(ctx.lavadero_id, nombre, desc, dur)
            uow.commit()
        return _dto(s)


class EditarServicio:
    """HU-A02: edita nombre, descripcion y duracion (no cambia `activo`; las reservas existentes
    conservan su propia duracion/precio). Errores: NoEncontrado (otro lavadero), ServicioInvalido,
    ErrorGuardado, errores de autorizacion."""

    def __init__(self, uow: UowFactory, autz: Autorizacion) -> None:
        self._uow, self._autz = uow, autz

    def __call__(self, cmd: EditarServicioCmd, ctx: Contexto) -> ServicioDto:
        self._autz.exigir(ctx, Rol.ADMINISTRADOR)
        nombre = normalizar_nombre(cmd.nombre)
        desc = normalizar_descripcion(cmd.descripcion)
        dur = validar_duracion(cmd.duracion_min)
        with self._uow() as uow:
            _cargar(uow, ctx, cmd.servicio_id, bloquear=True)
            s = uow.servicios.actualizar(ctx.lavadero_id, cmd.servicio_id, nombre, desc, dur)
            uow.commit()
        return _dto(s)


class _CambiarActivo:
    activo: bool

    def __init__(self, uow: UowFactory, autz: Autorizacion) -> None:
        self._uow, self._autz = uow, autz

    def __call__(self, servicio_id: UUID, ctx: Contexto) -> ServicioDto:
        self._autz.exigir(ctx, Rol.ADMINISTRADOR)
        with self._uow() as uow:
            s = _cargar(uow, ctx, servicio_id, bloquear=True)
            if s.activo != self.activo:  # idempotente
                s = uow.servicios.establecer_activo(ctx.lavadero_id, servicio_id, self.activo)
                uow.commit()
        return _dto(s)


class DesactivarServicio(_CambiarActivo):
    """AC-010-01: deja de ofrecerse para nuevas reservas SIN tocar las existentes (DEC-016; catalogo
    no lee ni escribe `reserva`). Idempotente. Errores: NoEncontrado, ErrorGuardado, autorizacion."""

    activo = False


class ActivarServicio(_CambiarActivo):
    """Vuelve a ofrecer el servicio. Idempotente. Errores: NoEncontrado, ErrorGuardado, autorizacion."""

    activo = True


class VerServicio:
    """Detalle para el administrador (activo o no). Errores: NoEncontrado, autorizacion."""

    def __init__(self, uow: UowFactory, autz: Autorizacion) -> None:
        self._uow, self._autz = uow, autz

    def __call__(self, servicio_id: UUID, ctx: Contexto) -> ServicioDto:
        self._autz.exigir(ctx, Rol.ADMINISTRADOR)
        with self._uow() as uow:
            return _dto(_cargar(uow, ctx, servicio_id))


class ListarServicios:
    """Servicios del lavadero del ctx, activos e inactivos, paginados (BR-21, pagina base 0).
    Errores: autorizacion."""

    def __init__(self, uow: UowFactory, autz: Autorizacion) -> None:
        self._uow, self._autz = uow, autz

    def __call__(self, ctx: Contexto, pagina: int = 0, tamano: int = 10) -> Pagina[ServicioDto]:
        self._autz.exigir(ctx, Rol.ADMINISTRADOR)
        with self._uow() as uow:
            servicios = uow.servicios.listar(ctx.lavadero_id)
        return paginar([_dto(s) for s in servicios], pagina, tamano)
