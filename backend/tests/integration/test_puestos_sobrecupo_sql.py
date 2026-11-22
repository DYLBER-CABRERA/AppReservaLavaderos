"""SPEC-012 contra PostgreSQL real: puestos, sobrecupo y duracion (EditarServicio de SPEC-010)."""
from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

import pytest

from src.modules.catalogo.application import EditarServicioCmd
from src.modules.catalogo.domain.errores import ServicioInvalido
from src.modules.configuracion.application import ConfigurarPuestosCmd, PuestosInvalidos
from src.modules.identidad_acceso.domain.modelo import SinPerfilEnLavadero
from src.modules.reservas.application import SinCupo
from src.shared.errores import NoAutorizado, NoEncontrado
from tests.spec003_helpers import crear_escenario, local


@pytest.fixture
def esc(engine):
    e = crear_escenario(engine, puestos=3)
    e.admin = e.nuevo_usuario("administrador")
    yield e
    e.limpiar()


def _insertar(esc, inicio, estado="confirmada", franjas=1, lav=None, servicio=None, tipo=None, cliente=None):
    """Reserva sembrada con SQL directo en el estado indicado."""
    lav = lav or esc.lav
    c = cliente or esc.cliente
    mem = esc.escalar("SELECT id FROM membresia WHERE usuario_id=:u AND lavadero_id=:l", u=c.usuario_id, l=c.lavadero_id)
    esc.sql(
        "INSERT INTO reserva (lavadero_id, cliente_membresia_id, servicio_id, tipo_vehiculo_id, inicio, fin, "
        "franjas, duracion_minutos, precio, estado, clave_idempotencia) VALUES (:l, :m, :s, :t, :i, :f, :n, :d, "
        "50000, :e, :c)",
        l=lav, m=mem, s=servicio or esc.servicio, t=tipo or esc.tipo, i=inicio,
        f=inicio + timedelta(minutes=30 * franjas), n=franjas, d=30 * franjas, e=estado, c="s12-" + uuid4().hex)


def _puestos(esc) -> int:
    return int(esc.escalar("SELECT puestos FROM lavadero WHERE id=:l", l=esc.lav))  # type: ignore[arg-type]


def _duracion(esc, servicio=None) -> int:
    return int(esc.escalar("SELECT duracion_min FROM servicio WHERE id=:s", s=servicio or esc.servicio))  # type: ignore[arg-type]


# ------------------------------------------------------------------ AC-012-01 / AC-012-02: duracion

@pytest.mark.ac("AC-012-01")
@pytest.mark.parametrize("minutos", [1, 45, 60, 61, 1440])
def test_duracion_valida_se_guarda_y_la_devuelve_el_catalogo(esc, minutos):
    esc.catalogo.editar_servicio(EditarServicioCmd(esc.servicio, "Srv", minutos, None), esc.admin)
    par = esc.catalogo.lectura.par(esc.lav, esc.servicio, esc.tipo)
    assert par.servicio.duracion_min == minutos


@pytest.mark.ac("AC-012-01")
def test_duracion_de_61_minutos_ocupa_3_franjas_al_reservar(esc):
    esc.catalogo.editar_servicio(EditarServicioCmd(esc.servicio, "Srv", 61, None), esc.admin)
    r = esc.confirmar(local(1, 10))
    assert (r.reserva.duracion_minutos, r.reserva.fin - r.reserva.inicio) == (61, timedelta(minutes=90))
    assert int(esc.escalar("SELECT franjas FROM reserva WHERE id=:i", i=r.reserva.id)) == 3  # type: ignore[arg-type]


@pytest.mark.ac("AC-012-02")
@pytest.mark.parametrize("valor", [0, -30, "-5", "abc", "1.5", "", "  ", None, 1441, "99999", True, 2.5])
def test_duracion_invalida_se_rechaza_y_se_conserva_la_anterior(esc, valor):
    with pytest.raises(ServicioInvalido):
        esc.catalogo.editar_servicio(EditarServicioCmd(esc.servicio, "Srv", valor, None), esc.admin)
    assert _duracion(esc) == 60


# ------------------------------------------------------------------ AC-012-03 / AC-012-06: sobrecupo

@pytest.mark.ac("AC-012-03")
def test_reducir_puestos_advierte_las_franjas_en_sobrecupo_sin_tocar_reservas(esc):
    inicio = local(1, 10)
    for _ in range(3):
        _insertar(esc, inicio, franjas=2)  # 10:00-11:00: franjas 10:00 y 10:30 con 3 activas
    r = esc.configuracion.configurar_puestos(ConfigurarPuestosCmd(2), esc.admin)
    assert (r.puestos, r.anterior, r.reducido) == (2, 3, True)
    sobre = esc.reservas.consultar_sobrecupo(esc.admin, 2)
    assert [(f.inicio.hour, f.inicio.minute, f.activas) for f in sobre.franjas] == [(10, 0, 3), (10, 30, 3)]
    assert sobre.franjas[0].inicio.tzinfo is not None and sobre.zona_horaria == "America/Bogota"
    assert esc.escalar("SELECT count(*) FROM reserva WHERE lavadero_id=:l AND estado='confirmada'", l=esc.lav) == 3
    assert esc.escalar("SELECT count(*) FROM historial_estado WHERE lavadero_id=:l", l=esc.lav) == 0  # nada cambio


@pytest.mark.ac("AC-012-06")
def test_solo_cuentan_reservas_activas_futuras_y_igual_a_puestos_no_es_sobrecupo(esc):
    futura = local(2, 9)
    _insertar(esc, futura, "confirmada")
    _insertar(esc, futura, "en atencion")
    for _ in range(3):
        _insertar(esc, futura, "cancelada")
        _insertar(esc, futura, "finalizada")
    for _ in range(4):  # activas pero en el pasado (AHORA = 2030-03-04 08:00 local)
        _insertar(esc, local(0, 6))
    s1 = esc.reservas.consultar_sobrecupo(esc.admin, 1)
    assert [(f.inicio, f.activas) for f in s1.franjas] == [(futura, 2)]
    assert esc.reservas.consultar_sobrecupo(esc.admin, 2).franjas == ()  # activas == puestos nuevos
    assert esc.reservas.consultar_sobrecupo(esc.admin, 50).hay_sobrecupo is False


@pytest.mark.ac("AC-012-06")
def test_sobrecupo_valida_el_rango_de_puestos(esc):
    for malo in (0, 51, "x", None, -1):
        with pytest.raises(PuestosInvalidos):
            esc.reservas.consultar_sobrecupo(esc.admin, malo)


# ------------------------------------------------------------------ AC-012-05: igual o mayor

@pytest.mark.ac("AC-012-05")
def test_igual_es_sin_cambios_y_mayor_se_refleja_de_inmediato_en_la_lectura(esc):
    r = esc.configuracion.configurar_puestos(ConfigurarPuestosCmd("3"), esc.admin)
    assert (r.cambio, _puestos(esc)) == (False, 3)
    r = esc.configuracion.configurar_puestos(ConfigurarPuestosCmd(6), esc.admin)
    assert (r.cambio, r.reducido, r.anterior) == (True, False, 3)
    assert esc.configuracion.lectura.consultar.puestos(esc.lav) == 6 == _puestos(esc)


@pytest.mark.ac("AC-012-05")
def test_los_puestos_nuevos_aplican_a_la_siguiente_reserva_de_spec_003(esc):
    esc.configuracion.configurar_puestos(ConfigurarPuestosCmd(1), esc.admin)
    inicio = local(1, 10)
    esc.confirmar(inicio)
    otro = esc.nuevo_usuario()
    with pytest.raises(SinCupo):
        esc.confirmar(inicio, ctx=otro)
    esc.configuracion.configurar_puestos(ConfigurarPuestosCmd(2), esc.admin)
    assert esc.confirmar(inicio, ctx=otro).reserva.estado == "confirmada"


@pytest.mark.ac("AC-012-04")
@pytest.mark.parametrize("valor", [0, -1, 51, "2.5", "", None, "abc"])
def test_puestos_invalidos_no_cambian_la_base(esc, valor):
    with pytest.raises(PuestosInvalidos):
        esc.configuracion.configurar_puestos(ConfigurarPuestosCmd(valor), esc.admin)
    assert _puestos(esc) == 3


@pytest.mark.ac("AC-012-04")
@pytest.mark.parametrize("valor", [1, 50])
def test_limites_de_puestos_validos_se_guardan(esc, valor):
    esc.configuracion.configurar_puestos(ConfigurarPuestosCmd(valor), esc.admin)
    assert _puestos(esc) == valor


# ------------------------------------------------------------------ AC-012-07: permisos

@pytest.mark.ac("AC-012-07")
@pytest.mark.parametrize("rol", ["empleado", "cliente"])
def test_empleado_y_cliente_no_cambian_puestos_ni_duracion_ni_ven_sobrecupo(esc, rol):
    ctx = esc.nuevo_usuario(rol)
    with pytest.raises(NoAutorizado):
        esc.configuracion.configurar_puestos(ConfigurarPuestosCmd(9), ctx)
    with pytest.raises(NoAutorizado):
        esc.catalogo.editar_servicio(EditarServicioCmd(esc.servicio, "Srv", 15, None), ctx)
    with pytest.raises(NoAutorizado):
        esc.reservas.consultar_sobrecupo(ctx, 1)
    assert (_puestos(esc), _duracion(esc)) == (3, 60)


@pytest.mark.ac("AC-012-07")
def test_usuario_sin_perfil_en_el_lavadero_se_deniega(esc):
    ajeno = esc.nuevo_usuario("administrador", lav=esc.otro_lavadero())
    ctx = type(ajeno)(ajeno.usuario_id, esc.lav, ajeno.rol)  # administrador de B actuando en A
    with pytest.raises(SinPerfilEnLavadero):
        esc.configuracion.configurar_puestos(ConfigurarPuestosCmd(9), ctx)
    assert _puestos(esc) == 3


# ------------------------------------------------------------------ AC-012-08: otro lavadero

@pytest.mark.ac("AC-012-08")
def test_puestos_y_sobrecupo_solo_afectan_al_lavadero_del_administrador(esc):
    b = esc.otro_lavadero(puestos=3)
    admin_b = esc.nuevo_usuario("administrador", lav=b)
    cliente_b = esc.nuevo_usuario("cliente", lav=b)
    srv_b, tipo_b = esc.nuevo_servicio(lav=b), esc.nuevo_tipo(lav=b)
    esc.tarifa(srv_b, tipo_b, lav=b)
    inicio = local(1, 10)
    for _ in range(5):
        _insertar(esc, inicio, lav=b, servicio=srv_b, tipo=tipo_b, cliente=cliente_b)
    _insertar(esc, inicio)
    esc.configuracion.configurar_puestos(ConfigurarPuestosCmd(7), esc.admin)
    assert _puestos(esc) == 7
    assert esc.escalar("SELECT puestos FROM lavadero WHERE id=:l", l=b) == 3
    assert esc.reservas.consultar_sobrecupo(esc.admin, 1).franjas == ()  # A tiene 1 activa; las 5 de B no cuentan
    assert [f.activas for f in esc.reservas.consultar_sobrecupo(admin_b, 1).franjas] == [5]


@pytest.mark.ac("AC-012-08")
def test_editar_la_duracion_de_un_servicio_de_otro_lavadero_responde_no_encontrado(esc):
    b = esc.otro_lavadero()
    srv_b = esc.nuevo_servicio(30, lav=b)
    with pytest.raises(NoEncontrado):
        esc.catalogo.editar_servicio(EditarServicioCmd(srv_b, "Srv", 99, None), esc.admin)
    assert _duracion(esc, srv_b) == 30


# ------------------------------------------------------------------ AC-012-10: reservas existentes intactas

@pytest.mark.ac("AC-012-10")
def test_cambiar_duracion_y_puestos_no_altera_reservas_existentes(esc):
    r = esc.confirmar(local(1, 10)).reserva
    esc.confirmar(local(1, 10), ctx=esc.nuevo_usuario())
    antes = esc.escalar(
        "SELECT (duracion_minutos, fin, precio, estado, franjas)::text FROM reserva WHERE id=:i", i=r.id)
    esc.catalogo.editar_servicio(EditarServicioCmd(esc.servicio, "Srv", 150, None), esc.admin)
    esc.tarifa(esc.servicio, esc.tipo, 99000)
    esc.configuracion.configurar_puestos(ConfigurarPuestosCmd(1), esc.admin)  # reduce: no cancela (BR-23)
    despues = esc.escalar(
        "SELECT (duracion_minutos, fin, precio, estado, franjas)::text FROM reserva WHERE id=:i", i=r.id)
    assert antes == despues
    assert (r.duracion_minutos, str(r.precio)) == (60, "50000.00")
    assert esc.escalar("SELECT count(*) FROM reserva WHERE lavadero_id=:l AND estado='confirmada'", l=esc.lav) == 2
    # la nueva reserva si usa 150 min = 5 franjas y el precio nuevo
    nueva = esc.confirmar(local(2, 10), ctx=esc.nuevo_usuario()).reserva
    assert (nueva.duracion_minutos, str(nueva.precio), nueva.fin - nueva.inicio) == (
        150, "99000.00", timedelta(minutes=150))
