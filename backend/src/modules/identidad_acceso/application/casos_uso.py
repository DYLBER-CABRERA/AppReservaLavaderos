"""Casos de uso de SPEC-015. API publica del modulo (junto con dto/puertos)."""
from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from src.modules.identidad_acceso.application.dto import (
    DesactivarEmpleadoCmd,
    EmpleadoDto,
    EstadoInicio,
    IniciarBotCmd,
    PerfilDto,
    RegistrarClienteCmd,
    ResultadoInicio,
    ResultadoVinculacion,
    VincularEmpleadoCmd,
)
from src.modules.identidad_acceso.application.puertos import IdentidadUoW
from src.modules.identidad_acceso.domain.modelo import (
    AccionVinculacion,
    EnlaceInvalido,
    MembresiaDesactivada,
    SinPerfilEnLavadero,
    Usuario,
    decidir_vinculacion,
    normalizar_nombre,
    parsear_lavadero_id,
    parsear_telegram_id,
)
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado, NoEncontrado
from src.shared.paginacion import Pagina, paginar

UowFactory = Callable[[], IdentidadUoW]


def _exigir_lavadero(uow: IdentidadUoW, lavadero_id: UUID) -> None:
    if not uow.lavaderos.existe(lavadero_id):
        raise EnlaceInvalido("El lavadero del enlace no existe")


class IniciarBot:
    """`/start <lavadero_id>` (BR-19). No crea nada: indica si hay que pedir el nombre.

    Errores: EnlaceInvalido (AC-015-02), MembresiaDesactivada.
    """

    def __init__(self, uow: UowFactory) -> None:
        self._uow = uow

    def __call__(self, cmd: IniciarBotCmd) -> ResultadoInicio:
        if cmd.payload is None:
            # P15-07: /start sin payload con exactamente una membresia activa -> RECONOCIDO.
            with self._uow() as uow:
                usuario = uow.usuarios.por_telegram_id(cmd.telegram_id)
                activas = uow.membresias.listar_activas(usuario.id) if usuario else []
                if usuario is not None and len(activas) == 1:
                    m = activas[0]
                    return ResultadoInicio(
                        EstadoInicio.RECONOCIDO, m.lavadero_id, usuario.id, usuario.nombre, m.rol
                    )
        lavadero_id = parsear_lavadero_id(cmd.payload)
        with self._uow() as uow:
            _exigir_lavadero(uow, lavadero_id)
            usuario = uow.usuarios.por_telegram_id(cmd.telegram_id)
            mem = uow.membresias.obtener(usuario.id, lavadero_id) if usuario else None
            if usuario is None or mem is None:
                return ResultadoInicio(EstadoInicio.REQUIERE_NOMBRE, lavadero_id)
            if not mem.activo:
                raise MembresiaDesactivada(lavadero_id)
            return ResultadoInicio(EstadoInicio.RECONOCIDO, lavadero_id, usuario.id, usuario.nombre, mem.rol)


class RegistrarCliente:
    """Registra al cliente en el lavadero con su nombre (AC-015-01). Idempotente (AC-015-03).

    Si ya tiene membresia (cualquier rol) no se duplica ni se cambia el rol (DEC-018).
    Errores: EnlaceInvalido (lavadero inexistente), ValidacionError (nombre),
    MembresiaDesactivada.
    """

    def __init__(self, uow: UowFactory) -> None:
        self._uow = uow

    def __call__(self, cmd: RegistrarClienteCmd) -> PerfilDto:
        nombre = normalizar_nombre(cmd.nombre)
        with self._uow() as uow:
            _exigir_lavadero(uow, cmd.lavadero_id)
            usuario = uow.usuarios.obtener_o_crear(cmd.telegram_id, nombre)
            mem, creada = uow.membresias.obtener_o_crear(usuario.id, cmd.lavadero_id, Rol.CLIENTE)
            if not mem.activo:
                raise MembresiaDesactivada(cmd.lavadero_id)
            uow.commit()
            return PerfilDto(
                usuario.id, cmd.lavadero_id, usuario.telegram_id, usuario.nombre, mem.rol, creada
            )


class ResolverContexto:
    """Construye el Contexto (usuario, lavadero, rol) desde el telegram_id; lo usa el borde de Telegram.

    Errores: SinPerfilEnLavadero (AC-015-04) o MembresiaDesactivada, con lavadero_id para indicar el enlace.
    """

    def __init__(self, uow: UowFactory) -> None:
        self._uow = uow

    def __call__(self, telegram_id: int, lavadero_id: UUID) -> Contexto:
        with self._uow() as uow:
            usuario = uow.usuarios.por_telegram_id(telegram_id)
            mem = uow.membresias.obtener(usuario.id, lavadero_id) if usuario else None
            if usuario is None or mem is None:
                raise SinPerfilEnLavadero(lavadero_id)
            if not mem.activo:
                raise MembresiaDesactivada(lavadero_id)
            return Contexto(usuario.id, lavadero_id, mem.rol)


class ObtenerMiId:
    """`/miid`: devuelve el ID de Telegram del solicitante; no requiere perfil (BR-19)."""

    def __call__(self, telegram_id: int) -> int:
        return telegram_id


class Autorizacion:
    """Servicio reutilizable por los demas modulos (BR-06, ADR-004). Verifica contra la BD, no confia en ctx.

    exigir(ctx, *roles): membresia activa en ctx.lavadero_id con rol igual a ctx.rol y dentro de `roles`
    (si `roles` esta vacio basta cualquier rol activo).
    Lanza SinPerfilEnLavadero / MembresiaDesactivada / NoAutorizado.
    exigir_recurso(ctx, lavadero_id_recurso): P0-07, NoEncontrado si el recurso es de otro lavadero.
    """

    def __init__(self, uow: UowFactory) -> None:
        self._uow = uow

    def exigir(self, ctx: Contexto, *roles: Rol | str) -> UUID:
        """Devuelve el id de la membresia del actor (lo necesita `reservas` para `cliente_membresia_id`)."""
        permitidos = {Rol(r) for r in roles}
        with self._uow() as uow:
            mem = uow.membresias.obtener(ctx.usuario_id, ctx.lavadero_id)
        if mem is not None and not mem.activo:
            raise MembresiaDesactivada(ctx.lavadero_id)
        if mem is None or mem.rol != ctx.rol:
            raise SinPerfilEnLavadero(ctx.lavadero_id)
        if permitidos and mem.rol not in permitidos:
            raise NoAutorizado("Tu rol no permite esta operacion")
        return mem.id

    @staticmethod
    def exigir_recurso(ctx: Contexto, lavadero_id_recurso: UUID | None) -> None:
        if lavadero_id_recurso != ctx.lavadero_id:
            raise NoEncontrado("Recurso no encontrado")


class LecturaIdentidad:
    """Lecturas internas para otros modulos (como `ConsultarCatalogo`); sin autorizacion propia: quien la usa
    ya autorizo al actor y pasa SU lavadero."""

    def __init__(self, uow: UowFactory) -> None:
        self._uow = uow

    def nombres_por_membresias(self, lavadero_id: UUID, membresia_ids: set[UUID]) -> dict[UUID, str]:
        """Nombre (de Telegram) de cada membresia del lavadero, por lote. Las de otro lavadero no salen."""
        with self._uow() as uow:
            return uow.membresias.nombres_por_ids(lavadero_id, membresia_ids)

    def telegram_id_de_membresia(self, lavadero_id: UUID, membresia_id: UUID) -> int | None:
        """Destinatario de los avisos de SPEC-005 (el cliente dueno de la reserva, DEC-084). None si la
        membresia no es de ese lavadero o no existe."""
        with self._uow() as uow:
            return uow.membresias.telegram_id_de(lavadero_id, membresia_id)


def _dto(u: Usuario, lavadero_id: UUID, activo: bool) -> EmpleadoDto:
    return EmpleadoDto(u.id, lavadero_id, u.telegram_id, u.nombre, activo)


class VincularEmpleado:
    """El administrador vincula un empleado por su ID de Telegram (RF-013-01, BR-04, BR-19, DEC-018).

    Cliente del lavadero -> cambia el rol en la misma membresia (historial intacto, AC-013-01).
    Empleado desactivado -> se reactiva. Sin perfil -> se crea usuario (nombre opcional, P13-01) y membresia.
    Errores: NoAutorizado/SinPerfilEnLavadero/MembresiaDesactivada (quien llama no es admin activo),
    ValidacionError (ID o nombre), EmpleadoYaVinculado (AC-013-03),
    VinculacionNoPermitida (administrador o cliente desactivado).
    """

    def __init__(self, uow: UowFactory, autz: Autorizacion) -> None:
        self._uow = uow
        self._autz = autz

    def __call__(self, cmd: VincularEmpleadoCmd, ctx: Contexto) -> ResultadoVinculacion:
        self._autz.exigir(ctx, Rol.ADMINISTRADOR)
        telegram_id = parsear_telegram_id(cmd.telegram_id)
        nombre = normalizar_nombre(cmd.nombre) if cmd.nombre is not None else f"Empleado {telegram_id}"
        with self._uow() as uow:
            usuario = uow.usuarios.obtener_o_crear(telegram_id, nombre)
            mem, creada = uow.membresias.obtener_o_crear(usuario.id, ctx.lavadero_id, Rol.EMPLEADO)
            if creada:
                accion = AccionVinculacion.CREAR
            else:
                actual = uow.membresias.obtener_bloqueada(usuario.id, ctx.lavadero_id)
                accion = decidir_vinculacion(actual)
                mem = uow.membresias.actualizar(usuario.id, ctx.lavadero_id, Rol.EMPLEADO, True)
            uow.commit()
            return ResultadoVinculacion(_dto(usuario, ctx.lavadero_id, mem.activo), accion.value)


class DesactivarEmpleado:
    """Desactiva al empleado; pierde el acceso en su siguiente peticion (AC-013-02: Autorizacion lee la BD).

    Idempotente si ya esta desactivado. Errores: no admin; NoEncontrado (no es empleado de este
    lavadero, P0-07).
    """

    def __init__(self, uow: UowFactory, autz: Autorizacion) -> None:
        self._uow = uow
        self._autz = autz

    def __call__(self, cmd: DesactivarEmpleadoCmd, ctx: Contexto) -> EmpleadoDto:
        self._autz.exigir(ctx, Rol.ADMINISTRADOR)
        with self._uow() as uow:
            mem = uow.membresias.obtener_bloqueada(cmd.usuario_id, ctx.lavadero_id)
            if mem is None or mem.rol is not Rol.EMPLEADO:
                raise NoEncontrado("Empleado no encontrado")
            mem = uow.membresias.actualizar(cmd.usuario_id, ctx.lavadero_id, Rol.EMPLEADO, False)
            filas = uow.membresias.listar_por_rol(ctx.lavadero_id, Rol.EMPLEADO)
            usuario = next(u for m, u in filas if m.id == mem.id)
            uow.commit()
            return _dto(usuario, ctx.lavadero_id, mem.activo)


class ListarEmpleados:
    """Empleados (activos e inactivos) del lavadero del ctx, paginados (BR-21). Pagina base 0.

    Errores: quien llama no es administrador activo.
    """

    def __init__(self, uow: UowFactory, autz: Autorizacion) -> None:
        self._uow = uow
        self._autz = autz

    def __call__(self, ctx: Contexto, pagina: int = 0, tamano: int = 10) -> Pagina[EmpleadoDto]:
        self._autz.exigir(ctx, Rol.ADMINISTRADOR)
        with self._uow() as uow:
            filas = uow.membresias.listar_por_rol(ctx.lavadero_id, Rol.EMPLEADO)
        return paginar([_dto(u, ctx.lavadero_id, m.activo) for m, u in filas], pagina, tamano)
