"""SPEC-006 contra PostgreSQL real: listado paginado en SQL y detalle de "Mis reservas"."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from src.modules.catalogo.application import EditarServicioCmd
from src.modules.identidad_acceso.domain.modelo import MembresiaDesactivada, SinPerfilEnLavadero
from src.modules.reservas.application import EstadoReserva, VistaReservas
from src.modules.reservas.infrastructure.sql import ReservasUowSql
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado, NoEncontrado
from tests.spec003_helpers import crear_escenario, local


@pytest.fixture
def esc(engine):
    e = crear_escenario(engine, puestos=3)
    yield e
    e.limpiar()


def _insertar(esc, cliente, inicio, estado="confirmada", franjas=2, lav=None, servicio=None, tipo=None,
              precio=50000) -> UUID:
    lav = lav or esc.lav
    mem = esc.escalar("SELECT id FROM membresia WHERE usuario_id=:u AND lavadero_id=:l", u=cliente.usuario_id, l=lav)
    return esc._uno(  # engine.begin(): confirma la insercion
        "INSERT INTO reserva (lavadero_id, cliente_membresia_id, servicio_id, tipo_vehiculo_id, inicio, fin, "
        "franjas, duracion_minutos, precio, estado, clave_idempotencia) VALUES (:l, :m, :s, :t, :i, :f, :n, :d, "
        ":p, :e, :c) RETURNING id",
        l=lav, m=mem, s=servicio or esc.servicio, t=tipo or esc.tipo, i=inicio,
        f=inicio + timedelta(minutes=30 * franjas), n=franjas, d=30 * franjas, p=precio, e=estado,
        c="s06-" + uuid4().hex)  # type: ignore[return-value]


def _ids(pagina) -> list[UUID]:
    return [r.id for r in pagina.items]


def _listar(esc, ctx=None, vista=VistaReservas.HISTORIAL, pagina=0, tamano=5):
    return esc.reservas.listar_mis_reservas(ctx or esc.cliente, vista, pagina, tamano)


# ------------------------------------------------------------------ AC-006-01 paginacion en SQL

@pytest.mark.ac("AC-006-01")
def test_historial_pagina_de_a_5_y_pagina_fuera_de_rango_muestra_la_ultima(esc):
    creadas = [_insertar(esc, esc.cliente, local(d, 9)) for d in range(1, 13)]  # d=1..12, una por dia
    paginas = [_listar(esc, pagina=n) for n in range(3)]
    assert [len(p.items) for p in paginas] == [5, 5, 2]
    assert [(p.total_paginas, p.total_items) for p in paginas] == [(3, 12)] * 3
    vistas = [i for p in paginas for i in _ids(p)]
    assert vistas == list(reversed(creadas))  # descendente por inicio, sin repetidos ni omitidos
    ultima = _listar(esc, pagina=99)
    assert (ultima.pagina, _ids(ultima)) == (2, _ids(paginas[2]))
    assert _listar(esc, pagina=-4).pagina == 0


# ------------------------------------------------------------------ AC-006-02 solo propias

@pytest.mark.ac("AC-006-02")
def test_cliente_solo_ve_sus_reservas_no_las_de_otro_cliente_ni_las_de_otro_lavadero(esc):
    otro = esc.nuevo_usuario()
    propia = _insertar(esc, esc.cliente, local(1, 9))
    _insertar(esc, otro, local(1, 11))
    b = esc.otro_lavadero()
    srv_b, tipo_b = esc.nuevo_servicio(lav=b), esc.nuevo_tipo(lav=b)
    esc.tarifa(srv_b, tipo_b, lav=b)
    # mismo usuario (mismo perfil de Telegram) con membresia tambien en B: DEC-018 / BR-17
    esc.sql("INSERT INTO membresia (usuario_id, lavadero_id, rol) VALUES (:u, :l, 'cliente')",
            u=esc.cliente.usuario_id, l=b)
    en_b = _insertar(esc, Contexto(esc.cliente.usuario_id, b, Rol.CLIENTE), local(1, 13), lav=b,
                     servicio=srv_b, tipo=tipo_b)
    assert _ids(_listar(esc)) == [propia]
    assert _ids(_listar(esc, Contexto(esc.cliente.usuario_id, b, Rol.CLIENTE))) == [en_b]
    assert [r.id for r in _listar(esc, otro).items] != [propia]
    assert _listar(esc, otro).total_items == 1


# ------------------------------------------------------------------ AC-006-03 vacio

@pytest.mark.ac("AC-006-03")
@pytest.mark.parametrize("vista", list(VistaReservas))
def test_cliente_sin_reservas_obtiene_pagina_vacia_en_cada_vista(esc, vista):
    p = _listar(esc, vista=vista)
    assert (p.items, p.total_items, p.total_paginas, p.pagina) == ((), 0, 1, 0)


# ------------------------------------------------------------------ AC-006-04 orden y estados

@pytest.mark.ac("AC-006-04")
def test_historial_incluye_todos_los_estados_ordenado_por_inicio_descendente(esc):
    ids = {e: _insertar(esc, esc.cliente, local(i + 1, 9), e.value) for i, e in enumerate(EstadoReserva)}
    p = _listar(esc)
    assert _ids(p) == [ids[EstadoReserva.CANCELADA], ids[EstadoReserva.FINALIZADA],
                       ids[EstadoReserva.EN_ATENCION], ids[EstadoReserva.CONFIRMADA]]
    assert [r.estado for r in p.items] == ["cancelada", "finalizada", "en atencion", "confirmada"]
    r = p.items[0]
    assert (r.servicio_nombre, r.tipo_vehiculo_nombre, r.precio) == ("Srv", "Tipo", Decimal("50000.00"))
    assert r.inicio.utcoffset() == timedelta(hours=-5) and r.zona_horaria == "America/Bogota"


@pytest.mark.ac("AC-006-04")
def test_empate_de_inicio_se_resuelve_por_id_de_forma_estable(esc):
    for _ in range(4):
        _insertar(esc, esc.cliente, local(1, 9))
    a, b = _ids(_listar(esc, tamano=2, pagina=0)), _ids(_listar(esc, tamano=2, pagina=1))
    todo = a + b
    assert todo == sorted(todo) and len(set(todo)) == 4  # mismo inicio: id ascendente, sin solapar paginas


# ------------------------------------------------------------------ AC-006-05 solo realizadas

@pytest.mark.ac("AC-006-05")
def test_solo_realizadas_lista_unicamente_finalizadas(esc):
    fin1 = _insertar(esc, esc.cliente, local(1, 9), "finalizada")
    fin2 = _insertar(esc, esc.cliente, local(2, 9), "finalizada")
    for e in ("confirmada", "en atencion", "cancelada"):
        _insertar(esc, esc.cliente, local(3, 9), e)
    p = _listar(esc, vista=VistaReservas.REALIZADAS)
    assert (_ids(p), p.total_items) == ([fin2, fin1], 2)
    assert _listar(esc).total_items == 5  # "Ver todas"


@pytest.mark.ac("AC-006-05")
def test_solo_realizadas_sin_resultados_esta_vacio(esc):
    _insertar(esc, esc.cliente, local(1, 9), "confirmada")
    assert _listar(esc, vista=VistaReservas.REALIZADAS).items == ()


# ------------------------------------------------------------------ AC-006-06 proximas

@pytest.mark.ac("AC-006-06")
def test_proximas_solo_activas_que_no_terminaron_por_inicio_ascendente(esc):
    esc.reloj.fijar(local(0, 12))  # 12:00 hora local
    lejana = _insertar(esc, esc.cliente, local(5, 9))
    en_curso = _insertar(esc, esc.cliente, local(0, 11), franjas=4)  # 11:00-13:00: aun no termino
    en_atencion = _insertar(esc, esc.cliente, local(2, 9), "en atencion")
    _insertar(esc, esc.cliente, local(0, 10), franjas=4)  # 10:00-12:00: fin == ahora, ya termino
    _insertar(esc, esc.cliente, local(0, 9))  # termino
    for e in ("cancelada", "finalizada"):
        _insertar(esc, esc.cliente, local(3, 9), e)
    _insertar(esc, esc.nuevo_usuario(), local(1, 9))  # de otro cliente
    p = _listar(esc, vista=VistaReservas.PROXIMAS)
    assert _ids(p) == [en_curso, en_atencion, lejana]
    assert p.total_items == 3


@pytest.mark.ac("AC-006-06")
def test_proximas_sin_reservas_esta_vacio_y_pagina(esc):
    assert _listar(esc, vista=VistaReservas.PROXIMAS).items == ()
    for d in range(1, 8):
        _insertar(esc, esc.cliente, local(d, 9))
    p0, p1 = (_listar(esc, vista=VistaReservas.PROXIMAS, pagina=n) for n in (0, 1))
    assert (len(p0.items), len(p1.items), p0.total_paginas) == (5, 2, 2)
    assert [r.inicio for r in p0.items + p1.items] == sorted(r.inicio for r in p0.items + p1.items)


# ------------------------------------------------------------------ AC-006-07 detalle

@pytest.mark.ac("AC-006-07")
def test_detalle_de_una_reserva_propia_con_todos_sus_datos(esc):
    creada = esc.confirmar(local(1, 10), observaciones="Lavar tapiceria").reserva
    d = esc.reservas.obtener_mi_reserva(esc.cliente, creada.id)
    assert (d.servicio_nombre, d.tipo_vehiculo_nombre) == ("Srv", "Tipo")
    assert (d.inicio, d.fin) == (local(1, 10), local(1, 11))
    assert (d.duracion_minutos, d.precio, d.estado, d.observaciones) == (
        60, Decimal("50000.00"), "confirmada", "Lavar tapiceria")
    assert d.zona_horaria == "America/Bogota"


@pytest.mark.ac("AC-006-07")
def test_detalle_sin_observaciones_las_devuelve_vacias(esc):
    rid = _insertar(esc, esc.cliente, local(1, 9))
    assert esc.reservas.obtener_mi_reserva(esc.cliente, rid).observaciones is None


# ------------------------------------------------------------------ AC-006-08 aislamiento

@pytest.mark.ac("AC-006-08")
def test_reserva_de_otro_cliente_o_de_otro_lavadero_responde_no_encontrado(esc):
    otro = esc.nuevo_usuario()
    ajena = _insertar(esc, otro, local(1, 9))
    b = esc.otro_lavadero()
    srv_b, tipo_b = esc.nuevo_servicio(lav=b), esc.nuevo_tipo(lav=b)
    cliente_b = esc.nuevo_usuario(lav=b)
    de_b = _insertar(esc, cliente_b, local(1, 9), lav=b, servicio=srv_b, tipo=tipo_b)
    for rid in (ajena, de_b, uuid4()):
        with pytest.raises(NoEncontrado):
            esc.reservas.obtener_mi_reserva(esc.cliente, rid)
    with pytest.raises(NoEncontrado):  # el cliente de B tampoco ve la de A
        esc.reservas.obtener_mi_reserva(cliente_b, ajena)
    assert esc.reservas.obtener_mi_reserva(otro, ajena).id == ajena


@pytest.mark.ac("AC-006-08")
def test_repositorio_filtra_por_lavadero_y_bloquea_la_reserva(esc):
    rid = _insertar(esc, esc.cliente, local(1, 9))
    b = esc.otro_lavadero()
    with ReservasUowSql(esc.sf) as uow:
        assert uow.repo.obtener(esc.lav, rid, bloquear=True).id == rid
        assert uow.repo.obtener(b, rid) is None
        assert uow.repo.obtener(esc.lav, uuid4()) is None
        mem = esc.escalar("SELECT id FROM membresia WHERE usuario_id=:u AND lavadero_id=:l",
                          u=esc.cliente.usuario_id, l=esc.lav)
        assert uow.repo.listar_por_cliente(b, mem) == [] and uow.repo.contar_por_cliente(b, mem) == 0
        assert uow.repo.contar_por_cliente(esc.lav, mem) == 1


# ------------------------------------------------------------------ AC-006-09 permisos

@pytest.mark.ac("AC-006-09")
@pytest.mark.parametrize("rol", ["empleado", "administrador"])
def test_empleado_y_administrador_no_usan_mis_reservas(esc, rol):
    rid = _insertar(esc, esc.cliente, local(1, 9))
    ctx = esc.nuevo_usuario(rol)
    with pytest.raises(NoAutorizado):
        _listar(esc, ctx)
    with pytest.raises(NoAutorizado):
        esc.reservas.obtener_mi_reserva(ctx, rid)


@pytest.mark.ac("AC-006-09")
def test_sin_perfil_o_con_membresia_desactivada_se_deniega(esc):
    sin_perfil = Contexto(uuid4(), esc.lav, Rol.CLIENTE)
    with pytest.raises(SinPerfilEnLavadero):
        _listar(esc, sin_perfil)
    baja = esc.nuevo_usuario()
    esc.sql("UPDATE membresia SET activo = false WHERE usuario_id = :u AND lavadero_id = :l",
            u=baja.usuario_id, l=esc.lav)
    with pytest.raises(MembresiaDesactivada):
        _listar(esc, baja)


# ------------------------------------------------------------------ AC-006-11 snapshot

@pytest.mark.ac("AC-006-11")
def test_reserva_conserva_precio_y_duracion_aunque_el_catalogo_cambie_o_se_desactive(esc):
    creada = esc.confirmar(local(1, 10)).reserva  # 60 min, 50000
    admin = esc.nuevo_usuario("administrador")
    esc.catalogo.editar_servicio(EditarServicioCmd(esc.servicio, "Nuevo nombre", 150, None), admin)
    esc.tarifa(esc.servicio, esc.tipo, 99000)
    esc.catalogo.desactivar_servicio(esc.servicio, admin)
    esc.catalogo.desactivar_tipo(esc.tipo, admin)
    d = esc.reservas.obtener_mi_reserva(esc.cliente, creada.id)
    item = _listar(esc).items[0]
    for x in (d, item):
        assert (x.servicio_nombre, x.tipo_vehiculo_nombre) == ("Nuevo nombre", "Tipo")
        assert (x.duracion_minutos, x.precio, x.fin - x.inicio) == (60, Decimal("50000.00"), timedelta(hours=1))
