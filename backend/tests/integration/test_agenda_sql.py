"""SPEC-007 contra PostgreSQL real: agenda, detalle y cambio de estado del servicio."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest

from src.bootstrap.container import componer_atencion
from src.modules.identidad_acceso.domain.modelo import MembresiaDesactivada, SinPerfilEnLavadero
from src.modules.reservas.application import (
    CambiarEstadoReserva,
    ConfirmarReservaCmd,
    ConsultarFranjasCmd,
    ErrorGuardado,
    EstadoReserva,
    ReservaNoActiva,
    SolicitudInvalida,
    TransicionInvalida,
)
from src.modules.reservas.infrastructure.sql import ReservaSql, ReservasUowSql
from src.shared.contexto import Contexto
from src.shared.errores import NoAutorizado, NoEncontrado
from tests.spec003_helpers import AHORA, Escenario, crear_escenario, local

E = EstadoReserva


@pytest.fixture
def esc(engine):
    e = crear_escenario(engine, puestos=4)
    yield e
    e.limpiar()


@pytest.fixture
def emp(esc: Escenario) -> Contexto:
    return esc.nuevo_usuario("empleado")


def _atencion(esc: Escenario):
    return componer_atencion(esc.reservas)


def _cliente(esc: Escenario, nombre: str, lav=None) -> Contexto:
    c = esc.nuevo_usuario("cliente", lav)
    esc.sql("UPDATE usuario SET nombre = :n WHERE id = :u", n=nombre, u=c.usuario_id)
    return c


def _reserva(esc: Escenario, inicio, nombre: str = "Ana", estado: str | None = None):
    r = esc.confirmar(inicio, ctx=_cliente(esc, nombre)).reserva
    if estado:
        esc.sql("UPDATE reserva SET estado = :e WHERE id = :r", e=estado, r=r.id)
    return r


def _reserva_en_b(esc: Escenario, lav_b):
    srv_b, tipo_b = esc.nuevo_servicio(lav=lav_b), esc.nuevo_tipo(lav=lav_b)
    esc.tarifa(srv_b, tipo_b, lav=lav_b)
    cli_b = _cliente(esc, "DeB", lav_b)
    return esc.reservas.confirmar_reserva(
        ConfirmarReservaCmd(uuid4().hex, srv_b, tipo_b, local(2, 9, 30)), cli_b).reserva


def _estado(esc: Escenario, rid):
    return esc.escalar("SELECT estado FROM reserva WHERE id = :r", r=rid)


def _historial(esc: Escenario, rid) -> int:
    return int(esc.escalar("SELECT count(*) FROM historial_estado WHERE reserva_id = :r", r=rid))  # type: ignore[arg-type]


def _membresia(esc: Escenario, ctx: Contexto):
    return esc.escalar("SELECT id FROM membresia WHERE usuario_id = :u AND lavadero_id = :l",
                       u=ctx.usuario_id, l=ctx.lavadero_id)


DIA = lambda esc, d: local(d, 0).date()  # noqa: E731


# ------------------------------------------------------------------ AC-007-01 agenda

@pytest.mark.ac("AC-007-01")
def test_agenda_lista_activas_de_la_fecha_ordenadas_y_sin_canceladas_finalizadas_ni_otras_fechas(esc, emp):
    tarde = _reserva(esc, local(2, 15, 0), "Tarde")
    manana = _reserva(esc, local(2, 9, 0), "Manana")
    en_atencion = _reserva(esc, local(2, 11, 0), "Atendiendo", estado="en atencion")
    _reserva(esc, local(2, 10, 0), "Cancelada", estado="cancelada")
    _reserva(esc, local(2, 12, 0), "Finalizada", estado="finalizada")
    _reserva(esc, local(3, 9, 0), "OtroDia")
    _reserva_en_b(esc, esc.otro_lavadero())  # otro lavadero: nunca aparece

    ag = esc.reservas.consultar_agenda(emp, DIA(esc, 2))
    assert [i.reserva_id for i in ag.pagina.items] == [manana.id, en_atencion.id, tarde.id]
    assert [i.cliente_nombre for i in ag.pagina.items] == ["Manana", "Atendiendo", "Tarde"]
    assert [i.estado for i in ag.pagina.items] == ["confirmada", "en atencion", "confirmada"]
    assert (ag.fecha, ag.zona_horaria, ag.pagina.total_items, ag.vacia) == (DIA(esc, 2), "America/Bogota", 3, False)
    primero = ag.pagina.items[0]
    assert (primero.inicio, primero.fin) == (local(2, 9, 0), local(2, 10, 0))
    assert (primero.servicio_nombre, primero.tipo_vehiculo_nombre) == ("Srv", "Tipo")


@pytest.mark.ac("AC-007-01")
def test_agenda_pagina_de_a_8_y_pagina_fuera_de_rango_devuelve_la_ultima(esc, emp):
    esc.sql("UPDATE lavadero SET puestos = 10 WHERE id = :l", l=esc.lav)
    ids = [_reserva(esc, local(2, 8 + i // 2, 30 * (i % 2)), f"C{i:02d}").id for i in range(10)]
    p0 = esc.reservas.consultar_agenda(emp, DIA(esc, 2))
    p1 = esc.reservas.consultar_agenda(emp, DIA(esc, 2), pagina=1)
    assert [len(p.pagina.items) for p in (p0, p1)] == [8, 2]
    assert (p0.pagina.total_paginas, p0.pagina.total_items) == (2, 10)
    assert p0.pagina.hay_siguiente and not p0.pagina.hay_anterior and p1.pagina.hay_anterior
    assert [i.reserva_id for i in p0.pagina.items + p1.pagina.items] == ids
    ultima = esc.reservas.consultar_agenda(emp, DIA(esc, 2), pagina=99)
    assert ultima.pagina.pagina == 1 and len(ultima.pagina.items) == 2
    assert esc.reservas.consultar_agenda(emp, DIA(esc, 2), pagina=-3).pagina.pagina == 0
    with pytest.raises(SolicitudInvalida):
        esc.reservas.consultar_agenda(emp, DIA(esc, 2), tamano=0)


@pytest.mark.ac("AC-007-01")
def test_agenda_usa_el_dia_local_del_lavadero_no_el_utc(esc, emp):
    for hora, nombre in ((23, "Noche"), (0, "Madrugada")):
        esc.sql(
            "INSERT INTO reserva (lavadero_id, cliente_membresia_id, servicio_id, tipo_vehiculo_id, inicio, fin, "
            "franjas, duracion_minutos, precio, estado, clave_idempotencia) VALUES (:l, :m, :s, :t, :i, :f, 1, 30, "
            "50000, 'confirmada', :c)",
            l=esc.lav, m=_membresia(esc, _cliente(esc, nombre)), s=esc.servicio, t=esc.tipo,
            i=local(2, hora, 0), f=local(2, hora, 30), c=uuid4().hex)
    dia2 = esc.reservas.consultar_agenda(emp, DIA(esc, 2))
    assert [i.cliente_nombre for i in dia2.pagina.items] == ["Madrugada", "Noche"]  # 23:00 local = 04:00 UTC del dia 3
    assert esc.reservas.consultar_agenda(emp, DIA(esc, 3)).vacia


@pytest.mark.ac("AC-007-01")
def test_nombres_por_membresias_solo_devuelve_las_del_lavadero(esc):
    a = _cliente(esc, "Ana")
    b = _cliente(esc, "Beto", esc.otro_lavadero())
    nombres = esc.identidad.lectura.nombres_por_membresias(  # type: ignore[attr-defined]
        esc.lav, {_membresia(esc, a), _membresia(esc, b), uuid4()})
    assert list(nombres.values()) == ["Ana"]
    assert esc.identidad.lectura.nombres_por_membresias(esc.lav, set()) == {}  # type: ignore[attr-defined]


# ------------------------------------------------------------------ AC-007-07 / 09

@pytest.mark.ac("AC-007-07")
def test_dia_sin_reservas_devuelve_agenda_vacia(esc, emp):
    ag = esc.reservas.consultar_agenda(emp, DIA(esc, 5))
    assert ag.vacia and ag.pagina.items == () and (ag.pagina.pagina, ag.pagina.total_paginas) == (0, 1)


@pytest.mark.ac("AC-007-09")
def test_fecha_por_defecto_es_hoy_en_la_zona_del_lavadero_y_se_navega_por_fecha(esc, emp):
    hoy = _reserva(esc, local(0, 12, 0), "Hoy")
    manana = _reserva(esc, local(1, 9, 0), "Manana")
    assert [i.reserva_id for i in esc.reservas.consultar_agenda(emp).pagina.items] == [hoy.id]
    assert esc.reservas.consultar_agenda(emp).fecha == DIA(esc, 0)
    assert [i.reserva_id for i in esc.reservas.consultar_agenda(emp, DIA(esc, 1)).pagina.items] == [manana.id]
    assert esc.reservas.consultar_agenda(emp, DIA(esc, -1)).vacia
    esc.reloj.fijar(AHORA.replace(day=5, hour=2))  # 02:00 UTC del 5 sigue siendo el 4 de marzo en Bogota
    assert esc.reservas.consultar_agenda(emp).fecha == DIA(esc, 0)


@pytest.mark.ac("AC-007-09")
def test_fecha_fuera_de_rango_es_solicitud_invalida(esc, emp):
    with pytest.raises(SolicitudInvalida):
        esc.reservas.consultar_agenda(emp, date.max)


# ------------------------------------------------------------------ AC-007-02 / 08 detalle

@pytest.mark.ac("AC-007-02")
def test_detalle_muestra_cliente_tipo_servicio_horas_duracion_precio_observaciones_y_estado(esc, emp):
    r = esc.confirmar(local(2, 10, 0), observaciones="Lavar con cuidado", ctx=_cliente(esc, "Maria Perez")).reserva
    d = esc.reservas.obtener_reserva_de_agenda(emp, r.id)
    assert d.cliente_nombre == "Maria Perez"
    x = d.reserva
    assert (x.tipo_vehiculo_nombre, x.servicio_nombre) == ("Tipo", "Srv")
    assert (x.inicio, x.fin, x.duracion_minutos) == (local(2, 10, 0), local(2, 11, 0), 60)
    assert (x.precio, x.observaciones, x.estado) == (Decimal("50000"), "Lavar con cuidado", "confirmada")
    assert (d.puede_iniciar, d.puede_finalizar) == (True, False)


@pytest.mark.ac("AC-007-02")
def test_detalle_en_atencion_ofrece_finalizar_y_conserva_el_snapshot_aunque_el_catalogo_cambie(esc, emp):
    r = _reserva(esc, local(2, 10, 0), estado="en atencion")
    esc.sql("UPDATE servicio SET activo = false, duracion_min = 120 WHERE id = :s", s=esc.servicio)
    d = esc.reservas.obtener_reserva_de_agenda(emp, r.id)
    assert (d.puede_iniciar, d.puede_finalizar) == (False, True)
    assert (d.reserva.duracion_minutos, d.reserva.servicio_nombre) == (60, "Srv")


@pytest.mark.ac("AC-007-08")
def test_detalle_de_cancelada_no_esta_activa_y_finalizada_se_muestra_sin_acciones(esc, emp):
    c = _reserva(esc, local(2, 10, 0), "Cancelada", estado="cancelada")
    with pytest.raises(ReservaNoActiva) as exc:
        esc.reservas.obtener_reserva_de_agenda(emp, c.id)
    assert exc.value.mensaje == "La reserva ya no esta activa" and "Cancelada" not in exc.value.mensaje
    f = _reserva(esc, local(2, 12, 0), "Fin", estado="finalizada")
    d = esc.reservas.obtener_reserva_de_agenda(emp, f.id)
    assert (d.cliente_nombre, d.puede_iniciar, d.puede_finalizar) == ("Fin", False, False)
    assert d.reserva.estado == "finalizada"


# ------------------------------------------------------------------ AC-007-03 / 04 / 05 / 11 / 12

@pytest.mark.ac("AC-007-03")
def test_iniciar_atencion_cambia_el_estado_y_registra_historial_con_responsable_y_fecha(esc, emp):
    r = _reserva(esc, local(2, 10, 0))
    esc.reloj.fijar(local(2, 10, 5))
    res = _atencion(esc).iniciar_atencion(emp, r.id)
    assert (res.ya_estaba, res.reserva.estado) == (False, "en atencion")
    assert _estado(esc, r.id) == "en atencion"
    assert _historial(esc, r.id) == 2
    nuevo = "FROM historial_estado WHERE reserva_id = :r AND estado_anterior IS NOT NULL"
    assert esc.escalar(f"SELECT concat(estado_anterior, '>', estado_nuevo) {nuevo}", r=r.id) == "confirmada>en atencion"
    assert esc.escalar(f"SELECT responsable_membresia_id {nuevo}", r=r.id) == _membresia(esc, emp)
    assert esc.escalar(f"SELECT fecha {nuevo}", r=r.id) == local(2, 10, 5)


@pytest.mark.ac("AC-007-04")
def test_finalizar_atencion_registra_en_atencion_a_finalizada(esc, emp):
    r = _reserva(esc, local(2, 10, 0), estado="en atencion")
    res = _atencion(esc).finalizar_atencion(emp, r.id)
    assert (res.ya_estaba, res.reserva.estado) == (False, "finalizada")
    nuevo = "FROM historial_estado WHERE reserva_id = :r AND estado_anterior IS NOT NULL"
    assert esc.escalar(f"SELECT concat(estado_anterior, '>', estado_nuevo) {nuevo}", r=r.id) == "en atencion>finalizada"
    assert esc.escalar(f"SELECT responsable_membresia_id {nuevo}", r=r.id) == _membresia(esc, emp)


@pytest.mark.ac("AC-007-03")
@pytest.mark.ac("AC-007-04")
def test_flujo_completo_confirmada_en_atencion_finalizada_y_sale_de_la_agenda(esc, emp):
    r = _reserva(esc, local(2, 10, 0))
    esc.reservas.cambiar_estado_reserva(emp, r.id, E.EN_ATENCION)
    assert [i.estado for i in esc.reservas.consultar_agenda(emp, DIA(esc, 2)).pagina.items] == ["en atencion"]
    esc.reservas.cambiar_estado_reserva(emp, r.id, E.FINALIZADA)
    assert esc.reservas.consultar_agenda(emp, DIA(esc, 2)).vacia
    assert _historial(esc, r.id) == 3


@pytest.mark.ac("AC-007-05")
@pytest.mark.parametrize(
    ("estado", "nuevo"),
    [("confirmada", E.FINALIZADA), ("en atencion", E.CONFIRMADA), ("finalizada", E.EN_ATENCION),
     ("finalizada", E.CONFIRMADA), ("cancelada", E.EN_ATENCION), ("cancelada", E.FINALIZADA),
     ("confirmada", E.CANCELADA), ("en atencion", E.CANCELADA), ("confirmada", E.CONFIRMADA)],
)
def test_transiciones_no_permitidas_se_rechazan_sin_cambiar_estado_ni_historial(esc, emp, estado, nuevo):
    r = _reserva(esc, local(2, 10, 0), estado=estado)
    with pytest.raises(TransicionInvalida) as exc:
        esc.reservas.cambiar_estado_reserva(emp, r.id, nuevo)
    assert (exc.value.actual, exc.value.nuevo) == (estado, str(nuevo))
    assert _estado(esc, r.id) == estado and _historial(esc, r.id) == 1


@pytest.mark.ac("AC-007-11")
def test_doble_toque_responde_ya_estaba_sin_error_ni_fila_nueva(esc, emp):
    r = _reserva(esc, local(2, 10, 0))
    atencion = _atencion(esc)
    a, b = atencion.iniciar_atencion(emp, r.id), atencion.iniciar_atencion(emp, r.id)
    assert (a.ya_estaba, b.ya_estaba) == (False, True) and b.reserva.estado == "en atencion"
    assert _historial(esc, r.id) == 2
    a, b = atencion.finalizar_atencion(emp, r.id), atencion.finalizar_atencion(emp, r.id)
    assert (a.ya_estaba, b.ya_estaba) == (False, True) and b.reserva.estado == "finalizada"
    assert _historial(esc, r.id) == 3


@pytest.mark.ac("AC-007-12")
def test_sin_restriccion_horaria_antes_despues_o_en_otra_fecha(esc, emp):
    r = _reserva(esc, local(20, 10, 0))  # dentro de 20 dias
    esc.reloj.fijar(local(0, 9, 0))  # 20 dias antes de la cita
    assert esc.reservas.cambiar_estado_reserva(emp, r.id, E.EN_ATENCION).reserva.estado == "en atencion"
    esc.reloj.fijar(local(45, 3, 0))  # mucho despues
    assert esc.reservas.cambiar_estado_reserva(emp, r.id, E.FINALIZADA).reserva.estado == "finalizada"
    with pytest.raises(TransicionInvalida):  # no se reabre ni se retrocede
        esc.reservas.cambiar_estado_reserva(emp, r.id, E.EN_ATENCION)


# ------------------------------------------------------------------ AC-007-06 / 10 permisos

@pytest.mark.ac("AC-007-06")
def test_empleado_desactivado_pierde_el_acceso_en_su_siguiente_accion(esc, emp):
    r = _reserva(esc, local(2, 10, 0))
    assert not esc.reservas.consultar_agenda(emp, DIA(esc, 2)).vacia  # sesion abierta
    esc.sql("UPDATE membresia SET activo = false WHERE usuario_id = :u AND lavadero_id = :l",
            u=emp.usuario_id, l=emp.lavadero_id)
    with pytest.raises(MembresiaDesactivada):
        esc.reservas.consultar_agenda(emp, DIA(esc, 2))
    with pytest.raises(MembresiaDesactivada):
        esc.reservas.obtener_reserva_de_agenda(emp, r.id)
    with pytest.raises(MembresiaDesactivada):
        esc.reservas.cambiar_estado_reserva(emp, r.id, E.EN_ATENCION)
    assert _estado(esc, r.id) == "confirmada" and _historial(esc, r.id) == 1


@pytest.mark.ac("AC-007-06")
def test_empleado_de_otro_lavadero_no_accede(esc, emp):
    r = _reserva(esc, local(2, 10, 0))
    emp_b = esc.nuevo_usuario("empleado", esc.otro_lavadero())
    falso = Contexto(emp_b.usuario_id, esc.lav, emp_b.rol)  # ctx manipulado hacia el lavadero A
    with pytest.raises(SinPerfilEnLavadero):
        esc.reservas.consultar_agenda(falso, DIA(esc, 2))
    with pytest.raises(SinPerfilEnLavadero):
        esc.reservas.cambiar_estado_reserva(falso, r.id, E.EN_ATENCION)
    with pytest.raises(NoEncontrado):  # y con SU contexto (lavadero B) la reserva de A no existe
        esc.reservas.cambiar_estado_reserva(emp_b, r.id, E.EN_ATENCION)
    assert esc.reservas.consultar_agenda(emp_b, DIA(esc, 2)).vacia
    assert _estado(esc, r.id) == "confirmada"


@pytest.mark.ac("AC-007-10")
def test_cliente_no_usa_los_casos_de_uso_de_atencion(esc):
    r = _reserva(esc, local(2, 10, 0))
    with pytest.raises(NoAutorizado):
        esc.reservas.consultar_agenda(esc.cliente, DIA(esc, 2))
    with pytest.raises(NoAutorizado):
        esc.reservas.obtener_reserva_de_agenda(esc.cliente, r.id)
    with pytest.raises(NoAutorizado):
        esc.reservas.cambiar_estado_reserva(esc.cliente, r.id, E.EN_ATENCION)
    assert _estado(esc, r.id) == "confirmada"


@pytest.mark.ac("AC-007-10")
def test_administrador_ve_agenda_y_detalle_pero_no_cambia_estados(esc):
    adm = esc.nuevo_usuario("administrador")
    r = _reserva(esc, local(2, 10, 0), "Ana")
    ag = esc.reservas.consultar_agenda(adm, DIA(esc, 2))
    assert [i.reserva_id for i in ag.pagina.items] == [r.id]
    d = esc.reservas.obtener_reserva_de_agenda(adm, r.id)
    assert d.cliente_nombre == "Ana" and (d.puede_iniciar, d.puede_finalizar) == (False, False)
    with pytest.raises(NoAutorizado):
        _atencion(esc).iniciar_atencion(adm, r.id)
    with pytest.raises(NoAutorizado):
        esc.reservas.cambiar_estado_reserva(adm, r.id, E.EN_ATENCION)
    assert _estado(esc, r.id) == "confirmada"


# ------------------------------------------------------------------ AC-007-14 aislamiento

@pytest.mark.ac("AC-007-14")
def test_reserva_de_otro_lavadero_o_inexistente_responde_no_encontrado_igual(esc, emp):
    en_b = _reserva_en_b(esc, esc.otro_lavadero())
    mensajes = set()
    for rid in (en_b.id, uuid4()):
        for operacion in (lambda i: esc.reservas.obtener_reserva_de_agenda(emp, i),
                          lambda i: esc.reservas.cambiar_estado_reserva(emp, i, E.EN_ATENCION),
                          lambda i: _atencion(esc).iniciar_atencion(emp, i)):
            with pytest.raises(NoEncontrado) as exc:
                operacion(rid)
            mensajes.add(exc.value.mensaje)
    assert len(mensajes) == 1
    assert _estado(esc, en_b.id) == "confirmada" and _historial(esc, en_b.id) == 1


# ------------------------------------------------------------------ AC-007-15 cupo

@pytest.mark.ac("AC-007-15")
def test_finalizada_y_cancelada_no_ocupan_cupo_confirmada_y_en_atencion_si(engine):
    esc = crear_escenario(engine, puestos=1)
    try:
        emp = esc.nuevo_usuario("empleado")

        def libres():
            return esc.reservas.consultar_franjas_libres(
                ConsultarFranjasCmd(esc.servicio, esc.tipo, DIA(esc, 2)), esc.cliente).inicios

        r = _reserva(esc, local(2, 10, 0))
        assert local(2, 10, 0) not in libres()  # confirmada ocupa
        esc.reservas.cambiar_estado_reserva(emp, r.id, E.EN_ATENCION)
        assert local(2, 10, 0) not in libres()  # en atencion ocupa
        esc.reservas.cambiar_estado_reserva(emp, r.id, E.FINALIZADA)
        assert local(2, 10, 0) in libres() and local(2, 10, 30) in libres()  # finalizada libera
        otra = _reserva(esc, local(2, 14, 0), "Otra")
        assert local(2, 14, 0) not in libres()
        esc.sql("UPDATE reserva SET estado = 'cancelada' WHERE id = :r", r=otra.id)
        assert local(2, 14, 0) in libres()  # cancelada libera
    finally:
        esc.limpiar()


# ------------------------------------------------------------------ AC-007-16 error tecnico

class _RepoQueFalla(ReservaSql):
    def registrar_historial(self, *a, **k):  # type: ignore[no-untyped-def]
        raise ErrorGuardado("fallo simulado")


class _UowQueFalla(ReservasUowSql):
    def __enter__(self):  # type: ignore[no-untyped-def]
        super().__enter__()
        self.repo = _RepoQueFalla(self._s)
        return self


@pytest.mark.ac("AC-007-16")
def test_error_tecnico_al_actualizar_no_cambia_el_estado(esc, emp):
    r = _reserva(esc, local(2, 10, 0))
    caso = CambiarEstadoReserva(lambda: _UowQueFalla(esc.sf), esc.catalogo.lectura, esc.configuracion.lectura,
                                esc.identidad.autorizacion, esc.reloj, esc.identidad.lectura)
    with pytest.raises(ErrorGuardado):
        caso(emp, r.id, E.EN_ATENCION)
    assert _estado(esc, r.id) == "confirmada" and _historial(esc, r.id) == 1
    # con Reintentar (sin el fallo) funciona
    assert esc.reservas.cambiar_estado_reserva(emp, r.id, E.EN_ATENCION).reserva.estado == "en atencion"
