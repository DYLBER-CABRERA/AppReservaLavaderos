"""SPEC-011 con repositorios en memoria (dominio + casos de uso): tipos de vehiculo y tarifas."""
from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from src.modules.catalogo.application import (
    ActivarTipoVehiculo,
    ConsultarCatalogo,
    ConsultarTarifasServicio,
    CrearTipoVehiculo,
    CrearTipoVehiculoCmd,
    DefinirTarifa,
    DefinirTarifaCmd,
    DesactivarTipoVehiculo,
    EditarTipoVehiculo,
    EditarTipoVehiculoCmd,
    ListarTiposVehiculo,
    VerTipoVehiculo,
    validar_precio,
)
from src.modules.catalogo.domain.errores import PrecioInvalido, TipoVehiculoInvalido
from src.modules.catalogo.domain.modelo import Servicio, Tarifa, TipoVehiculo
from src.modules.identidad_acceso.application import Autorizacion
from src.modules.identidad_acceso.domain.modelo import Membresia, SinPerfilEnLavadero
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado, NoEncontrado

LAV_A, LAV_B = uuid4(), uuid4()


class _Servicios:
    def __init__(self) -> None:
        self.datos: dict[UUID, Servicio] = {}

    def obtener(self, lav, sid, bloquear=False):
        s = self.datos.get(sid)
        return s if s and s.lavadero_id == lav else None


class _Tipos:
    def __init__(self) -> None:
        self.datos: dict[UUID, TipoVehiculo] = {}

    def obtener(self, lav, tid, bloquear=False):
        t = self.datos.get(tid)
        return t if t and t.lavadero_id == lav else None

    def listar(self, lav, solo_activos=False):
        r = [t for t in self.datos.values() if t.lavadero_id == lav and (t.activo or not solo_activos)]
        return sorted(r, key=lambda t: (t.nombre.lower(), t.id))

    def crear(self, lav, nombre):
        t = TipoVehiculo(uuid4(), lav, nombre, True)
        self.datos[t.id] = t
        return t

    def actualizar_nombre(self, lav, tid, nombre):
        t = replace(self.datos[tid], nombre=nombre)
        self.datos[tid] = t
        return t

    def establecer_activo(self, lav, tid, activo):
        t = replace(self.datos[tid], activo=activo)
        self.datos[tid] = t
        return t


class _Tarifas:
    def __init__(self) -> None:
        self.datos: dict[tuple[UUID, UUID], Tarifa] = {}

    def obtener(self, lav, sid, tid):
        t = self.datos.get((sid, tid))
        return t if t and t.lavadero_id == lav else None

    def listar_por_servicio(self, lav, sid):
        return [t for (s, _), t in self.datos.items() if s == sid and t.lavadero_id == lav]

    def guardar(self, lav, sid, tid, precio):
        t = Tarifa(lav, sid, tid, precio)
        self.datos[(sid, tid)] = t
        return t


class _Uow:
    def __init__(self, servicios, tipos, tarifas) -> None:
        self.servicios, self.tipos, self.tarifas = servicios, tipos, tarifas

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def commit(self):
        return None


class _IdUow:
    def __init__(self, membresias):
        self.membresias = self
        self.m = membresias

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def obtener(self, u, lav):
        return self.m.get((u, lav))


@pytest.fixture
def mundo():
    srv, tip, tar = _Servicios(), _Tipos(), _Tarifas()
    mem: dict = {}
    admin, cli, emp, admin_b = uuid4(), uuid4(), uuid4(), uuid4()
    mem[(admin, LAV_A)] = Membresia(uuid4(), admin, LAV_A, Rol.ADMINISTRADOR, True)
    mem[(cli, LAV_A)] = Membresia(uuid4(), cli, LAV_A, Rol.CLIENTE, True)
    mem[(emp, LAV_A)] = Membresia(uuid4(), emp, LAV_A, Rol.EMPLEADO, True)
    mem[(admin_b, LAV_B)] = Membresia(uuid4(), admin_b, LAV_B, Rol.ADMINISTRADOR, True)
    autz = Autorizacion(lambda: _IdUow(mem))

    def uow():
        return _Uow(srv, tip, tar)

    api = {
        "crear": CrearTipoVehiculo(uow, autz), "editar": EditarTipoVehiculo(uow, autz),
        "desactivar": DesactivarTipoVehiculo(uow, autz), "activar": ActivarTipoVehiculo(uow, autz),
        "ver": VerTipoVehiculo(uow, autz), "listar": ListarTiposVehiculo(uow, autz),
        "definir": DefinirTarifa(uow, autz), "tarifas": ConsultarTarifasServicio(uow, autz),
        "lectura": ConsultarCatalogo(uow),
    }

    def servicio(lav, nombre="Lavado", activo=True):
        s = Servicio(uuid4(), lav, nombre, None, 30, activo)
        srv.datos[s.id] = s
        return s

    return {
        "api": api, "srv": srv, "tip": tip, "tar": tar, "servicio": servicio,
        "adm": Contexto(admin, LAV_A, Rol.ADMINISTRADOR), "cli": Contexto(cli, LAV_A, Rol.CLIENTE),
        "emp": Contexto(emp, LAV_A, Rol.EMPLEADO), "adm_b": Contexto(admin_b, LAV_B, Rol.ADMINISTRADOR),
    }


# ---------------------------------------------------------------- tipos de vehiculo

@pytest.mark.ac("AC-011-04")
def test_crear_tipo_activo_y_normalizado(mundo):
    t = mundo["api"]["crear"](CrearTipoVehiculoCmd("  Moto   grande "), mundo["adm"])
    assert (t.nombre, t.activo, t.lavadero_id) == ("Moto grande", True, LAV_A)
    assert mundo["tip"].datos[t.id].lavadero_id == LAV_A


@pytest.mark.ac("AC-011-04")
def test_nombres_repetidos_permitidos(mundo):
    api, adm = mundo["api"], mundo["adm"]
    a = api["crear"](CrearTipoVehiculoCmd("Carro"), adm)
    b = api["crear"](CrearTipoVehiculoCmd("Carro"), adm)
    assert a.id != b.id and api["listar"](adm).total_items == 2


@pytest.mark.ac("AC-011-05")
@pytest.mark.parametrize("nombre", [None, "", "   ", "x" * 121, "a\x00b"])
def test_nombre_invalido_al_crear_no_guarda(mundo, nombre):
    with pytest.raises(TipoVehiculoInvalido):
        mundo["api"]["crear"](CrearTipoVehiculoCmd(nombre), mundo["adm"])
    assert mundo["tip"].datos == {}


@pytest.mark.ac("AC-011-05")
def test_nombre_limite_120_valido(mundo):
    assert len(mundo["api"]["crear"](CrearTipoVehiculoCmd("x" * 120), mundo["adm"]).nombre) == 120


@pytest.mark.ac("AC-011-05")
@pytest.mark.ac("AC-011-06")
def test_editar_reemplaza_nombre_y_edicion_invalida_conserva(mundo):
    api, adm = mundo["api"], mundo["adm"]
    t = api["crear"](CrearTipoVehiculoCmd("Carro"), adm)
    api["desactivar"](t.id, adm)
    e = api["editar"](EditarTipoVehiculoCmd(t.id, " Camioneta "), adm)
    assert (e.nombre, e.activo) == ("Camioneta", False)  # no toca activo
    for malo in ("", "y" * 121):
        with pytest.raises(TipoVehiculoInvalido):
            api["editar"](EditarTipoVehiculoCmd(t.id, malo), adm)
    assert api["ver"](t.id, adm).nombre == "Camioneta"


@pytest.mark.ac("AC-011-01")
@pytest.mark.ac("AC-011-07")
def test_desactivar_activar_idempotentes_reversibles(mundo):
    api, adm = mundo["api"], mundo["adm"]
    t = api["crear"](CrearTipoVehiculoCmd("Moto"), adm)
    otro = api["crear"](CrearTipoVehiculoCmd("Carro"), adm)
    assert api["desactivar"](t.id, adm).activo is False
    assert api["desactivar"](t.id, adm).activo is False  # idempotente
    assert [x.id for x in api["lectura"].tipos_activos(LAV_A)] == [otro.id]
    assert api["lectura"].tipo_vehiculo(LAV_A, t.id).activo is False  # incluye inactivos por id
    assert api["activar"](t.id, adm).activo is True
    assert api["activar"](t.id, adm).activo is True
    assert {x.id for x in api["lectura"].tipos_activos(LAV_A)} == {t.id, otro.id}
    assert t.id in mundo["tip"].datos  # no se elimina


@pytest.mark.ac("AC-011-01")
def test_desactivar_no_consulta_reservas_y_conserva_tarifas(mundo):
    """DEC-016: el uow de catalogo ni siquiera expone reservas; las tarifas del tipo se conservan."""
    api, adm = mundo["api"], mundo["adm"]
    s = mundo["servicio"](LAV_A)
    t = api["crear"](CrearTipoVehiculoCmd("Moto"), adm)
    api["definir"](DefinirTarifaCmd(s.id, t.id, 15000), adm)
    api["desactivar"](t.id, adm)
    assert mundo["tar"].obtener(LAV_A, s.id, t.id).precio == Decimal(15000)
    assert not hasattr(_Uow(None, None, None), "reservas")


def test_listar_tipos_incluye_inactivos_y_pagina(mundo):
    api, adm = mundo["api"], mundo["adm"]
    ids = [api["crear"](CrearTipoVehiculoCmd(f"T{n:02d}"), adm).id for n in range(12)]
    api["desactivar"](ids[0], adm)
    p0 = api["listar"](adm)
    assert p0.total_items == 12 and len(p0.items) == 10 and p0.items[0].activo is False
    assert len(api["listar"](adm, 1).items) == 2


# ---------------------------------------------------------------- precio

@pytest.mark.ac("AC-011-02")
@pytest.mark.parametrize(("entrada", "esperado"), [(1, 1), ("1", 1), (" 15000 ", 15000), (10_000_000, 10_000_000), ("10000000", 10_000_000)])
def test_precio_valido(entrada, esperado):
    p = validar_precio(entrada)
    assert p == Decimal(esperado) and isinstance(p, Decimal)


@pytest.mark.ac("AC-011-03")
@pytest.mark.parametrize("precio", [-1, 0, "-5", "0", "abc", "", "   ", None, True, "12a", "1e3"])
def test_precio_negativo_cero_o_no_numerico(precio):
    with pytest.raises(PrecioInvalido):
        validar_precio(precio)


@pytest.mark.ac("AC-011-10")
@pytest.mark.parametrize("precio", [1.5, 100.0, "1.5", "1,5", "15.000", "15,000", "$15000", Decimal("10.5"), 10_000_001, "10000001", "٣٠٠٠"])
def test_precio_no_entero_o_sobre_el_maximo(precio):
    with pytest.raises(PrecioInvalido):
        validar_precio(precio)


# ---------------------------------------------------------------- tarifas

@pytest.mark.ac("AC-011-02")
def test_definir_tarifa_registra_el_par(mundo):
    api, adm = mundo["api"], mundo["adm"]
    s = mundo["servicio"](LAV_A)
    t = api["crear"](CrearTipoVehiculoCmd("Carro"), adm)
    r = api["definir"](DefinirTarifaCmd(s.id, t.id, "20000"), adm)
    assert (r.servicio_id, r.tipo_vehiculo_id, r.precio) == (s.id, t.id, Decimal(20000))
    par = api["lectura"].tarifa(LAV_A, s.id, t.id)
    assert par.definida and par.precio == Decimal(20000)
    assert mundo["tar"].datos[(s.id, t.id)].lavadero_id == LAV_A


@pytest.mark.ac("AC-011-03")
@pytest.mark.ac("AC-011-10")
@pytest.mark.parametrize("precio", [-1, 0, "x", None, 1.5, "1.5", 10_000_001])
def test_tarifa_invalida_no_guarda_ni_pisa(mundo, precio):
    api, adm = mundo["api"], mundo["adm"]
    s = mundo["servicio"](LAV_A)
    t = api["crear"](CrearTipoVehiculoCmd("Carro"), adm)
    with pytest.raises(PrecioInvalido):
        api["definir"](DefinirTarifaCmd(s.id, t.id, precio), adm)
    assert mundo["tar"].datos == {}
    api["definir"](DefinirTarifaCmd(s.id, t.id, 5000), adm)
    with pytest.raises(PrecioInvalido):
        api["definir"](DefinirTarifaCmd(s.id, t.id, precio), adm)
    assert mundo["tar"].datos[(s.id, t.id)].precio == Decimal(5000)


@pytest.mark.ac("AC-011-08")
def test_editar_tarifa_reemplaza_el_valor(mundo):
    api, adm = mundo["api"], mundo["adm"]
    s = mundo["servicio"](LAV_A)
    t = api["crear"](CrearTipoVehiculoCmd("Carro"), adm)
    api["definir"](DefinirTarifaCmd(s.id, t.id, 20000), adm)
    api["definir"](DefinirTarifaCmd(s.id, t.id, 25000), adm)
    assert len(mundo["tar"].datos) == 1
    assert api["lectura"].tarifa(LAV_A, s.id, t.id).precio == Decimal(25000)


@pytest.mark.ac("AC-011-09")
def test_par_sin_tarifa_se_informa_explicitamente(mundo):
    api, adm = mundo["api"], mundo["adm"]
    s = mundo["servicio"](LAV_A)
    t1 = api["crear"](CrearTipoVehiculoCmd("Carro"), adm)
    t2 = api["crear"](CrearTipoVehiculoCmd("Moto"), adm)
    api["definir"](DefinirTarifaCmd(s.id, t1.id, 20000), adm)
    par = api["lectura"].tarifa(LAV_A, s.id, t2.id)
    assert par.precio is None and par.definida is False
    filas = {f.tipo.id: f.precio for f in api["tarifas"](s.id, adm).items}
    assert filas == {t1.id: Decimal(20000), t2.id: None}


@pytest.mark.ac("AC-011-11")
def test_tarifa_con_servicio_o_tipo_inactivo_se_guarda_y_se_conserva(mundo):
    api, adm = mundo["api"], mundo["adm"]
    s = mundo["servicio"](LAV_A, activo=False)
    t = api["crear"](CrearTipoVehiculoCmd("Carro"), adm)
    api["desactivar"](t.id, adm)
    api["definir"](DefinirTarifaCmd(s.id, t.id, 12000), adm)
    api["definir"](DefinirTarifaCmd(s.id, t.id, 13000), adm)
    par = api["lectura"].tarifa(LAV_A, s.id, t.id)
    assert par.precio == Decimal(13000)
    # el llamador ve ambos inactivos y por tanto no ofrece el par
    assert api["lectura"].tipo_vehiculo(LAV_A, t.id).activo is False
    assert t.id not in {x.id for x in api["lectura"].tipos_activos(LAV_A)}
    api["activar"](t.id, adm)
    assert api["lectura"].tarifa(LAV_A, s.id, t.id).precio == Decimal(13000)  # se conserva


# ---------------------------------------------------------------- autorizacion y otro lavadero

@pytest.mark.ac("AC-011-12")
def test_otro_lavadero_tipos(mundo):
    api, adm, adm_b = mundo["api"], mundo["adm"], mundo["adm_b"]
    t = api["crear"](CrearTipoVehiculoCmd("De A"), adm)
    for llamada in (
        lambda: api["ver"](t.id, adm_b),
        lambda: api["editar"](EditarTipoVehiculoCmd(t.id, "Hack"), adm_b),
        lambda: api["desactivar"](t.id, adm_b),
        lambda: api["activar"](t.id, adm_b),
        lambda: api["lectura"].tipo_vehiculo(LAV_B, t.id),
    ):
        with pytest.raises(NoEncontrado):
            llamada()
    with pytest.raises(SinPerfilEnLavadero):
        api["desactivar"](t.id, Contexto(adm_b.usuario_id, LAV_A, Rol.ADMINISTRADOR))
    assert api["listar"](adm_b).total_items == 0 and api["lectura"].tipos_activos(LAV_B) == []
    assert mundo["tip"].datos[t.id] == TipoVehiculo(t.id, LAV_A, "De A", True)


@pytest.mark.ac("AC-011-12")
def test_otro_lavadero_tarifas_par_mixto_no_cambia_nada(mundo):
    api, adm, adm_b = mundo["api"], mundo["adm"], mundo["adm_b"]
    sa, sb = mundo["servicio"](LAV_A), mundo["servicio"](LAV_B)
    ta = api["crear"](CrearTipoVehiculoCmd("Carro"), adm)
    tb = api["crear"](CrearTipoVehiculoCmd("Moto"), adm_b)
    for cmd, ctx in (
        (DefinirTarifaCmd(sb.id, ta.id, 1000), adm_b),  # tipo de A en lavadero B
        (DefinirTarifaCmd(sa.id, tb.id, 1000), adm_b),  # servicio de A en lavadero B
        (DefinirTarifaCmd(sa.id, tb.id, 1000), adm),  # tipo de B en lavadero A
        (DefinirTarifaCmd(sb.id, ta.id, 1000), adm),  # servicio de B en lavadero A
        (DefinirTarifaCmd(uuid4(), ta.id, 1000), adm),  # inexistente
    ):
        with pytest.raises(NoEncontrado):
            api["definir"](cmd, ctx)
    assert mundo["tar"].datos == {}
    api["definir"](DefinirTarifaCmd(sa.id, ta.id, 7000), adm)
    with pytest.raises(NoEncontrado):
        api["tarifas"](sa.id, adm_b)
    assert api["lectura"].tarifa(LAV_B, sa.id, ta.id).definida is False  # B no ve tarifas de A
    assert mundo["tar"].datos[(sa.id, ta.id)].precio == Decimal(7000)


@pytest.mark.ac("AC-011-12")
@pytest.mark.ac("BR-04")
def test_solo_el_administrador_opera_tipos_y_tarifas(mundo):
    api, adm = mundo["api"], mundo["adm"]
    t = api["crear"](CrearTipoVehiculoCmd("Carro"), adm)
    s = mundo["servicio"](LAV_A)
    for ctx in (mundo["cli"], mundo["emp"]):
        for llamada in (
            lambda ctx=ctx: api["crear"](CrearTipoVehiculoCmd("X"), ctx),
            lambda ctx=ctx: api["editar"](EditarTipoVehiculoCmd(t.id, "X"), ctx),
            lambda ctx=ctx: api["desactivar"](t.id, ctx),
            lambda ctx=ctx: api["activar"](t.id, ctx),
            lambda ctx=ctx: api["ver"](t.id, ctx),
            lambda ctx=ctx: api["listar"](ctx),
            lambda ctx=ctx: api["definir"](DefinirTarifaCmd(s.id, t.id, 1000), ctx),
            lambda ctx=ctx: api["tarifas"](s.id, ctx),
        ):
            with pytest.raises(NoAutorizado):
                llamada()
    assert mundo["tar"].datos == {} and mundo["tip"].datos[t.id].nombre == "Carro"
