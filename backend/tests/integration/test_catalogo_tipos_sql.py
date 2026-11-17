"""SPEC-011 contra PostgreSQL real: tipos de vehiculo, tarifas (upsert), API de lectura, otro lavadero."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from threading import Barrier, Thread
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from src.bootstrap.container import componer_catalogo, componer_identidad
from src.modules.catalogo.application import (
    CrearServicioCmd,
    CrearTipoVehiculoCmd,
    DefinirTarifaCmd,
    EditarTipoVehiculoCmd,
)
from src.modules.catalogo.domain.errores import ErrorGuardado, PrecioInvalido, TipoVehiculoInvalido
from src.modules.catalogo.infrastructure.sql import CatalogoUowSql
from src.modules.identidad_acceso.domain.modelo import SinPerfilEnLavadero
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado, NoEncontrado


@pytest.fixture
def mundo(engine):
    tg_base = 940_000_000 + (uuid4().int % 50_000_000) * 10
    with engine.begin() as cx:
        a = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('TipA') RETURNING id")).scalar_one()
        b = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('TipB') RETURNING id")).scalar_one()
        ids = {}
        for i, (nombre, lav, rol) in enumerate(
            (("AdminA", a, "administrador"), ("AdminB", b, "administrador"),
             ("CliA", a, "cliente"), ("EmpA", a, "empleado"))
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
    return api, ctx, a, b, engine, sf


def _precio_bd(eng, s, t):
    with eng.connect() as cx:
        return cx.execute(
            text("SELECT precio FROM tarifa WHERE servicio_id = :s AND tipo_vehiculo_id = :t"),
            {"s": s, "t": t},
        ).scalars().all()


@pytest.mark.ac("AC-011-04")
@pytest.mark.ac("AC-011-06")
def test_crear_editar_listar_tipo_se_persiste(mundo):
    api, c, a, _b, eng, _sf = mundo
    t = api.crear_tipo(CrearTipoVehiculoCmd("  Carro   sedan "), c["AdminA"])
    api.crear_tipo(CrearTipoVehiculoCmd("Carro sedan"), c["AdminA"])  # repetido permitido (DEC-025)
    api.editar_tipo(EditarTipoVehiculoCmd(t.id, "Camioneta"), c["AdminA"])
    with eng.connect() as cx:
        fila = cx.execute(
            text("SELECT nombre, activo, lavadero_id FROM tipo_vehiculo WHERE id = :i"), {"i": t.id}
        ).one()
    assert tuple(fila) == ("Camioneta", True, a)
    assert api.listar_tipos(c["AdminA"]).total_items == 2


@pytest.mark.ac("AC-011-05")
def test_nombre_invalido_no_llega_a_la_base(mundo):
    api, c, a, _b, eng, _sf = mundo
    for n in (None, "", "   ", "x" * 121):
        with pytest.raises(TipoVehiculoInvalido):
            api.crear_tipo(CrearTipoVehiculoCmd(n), c["AdminA"])
    t = api.crear_tipo(CrearTipoVehiculoCmd("Ok"), c["AdminA"])
    with pytest.raises(TipoVehiculoInvalido):
        api.editar_tipo(EditarTipoVehiculoCmd(t.id, "z" * 121), c["AdminA"])
    with eng.connect() as cx:
        nombres = cx.execute(text("SELECT nombre FROM tipo_vehiculo WHERE lavadero_id = :l"), {"l": a}).scalars().all()
    assert nombres == ["Ok"]
    assert len(api.crear_tipo(CrearTipoVehiculoCmd("y" * 120), c["AdminA"]).nombre) == 120


@pytest.mark.ac("AC-011-01")
def test_desactivar_con_reservas_futuras_no_las_toca(mundo):
    """DEC-016: la reserva futura sigue confirmada y con el tipo; el tipo sale de los activos."""
    api, c, a, _b, eng, _sf = mundo
    s = api.crear_servicio(CrearServicioCmd("Pulido", 90), c["AdminA"])
    t = api.crear_tipo(CrearTipoVehiculoCmd("Auto"), c["AdminA"])
    otro = api.crear_tipo(CrearTipoVehiculoCmd("Moto"), c["AdminA"])
    api.definir_tarifa(DefinirTarifaCmd(s.id, t.id, 10000), c["AdminA"])
    with eng.begin() as cx:
        mem = cx.execute(
            text("SELECT id FROM membresia WHERE usuario_id = :u AND lavadero_id = :l"),
            {"u": c["CliA"].usuario_id, "l": a},
        ).scalar_one()
        inicio = datetime.now(UTC) + timedelta(days=3)
        rid = cx.execute(
            text(
                "INSERT INTO reserva (lavadero_id, cliente_membresia_id, servicio_id, tipo_vehiculo_id, inicio, fin, "
                "franjas, precio, clave_idempotencia) VALUES (:l, :m, :s, :t, :i, :f, 3, 10000, :k) RETURNING id"
            ),
            {"l": a, "m": mem, "s": s.id, "t": t.id, "i": inicio, "f": inicio + timedelta(minutes=90), "k": str(uuid4())},
        ).scalar_one()
    api.desactivar_tipo(t.id, c["AdminA"])
    with eng.connect() as cx:
        estado, tid, precio = cx.execute(
            text("SELECT estado, tipo_vehiculo_id, precio FROM reserva WHERE id = :i"), {"i": rid}
        ).one()
    assert (estado, tid, precio) == ("confirmada", t.id, Decimal(10000))
    assert [x.id for x in api.lectura.tipos_activos(a)] == [otro.id]
    assert api.lectura.tipo_vehiculo(a, t.id).activo is False


@pytest.mark.ac("AC-011-07")
def test_activar_desactivar_idempotentes_y_reversibles_sql(mundo):
    api, c, a, _b, eng, _sf = mundo
    t = api.crear_tipo(CrearTipoVehiculoCmd("Moto"), c["AdminA"])
    for _ in range(2):
        assert api.desactivar_tipo(t.id, c["AdminA"]).activo is False
    assert api.lectura.tipos_activos(a) == []
    for _ in range(2):
        assert api.activar_tipo(t.id, c["AdminA"]).activo is True
    assert [x.id for x in api.lectura.tipos_activos(a)] == [t.id]
    with eng.connect() as cx:
        assert cx.execute(text("SELECT count(*) FROM tipo_vehiculo WHERE id = :i"), {"i": t.id}).scalar_one() == 1


@pytest.mark.ac("AC-011-02")
@pytest.mark.ac("AC-011-08")
def test_definir_y_reemplazar_tarifa_una_sola_fila_y_reserva_conserva_precio(mundo):
    api, c, a, _b, eng, _sf = mundo
    s = api.crear_servicio(CrearServicioCmd("Lavado", 30), c["AdminA"])
    t = api.crear_tipo(CrearTipoVehiculoCmd("Carro"), c["AdminA"])
    r = api.definir_tarifa(DefinirTarifaCmd(s.id, t.id, "20000"), c["AdminA"])
    assert r.precio == Decimal(20000)
    with eng.begin() as cx:
        mem = cx.execute(
            text("SELECT id FROM membresia WHERE usuario_id = :u AND lavadero_id = :l"),
            {"u": c["CliA"].usuario_id, "l": a},
        ).scalar_one()
        ini = datetime.now(UTC) + timedelta(days=3)
        rid = cx.execute(
            text(
                "INSERT INTO reserva (lavadero_id, cliente_membresia_id, servicio_id, tipo_vehiculo_id, inicio, fin, "
                "franjas, precio, clave_idempotencia) VALUES (:l, :m, :s, :t, :i, :f, 1, 20000, :k) RETURNING id"
            ),
            {"l": a, "m": mem, "s": s.id, "t": t.id, "i": ini, "f": ini + timedelta(minutes=30), "k": str(uuid4())},
        ).scalar_one()
    api.definir_tarifa(DefinirTarifaCmd(s.id, t.id, 25000), c["AdminA"])
    assert _precio_bd(eng, s.id, t.id) == [Decimal("25000.00")]
    assert api.lectura.tarifa(a, s.id, t.id).precio == Decimal(25000)
    with eng.connect() as cx:
        assert cx.execute(text("SELECT precio FROM reserva WHERE id = :i"), {"i": rid}).scalar_one() == Decimal(20000)


@pytest.mark.ac("AC-011-08")
def test_definir_tarifa_concurrente_sobre_el_mismo_par_deja_una_fila(mundo):
    api, c, _a, _b, eng, _sf = mundo
    s = api.crear_servicio(CrearServicioCmd("Lavado", 30), c["AdminA"])
    t = api.crear_tipo(CrearTipoVehiculoCmd("Carro"), c["AdminA"])
    n = 8
    barrera, errores = Barrier(n), []

    def tarea(p: int) -> None:
        try:
            barrera.wait()
            api.definir_tarifa(DefinirTarifaCmd(s.id, t.id, 1000 + p), c["AdminA"])
        except Exception as exc:  # pragma: no cover - solo si falla
            errores.append(exc)

    hilos = [Thread(target=tarea, args=(i,)) for i in range(n)]
    [h.start() for h in hilos]
    [h.join() for h in hilos]
    assert errores == []
    filas = _precio_bd(eng, s.id, t.id)
    assert len(filas) == 1 and 1000 <= filas[0] < 1000 + n


@pytest.mark.ac("AC-011-03")
@pytest.mark.ac("AC-011-10")
def test_precio_invalido_no_llega_a_la_base_ni_pisa_el_vigente(mundo):
    api, c, _a, _b, eng, _sf = mundo
    s = api.crear_servicio(CrearServicioCmd("Lavado", 30), c["AdminA"])
    t = api.crear_tipo(CrearTipoVehiculoCmd("Carro"), c["AdminA"])
    for p in (-1, 0, "x", None, 12.5, "12.5", 10_000_001):
        with pytest.raises(PrecioInvalido):
            api.definir_tarifa(DefinirTarifaCmd(s.id, t.id, p), c["AdminA"])
    assert _precio_bd(eng, s.id, t.id) == []
    api.definir_tarifa(DefinirTarifaCmd(s.id, t.id, 10_000_000), c["AdminA"])
    with pytest.raises(PrecioInvalido):
        api.definir_tarifa(DefinirTarifaCmd(s.id, t.id, 0), c["AdminA"])
    assert _precio_bd(eng, s.id, t.id) == [Decimal("10000000.00")]


@pytest.mark.ac("AC-011-09")
def test_par_sin_tarifa_explicito_y_consulta_por_servicio(mundo):
    api, c, a, _b, _e, _sf = mundo
    s = api.crear_servicio(CrearServicioCmd("Lavado", 30), c["AdminA"])
    t1 = api.crear_tipo(CrearTipoVehiculoCmd("Carro"), c["AdminA"])
    t2 = api.crear_tipo(CrearTipoVehiculoCmd("Moto"), c["AdminA"])
    api.definir_tarifa(DefinirTarifaCmd(s.id, t1.id, 20000), c["AdminA"])
    par = api.lectura.tarifa(a, s.id, t2.id)
    assert par.precio is None and not par.definida
    assert {f.tipo.id: f.precio for f in api.consultar_tarifas_servicio(s.id, c["AdminA"]).items} == {
        t1.id: Decimal(20000), t2.id: None,
    }


@pytest.mark.ac("AC-011-11")
def test_tarifa_de_servicio_y_tipo_inactivos_se_guarda_y_se_conserva(mundo):
    api, c, a, _b, _e, _sf = mundo
    s = api.crear_servicio(CrearServicioCmd("Lavado", 30), c["AdminA"])
    t = api.crear_tipo(CrearTipoVehiculoCmd("Carro"), c["AdminA"])
    api.desactivar_servicio(s.id, c["AdminA"])
    api.desactivar_tipo(t.id, c["AdminA"])
    api.definir_tarifa(DefinirTarifaCmd(s.id, t.id, 9000), c["AdminA"])
    api.definir_tarifa(DefinirTarifaCmd(s.id, t.id, 9500), c["AdminA"])
    assert api.lectura.tarifa(a, s.id, t.id).precio == Decimal(9500)
    assert not api.lectura.servicio(a, s.id).activo and not api.lectura.tipo_vehiculo(a, t.id).activo
    api.activar_servicio(s.id, c["AdminA"])
    api.activar_tipo(t.id, c["AdminA"])
    assert api.lectura.tarifa(a, s.id, t.id).precio == Decimal(9500)


@pytest.mark.ac("AC-011-12")
def test_otro_lavadero_tipos_y_tarifas_sql(mundo):
    api, c, a, b, eng, _sf = mundo
    sa = api.crear_servicio(CrearServicioCmd("De A", 30), c["AdminA"])
    sb = api.crear_servicio(CrearServicioCmd("De B", 30), c["AdminB"])
    ta = api.crear_tipo(CrearTipoVehiculoCmd("Tipo A"), c["AdminA"])
    tb = api.crear_tipo(CrearTipoVehiculoCmd("Tipo B"), c["AdminB"])
    api.definir_tarifa(DefinirTarifaCmd(sa.id, ta.id, 5000), c["AdminA"])
    cb = c["AdminB"]
    for llamada in (
        lambda: api.ver_tipo(ta.id, cb),
        lambda: api.editar_tipo(EditarTipoVehiculoCmd(ta.id, "Hack"), cb),
        lambda: api.desactivar_tipo(ta.id, cb),
        lambda: api.activar_tipo(ta.id, cb),
        lambda: api.lectura.tipo_vehiculo(b, ta.id),
        lambda: api.consultar_tarifas_servicio(sa.id, cb),
        lambda: api.definir_tarifa(DefinirTarifaCmd(sa.id, tb.id, 1), cb),  # servicio ajeno
        lambda: api.definir_tarifa(DefinirTarifaCmd(sb.id, ta.id, 1), cb),  # tipo ajeno
        lambda: api.definir_tarifa(DefinirTarifaCmd(sa.id, ta.id, 1), cb),  # par ajeno completo
    ):
        with pytest.raises(NoEncontrado):
            llamada()
    with pytest.raises(NoEncontrado):  # A con un recurso de B
        api.definir_tarifa(DefinirTarifaCmd(sa.id, tb.id, 1), c["AdminA"])
    with pytest.raises(SinPerfilEnLavadero):
        api.desactivar_tipo(ta.id, Contexto(cb.usuario_id, a, Rol.ADMINISTRADOR))
    assert api.listar_tipos(cb).total_items == 1 and api.lectura.tipos_activos(b)[0].id == tb.id
    assert api.lectura.tarifa(b, sa.id, ta.id).definida is False
    with eng.connect() as cx:
        assert cx.execute(text("SELECT nombre, activo FROM tipo_vehiculo WHERE id = :i"), {"i": ta.id}).one() == ("Tipo A", True)
        assert cx.execute(text("SELECT count(*) FROM tarifa")).scalar_one() >= 1
    assert _precio_bd(eng, sa.id, ta.id) == [Decimal("5000.00")]
    assert _precio_bd(eng, sa.id, tb.id) == [] and _precio_bd(eng, sb.id, ta.id) == []


@pytest.mark.ac("AC-011-12")
def test_cliente_y_empleado_no_operan_tipos_ni_tarifas_sql(mundo):
    api, c, _a, _b, _e, _sf = mundo
    s = api.crear_servicio(CrearServicioCmd("Lavado", 30), c["AdminA"])
    t = api.crear_tipo(CrearTipoVehiculoCmd("Carro"), c["AdminA"])
    for rol in ("CliA", "EmpA"):
        x = c[rol]
        for llamada in (
            lambda x=x: api.crear_tipo(CrearTipoVehiculoCmd("X"), x),
            lambda x=x: api.editar_tipo(EditarTipoVehiculoCmd(t.id, "X"), x),
            lambda x=x: api.desactivar_tipo(t.id, x),
            lambda x=x: api.activar_tipo(t.id, x),
            lambda x=x: api.listar_tipos(x),
            lambda x=x: api.definir_tarifa(DefinirTarifaCmd(s.id, t.id, 1000), x),
            lambda x=x: api.consultar_tarifas_servicio(s.id, x),
        ):
            with pytest.raises(NoAutorizado):
                llamada()
    assert api.ver_tipo(t.id, c["AdminA"]).activo is True


@pytest.mark.ac("AC-011-04")
def test_error_al_guardar_tipo_y_tarifa_se_informa_y_permite_reintentar(mundo):
    """Flujos de excepcion HU-A03/HU-A04: un fallo real de SQL (FK) da ErrorGuardado."""
    _api, _c, _a, _b, _e, sf = mundo
    with CatalogoUowSql(sf) as uow, pytest.raises(ErrorGuardado):
        uow.tipos.crear(uuid4(), "X")  # lavadero inexistente
    with CatalogoUowSql(sf) as uow, pytest.raises(ErrorGuardado):
        uow.tarifas.guardar(uuid4(), uuid4(), uuid4(), Decimal(1000))
