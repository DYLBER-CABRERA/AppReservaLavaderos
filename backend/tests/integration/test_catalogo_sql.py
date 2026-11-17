"""SPEC-010 contra PostgreSQL real (adaptador SQL, API de lectura, reservas futuras intactas)."""
from __future__ import annotations

import time as reloj
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from src.bootstrap.container import componer_catalogo, componer_identidad
from src.modules.catalogo.application import CrearServicioCmd, EditarServicioCmd
from src.modules.catalogo.domain.errores import ErrorGuardado, ServicioInvalido
from src.modules.catalogo.infrastructure.sql import CatalogoUowSql
from src.modules.identidad_acceso.domain.modelo import SinPerfilEnLavadero
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado, NoEncontrado


@pytest.fixture
def mundo(engine):
    tg_base = 940_000_000 + (uuid4().int % 50_000_000) * 10
    with engine.begin() as cx:
        a = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('CatA') RETURNING id")).scalar_one()
        b = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('CatB') RETURNING id")).scalar_one()
        ids = {}
        for i, (nombre, lav, rol) in enumerate(
            (("AdminA", a, "administrador"), ("AdminB", b, "administrador"), ("CliA", a, "cliente"))
        ):
            u = cx.execute(
                text("INSERT INTO usuario (telegram_id, nombre) VALUES (:t, :n) RETURNING id"),
                {"t": tg_base + i, "n": nombre},
            ).scalar_one()
            cx.execute(
                text("INSERT INTO membresia (usuario_id, lavadero_id, rol) VALUES (:u, :l, :r)"),
                {"u": u, "l": lav, "r": rol},
            )
            ids[nombre] = (u, lav, rol)
    sf = sessionmaker(engine, expire_on_commit=False)
    api = componer_catalogo(sf, componer_identidad(sf))
    ctx = {n: Contexto(u, lav, Rol(r)) for n, (u, lav, r) in ids.items()}
    return api, ctx["AdminA"], ctx["AdminB"], ctx["CliA"], a, b, engine, sf


@pytest.mark.ac("AC-010-02")
@pytest.mark.ac("AC-010-04")
def test_crear_editar_listar_se_persisten(mundo):
    api, ca, _cb, _cc, a, _b, eng, _sf = mundo
    s = api.crear_servicio(CrearServicioCmd(" Lavado  basico ", 45, "Exterior"), ca)
    api.editar_servicio(EditarServicioCmd(s.id, "Lavado completo", "60", None), ca)
    with eng.connect() as cx:
        fila = cx.execute(
            text("SELECT nombre, descripcion, duracion_min, activo, lavadero_id FROM servicio WHERE id = :i"),
            {"i": s.id},
        ).one()
    assert tuple(fila) == ("Lavado completo", None, 60, True, a)
    assert [x.id for x in api.listar_servicios(ca).items] == [s.id]


@pytest.mark.ac("AC-010-03")
def test_duracion_invalida_no_llega_a_la_base(mundo):
    api, ca, _cb, _cc, a, _b, eng, _sf = mundo
    for dur in (0, -1, "x", None):
        with pytest.raises(ServicioInvalido):
            api.crear_servicio(CrearServicioCmd("X", dur), ca)
    with eng.connect() as cx:
        n = cx.execute(text("SELECT count(*) FROM servicio WHERE lavadero_id = :l"), {"l": a}).scalar_one()
    assert n == 0


@pytest.mark.ac("AC-010-01")
def test_desactivar_con_reservas_futuras_no_las_toca(mundo):
    """DEC-016: la reserva futura sigue confirmada y con el servicio; el servicio sale de los activos."""
    api, ca, _cb, cc, a, _b, eng, _sf = mundo
    s = api.crear_servicio(CrearServicioCmd("Pulido", 90), ca)
    otro = api.crear_servicio(CrearServicioCmd("Aspirado", 30), ca)
    with eng.begin() as cx:
        tv = cx.execute(
            text("INSERT INTO tipo_vehiculo (lavadero_id, nombre) VALUES (:l, 'Auto') RETURNING id"), {"l": a}
        ).scalar_one()
        mem = cx.execute(
            text("SELECT id FROM membresia WHERE usuario_id = :u AND lavadero_id = :l"),
            {"u": cc.usuario_id, "l": a},
        ).scalar_one()
        inicio = datetime.now(UTC) + timedelta(days=3)
        rid = cx.execute(
            text(
                "INSERT INTO reserva (lavadero_id, cliente_membresia_id, servicio_id, tipo_vehiculo_id, inicio, fin, "
                "franjas, precio, clave_idempotencia) VALUES (:l, :m, :s, :t, :i, :f, 3, 10, :k) RETURNING id"
            ),
            {"l": a, "m": mem, "s": s.id, "t": tv, "i": inicio, "f": inicio + timedelta(minutes=90), "k": str(uuid4())},
        ).scalar_one()
    api.desactivar_servicio(s.id, ca)
    with eng.connect() as cx:
        estado, sid = cx.execute(text("SELECT estado, servicio_id FROM reserva WHERE id = :i"), {"i": rid}).one()
    assert (estado, sid) == ("confirmada", s.id)
    assert [x.id for x in api.lectura.servicios_activos(a)] == [otro.id]
    assert api.lectura.servicio(a, s.id).activo is False  # sigue resoluble para la reserva existente
    assert api.activar_servicio(s.id, ca).activo is True


@pytest.mark.ac("AC-010-06")
def test_otro_lavadero_sql(mundo):
    api, ca, cb, _cc, a, b, eng, _sf = mundo
    s = api.crear_servicio(CrearServicioCmd("De A", 30), ca)
    for llamada in (
        lambda: api.ver_servicio(s.id, cb),
        lambda: api.editar_servicio(EditarServicioCmd(s.id, "Hack", 5), cb),
        lambda: api.desactivar_servicio(s.id, cb),
        lambda: api.activar_servicio(s.id, cb),
        lambda: api.lectura.servicio(b, s.id),
    ):
        with pytest.raises(NoEncontrado):
            llamada()
    with pytest.raises(SinPerfilEnLavadero):
        api.desactivar_servicio(s.id, Contexto(cb.usuario_id, a, Rol.ADMINISTRADOR))
    assert api.listar_servicios(cb).total_items == 0
    assert api.lectura.servicios_activos(b) == [] and api.lectura.servicios_por_ids(b, {s.id}) == {}
    with eng.connect() as cx:
        fila = cx.execute(text("SELECT nombre, activo FROM servicio WHERE id = :i"), {"i": s.id}).one()
    assert tuple(fila) == ("De A", True)


@pytest.mark.ac("BR-04")
def test_cliente_no_opera_el_catalogo(mundo):
    api, ca, _cb, cc, _a, _b, _e, _sf = mundo
    s = api.crear_servicio(CrearServicioCmd("A", 30), ca)
    with pytest.raises(NoAutorizado):
        api.crear_servicio(CrearServicioCmd("B", 30), cc)
    with pytest.raises(NoAutorizado):
        api.desactivar_servicio(s.id, cc)


@pytest.mark.ac("AC-010-02")
def test_error_al_guardar_se_informa_y_permite_reintentar(mundo):
    """Flujo de excepcion HU-A02: un fallo real de SQL (FK) da ErrorGuardado y el reintento funciona."""
    api, ca, _cb, _cc, _a, _b, _e, sf = mundo
    with CatalogoUowSql(sf) as uow, pytest.raises(ErrorGuardado):
        uow.servicios.crear(uuid4(), "X", None, 30)  # lavadero inexistente
    assert api.listar_servicios(ca).total_items == 0
    assert api.crear_servicio(CrearServicioCmd("X", 30), ca).activo


@pytest.mark.ac("RNF-010-01")
def test_rendimiento_catalogo_max_1_5s(mundo):
    api, ca, _cb, _cc, a, _b, _e, _sf = mundo
    s = api.crear_servicio(CrearServicioCmd("Base", 30), ca)
    peor = 0.0
    for op in (
        lambda: api.crear_servicio(CrearServicioCmd("Nuevo", 20), ca),
        lambda: api.editar_servicio(EditarServicioCmd(s.id, "Base2", 40), ca),
        lambda: api.desactivar_servicio(s.id, ca),
        lambda: api.activar_servicio(s.id, ca),
        lambda: api.listar_servicios(ca),
        lambda: api.lectura.servicios_activos(a),
    ):
        t0 = reloj.perf_counter()
        op()
        peor = max(peor, reloj.perf_counter() - t0)
    assert peor <= 1.5
