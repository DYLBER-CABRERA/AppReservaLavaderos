"""Casos de uso de SPEC-015. API publica del modulo (junto con dto/puertos)."""
from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from src.modules.identidad_acceso.application.dto import (
    EstadoInicio,
    IniciarBotCmd,
    PerfilDto,
    RegistrarClienteCmd,
    ResultadoInicio,
)
from src.modules.identidad_acceso.application.puertos import IdentidadUoW
from src.modules.identidad_acceso.domain.modelo import (
    EnlaceInvalido,
    MembresiaDesactivada,
    SinPerfilEnLavadero,
    normalizar_nombre,
    parsear_lavadero_id,
)
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado, NoEncontrado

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

    def exigir(self, ctx: Contexto, *roles: Rol | str) -> None:
        permitidos = {Rol(r) for r in roles}
        with self._uow() as uow:
            mem = uow.membresias.obtener(ctx.usuario_id, ctx.lavadero_id)
        if mem is not None and not mem.activo:
            raise MembresiaDesactivada(ctx.lavadero_id)
        if mem is None or mem.rol != ctx.rol:
            raise SinPerfilEnLavadero(ctx.lavadero_id)
        if permitidos and mem.rol not in permitidos:
            raise NoAutorizado("Tu rol no permite esta operacion")

    @staticmethod
    def exigir_recurso(ctx: Contexto, lavadero_id_recurso: UUID | None) -> None:
        if lavadero_id_recurso != ctx.lavadero_id:
            raise NoEncontrado("Recurso no encontrado")
