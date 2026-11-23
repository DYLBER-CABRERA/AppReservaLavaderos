"""SPEC-004 contra PostgreSQL real: modificacion y cancelacion de reservas por el cliente."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import text

from src.modules.reservas.application import (
    ConfirmarCancelacion,
    ConfirmarModificacion,
    ConfirmarReservaCmd,
    ConsultarFranjasCmd,
    ConsultarFranjasModificarCmd,
    ErrorGuardado,
    FueraDeHorario,
    FueraDeLimiteCambio,
    FueraDeVentana,
    InicioEnElPasado,
    InicioNoAlineado,
    ModificarReservaCmd,
    ReservaNoModificable,
    SinCambios,
    SinCupo,
    SolicitudInvalida,
)
from src.modules.reservas.infrastructure.sql import ReservaSql, ReservasUowSql
from src.shared.contexto import Contexto
from src.shared.errores import NoAutorizado, NoEncontrado
from tests.spec003_helpers import AHORA, Escenario, crear_escenario, local


@pytest.fixture
def esc(engine):
    e = crear_escenario(engine, puestos=1)
    yield e
    e.limpiar()


def _crear(esc: Escenario, inicio, ctx: Contexto | None = None):
    return esc.confirmar(inicio, ctx=ctx).reserva


def _mod(esc: Escenario, rid, nuevo, ctx: Contexto | None = None):
    return esc.reservas.confirmar_modificacion(ModificarReservaCmd(rid, nuevo), ctx or esc.cliente)


def _prep(esc: Escenario, rid, nuevo, ctx: Contexto | None = None):
    return esc.reservas.preparar_modificacion(ModificarReservaCmd(rid, nuevo), ctx or esc.cliente)


def _cx(esc: Escenario, rid, ctx: Contexto | None = None):
    return esc.reservas.confirmar_cancelacion(rid, ctx or esc.cliente)


def _filas(esc: Escenario, rid):
    with esc.engine.connect() as cx:
        return cx.execute(
            text("SELECT estado_anterior, estado_nuevo, responsable_membresia_id FROM historial_estado "
                 "WHERE reserva_id = :r ORDER BY fecha, estado_anterior NULLS FIRST"), {"r": rid}).all()


def _historial(esc: Escenario, rid) -> int:
    return int(esc.escalar("SELECT count(*) FROM historial_estado WHERE reserva_id = :r", r=rid))  # type: ignore[arg-type]


def _datos(esc: Escenario, rid):
    return esc.escalar("SELECT concat(inicio, '|', fin, '|', estado, '|', precio, '|', duracion_minutos) "
                       "FROM reserva WHERE id = :r", r=rid)


def _membresia(esc: Escenario, ctx: Contexto):
    return esc.escalar("SELECT id FROM membresia WHERE usuario_id = :u AND lavadero_id = :l",
                       u=ctx.usuario_id, l=ctx.lavadero_id)


# ------------------------------------------------------------------ AC-004-01 modificar

@pytest.mark.ac("AC-004-01")
def test_modificar_actualiza_inicio_fin_conserva_datos_historial_y_libera_cupo(esc: Escenario):
    r = _crear(esc, local(2, 10, 0), )
    res = _mod(esc, r.id, local(3, 14, 0))
    assert res.ya_modificada is False
    n = res.reserva
    assert (n.inicio, n.fin, n.estado) == (local(3, 14, 0), local(3, 15, 0), "confirmada")
    assert (n.servicio_id, n.tipo_vehiculo_id, n.precio, n.duracion_minutos) == (
        r.servicio_id, r.tipo_vehiculo_id, r.precio, r.duracion_minutos)
    assert n.id == r.id
    filas = _filas(esc, r.id)
    assert len(filas) == 2
    ultima = [f for f in filas if f.estado_anterior is not None]
    assert len(ultima) == 1 and (ultima[0].estado_anterior, ultima[0].estado_nuevo) == ("confirmada", "confirmada")
    assert ultima[0].responsable_membresia_id == _membresia(esc, esc.cliente)
    # el cupo anterior queda libre: otro cliente (1 puesto) lo reserva
    assert esc.confirmar(local(2, 10, 0), ctx=esc.nuevo_usuario()).reserva.estado == "confirmada"


@pytest.mark.ac("AC-004-01")
def test_modificar_servicio_de_45_min_fin_es_inicio_mas_franjas(esc: Escenario):
    srv = esc.nuevo_servicio(45)
    esc.tarifa(srv, esc.tipo)
    r = esc.confirmar(local(2, 10, 0), servicio=srv).reserva
    n = _mod(esc, r.id, local(2, 12, 0)).reserva
    assert (n.duracion_minutos, n.fin) == (45, local(2, 13, 0))


# ------------------------------------------------------------------ AC-004-02 / 07 estados

@pytest.mark.ac("AC-004-02")
@pytest.mark.parametrize("estado", ["en atencion", "finalizada", "cancelada"])
def test_modificar_reserva_no_confirmada_se_impide_y_no_cambia(esc: Escenario, estado: str):
    r = _crear(esc, local(2, 10, 0))
    esc.sql("UPDATE reserva SET estado = :e WHERE id = :r", e=estado, r=r.id)
    antes = _datos(esc, r.id)
    with pytest.raises(ReservaNoModificable) as exc:
        _mod(esc, r.id, local(3, 10, 0))
    assert exc.value.estado == estado
    with pytest.raises(ReservaNoModificable):
        _prep(esc, r.id, local(3, 10, 0))
    assert _datos(esc, r.id) == antes and _historial(esc, r.id) == 1


@pytest.mark.ac("AC-004-07")
@pytest.mark.parametrize("estado", ["en atencion", "finalizada"])
def test_cancelar_reserva_en_atencion_o_finalizada_se_impide(esc: Escenario, estado: str):
    r = _crear(esc, local(2, 10, 0))
    esc.sql("UPDATE reserva SET estado = :e WHERE id = :r", e=estado, r=r.id)
    with pytest.raises(ReservaNoModificable):
        _cx(esc, r.id)
    with pytest.raises(ReservaNoModificable):
        esc.reservas.preparar_cancelacion(r.id, esc.cliente)
    assert esc.escalar("SELECT estado FROM reserva WHERE id = :r", r=r.id) == estado
    assert _historial(esc, r.id) == 1


# ------------------------------------------------------------------ AC-004-03 sin cupo

@pytest.mark.ac("AC-004-03")
def test_nueva_fecha_sin_cupo_responde_franja_no_disponible_con_alternativas(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    esc.reservar_directo(local(3, 12, 0), franjas=2)  # ocupa 12:00-13:00 (1 puesto)
    antes = _datos(esc, r.id)
    for operacion in (_mod, _prep):
        with pytest.raises(SinCupo) as exc:
            operacion(esc, r.id, local(3, 12, 0))
        assert exc.value.mensaje == "Franja no disponible"
        alt = exc.value.alternativas
        assert 1 <= len(alt) <= 5
        assert all(a.date() == local(3, 12, 0).date() for a in alt)
        assert local(3, 12, 0) not in alt and local(3, 12, 30) not in alt  # 12:30 solaparia con 12:00-13:00
    assert _datos(esc, r.id) == antes and _historial(esc, r.id) == 1


# ------------------------------------------------------------------ AC-004-04 / 08 limite inclusivo

@pytest.mark.ac("AC-004-04")
def test_modificar_limite_inclusivo_exacto_se_permite_y_un_segundo_menos_se_rechaza(esc: Escenario):
    r = _crear(esc, local(1, 10, 0))
    esc.reloj.fijar(local(1, 10, 0) - timedelta(hours=2) + timedelta(seconds=1))  # faltan 1h59m59s
    with pytest.raises(FueraDeLimiteCambio):
        _mod(esc, r.id, local(3, 10, 0))
    assert _historial(esc, r.id) == 1
    esc.reloj.fijar(local(1, 10, 0) - timedelta(hours=2))  # exactamente 2 h
    assert _mod(esc, r.id, local(3, 10, 0)).reserva.inicio == local(3, 10, 0)


@pytest.mark.ac("AC-004-04")
def test_limite_de_cambio_usa_la_configuracion_del_lavadero(esc: Escenario):
    esc.sql("UPDATE lavadero SET limite_cambio_horas = 5 WHERE id = :l", l=esc.lav)
    r = _crear(esc, local(2, 10, 0))
    esc.reloj.fijar(local(2, 10, 0) - timedelta(hours=4, minutes=59))
    with pytest.raises(FueraDeLimiteCambio) as exc:
        _mod(esc, r.id, local(4, 10, 0))
    assert exc.value.limite_horas == 5
    esc.reloj.fijar(local(2, 10, 0) - timedelta(hours=5))
    assert _mod(esc, r.id, local(4, 10, 0)).ya_modificada is False


@pytest.mark.ac("AC-004-08")
def test_cancelar_limite_inclusivo_exacto_se_permite_y_un_segundo_menos_se_rechaza(esc: Escenario):
    r = _crear(esc, local(1, 10, 0))
    esc.reloj.fijar(local(1, 10, 0) - timedelta(hours=2) + timedelta(seconds=1))
    with pytest.raises(FueraDeLimiteCambio):
        _cx(esc, r.id)
    with pytest.raises(FueraDeLimiteCambio):
        esc.reservas.preparar_cancelacion(r.id, esc.cliente)
    assert esc.escalar("SELECT estado FROM reserva WHERE id = :r", r=r.id) == "confirmada"
    esc.reloj.fijar(local(1, 10, 0) - timedelta(hours=2))
    assert _cx(esc, r.id).reserva.estado == "cancelada"


# ------------------------------------------------------------------ AC-004-05 ventana

@pytest.mark.ac("AC-004-05")
def test_nueva_fecha_en_el_pasado_o_antes_del_minimo_se_rechaza(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    antes = _datos(esc, r.id)
    with pytest.raises(InicioEnElPasado):
        _mod(esc, r.id, local(0, 7, 0))
    with pytest.raises(FueraDeVentana):
        _mod(esc, r.id, local(0, 9, 30))  # ahora = 08:00: minimo 10:00
    assert _datos(esc, r.id) == antes
    assert _mod(esc, r.id, local(0, 10, 0)).reserva.inicio == local(0, 10, 0)  # exactamente el minimo (+2 h)


@pytest.mark.ac("AC-004-05")
def test_nueva_fecha_despues_del_maximo_se_rechaza_y_exactamente_el_maximo_se_acepta(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    antes = _datos(esc, r.id)
    with pytest.raises(FueraDeVentana):
        _mod(esc, r.id, local(30, 8, 30))  # ahora + 30 d = 08:00
    assert _datos(esc, r.id) == antes
    assert _mod(esc, r.id, local(30, 8, 0)).reserva.inicio == local(30, 8, 0)


# ------------------------------------------------------------------ AC-004-09 alineacion y cierre

@pytest.mark.ac("AC-004-09")
def test_nueva_fecha_no_alineada_o_que_pasa_el_cierre_se_rechaza_y_se_conserva(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    antes = _datos(esc, r.id)
    with pytest.raises(InicioNoAlineado):
        _mod(esc, r.id, local(3, 10, 15))
    with pytest.raises(FueraDeHorario):
        _mod(esc, r.id, local(3, 17, 30))  # 60 min -> terminaria 18:30 (cierre 18:00)
    with pytest.raises(FueraDeHorario):
        _mod(esc, r.id, local(3, 7, 30))
    assert _datos(esc, r.id) == antes and _historial(esc, r.id) == 1
    assert _mod(esc, r.id, local(3, 17, 0)).reserva.fin == local(3, 18, 0)  # termina exactamente al cierre


@pytest.mark.ac("AC-004-09")
def test_nueva_fecha_sin_zona_horaria_es_solicitud_invalida(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    naive = local(3, 10, 0).replace(tzinfo=None)
    with pytest.raises(SolicitudInvalida):
        _mod(esc, r.id, naive)
    with pytest.raises(SolicitudInvalida):
        _prep(esc, r.id, naive)


# ------------------------------------------------------------------ AC-004-10 cupo propio

@pytest.mark.ac("AC-004-10")
def test_mover_a_franja_que_solapa_con_la_propia_se_acepta_pero_no_con_un_tercero(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))  # 10:00-11:00, 1 puesto
    assert _mod(esc, r.id, local(2, 10, 30)).reserva.fin == local(2, 11, 30)
    assert _mod(esc, r.id, local(2, 10, 0)).reserva.fin == local(2, 11, 0)  # y de vuelta
    esc.reservar_directo(local(2, 11, 0), franjas=1)  # un tercero ocupa 11:00-11:30
    with pytest.raises(SinCupo):
        _mod(esc, r.id, local(2, 10, 30))
    assert esc.escalar("SELECT inicio FROM reserva WHERE id = :r", r=r.id) == local(2, 10, 0)


@pytest.mark.ac("AC-004-10")
def test_consultar_franjas_para_modificar_no_cuenta_la_propia_reserva(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    esc.reservar_directo(local(2, 14, 0), franjas=2)
    f = esc.reservas.consultar_franjas_para_modificar(ConsultarFranjasModificarCmd(r.id, local(2, 0).date()), esc.cliente)
    assert local(2, 10, 0) in f.inicios and local(2, 10, 30) in f.inicios  # la propia no ocupa
    assert local(2, 13, 30) not in f.inicios and local(2, 14, 0) not in f.inicios and local(2, 14, 30) not in f.inicios
    assert (f.servicio_nombre, f.tipo_vehiculo_nombre, f.duracion_minutos, f.precio) == (
        "Srv", "Tipo", 60, Decimal("50000"))
    # la consulta normal (SPEC-003) SI cuenta la reserva propia
    ocupadas = esc.reservas.consultar_franjas_libres(
        ConsultarFranjasCmd(esc.servicio, esc.tipo, local(2, 0).date()), esc.cliente)
    assert local(2, 10, 0) not in ocupadas.inicios


@pytest.mark.ac("AC-004-10")
def test_consultar_franjas_para_modificar_rechaza_estado_y_limite(esc: Escenario):
    r = _crear(esc, local(1, 10, 0))
    esc.reloj.fijar(local(1, 10, 0) - timedelta(hours=1))
    with pytest.raises(FueraDeLimiteCambio):
        esc.reservas.consultar_franjas_para_modificar(ConsultarFranjasModificarCmd(r.id, local(2, 0).date()), esc.cliente)
    esc.reloj.fijar(AHORA)
    esc.sql("UPDATE reserva SET estado = 'cancelada' WHERE id = :r", r=r.id)
    with pytest.raises(ReservaNoModificable):
        esc.reservas.consultar_franjas_para_modificar(ConsultarFranjasModificarCmd(r.id, local(2, 0).date()), esc.cliente)


# ------------------------------------------------------------------ AC-004-06 cancelar

@pytest.mark.ac("AC-004-06")
def test_cancelar_pasa_a_cancelada_registra_historial_y_libera_el_cupo(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    res = _cx(esc, r.id)
    assert res.ya_cancelada is False and res.reserva.estado == "cancelada"
    assert esc.escalar("SELECT estado FROM reserva WHERE id = :r", r=r.id) == "cancelada"
    ultima = [f for f in _filas(esc, r.id) if f.estado_anterior is not None]
    assert len(ultima) == 1 and (ultima[0].estado_anterior, ultima[0].estado_nuevo) == ("confirmada", "cancelada")
    assert ultima[0].responsable_membresia_id == _membresia(esc, esc.cliente)
    # una reserva nueva en esa franja con 1 puesto se acepta
    assert esc.confirmar(local(2, 10, 0), ctx=esc.nuevo_usuario()).reserva.estado == "confirmada"


# ------------------------------------------------------------------ AC-004-12 idempotencia

@pytest.mark.ac("AC-004-12")
def test_cancelar_dos_veces_la_segunda_responde_ya_estaba_cancelada_con_una_sola_fila(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    a, b = _cx(esc, r.id), _cx(esc, r.id)
    assert (a.ya_cancelada, b.ya_cancelada) == (False, True)
    assert b.reserva.estado == "cancelada"
    assert len([f for f in _filas(esc, r.id) if f.estado_nuevo == "cancelada"]) == 1
    assert _historial(esc, r.id) == 2


@pytest.mark.ac("AC-004-12")
def test_cancelar_ya_cancelada_con_el_limite_vencido_sigue_siendo_ya_estaba(esc: Escenario):
    r = _crear(esc, local(1, 10, 0))
    _cx(esc, r.id)
    esc.reloj.fijar(local(1, 9, 0))
    assert _cx(esc, r.id).ya_cancelada is True


@pytest.mark.ac("AC-004-12")
def test_confirmar_dos_veces_la_misma_modificacion_responde_ya_estaba_modificada(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    a, b = _mod(esc, r.id, local(3, 10, 0)), _mod(esc, r.id, local(3, 10, 0))
    assert (a.ya_modificada, b.ya_modificada) == (False, True)
    assert b.reserva.inicio == local(3, 10, 0)
    assert _historial(esc, r.id) == 2  # la creacion y UNA modificacion


@pytest.mark.ac("AC-004-12")
def test_preparar_con_la_misma_fecha_es_sin_cambios(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    with pytest.raises(SinCambios) as exc:
        _prep(esc, r.id, local(2, 10, 0))
    assert exc.value.mensaje == "La nueva fecha es igual a la actual"
    assert _historial(esc, r.id) == 1


@pytest.mark.ac("AC-004-12")
def test_ya_modificada_con_reserva_cancelada_es_no_modificable_no_ya_estaba(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    _cx(esc, r.id)
    with pytest.raises(ReservaNoModificable):
        _mod(esc, r.id, local(2, 10, 0))


# ------------------------------------------------------------------ AC-004-13 aislamiento

@pytest.mark.ac("AC-004-13")
def test_reserva_de_otro_cliente_del_mismo_lavadero_responde_no_encontrado(esc: Escenario):
    ajeno = esc.nuevo_usuario()
    r = _crear(esc, local(2, 10, 0), ctx=ajeno)
    antes = _datos(esc, r.id)
    with pytest.raises(NoEncontrado):
        _mod(esc, r.id, local(3, 10, 0))
    with pytest.raises(NoEncontrado):
        _prep(esc, r.id, local(3, 10, 0))
    with pytest.raises(NoEncontrado):
        _cx(esc, r.id)
    with pytest.raises(NoEncontrado):
        esc.reservas.preparar_cancelacion(r.id, esc.cliente)
    with pytest.raises(NoEncontrado):
        esc.reservas.consultar_franjas_para_modificar(ConsultarFranjasModificarCmd(r.id, local(2, 0).date()), esc.cliente)
    assert _datos(esc, r.id) == antes and _historial(esc, r.id) == 1


@pytest.mark.ac("AC-004-13")
def test_reserva_de_otro_lavadero_o_inexistente_responde_lo_mismo(esc: Escenario):
    lav_b = esc.otro_lavadero()
    cli_b = esc.nuevo_usuario(lav=lav_b)
    srv_b, tipo_b = esc.nuevo_servicio(lav=lav_b), esc.nuevo_tipo(lav=lav_b)
    esc.tarifa(srv_b, tipo_b, lav=lav_b)
    en_b = esc.reservas.confirmar_reserva(
        ConfirmarReservaCmd(uuid4().hex, srv_b, tipo_b, local(2, 10, 0)), cli_b).reserva
    antes = _datos(esc, en_b.id)
    mensajes = set()
    for rid in (en_b.id, uuid4()):  # id de otro lavadero (manipulado) e id inexistente
        for operacion in (lambda i: _mod(esc, i, local(3, 10, 0)), lambda i: _prep(esc, i, local(3, 10, 0)),
                          lambda i: _cx(esc, i), lambda i: esc.reservas.preparar_cancelacion(i, esc.cliente)):
            with pytest.raises(NoEncontrado) as exc:
                operacion(rid)
            mensajes.add(exc.value.mensaje)
    assert len(mensajes) == 1  # misma respuesta: no revela si existe
    assert _datos(esc, en_b.id) == antes and _historial(esc, en_b.id) == 1


# ------------------------------------------------------------------ AC-004-14 roles

@pytest.mark.ac("AC-004-14")
@pytest.mark.parametrize("rol", ["empleado", "administrador"])
def test_empleado_y_administrador_no_usan_los_casos_de_uso_del_cliente(esc: Escenario, rol: str):
    r = _crear(esc, local(2, 10, 0))
    otro = esc.nuevo_usuario(rol)
    antes = _datos(esc, r.id)
    with pytest.raises(NoAutorizado):
        _mod(esc, r.id, local(3, 10, 0), ctx=otro)
    with pytest.raises(NoAutorizado):
        _prep(esc, r.id, local(3, 10, 0), ctx=otro)
    with pytest.raises(NoAutorizado):
        _cx(esc, r.id, ctx=otro)
    with pytest.raises(NoAutorizado):
        esc.reservas.preparar_cancelacion(r.id, otro)
    with pytest.raises(NoAutorizado):
        esc.reservas.consultar_franjas_para_modificar(ConsultarFranjasModificarCmd(r.id, local(2, 0).date()), otro)
    assert _datos(esc, r.id) == antes


# ------------------------------------------------------------------ AC-004-15 confirmacion previa

@pytest.mark.ac("AC-004-15")
def test_preparar_modificacion_muestra_antes_y_despues_sin_cambiar_nada(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    antes = _datos(esc, r.id)
    resumen = _prep(esc, r.id, local(3, 14, 30))
    assert (resumen.reserva.inicio, resumen.reserva.fin) == (local(2, 10, 0), local(2, 11, 0))
    assert (resumen.inicio_nuevo, resumen.fin_nuevo) == (local(3, 14, 30), local(3, 15, 30))
    assert resumen.reserva.servicio_nombre == "Srv"
    assert _datos(esc, r.id) == antes and _historial(esc, r.id) == 1


@pytest.mark.ac("AC-004-15")
def test_preparar_cancelacion_muestra_la_reserva_sin_cambiar_nada(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    resumen = esc.reservas.preparar_cancelacion(r.id, esc.cliente)
    assert (resumen.servicio_nombre, resumen.inicio, resumen.estado) == ("Srv", local(2, 10, 0), "confirmada")
    assert esc.escalar("SELECT estado FROM reserva WHERE id = :r", r=r.id) == "confirmada"
    assert _historial(esc, r.id) == 1


# ------------------------------------------------------------------ AC-004-16 snapshot

@pytest.mark.ac("AC-004-16")
def test_modificar_con_precio_duracion_servicio_y_tipo_cambiados_conserva_el_snapshot(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))  # 60 min, 50000
    esc.tarifa(esc.servicio, esc.tipo, precio=99000)
    esc.sql("UPDATE servicio SET duracion_min = 120, activo = false WHERE id = :s", s=esc.servicio)
    esc.sql("UPDATE tipo_vehiculo SET activo = false WHERE id = :t", t=esc.tipo)
    esc.sql("DELETE FROM tarifa WHERE servicio_id = :s", s=esc.servicio)  # y ni siquiera hay tarifa vigente
    n = _mod(esc, r.id, local(3, 10, 0)).reserva
    assert (n.precio, n.duracion_minutos, n.fin) == (Decimal("50000"), 60, local(3, 11, 0))
    assert (n.servicio_nombre, n.tipo_vehiculo_nombre) == ("Srv", "Tipo")
    assert esc.escalar("SELECT franjas FROM reserva WHERE id = :r", r=r.id) == 2
    assert esc.reservas.confirmar_cancelacion(r.id, esc.cliente).reserva.estado == "cancelada"  # tambien cancelar


# ------------------------------------------------------------------ AC-004-17 fallo tecnico

class _RepoQueFalla(ReservaSql):
    """Falla al escribir el historial, DESPUES de haber actualizado la reserva en la misma transaccion."""

    def registrar_historial(self, *a, **k):  # type: ignore[no-untyped-def]
        raise ErrorGuardado("fallo simulado")


class _UowQueFalla(ReservasUowSql):
    def __enter__(self):  # type: ignore[no-untyped-def]
        super().__enter__()
        self.repo = _RepoQueFalla(self._s)
        return self


@pytest.mark.ac("AC-004-17")
def test_fallo_tecnico_al_modificar_deja_la_reserva_intacta_sin_historial_parcial(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    antes = _datos(esc, r.id)
    args = (lambda: _UowQueFalla(esc.sf), esc.catalogo.lectura, esc.configuracion.lectura,  # type: ignore[attr-defined]
            esc.identidad.autorizacion, esc.reloj)  # type: ignore[attr-defined]
    with pytest.raises(ErrorGuardado):
        ConfirmarModificacion(*args)(ModificarReservaCmd(r.id, local(3, 10, 0)), esc.cliente)
    assert _datos(esc, r.id) == antes and _historial(esc, r.id) == 1


@pytest.mark.ac("AC-004-17")
def test_fallo_tecnico_al_cancelar_deja_la_reserva_intacta_sin_historial_parcial(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    args = (lambda: _UowQueFalla(esc.sf), esc.catalogo.lectura, esc.configuracion.lectura,  # type: ignore[attr-defined]
            esc.identidad.autorizacion, esc.reloj)  # type: ignore[attr-defined]
    with pytest.raises(ErrorGuardado):
        ConfirmarCancelacion(*args)(r.id, esc.cliente)
    assert esc.escalar("SELECT estado FROM reserva WHERE id = :r", r=r.id) == "confirmada"
    assert _historial(esc, r.id) == 1


# ------------------------------------------------------------------ extension para SPEC-005 (AC-004-19 pendiente)

@pytest.mark.ac("AC-004-12")
def test_los_resultados_indican_si_hubo_cambio_real_para_que_el_handler_decida_avisar(esc: Escenario):
    """Punto de extension de DEC-063: el aviso lo pide el handler (SPEC-005, pendiente); el backend solo
    informa `ya_modificada`/`ya_cancelada` para no avisar en los dobles toques."""
    r = _crear(esc, local(2, 10, 0))
    assert [_mod(esc, r.id, local(3, 10, 0)).ya_modificada, _mod(esc, r.id, local(3, 10, 0)).ya_modificada] == [False, True]
    assert [_cx(esc, r.id).ya_cancelada, _cx(esc, r.id).ya_cancelada] == [False, True]
