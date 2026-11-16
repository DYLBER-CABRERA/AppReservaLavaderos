"""SPEC-013 contra PostgreSQL real: cambio de rol, historial, acceso inmediato, concurrencia, otro lavadero."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from src.bootstrap.container import componer_identidad
from src.modules.identidad_acceso.application import (
    DesactivarEmpleadoCmd,
    EstadoInicio,
    IniciarBotCmd,
    RegistrarClienteCmd,
    VincularEmpleadoCmd,
)
from src.modules.identidad_acceso.domain.modelo import (
    EmpleadoYaVinculado,
    MembresiaDesactivada,
    SinPerfilEnLavadero,
)
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado, NoEncontrado

TG = 920_000_000 + (uuid4().int % 1_000_000) * 100


@pytest.fixture
def mundo(engine):
    with engine.begin() as cx:
        a = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('A13') RETURNING id")).scalar_one()
        b = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('B13') RETURNING id")).scalar_one()
        adm = cx.execute(
            text("INSERT INTO usuario (telegram_id, nombre) VALUES (:t,'Admin') RETURNING id"), {"t": TG}
        ).scalar_one()
        adm_b = cx.execute(
            text("INSERT INTO usuario (telegram_id, nombre) VALUES (:t,'AdminB') RETURNING id"), {"t": TG + 1}
        ).scalar_one()
        for u, lav in ((adm, a), (adm_b, b)):
            cx.execute(
                text("INSERT INTO membresia (usuario_id, lavadero_id, rol) VALUES (:u,:l,'administrador')"),
                {"u": u, "l": lav},
            )
    api = componer_identidad(sessionmaker(engine, expire_on_commit=False))
    yield api, Contexto(adm, a, Rol.ADMINISTRADOR), Contexto(adm_b, b, Rol.ADMINISTRADOR), engine
    with engine.begin() as cx:
        cx.execute(text("DELETE FROM membresia WHERE lavadero_id IN (:a,:b)"), {"a": a, "b": b})
        cx.execute(text("DELETE FROM usuario WHERE telegram_id BETWEEN :i AND :f"), {"i": TG, "f": TG + 99})
        cx.execute(text("DELETE FROM lavadero WHERE id IN (:a,:b)"), {"a": a, "b": b})


def _n(eng, sql, **p):
    with eng.connect() as cx:
        return cx.execute(text(sql), p).scalar_one()


@pytest.mark.ac("AC-013-01")
def test_cliente_a_empleado_conserva_membresia_e_historial(mundo):
    api, ca, _cb, eng = mundo
    p = api.registrar_cliente(RegistrarClienteCmd(TG + 10, ca.lavadero_id, "Ana"))
    sql = "SELECT id FROM membresia WHERE usuario_id=:u AND lavadero_id=:l"
    mem_id = _n(eng, sql, u=p.usuario_id, l=ca.lavadero_id)
    r = api.vincular_empleado(VincularEmpleadoCmd(TG + 10), ca)
    assert r.accion == "cambiar_rol" and r.empleado.usuario_id == p.usuario_id and r.empleado.nombre == "Ana"
    with eng.connect() as cx:
        fila = cx.execute(
            text("SELECT id, rol, activo FROM membresia WHERE usuario_id=:u AND lavadero_id=:l"),
            {"u": p.usuario_id, "l": ca.lavadero_id},
        ).all()
    assert [(f.id, f.rol, f.activo) for f in fila] == [(mem_id, "empleado", True)]  # misma fila: reservas intactas
    assert api.resolver_contexto(TG + 10, ca.lavadero_id).rol is Rol.EMPLEADO


@pytest.mark.ac("AC-013-01")
def test_id_sin_perfil_se_vincula_y_luego_entra_con_el_enlace(mundo):
    api, ca, _cb, _eng = mundo
    r = api.vincular_empleado(VincularEmpleadoCmd(str(TG + 11)), ca)
    assert r.accion == "crear" and r.empleado.nombre == f"Empleado {TG + 11}"
    ini = api.iniciar_bot(IniciarBotCmd(TG + 11, str(ca.lavadero_id)))
    assert ini.estado is EstadoInicio.RECONOCIDO and ini.rol is Rol.EMPLEADO


@pytest.mark.ac("AC-013-03")
def test_ya_vinculado_no_duplica(mundo):
    api, ca, _cb, eng = mundo
    api.vincular_empleado(VincularEmpleadoCmd(TG + 12), ca)
    with pytest.raises(EmpleadoYaVinculado):
        api.vincular_empleado(VincularEmpleadoCmd(TG + 12), ca)
    sql = "SELECT count(*) FROM membresia WHERE lavadero_id=:l AND rol='empleado'"
    assert _n(eng, sql, l=ca.lavadero_id) == 1


@pytest.mark.ac("AC-013-03")
def test_vinculaciones_concurrentes_un_solo_exito(mundo):
    api, ca, _cb, eng = mundo

    def intento(_):
        try:
            return api.vincular_empleado(VincularEmpleadoCmd(TG + 13), ca).accion
        except EmpleadoYaVinculado:
            return "ya"

    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(intento, range(8)))
    assert res.count("ya") == 7 and res.count("crear") == 1
    sql = "SELECT count(*) FROM membresia WHERE lavadero_id=:l AND rol='empleado'"
    assert _n(eng, sql, l=ca.lavadero_id) == 1


@pytest.mark.ac("AC-013-02")
def test_desactivado_pierde_acceso_de_inmediato_y_se_reactiva(mundo):
    api, ca, _cb, _eng = mundo
    r = api.vincular_empleado(VincularEmpleadoCmd(TG + 14), ca)
    ctx_e = api.resolver_contexto(TG + 14, ca.lavadero_id)
    api.autorizacion.exigir(ctx_e, Rol.EMPLEADO)
    d = api.desactivar_empleado(DesactivarEmpleadoCmd(r.empleado.usuario_id), ca)
    assert not d.activo and d.nombre == r.empleado.nombre
    with pytest.raises(MembresiaDesactivada):  # el ctx de la sesion vieja deja de servir
        api.autorizacion.exigir(ctx_e, Rol.EMPLEADO)
    with pytest.raises(MembresiaDesactivada):
        api.resolver_contexto(TG + 14, ca.lavadero_id)
    assert api.vincular_empleado(VincularEmpleadoCmd(TG + 14), ca).accion == "reactivar"
    api.autorizacion.exigir(ctx_e, Rol.EMPLEADO)


@pytest.mark.ac("AC-013-02")
def test_otro_lavadero_no_ve_ni_desactiva(mundo):
    api, ca, cb, _eng = mundo
    r = api.vincular_empleado(VincularEmpleadoCmd(TG + 15), ca)
    with pytest.raises(NoEncontrado):  # admin de B no desactiva al empleado de A
        api.desactivar_empleado(DesactivarEmpleadoCmd(r.empleado.usuario_id), cb)
    assert [e.telegram_id for e in api.listar_empleados(cb).items] == []
    assert [e.telegram_id for e in api.listar_empleados(ca).items] == [TG + 15]
    api.autorizacion.exigir(api.resolver_contexto(TG + 15, ca.lavadero_id), Rol.EMPLEADO)  # sigue activo
    ajeno = Contexto(ca.usuario_id, cb.lavadero_id, Rol.ADMINISTRADOR)  # admin de A operando en B
    with pytest.raises(SinPerfilEnLavadero):
        api.vincular_empleado(VincularEmpleadoCmd(TG + 16), ajeno)
    # el mismo ID puede ser cliente en B y empleado en A (rol por lavadero, DEC-018)
    api.registrar_cliente(RegistrarClienteCmd(TG + 15, cb.lavadero_id, "X"))
    assert api.resolver_contexto(TG + 15, cb.lavadero_id).rol is Rol.CLIENTE


@pytest.mark.ac("AC-013-01")
def test_solo_administrador_y_listado_paginado(mundo):
    api, ca, _cb, _eng = mundo
    for i in range(12):
        api.vincular_empleado(VincularEmpleadoCmd(TG + 20 + i, f"Emp{i:02d}"), ca)
    p = api.listar_empleados(ca, 0, 5)
    assert p.total_items == 12 and p.total_paginas == 3 and p.items[0].nombre == "Emp00"
    ctx_e = api.resolver_contexto(TG + 20, ca.lavadero_id)
    for caso in (
        lambda: api.listar_empleados(ctx_e),
        lambda: api.vincular_empleado(VincularEmpleadoCmd(TG + 50), ctx_e),
        lambda: api.desactivar_empleado(DesactivarEmpleadoCmd(ctx_e.usuario_id), ctx_e),
    ):
        with pytest.raises(NoAutorizado):
            caso()


@pytest.mark.ac("AC-013-04")
def test_miid_no_requiere_perfil(mundo):
    api, *_ = mundo
    assert api.obtener_mi_id(TG + 99) == TG + 99
