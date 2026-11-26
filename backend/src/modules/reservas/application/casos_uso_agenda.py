"""SPEC-007: agenda y atencion del servicio (HU-E01, HU-E02, HU-E03).

La agenda y el detalle los ven el empleado y el administrador (solo lectura, DEC-066); solo el empleado cambia
estados (BR-05, P07-03). Cualquier empleado ACTIVO del lavadero puede cambiar cualquier reserva de ese
lavadero (DEC-017). `Autorizacion.exigir` lee la membresia en cada llamada: un empleado desactivado pierde el
acceso en su siguiente accion (AC-007-06). La fachada `AtencionApi` (modulo `atencion`) delega aqui.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import date
from math import ceil
from uuid import UUID
from zoneinfo import ZoneInfo

from src.modules.catalogo.application import ConsultarCatalogo
from src.modules.configuracion.application import LecturaConfiguracionApi
from src.modules.identidad_acceso.application import Autorizacion, LecturaIdentidad
from src.modules.reservas.application.casos_uso import _dto, _rango_del_dia
from src.modules.reservas.application.dto import (
    AgendaDto,
    DetalleAgendaDto,
    ItemAgendaDto,
    ResultadoCambioEstadoDto,
)
from src.modules.reservas.application.puertos import ReservasUoW
from src.modules.reservas.domain.errores import ReservaNoActiva, SolicitudInvalida, TransicionInvalida
from src.modules.reservas.domain.estado import EstadoReserva, puede_cambiar, transicion_permitida
from src.shared.clock import Clock
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoEncontrado
from src.shared.paginacion import Pagina

UowFactory = Callable[[], ReservasUoW]
TAMANO_AGENDA = 8  # DEC-067
_NO_DISPONIBLE = "(no disponible)"  # solo si faltara el catalogo o el usuario; las FK lo impiden

# Estados a los que puede llevar el empleado (BR-05, BR-13); cancelar es del cliente o del administrador.
ESTADOS_DE_ATENCION = (EstadoReserva.EN_ATENCION, EstadoReserva.FINALIZADA)


class _Agenda:
    def __init__(
        self, uow: UowFactory, catalogo: ConsultarCatalogo, config: LecturaConfiguracionApi,
        autz: Autorizacion, reloj: Clock, identidad: LecturaIdentidad,
    ) -> None:
        self._uow, self._catalogo, self._config = uow, catalogo, config
        self._autz, self._reloj, self._identidad = autz, reloj, identidad


class ConsultarAgenda(_Agenda):
    """Pagina de la agenda de una fecha: reservas `confirmada` y `en atencion` cuyo `inicio` cae ese dia en la
    zona del lavadero, por inicio ascendente, 8 por pagina (AC-007-01, BR-20, DEC-067). Lee la base en cada
    llamada (DEC-072). `fecha=None`: hoy en la zona del lavadero. `pagina` base 0 (fuera de rango: la ultima);
    un dia sin reservas devuelve una pagina vacia (`AgendaDto.vacia`, AC-007-07). Nombres por lote.

    Empleado o administrador (AC-007-10). Errores: NoAutorizado, SinPerfilEnLavadero, MembresiaDesactivada
    (AC-007-06), SolicitudInvalida (`tamano` < 1 o fecha fuera de rango).
    """

    def __call__(
        self, ctx: Contexto, fecha: date | None = None, pagina: int = 0, tamano: int = TAMANO_AGENDA
    ) -> AgendaDto:
        self._autz.exigir(ctx, Rol.EMPLEADO, Rol.ADMINISTRADOR)
        if tamano < 1:
            raise SolicitudInvalida("El tamano de pagina debe ser al menos 1")
        cfg = self._config.consultar(ctx.lavadero_id)
        zona = ZoneInfo(cfg.zona_horaria)
        dia = fecha or self._reloj.ahora().astimezone(zona).date()
        try:
            desde, hasta = _rango_del_dia(dia, zona)
        except OverflowError as exc:
            raise SolicitudInvalida("La fecha esta fuera de rango") from exc
        with self._uow() as uow:
            total = uow.repo.contar_agenda(ctx.lavadero_id, desde, hasta)
            total_paginas = max(1, ceil(total / tamano))
            pagina = min(max(pagina, 0), total_paginas - 1)
            filas = (
                uow.repo.listar_agenda(ctx.lavadero_id, desde, hasta, offset=pagina * tamano, limite=tamano)
                if total
                else []
            )
        if not filas:
            return AgendaDto(dia, cfg.zona_horaria, Pagina((), pagina, total_paginas, total))
        servicios = self._catalogo.servicios_por_ids(ctx.lavadero_id, {r.servicio_id for r in filas})
        tipos = self._catalogo.tipos_por_ids(ctx.lavadero_id, {r.tipo_vehiculo_id for r in filas})
        ids_clientes = {r.cliente_membresia_id for r in filas}
        clientes = self._identidad.nombres_por_membresias(ctx.lavadero_id, ids_clientes)
        items = []
        for r in filas:
            self._autz.exigir_recurso(ctx, r.lavadero_id)
            s, t = servicios.get(r.servicio_id), tipos.get(r.tipo_vehiculo_id)
            items.append(
                ItemAgendaDto(
                    r.id, r.inicio.astimezone(zona), r.fin.astimezone(zona),
                    s.nombre if s else _NO_DISPONIBLE, t.nombre if t else _NO_DISPONIBLE,
                    clientes.get(r.cliente_membresia_id, _NO_DISPONIBLE), str(r.estado),
                )
            )
        return AgendaDto(dia, cfg.zona_horaria, Pagina(tuple(items), pagina, total_paginas, total))


class ObtenerReservaDeAgenda(_Agenda):
    """Detalle de una reserva del lavadero: cliente, tipo de vehiculo, servicio, horas, duracion, precio,
    observaciones y estado (AC-007-02, DEC-068). Una `finalizada` se muestra sin acciones; una `cancelada` no
    se muestra (ReservaNoActiva, AC-007-08). `puede_iniciar`/`puede_finalizar` solo son verdaderos para el
    empleado y segun el estado (el administrador no cambia estados, AC-007-10); `puede_gestionar` solo para el
    administrador sobre una `confirmada` (modificar o cancelar, SPEC-008, AC-008-18).

    Empleado o administrador. Errores: NoEncontrado (inexistente o de otro lavadero: misma respuesta,
    AC-007-14), ReservaNoActiva, NoAutorizado, SinPerfilEnLavadero, MembresiaDesactivada.
    """

    def __call__(self, ctx: Contexto, reserva_id: UUID) -> DetalleAgendaDto:
        self._autz.exigir(ctx, Rol.EMPLEADO, Rol.ADMINISTRADOR)
        with self._uow() as uow:
            r = uow.repo.obtener(ctx.lavadero_id, reserva_id)
        if r is None:
            raise NoEncontrado("Reserva no encontrada")
        self._autz.exigir_recurso(ctx, r.lavadero_id)
        if r.estado is EstadoReserva.CANCELADA:
            raise ReservaNoActiva("La reserva ya no esta activa")
        zona = self._config.consultar(ctx.lavadero_id).zona_horaria
        servicio = self._catalogo.servicio(ctx.lavadero_id, r.servicio_id)
        tipo = self._catalogo.tipo_vehiculo(ctx.lavadero_id, r.tipo_vehiculo_id)
        cliente = self._identidad.nombres_por_membresias(ctx.lavadero_id, {r.cliente_membresia_id})
        es_empleado = ctx.rol is Rol.EMPLEADO
        return DetalleAgendaDto(
            _dto(r, servicio.nombre, tipo.nombre, zona),
            cliente.get(r.cliente_membresia_id, _NO_DISPONIBLE),
            es_empleado and transicion_permitida(r.estado, EstadoReserva.EN_ATENCION),
            es_empleado and transicion_permitida(r.estado, EstadoReserva.FINALIZADA),
            ctx.rol is Rol.ADMINISTRADOR and puede_cambiar(r.estado),
        )


class CambiarEstadoReserva(_Agenda):
    """Cambia el estado del servicio: `confirmada` -> `en atencion` -> `finalizada` (AC-007-03, AC-007-04).

    Una transaccion corta con `FOR UPDATE` del lavadero y luego de la fila de la reserva (orden global
    lavadero -> reserva). DEC-071 pedia bloquear solo la reserva, pero el INSERT en `historial_estado` toma un
    `FOR KEY SHARE` de la fila del lavadero (FK) y chocaba con el `FOR UPDATE` del lavadero de una cancelacion
    simultanea: interbloqueo real (ver P07-07). Escribe una fila de `historial_estado` con la membresia del
    empleado y la fecha del `Clock`. Sin restriccion horaria
    (AC-007-12). Doble toque: si la reserva ya esta en el estado pedido devuelve `ya_estaba=True` sin error ni
    fila nueva (AC-007-11). El resto de transiciones, y cualquier destino distinto de `en atencion` o
    `finalizada`, se rechazan sin tocar nada (AC-007-05).

    Solo rol empleado activo (AC-007-06, AC-007-10). Errores: NoAutorizado, SinPerfilEnLavadero,
    MembresiaDesactivada, NoEncontrado (inexistente o de otro lavadero, AC-007-14), TransicionInvalida
    (`actual` y `nuevo` en la excepcion), ErrorGuardado (rollback completo, AC-007-16).
    """

    def __call__(self, ctx: Contexto, reserva_id: UUID, nuevo: EstadoReserva) -> ResultadoCambioEstadoDto:
        membresia_id = self._autz.exigir(ctx, Rol.EMPLEADO)
        zona = self._config.consultar(ctx.lavadero_id).zona_horaria
        with self._uow() as uow:
            uow.repo.bloquear_lavadero(ctx.lavadero_id)
            r = uow.repo.obtener(ctx.lavadero_id, reserva_id, bloquear=True)
            if r is None:
                raise NoEncontrado("Reserva no encontrada")
            self._autz.exigir_recurso(ctx, r.lavadero_id)
            if nuevo not in ESTADOS_DE_ATENCION:
                raise TransicionInvalida("El empleado solo inicia o finaliza la atencion", r.estado, nuevo)
            if r.estado is nuevo:
                actualizada, ya = r, True
            elif not transicion_permitida(r.estado, nuevo):
                raise TransicionInvalida(f"No se puede pasar de {r.estado} a {nuevo}", r.estado, nuevo)
            else:
                ahora = self._reloj.ahora()
                actualizada, ya = uow.repo.actualizar_estado(ctx.lavadero_id, r.id, nuevo), False
                uow.repo.registrar_historial(ctx.lavadero_id, r.id, r.estado, nuevo, membresia_id, ahora)
                uow.commit()
        servicio = self._catalogo.servicio(ctx.lavadero_id, actualizada.servicio_id)
        tipo = self._catalogo.tipo_vehiculo(ctx.lavadero_id, actualizada.tipo_vehiculo_id)
        return ResultadoCambioEstadoDto(_dto(actualizada, servicio.nombre, tipo.nombre, zona), ya)
