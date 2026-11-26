"""SPEC-006: "Mis reservas" del cliente (historial y proximas). SPEC-004 reutiliza ambos casos de uso.

Un cliente solo ve las reservas de SU membresia en el lavadero del contexto (BR-01, P0-07): el filtro va en
SQL y ademas se verifica `lavadero_id` con `exigir_recurso`. Todo lo ajeno responde NoEncontrado.
"""
from __future__ import annotations

from collections.abc import Callable
from math import ceil
from uuid import UUID

from src.modules.catalogo.application import ConsultarCatalogo
from src.modules.configuracion.application import LecturaConfiguracionApi
from src.modules.identidad_acceso.application import Autorizacion
from src.modules.reservas.application.casos_uso import _dto
from src.modules.reservas.application.dto import ReservaDto, ReservaParaAvisoDto, VistaReservas
from src.modules.reservas.application.puertos import ReservasUoW
from src.modules.reservas.domain.errores import SolicitudInvalida
from src.modules.reservas.domain.estado import ESTADOS_ACTIVOS, EstadoReserva
from src.modules.reservas.domain.modelo import Reserva
from src.shared.clock import Clock
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoEncontrado
from src.shared.paginacion import Pagina

UowFactory = Callable[[], ReservasUoW]
TAMANO_PAGINA = 5  # DEC-053
_NO_DISPONIBLE = "(no disponible)"  # solo si faltara el catalogo; las FK lo impiden


class _Lectura:
    def __init__(
        self, uow: UowFactory, catalogo: ConsultarCatalogo, config: LecturaConfiguracionApi,
        autz: Autorizacion, reloj: Clock,
    ) -> None:
        self._uow, self._catalogo, self._config, self._autz, self._reloj = uow, catalogo, config, autz, reloj


class ListarMisReservas(_Lectura):
    """Pagina de reservas del cliente autenticado (AC-006-01..06, AC-006-10, AC-006-11).

    `vista`: PROXIMAS (confirmada o en atencion con `fin` posterior a ahora, inicio ascendente), HISTORIAL
    (todos los estados, inicio descendente; empate por id) o REALIZADAS (solo `finalizada`, inicio
    descendente). Paginacion en SQL: `pagina` base 0; una pagina fuera de rango devuelve la ultima; sin
    reservas devuelve una pagina vacia (total_items 0). Precio y duracion salen de lo guardado (DEC-034).

    Solo rol cliente (AC-006-09). Errores: NoAutorizado, SinPerfilEnLavadero, MembresiaDesactivada,
    SolicitudInvalida (`tamano` < 1).
    """

    def __call__(
        self, ctx: Contexto, vista: VistaReservas = VistaReservas.HISTORIAL, pagina: int = 0,
        tamano: int = TAMANO_PAGINA,
    ) -> Pagina[ReservaDto]:
        membresia_id = self._autz.exigir(ctx, Rol.CLIENTE)
        if tamano < 1:
            raise SolicitudInvalida("El tamano de pagina debe ser al menos 1")
        estados, fin_despues_de, orden = None, None, "desc"
        if vista is VistaReservas.PROXIMAS:
            estados, fin_despues_de, orden = ESTADOS_ACTIVOS, self._reloj.ahora(), "asc"
        elif vista is VistaReservas.REALIZADAS:
            estados = (EstadoReserva.FINALIZADA,)
        with self._uow() as uow:
            total = uow.repo.contar_por_cliente(
                ctx.lavadero_id, membresia_id, estados=estados, fin_despues_de=fin_despues_de
            )
            total_paginas = max(1, ceil(total / tamano))
            pagina = min(max(pagina, 0), total_paginas - 1)
            filas = (
                uow.repo.listar_por_cliente(
                    ctx.lavadero_id, membresia_id, estados=estados, fin_despues_de=fin_despues_de,
                    orden=orden, offset=pagina * tamano, limite=tamano,
                )
                if total
                else []
            )
        if not filas:
            return Pagina((), pagina, total_paginas, total)
        zona = self._config.consultar(ctx.lavadero_id).zona_horaria
        servicios = self._catalogo.servicios_por_ids(ctx.lavadero_id, {r.servicio_id for r in filas})
        tipos = self._catalogo.tipos_por_ids(ctx.lavadero_id, {r.tipo_vehiculo_id for r in filas})
        items = []
        for r in filas:
            self._autz.exigir_recurso(ctx, r.lavadero_id)
            s, t = servicios.get(r.servicio_id), tipos.get(r.tipo_vehiculo_id)
            items.append(_dto(r, s.nombre if s else _NO_DISPONIBLE, t.nombre if t else _NO_DISPONIBLE, zona))
        return Pagina(tuple(items), pagina, total_paginas, total)


class ObtenerMiReserva(_Lectura):
    """Detalle de una reserva propia (AC-006-07, AC-006-08, AC-006-11, DEC-055).

    Devuelve lo guardado en la reserva (precio y duracion, DEC-034) y el nombre del servicio y del tipo aunque
    esten desactivados; no expone `historial_estado`. Solo rol cliente (AC-006-09). Errores: NoEncontrado (no
    existe, es de otro cliente o de otro lavadero: no se revela cual), NoAutorizado, SinPerfilEnLavadero,
    MembresiaDesactivada.
    """

    def __call__(self, ctx: Contexto, reserva_id: UUID) -> ReservaDto:
        membresia_id = self._autz.exigir(ctx, Rol.CLIENTE)
        with self._uow() as uow:
            r: Reserva | None = uow.repo.obtener(ctx.lavadero_id, reserva_id)
        if r is None or r.cliente_membresia_id != membresia_id:
            raise NoEncontrado("Reserva no encontrada")
        self._autz.exigir_recurso(ctx, r.lavadero_id)
        zona = self._config.consultar(ctx.lavadero_id).zona_horaria
        servicio = self._catalogo.servicio(ctx.lavadero_id, r.servicio_id)
        tipo = self._catalogo.tipo_vehiculo(ctx.lavadero_id, r.tipo_vehiculo_id)
        return _dto(r, servicio.nombre, tipo.nombre, zona)


class ObtenerReservaParaAviso(_Lectura):
    """Lectura interna para `notificaciones` (SPEC-005): `(lavadero_id, reserva_id) -> dto | None`.

    Sin autorizacion de rol (la usan casos de uso que ya autorizaron o el job de avisos, que no es usuario).
    Filtra por `lavadero_id` en SQL: una reserva de otro lavadero o inexistente da None (DEC-085, P0-07).
    Fechas en la zona del lavadero y nombres actuales del servicio y del tipo (aunque esten desactivados).
    """

    def __call__(self, lavadero_id: UUID, reserva_id: UUID) -> ReservaParaAvisoDto | None:
        with self._uow() as uow:
            r: Reserva | None = uow.repo.obtener(lavadero_id, reserva_id)
        if r is None or r.lavadero_id != lavadero_id:
            return None
        zona = self._config.consultar(lavadero_id).zona_horaria
        servicio = self._catalogo.servicio(lavadero_id, r.servicio_id)
        tipo = self._catalogo.tipo_vehiculo(lavadero_id, r.tipo_vehiculo_id)
        return ReservaParaAvisoDto(_dto(r, servicio.nombre, tipo.nombre, zona), r.cliente_membresia_id)
