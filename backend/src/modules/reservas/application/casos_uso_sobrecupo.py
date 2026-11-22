"""SPEC-012: consulta de sobrecupo tras reducir los puestos (BR-23, DEC-044). `reservas` es el dueno
de la tabla `reserva`; `configuracion` no la lee, asi que la interfaz orquesta `ConfigurarPuestos` y este caso
de uso."""
from __future__ import annotations

from collections.abc import Callable
from zoneinfo import ZoneInfo

from src.modules.configuracion.application import LecturaConfiguracionApi, validar_puestos
from src.modules.identidad_acceso.application import Autorizacion
from src.modules.reservas.application.dto import FranjaSobrecupoDto, SobrecupoDto
from src.modules.reservas.application.puertos import ReservasUoW
from src.modules.reservas.domain.franjas import franjas_en_sobrecupo
from src.shared.clock import Clock
from src.shared.contexto import Contexto, Rol

UowFactory = Callable[[], ReservasUoW]


class ConsultarSobrecupo:
    """Franjas de 30 min futuras con mas reservas activas que `puestos_nuevos` (activas > puestos; igual NO es
    sobrecupo; canceladas, finalizadas y franjas pasadas no cuentan; AC-012-03, AC-012-06). Solo lectura: no
    cancela ni modifica reservas (BR-23). Solo cuenta reservas del lavadero del contexto (AC-012-08).

    Solo administrador (AC-012-07). Errores: PuestosInvalidos (fuera de 1 a 50),
    NoAutorizado/SinPerfilEnLavadero/MembresiaDesactivada, NoEncontrado (lavadero inexistente).
    """

    def __init__(
        self, uow: UowFactory, config: LecturaConfiguracionApi, autz: Autorizacion, reloj: Clock
    ) -> None:
        self._uow, self._config, self._autz, self._reloj = uow, config, autz, reloj

    def __call__(self, ctx: Contexto, puestos_nuevos: int | str | None) -> SobrecupoDto:
        self._autz.exigir(ctx, Rol.ADMINISTRADOR)
        puestos = validar_puestos(puestos_nuevos)
        ahora = self._reloj.ahora()
        zona = self._config.consultar(ctx.lavadero_id).zona_horaria
        with self._uow() as uow:
            ocupaciones = uow.repo.ocupaciones_futuras(ctx.lavadero_id, ahora)
        z = ZoneInfo(zona)
        franjas = tuple(
            FranjaSobrecupoDto(f.inicio.astimezone(z), f.activas)
            for f in franjas_en_sobrecupo(ocupaciones, puestos, ahora)
        )
        return SobrecupoDto(puestos, zona, franjas)
