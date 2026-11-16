"""SPEC-013 con repositorios en memoria (dominio + casos de uso)."""
from __future__ import annotations

from dataclasses import replace
from uuid import uuid4

import pytest

from src.modules.identidad_acceso.application import (
    Autorizacion,
    DesactivarEmpleado,
    DesactivarEmpleadoCmd,
    ListarEmpleados,
    ObtenerMiId,
    VincularEmpleado,
    VincularEmpleadoCmd,
)
from src.modules.identidad_acceso.domain.modelo import (
    EmpleadoYaVinculado,
    Membresia,
    MembresiaDesactivada,
    SinPerfilEnLavadero,
    Usuario,
    VinculacionNoPermitida,
    parsear_telegram_id,
)
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado, NoEncontrado, ValidacionError

LAV_A, LAV_B = uuid4(), uuid4()


class Almacen:
    def __init__(self) -> None:
        self.usuarios: dict[int, Usuario] = {}
        self.membresias: dict = {}


class _Usuarios:
    def __init__(self, a):
        self.a = a

    def por_telegram_id(self, t):
        return self.a.usuarios.get(t)

    def obtener_o_crear(self, t, nombre):
        return self.a.usuarios.setdefault(t, Usuario(uuid4(), t, nombre))


class _Membresias:
    def __init__(self, a):
        self.a = a

    def obtener(self, u, lav):
        return self.a.membresias.get((u, lav))

    obtener_bloqueada = obtener

    def obtener_o_crear(self, u, lav, rol):
        if (u, lav) in self.a.membresias:
            return self.a.membresias[(u, lav)], False
        m = Membresia(uuid4(), u, lav, rol, True)
        self.a.membresias[(u, lav)] = m
        return m, True

    def actualizar(self, u, lav, rol, activo):
        m = replace(self.a.membresias[(u, lav)], rol=rol, activo=activo)
        self.a.membresias[(u, lav)] = m
        return m

    def listar_por_rol(self, lav, rol):
        por_id = {x.id: x for x in self.a.usuarios.values()}
        res = [
            (m, por_id[m.usuario_id])
            for m in self.a.membresias.values()
            if m.lavadero_id == lav and m.rol is rol
        ]
        return sorted(res, key=lambda t: t[1].nombre.lower())


class UowMem:
    def __init__(self, a):
        self.usuarios, self.membresias = _Usuarios(a), _Membresias(a)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def commit(self):
        return None


@pytest.fixture
def mundo():
    a = Almacen()

    def uow():
        return UowMem(a)

    autz = Autorizacion(uow)
    adm = Usuario(uuid4(), 1, "Admin")
    a.usuarios[1] = adm
    a.membresias[(adm.id, LAV_A)] = Membresia(uuid4(), adm.id, LAV_A, Rol.ADMINISTRADOR, True)
    ctx = Contexto(adm.id, LAV_A, Rol.ADMINISTRADOR)
    return a, uow, autz, ctx


def _cliente(a, tg, lav=LAV_A, activo=True, nombre="Cli"):
    u = a.usuarios.setdefault(tg, Usuario(uuid4(), tg, nombre))
    m = Membresia(uuid4(), u.id, lav, Rol.CLIENTE, activo)
    a.membresias[(u.id, lav)] = m
    return u, m


@pytest.mark.ac("AC-013-01")
def test_cliente_pasa_a_empleado_en_la_misma_membresia(mundo):
    a, uow, autz, ctx = mundo
    u, m = _cliente(a, 50)
    r = VincularEmpleado(uow, autz)(VincularEmpleadoCmd(50), ctx)
    assert r.accion == "cambiar_rol" and r.empleado.activo and r.empleado.nombre == "Cli"
    nueva = a.membresias[(u.id, LAV_A)]
    assert nueva.id == m.id and nueva.rol is Rol.EMPLEADO  # misma fila: historial conservado (DEC-018)
    assert len([k for k in a.membresias if k[0] == u.id]) == 1


@pytest.mark.ac("AC-013-01")
def test_vincular_id_sin_perfil_crea_usuario_y_membresia(mundo):
    a, uow, autz, ctx = mundo
    r = VincularEmpleado(uow, autz)(VincularEmpleadoCmd("777", "  Luis  Gomez "), ctx)
    assert r.accion == "crear" and r.empleado.nombre == "Luis Gomez" and r.empleado.telegram_id == 777
    r2 = VincularEmpleado(uow, autz)(VincularEmpleadoCmd(778), ctx)
    assert r2.empleado.nombre == "Empleado 778"


@pytest.mark.ac("AC-013-03")
def test_id_ya_empleado_informa_sin_duplicar(mundo):
    a, uow, autz, ctx = mundo
    VincularEmpleado(uow, autz)(VincularEmpleadoCmd(60), ctx)
    n = len(a.membresias)
    with pytest.raises(EmpleadoYaVinculado):
        VincularEmpleado(uow, autz)(VincularEmpleadoCmd(60), ctx)
    assert len(a.membresias) == n


@pytest.mark.ac("AC-013-01")
def test_casos_no_permitidos_y_reactivacion(mundo):
    a, uow, autz, ctx = mundo
    vinc = VincularEmpleado(uow, autz)
    with pytest.raises(VinculacionNoPermitida):  # el propio administrador
        vinc(VincularEmpleadoCmd(1), ctx)
    _cliente(a, 70, activo=False)
    with pytest.raises(VinculacionNoPermitida):
        vinc(VincularEmpleadoCmd(70), ctx)
    r = vinc(VincularEmpleadoCmd(80), ctx)
    DesactivarEmpleado(uow, autz)(DesactivarEmpleadoCmd(r.empleado.usuario_id), ctx)
    assert vinc(VincularEmpleadoCmd(80), ctx).accion == "reactivar"


@pytest.mark.ac("AC-013-03")
@pytest.mark.parametrize("valor", [0, -5, "abc", "12.5", "", None, True, 2**63])
def test_id_telegram_invalido(mundo, valor):
    _a, uow, autz, ctx = mundo
    with pytest.raises(ValidacionError):
        VincularEmpleado(uow, autz)(VincularEmpleadoCmd(valor), ctx)


def test_parsear_telegram_id():
    assert parsear_telegram_id(" 123 ") == 123 and parsear_telegram_id(5) == 5


@pytest.mark.ac("AC-013-02")
def test_desactivar_pierde_acceso_en_la_siguiente_peticion(mundo):
    _a, uow, autz, ctx = mundo
    r = VincularEmpleado(uow, autz)(VincularEmpleadoCmd(90), ctx)
    ctx_e = Contexto(r.empleado.usuario_id, LAV_A, Rol.EMPLEADO)
    autz.exigir(ctx_e, Rol.EMPLEADO)
    d = DesactivarEmpleado(uow, autz)(DesactivarEmpleadoCmd(r.empleado.usuario_id), ctx)
    assert not d.activo
    with pytest.raises(MembresiaDesactivada):
        autz.exigir(ctx_e, Rol.EMPLEADO)
    otra = DesactivarEmpleado(uow, autz)(DesactivarEmpleadoCmd(r.empleado.usuario_id), ctx)
    assert not otra.activo  # idempotente


@pytest.mark.ac("AC-013-02")
def test_desactivar_solo_empleados_del_propio_lavadero(mundo):
    a, uow, autz, ctx = mundo
    u, _ = _cliente(a, 91)
    with pytest.raises(NoEncontrado):  # un cliente no es empleado
        DesactivarEmpleado(uow, autz)(DesactivarEmpleadoCmd(u.id), ctx)
    with pytest.raises(NoEncontrado):
        DesactivarEmpleado(uow, autz)(DesactivarEmpleadoCmd(uuid4()), ctx)


@pytest.mark.ac("AC-013-01")
def test_solo_admin_activo_opera_y_otro_lavadero(mundo):
    a, uow, autz, ctx = mundo
    r = VincularEmpleado(uow, autz)(VincularEmpleadoCmd(95), ctx)
    emp = Contexto(r.empleado.usuario_id, LAV_A, Rol.EMPLEADO)
    cli, _ = _cliente(a, 96)
    vinc = VincularEmpleado(uow, autz)
    for c in (emp, Contexto(cli.id, LAV_A, Rol.CLIENTE)):
        with pytest.raises(NoAutorizado):
            vinc(VincularEmpleadoCmd(97), c)
    with pytest.raises(NoAutorizado):
        ListarEmpleados(uow, autz)(emp)
    with pytest.raises(NoAutorizado):
        DesactivarEmpleado(uow, autz)(DesactivarEmpleadoCmd(r.empleado.usuario_id), emp)
    # el admin de A no tiene membresia en B ni aunque ponga B en su ctx (P0-07)
    with pytest.raises(SinPerfilEnLavadero):
        vinc(VincularEmpleadoCmd(98), replace(ctx, lavadero_id=LAV_B))


@pytest.mark.ac("AC-013-01")
def test_listar_paginado_y_aislado(mundo):
    a, uow, autz, ctx = mundo
    for i in range(25):
        VincularEmpleado(uow, autz)(VincularEmpleadoCmd(1000 + i, f"E{i:02d}"), ctx)
    otro = a.usuarios.setdefault(5000, Usuario(uuid4(), 5000, "Otro"))
    a.membresias[(otro.id, LAV_B)] = Membresia(uuid4(), otro.id, LAV_B, Rol.EMPLEADO, True)
    p = ListarEmpleados(uow, autz)(ctx, 0, 10)
    assert p.total_items == 25 and len(p.items) == 10 and p.total_paginas == 3 and p.hay_siguiente
    ultima = ListarEmpleados(uow, autz)(ctx, 2, 10)
    assert len(ultima.items) == 5 and all(e.lavadero_id == LAV_A for e in ultima.items)
    assert ListarEmpleados(uow, autz)(ctx, 99, 10).pagina == 2


@pytest.mark.ac("AC-013-04")
def test_miid_sin_perfil_devuelve_el_id():
    assert ObtenerMiId()(424242) == 424242
