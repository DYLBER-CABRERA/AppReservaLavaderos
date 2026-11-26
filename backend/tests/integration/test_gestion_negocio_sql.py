"""SPEC-008 contra PostgreSQL real: el administrador modifica y cancela reservas confirmadas del lavadero
reutilizando el nucleo de SPEC-004 con POLITICA_ADMINISTRADOR (DEC-074)."""
from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import text

from src.modules.identidad_acceso.domain.modelo import MembresiaDesactivada
from src.modules.reservas.application import (
    POLITICA_ADMINISTRADOR,
    ConfirmarCancelacion,
    ConfirmarModificacion,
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
)
from src.modules.reservas.infrastructure.sql import ReservaSql, ReservasUowSql
from src.shared.contexto import Contexto
from src.shared.errores import NoAutorizado, NoEncontrado
from tests.spec003_helpers import Escenario, crear_escenario, local


@pytest.fixture
def esc(engine):
    e = crear_escenario(engine, puestos=1)
    e.admin = e.nuevo_usuario("administrador")  # type: ignore[attr-defined]
    yield e
    e.limpiar()


def _admin(esc: Escenario) -> Contexto:
    return esc.admin  # type: ignore[attr-defined,no-any-return]


def _mod(esc: Escenario, rid, nuevo, ctx: Contexto | None = None):
    return esc.reservas.confirmar_modificacion_negocio(ModificarReservaCmd(rid, nuevo), ctx or _admin(esc))  # type: ignore[attr-defined]


def _prep(esc: Escenario, rid, nuevo, ctx: Contexto | None = None):
    return esc.reservas.preparar_modificacion_negocio(ModificarReservaCmd(rid, nuevo), ctx or _admin(esc))  # type: ignore[attr-defined]


def _cx(esc: Escenario, rid, ctx: Contexto | None = None):
    return esc.reservas.confirmar_cancelacion_negocio(rid, ctx or _admin(esc))  # type: ignore[attr-defined]


def _prep_cx(esc: Escenario, rid, ctx: Contexto | None = None):
    return esc.reservas.preparar_cancelacion_negocio(rid, ctx or _admin(esc))  # type: ignore[attr-defined]


def _franjas(esc: Escenario, rid, fecha, ctx: Contexto | None = None):
    return esc.reservas.consultar_franjas_para_modificar_negocio(  # type: ignore[attr-defined]
        ConsultarFranjasModificarCmd(rid, fecha), ctx or _admin(esc))


def _crear(esc: Escenario, inicio, ctx: Contexto | None = None):
    return esc.confirmar(inicio, ctx=ctx).reserva


def _historial(esc: Escenario, rid) -> int:
    return int(esc.escalar("SELECT count(*) FROM historial_estado WHERE reserva_id = :r", r=rid))  # type: ignore[arg-type]


def _ultima_fila(esc: Escenario, rid):
    with esc.engine.connect() as cx:
        return cx.execute(text(
            "SELECT estado_anterior, estado_nuevo, responsable_membresia_id, fecha FROM historial_estado "
            "WHERE reserva_id = :r AND estado_anterior IS NOT NULL ORDER BY fecha DESC LIMIT 1"), {"r": rid}).one()


def _datos(esc: Escenario, rid):
    return esc.escalar("SELECT concat(inicio, '|', fin, '|', estado, '|', precio, '|', duracion_minutos) "
                       "FROM reserva WHERE id = :r", r=rid)


def _membresia(esc: Escenario, ctx: Contexto):
    return esc.escalar("SELECT id FROM membresia WHERE usuario_id = :u AND lavadero_id = :l",
                       u=ctx.usuario_id, l=ctx.lavadero_id)


# ------------------------------------------------------------------ AC-008-01 cancelar

@pytest.mark.ac("AC-008-01")
def test_admin_cancela_a_menos_del_limite_libera_cupo_y_registra_al_administrador(esc: Escenario):
    r = _crear(esc, local(0, 14, 0))  # hoy 14:00; ahora 08:00
    esc.reloj.fijar(local(0, 13, 0))  # a 1 h de la cita: el cliente ya no podria
    with pytest.raises(FueraDeLimiteCambio):
        esc.reservas.confirmar_cancelacion(r.id, esc.cliente)  # type: ignore[attr-defined]
    res = _cx(esc, r.id)
    assert res.ya_cancelada is False and res.reserva.estado == "cancelada"
    fila = _ultima_fila(esc, r.id)
    assert (fila.estado_anterior, fila.estado_nuevo) == ("confirmada", "cancelada")
    assert fila.responsable_membresia_id == _membresia(esc, _admin(esc))
    assert fila.fecha == local(0, 13, 0)
    assert _historial(esc, r.id) == 2
    # el cupo queda libre: otro reserva la misma franja (1 puesto) en un dia valido
    r2 = _crear(esc, local(2, 10, 0))
    assert _cx(esc, r2.id).ya_cancelada is False
    assert esc.confirmar(local(2, 10, 0), ctx=esc.nuevo_usuario()).reserva.estado == "confirmada"


@pytest.mark.ac("AC-008-01")
def test_preparar_cancelacion_del_admin_devuelve_la_reserva_de_cualquier_cliente(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    dto = _prep_cx(esc, r.id)
    assert (dto.id, dto.estado, dto.servicio_id) == (r.id, "confirmada", r.servicio_id)


# ------------------------------------------------------------------ AC-008-02 modificar

@pytest.mark.ac("AC-008-02")
def test_admin_modifica_conserva_datos_y_registra_responsable(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    res = _mod(esc, r.id, local(3, 14, 0))
    n = res.reserva
    assert res.ya_modificada is False
    assert (n.id, n.inicio, n.fin, n.estado) == (r.id, local(3, 14, 0), local(3, 15, 0), "confirmada")
    assert (n.servicio_id, n.tipo_vehiculo_id, n.precio, n.duracion_minutos) == (
        r.servicio_id, r.tipo_vehiculo_id, r.precio, r.duracion_minutos)
    fila = _ultima_fila(esc, r.id)
    assert (fila.estado_anterior, fila.estado_nuevo) == ("confirmada", "confirmada")
    assert fila.responsable_membresia_id == _membresia(esc, _admin(esc))
    # el cupo anterior queda libre
    assert esc.confirmar(local(2, 10, 0), ctx=esc.nuevo_usuario()).reserva.estado == "confirmada"


@pytest.mark.ac("AC-008-02")
def test_preparar_modificacion_del_admin_muestra_antes_y_despues(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    resumen = _prep(esc, r.id, local(3, 14, 0))
    assert (resumen.reserva.inicio, resumen.inicio_nuevo, resumen.fin_nuevo) == (
        local(2, 10, 0), local(3, 14, 0), local(3, 15, 0))
    with pytest.raises(SinCambios):
        _prep(esc, r.id, local(2, 10, 0))


# ------------------------------------------------------------------ AC-008-03 / AC-008-05 estados

@pytest.mark.ac("AC-008-03")
def test_reserva_en_atencion_no_se_modifica_ni_cancela(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    esc.sql("UPDATE reserva SET estado = 'en atencion' WHERE id = :r", r=r.id)
    antes = _datos(esc, r.id)
    for accion in (lambda: _mod(esc, r.id, local(3, 10, 0)), lambda: _prep(esc, r.id, local(3, 10, 0)),
                   lambda: _cx(esc, r.id), lambda: _prep_cx(esc, r.id),
                   lambda: _franjas(esc, r.id, local(3, 10, 0).date())):
        with pytest.raises(ReservaNoModificable):
            accion()
    assert _datos(esc, r.id) == antes and _historial(esc, r.id) == 1


@pytest.mark.ac("AC-008-05")
@pytest.mark.parametrize("estado", ["finalizada", "cancelada"])
def test_reserva_finalizada_o_cancelada_no_se_modifica(esc: Escenario, estado: str):
    r = _crear(esc, local(2, 10, 0))
    esc.sql("UPDATE reserva SET estado = :e WHERE id = :r", e=estado, r=r.id)
    antes = _datos(esc, r.id)
    with pytest.raises(ReservaNoModificable):
        _mod(esc, r.id, local(3, 10, 0))
    with pytest.raises(ReservaNoModificable):
        _prep_cx(esc, r.id)
    assert _datos(esc, r.id) == antes and _historial(esc, r.id) == 1


@pytest.mark.ac("AC-008-05")
def test_finalizada_no_se_cancela_y_cancelada_responde_ya_estaba(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    esc.sql("UPDATE reserva SET estado = 'finalizada' WHERE id = :r", r=r.id)
    with pytest.raises(ReservaNoModificable):
        _cx(esc, r.id)
    r2 = _crear(esc, local(2, 12, 0))
    esc.sql("UPDATE reserva SET estado = 'cancelada' WHERE id = :r", r=r2.id)
    res = _cx(esc, r2.id)
    assert res.ya_cancelada is True and _historial(esc, r2.id) == 1


# ------------------------------------------------------------------ AC-008-06 / AC-008-07 fechas

@pytest.mark.ac("AC-008-06")
def test_nueva_fecha_pasada_o_igual_a_ahora_se_rechaza_un_segundo_despues_se_acepta(esc: Escenario):
    r = _crear(esc, local(0, 14, 0))
    antes = _datos(esc, r.id)
    esc.reloj.fijar(local(0, 10, 0))
    for nuevo in (local(0, 10, 0), local(0, 9, 30)):
        with pytest.raises(InicioEnElPasado):
            _mod(esc, r.id, nuevo)
        with pytest.raises(InicioEnElPasado):
            _prep(esc, r.id, nuevo)
    assert _datos(esc, r.id) == antes and _historial(esc, r.id) == 1
    esc.reloj.fijar(local(0, 10, 0) - timedelta(seconds=1))
    assert _mod(esc, r.id, local(0, 10, 0)).reserva.inicio == local(0, 10, 0)


@pytest.mark.ac("AC-008-07")
def test_cita_original_a_menos_de_2_h_se_modifica(esc: Escenario):
    r = _crear(esc, local(0, 14, 0))
    esc.reloj.fijar(local(0, 13, 0))
    with pytest.raises(FueraDeLimiteCambio):
        esc.reservas.confirmar_modificacion(ModificarReservaCmd(r.id, local(1, 10, 0)), esc.cliente)  # type: ignore[attr-defined]
    assert _mod(esc, r.id, local(1, 10, 0)).reserva.inicio == local(1, 10, 0)


@pytest.mark.ac("AC-008-07")
def test_cita_vencida_sin_atender_se_mueve_o_se_cancela(esc: Escenario):
    r1 = _crear(esc, local(0, 14, 0))
    r2 = _crear(esc, local(0, 16, 0))
    esc.reloj.fijar(local(0, 17, 30))  # ambas citas ya pasaron y siguen confirmadas
    assert _mod(esc, r1.id, local(1, 9, 0)).reserva.inicio == local(1, 9, 0)
    assert _cx(esc, r2.id).reserva.estado == "cancelada"


@pytest.mark.ac("AC-008-07")
def test_nueva_fecha_a_menos_de_2_h_o_a_mas_de_30_dias_se_permite(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    with pytest.raises(FueraDeVentana):  # el cliente no puede
        esc.reservas.confirmar_modificacion(ModificarReservaCmd(r.id, local(0, 9, 0)), esc.cliente)  # type: ignore[attr-defined]
    assert _mod(esc, r.id, local(0, 9, 0)).reserva.inicio == local(0, 9, 0)  # a 1 h de ahora
    assert _mod(esc, r.id, local(45, 11, 0)).reserva.inicio == local(45, 11, 0)  # a 45 dias


@pytest.mark.ac("AC-008-07")
def test_franjas_para_modificar_del_admin_sin_ventana(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    lejos = _franjas(esc, r.id, local(45, 8, 0).date())
    assert len(lejos.inicios) == 19 and lejos.inicios[0] == local(45, 8, 0)  # 08:00..17:00
    esc.reloj.fijar(local(0, 16, 0))
    hoy = _franjas(esc, r.id, local(0, 8, 0).date())
    assert hoy.inicios == (local(0, 16, 30), local(0, 17, 0))  # solo inicios posteriores a ahora
    cliente = esc.reservas.consultar_franjas_para_modificar(  # type: ignore[attr-defined]
        ConsultarFranjasModificarCmd(r.id, local(45, 8, 0).date()), esc.cliente)
    assert cliente.inicios == ()


# ------------------------------------------------------------------ AC-008-04 / AC-008-08 cupo

@pytest.mark.ac("AC-008-04")
def test_sin_cupo_ofrece_hasta_5_alternativas_futuras_y_conserva_la_original(esc: Escenario):
    r = _crear(esc, local(2, 8, 0))
    esc.reservar_directo(local(3, 12, 0))  # ocupa 12:00-13:00 del dia 3
    antes = _datos(esc, r.id)
    with pytest.raises(SinCupo) as exc:
        _mod(esc, r.id, local(3, 12, 0))
    alt = exc.value.alternativas
    assert exc.value.mensaje == "Franja no disponible"
    assert 1 <= len(alt) <= 5 and list(alt) == sorted(alt)
    assert all(a.date() == local(3, 12, 0).date() for a in alt)
    assert local(3, 11, 30) not in alt and local(3, 12, 30) not in alt  # solaparian
    assert _datos(esc, r.id) == antes and _historial(esc, r.id) == 1
    for a in alt:  # toda alternativa se acepta realmente
        assert _prep(esc, r.id, a).inicio_nuevo == a


@pytest.mark.ac("AC-008-04")
def test_alternativas_del_admin_incluyen_inicios_a_menos_de_2_h(esc: Escenario):
    r = _crear(esc, local(2, 8, 0))
    esc.reloj.fijar(local(0, 8, 30))
    esc.reservar_directo(local(0, 10, 0))  # 10:00-11:00 de hoy ocupado
    with pytest.raises(SinCupo) as exc:
        _mod(esc, r.id, local(0, 10, 0))
    alt = exc.value.alternativas
    assert local(0, 9, 30) not in alt  # 09:30-10:30 solapa
    assert local(0, 9, 0) in alt  # a 30 min de ahora: sin ventana minima para el administrador
    assert local(0, 8, 30) not in alt and all(a > local(0, 8, 30) for a in alt)


@pytest.mark.ac("AC-008-08")
def test_la_propia_reserva_no_cuenta_y_un_tercero_si(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))  # 10:00-11:00, 1 puesto
    assert _mod(esc, r.id, local(2, 10, 30)).reserva.fin == local(2, 11, 30)
    r2 = _crear(esc, local(3, 10, 0))
    esc.reservar_directo(local(3, 11, 0), franjas=1)  # tercero 11:00-11:30
    with pytest.raises(SinCupo):
        _mod(esc, r2.id, local(3, 10, 30))
    assert esc.escalar("SELECT inicio FROM reserva WHERE id = :r", r=r2.id) == local(3, 10, 0)


# ------------------------------------------------------------------ AC-008-09 horario

@pytest.mark.ac("AC-008-09")
def test_no_alineada_cruza_cierre_o_dia_sin_atencion_se_rechaza_y_conserva(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    antes = _datos(esc, r.id)
    with pytest.raises(InicioNoAlineado):
        _mod(esc, r.id, local(3, 10, 15))
    with pytest.raises(FueraDeHorario):
        _mod(esc, r.id, local(3, 17, 30))  # 60 min: terminaria 18:30
    dia = local(4, 10, 0)
    esc.sql("DELETE FROM horario_atencion WHERE lavadero_id = :l AND dia_semana = :d", l=esc.lav, d=dia.weekday())
    with pytest.raises(FueraDeHorario):
        _mod(esc, r.id, dia)
    assert _datos(esc, r.id) == antes and _historial(esc, r.id) == 1
    assert _mod(esc, r.id, local(3, 17, 0)).reserva.fin == local(3, 18, 0)  # termina justo al cierre


# ------------------------------------------------------------------ AC-008-10 permisos

def _todas(esc: Escenario, rid, ctx: Contexto):
    return [
        lambda: _mod(esc, rid, local(3, 10, 0), ctx), lambda: _prep(esc, rid, local(3, 10, 0), ctx),
        lambda: _cx(esc, rid, ctx), lambda: _prep_cx(esc, rid, ctx),
        lambda: _franjas(esc, rid, local(3, 10, 0).date(), ctx),
    ]


@pytest.mark.ac("AC-008-10")
@pytest.mark.parametrize("rol", ["cliente", "empleado"])
def test_cliente_o_empleado_no_usan_la_via_del_negocio(esc: Escenario, rol: str):
    r = _crear(esc, local(2, 10, 0))
    ctx = esc.cliente if rol == "cliente" else esc.nuevo_usuario("empleado")  # el cliente es el dueno
    antes = _datos(esc, r.id)
    for accion in _todas(esc, r.id, ctx):
        with pytest.raises(NoAutorizado):
            accion()
    assert _datos(esc, r.id) == antes and _historial(esc, r.id) == 1


@pytest.mark.ac("AC-008-10")
def test_admin_desactivado_es_denegado(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    esc.sql("UPDATE membresia SET activo = false WHERE usuario_id = :u AND lavadero_id = :l",
            u=_admin(esc).usuario_id, l=esc.lav)
    for accion in _todas(esc, r.id, _admin(esc)):
        with pytest.raises(MembresiaDesactivada):
            accion()
    assert _historial(esc, r.id) == 1


# ------------------------------------------------------------------ AC-008-12 idempotencia

@pytest.mark.ac("AC-008-12")
def test_doble_cancelar_y_doble_confirmar_modificacion_sin_filas_extra(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    assert [_mod(esc, r.id, local(3, 10, 0)).ya_modificada, _mod(esc, r.id, local(3, 10, 0)).ya_modificada] == [
        False, True]
    assert _historial(esc, r.id) == 2
    assert [_cx(esc, r.id).ya_cancelada, _cx(esc, r.id).ya_cancelada] == [False, True]
    assert _historial(esc, r.id) == 3


# ------------------------------------------------------------------ AC-008-13 otro lavadero

@pytest.mark.ac("AC-008-13")
def test_reserva_de_otro_lavadero_no_encontrada_y_sin_cambios(esc: Escenario):
    otro = esc.otro_lavadero()
    admin_b = esc.nuevo_usuario("administrador", lav=otro)
    r = _crear(esc, local(2, 10, 0))
    antes = _datos(esc, r.id)
    for accion in _todas(esc, r.id, admin_b):
        with pytest.raises(NoEncontrado):
            accion()
    with pytest.raises(NoEncontrado):  # inexistente: la misma respuesta
        _cx(esc, uuid4())
    assert _datos(esc, r.id) == antes and _historial(esc, r.id) == 1


@pytest.mark.ac("AC-008-13")
def test_cupo_y_alternativas_solo_cuentan_el_lavadero_del_admin(esc: Escenario):
    otro = esc.otro_lavadero()
    srv_b, tipo_b = esc.nuevo_servicio(lav=otro), esc.nuevo_tipo(lav=otro)
    cli_b = esc.nuevo_usuario(lav=otro)
    mem_b = _membresia(esc, cli_b)
    for h in range(8, 18):  # el otro lavadero lleno todo el dia 3
        esc.sql("INSERT INTO reserva (lavadero_id, cliente_membresia_id, servicio_id, tipo_vehiculo_id, inicio, fin, "
                "franjas, duracion_minutos, precio, estado, clave_idempotencia) VALUES (:l,:m,:s,:t,:i,:f,2,60,1000,"
                "'confirmada',:c)", l=otro, m=mem_b, s=srv_b, t=tipo_b, i=local(3, h, 0), f=local(3, h + 1, 0),
                c=f"b{h}")
    r = _crear(esc, local(2, 10, 0))
    assert _mod(esc, r.id, local(3, 12, 0)).reserva.inicio == local(3, 12, 0)
    assert len(_franjas(esc, r.id, local(3, 8, 0).date()).inicios) == 19


# ------------------------------------------------------------------ AC-008-14 confirmar antes de cambiar

@pytest.mark.ac("AC-008-14")
def test_preparar_no_cambia_nada_hasta_confirmar(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    antes = _datos(esc, r.id)
    _prep(esc, r.id, local(3, 10, 0))
    _prep_cx(esc, r.id)
    _franjas(esc, r.id, local(3, 10, 0).date())
    assert _datos(esc, r.id) == antes and _historial(esc, r.id) == 1


# ------------------------------------------------------------------ AC-008-15 / AC-008-18 detalle de la agenda

@pytest.mark.ac("AC-008-15")
def test_admin_gestiona_reservas_de_cualquier_cliente_del_lavadero(esc: Escenario):
    otro_cliente = esc.nuevo_usuario()
    r1 = _crear(esc, local(2, 10, 0))
    r2 = _crear(esc, local(2, 12, 0), ctx=otro_cliente)
    assert _mod(esc, r1.id, local(3, 10, 0)).ya_modificada is False
    assert _cx(esc, r2.id).ya_cancelada is False
    with pytest.raises(NoEncontrado):  # el cliente sigue sin poder tocar la reserva ajena (BR-01)
        esc.reservas.confirmar_cancelacion(r1.id, otro_cliente)  # type: ignore[attr-defined]


@pytest.mark.ac("AC-008-18")
def test_puede_gestionar_solo_admin_y_solo_confirmada(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    det = esc.reservas.obtener_reserva_de_agenda(_admin(esc), r.id)  # type: ignore[attr-defined]
    assert det.puede_gestionar is True and det.cliente_nombre == "U"
    emp = esc.nuevo_usuario("empleado")
    assert esc.reservas.obtener_reserva_de_agenda(emp, r.id).puede_gestionar is False  # type: ignore[attr-defined]
    for estado in ("en atencion", "finalizada"):
        esc.sql("UPDATE reserva SET estado = :e WHERE id = :r", e=estado, r=r.id)
        assert esc.reservas.obtener_reserva_de_agenda(_admin(esc), r.id).puede_gestionar is False  # type: ignore[attr-defined]


@pytest.mark.ac("AC-008-18")
def test_confirmada_vencida_sigue_gestionable(esc: Escenario):
    r = _crear(esc, local(0, 14, 0))
    esc.reloj.fijar(local(0, 17, 0))
    assert esc.reservas.obtener_reserva_de_agenda(_admin(esc), r.id).puede_gestionar is True  # type: ignore[attr-defined]


# ------------------------------------------------------------------ AC-008-16 fallo tecnico

class _RepoQueFalla(ReservaSql):
    def registrar_historial(self, *a, **k):  # type: ignore[no-untyped-def]
        raise ErrorGuardado("fallo simulado")


class _UowQueFalla(ReservasUowSql):
    def __enter__(self):  # type: ignore[no-untyped-def]
        super().__enter__()
        self.repo = _RepoQueFalla(self._s)
        return self


@pytest.mark.ac("AC-008-16")
def test_fallo_tecnico_deja_la_reserva_intacta_sin_historial_parcial(esc: Escenario):
    r = _crear(esc, local(2, 10, 0))
    antes = _datos(esc, r.id)
    args = (lambda: _UowQueFalla(esc.sf), esc.catalogo.lectura, esc.configuracion.lectura,  # type: ignore[attr-defined]
            esc.identidad.autorizacion, esc.reloj)  # type: ignore[attr-defined]
    with pytest.raises(ErrorGuardado):
        ConfirmarModificacion(*args, politica=POLITICA_ADMINISTRADOR)(
            ModificarReservaCmd(r.id, local(3, 10, 0)), _admin(esc))
    with pytest.raises(ErrorGuardado):
        ConfirmarCancelacion(*args, politica=POLITICA_ADMINISTRADOR)(r.id, _admin(esc))
    assert _datos(esc, r.id) == antes and _historial(esc, r.id) == 1


# ------------------------------------------------------------------ AC-008-17 punto de extension del aviso

@pytest.mark.ac("AC-008-17")
def test_resultados_distinguen_cambio_real_para_pedir_el_aviso(esc: Escenario):
    """El handler pide el aviso a NotificacionesApi solo si `ya_modificada`/`ya_cancelada` es False."""
    r = _crear(esc, local(2, 10, 0))
    primera, segunda = _mod(esc, r.id, local(3, 9, 0)), _mod(esc, r.id, local(3, 9, 0))
    assert (primera.ya_modificada, segunda.ya_modificada) == (False, True)
    assert primera.reserva.lavadero_id == esc.lav and primera.reserva.id == r.id
