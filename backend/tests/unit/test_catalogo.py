"""SPEC-010 con repositorios en memoria (dominio + casos de uso)."""
from __future__ import annotations

from dataclasses import replace
from uuid import UUID, uuid4

import pytest

from src.modules.catalogo.application import (
    ActivarServicio,
    ConsultarCatalogo,
    CrearServicio,
    CrearServicioCmd,
    DesactivarServicio,
    EditarServicio,
    EditarServicioCmd,
    ListarServicios,
    VerServicio,
)
from src.modules.catalogo.domain.errores import ServicioInvalido
from src.modules.catalogo.domain.modelo import Servicio
from src.modules.identidad_acceso.application import Autorizacion
from src.modules.identidad_acceso.domain.modelo import Membresia, SinPerfilEnLavadero
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado, NoEncontrado

LAV_A, LAV_B = uuid4(), uuid4()


class _Repo:
    def __init__(self) -> None:
        self.datos: dict[UUID, Servicio] = {}

    def obtener(self, lav, sid, bloquear=False):
        s = self.datos.get(sid)
        return s if s and s.lavadero_id == lav else None

    def listar(self, lav, solo_activos=False):
        r = [s for s in self.datos.values() if s.lavadero_id == lav and (s.activo or not solo_activos)]
        return sorted(r, key=lambda s: (s.nombre.lower(), s.id))

    def crear(self, lav, nombre, desc, dur):
        s = Servicio(uuid4(), lav, nombre, desc, dur, True)
        self.datos[s.id] = s
        return s

    def actualizar(self, lav, sid, nombre, desc, dur):
        s = replace(self.datos[sid], nombre=nombre, descripcion=desc, duracion_min=dur)
        self.datos[sid] = s
        return s

    def establecer_activo(self, lav, sid, activo):
        s = replace(self.datos[sid], activo=activo)
        self.datos[sid] = s
        return s


class _Uow:
    def __init__(self, repo: _Repo) -> None:
        self.servicios = repo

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
    repo = _Repo()
    mem: dict = {}
    admin, cli, admin_b = uuid4(), uuid4(), uuid4()
    mem[(admin, LAV_A)] = Membresia(uuid4(), admin, LAV_A, Rol.ADMINISTRADOR, True)
    mem[(cli, LAV_A)] = Membresia(uuid4(), cli, LAV_A, Rol.CLIENTE, True)
    mem[(admin_b, LAV_B)] = Membresia(uuid4(), admin_b, LAV_B, Rol.ADMINISTRADOR, True)
    autz = Autorizacion(lambda: _IdUow(mem))

    def uow():
        return _Uow(repo)

    api = {
        "crear": CrearServicio(uow, autz), "editar": EditarServicio(uow, autz),
        "desactivar": DesactivarServicio(uow, autz), "activar": ActivarServicio(uow, autz),
        "ver": VerServicio(uow, autz), "listar": ListarServicios(uow, autz),
        "lectura": ConsultarCatalogo(uow),
    }
    return (
        api, repo, Contexto(admin, LAV_A, Rol.ADMINISTRADOR), Contexto(cli, LAV_A, Rol.CLIENTE),
        Contexto(admin_b, LAV_B, Rol.ADMINISTRADOR),
    )


@pytest.mark.ac("AC-010-02")
def test_crear_servicio_activo_y_normalizado(mundo):
    api, _r, adm, _c, _b = mundo
    s = api["crear"](CrearServicioCmd("  Lavado   basico ", "45", "  Exterior  "), adm)
    assert (s.nombre, s.descripcion, s.duracion_min, s.activo, s.lavadero_id) == (
        "Lavado basico", "Exterior", 45, True, LAV_A,
    )
    assert api["crear"](CrearServicioCmd("Sin desc", 30, "  "), adm).descripcion is None


@pytest.mark.ac("AC-010-03")
@pytest.mark.parametrize("dur", [0, -5, None, "", "abc", "3.5", 30.5, True, 24 * 60 + 1, "-1"])
def test_duracion_invalida_se_rechaza(mundo, dur):
    api, repo, adm, _c, _b = mundo
    with pytest.raises(ServicioInvalido):
        api["crear"](CrearServicioCmd("X", dur), adm)
    assert repo.datos == {}


@pytest.mark.ac("AC-010-03")
def test_duracion_limites_validos(mundo):
    api, _r, adm, _c, _b = mundo
    assert api["crear"](CrearServicioCmd("Min", 1), adm).duracion_min == 1
    assert api["crear"](CrearServicioCmd("Max", 24 * 60), adm).duracion_min == 24 * 60


@pytest.mark.ac("AC-010-03")
@pytest.mark.parametrize("nombre", [None, "", "   ", "x" * 121, "a\x00b"])
def test_nombre_invalido(mundo, nombre):
    api, _r, adm, _c, _b = mundo
    with pytest.raises(ServicioInvalido):
        api["crear"](CrearServicioCmd(nombre, 30), adm)


@pytest.mark.ac("AC-010-03")
def test_descripcion_demasiado_larga(mundo):
    api, _r, adm, _c, _b = mundo
    with pytest.raises(ServicioInvalido):
        api["crear"](CrearServicioCmd("X", 30, "d" * 1001), adm)


@pytest.mark.ac("AC-010-03")
@pytest.mark.ac("AC-010-04")
def test_editar_servicio_y_edicion_invalida_conserva_lo_guardado(mundo):
    api, _r, adm, _c, _b = mundo
    s = api["crear"](CrearServicioCmd("Lavado", 30, "a"), adm)
    e = api["editar"](EditarServicioCmd(s.id, "Lavado Pro", 60, "b"), adm)
    assert (e.nombre, e.duracion_min, e.descripcion, e.activo) == ("Lavado Pro", 60, "b", True)
    with pytest.raises(ServicioInvalido):
        api["editar"](EditarServicioCmd(s.id, "Otro", 0, "c"), adm)
    assert api["ver"](s.id, adm).nombre == "Lavado Pro"


@pytest.mark.ac("AC-010-01")
@pytest.mark.ac("AC-010-05")
def test_desactivar_oculta_para_nuevas_pero_se_sigue_resolviendo_por_id(mundo):
    api, _r, adm, _c, _b = mundo
    s = api["crear"](CrearServicioCmd("Pulido", 90), adm)
    otro = api["crear"](CrearServicioCmd("Aspirado", 20), adm)
    d = api["desactivar"](s.id, adm)
    assert d.activo is False
    assert [x.id for x in api["lectura"].servicios_activos(LAV_A)] == [otro.id]
    # las reservas existentes (DEC-016) siguen resolviendo el servicio por id; se informa que no esta activo
    assert api["lectura"].servicio(LAV_A, s.id).activo is False
    assert api["lectura"].servicios_por_ids(LAV_A, {s.id})[s.id].duracion_min == 90
    api["desactivar"](s.id, adm)  # idempotente
    assert api["activar"](s.id, adm).activo is True
    assert {x.id for x in api["lectura"].servicios_activos(LAV_A)} == {s.id, otro.id}


@pytest.mark.ac("AC-010-05")
def test_desactivar_no_toca_nombre_ni_duracion(mundo):
    api, _r, adm, _c, _b = mundo
    s = api["crear"](CrearServicioCmd("Pulido", 90, "x"), adm)
    d = api["desactivar"](s.id, adm)
    assert (d.nombre, d.duracion_min, d.descripcion) == ("Pulido", 90, "x")


def test_listar_incluye_inactivos_ordenado_y_paginado(mundo):
    api, _r, adm, _c, _b = mundo
    ids = [api["crear"](CrearServicioCmd(f"S{n:02d}", 30), adm).id for n in range(12)]
    api["desactivar"](ids[0], adm)
    p0 = api["listar"](adm)
    assert p0.total_items == 12 and len(p0.items) == 10 and p0.items[0].activo is False
    assert len(api["listar"](adm, 1).items) == 2


@pytest.mark.ac("BR-04")
def test_solo_el_administrador_opera(mundo):
    api, repo, adm, cli, _b = mundo
    s = api["crear"](CrearServicioCmd("A", 30), adm)
    for llamada in (
        lambda: api["crear"](CrearServicioCmd("B", 30), cli),
        lambda: api["editar"](EditarServicioCmd(s.id, "B", 30), cli),
        lambda: api["desactivar"](s.id, cli),
        lambda: api["activar"](s.id, cli),
        lambda: api["ver"](s.id, cli),
        lambda: api["listar"](cli),
    ):
        with pytest.raises(NoAutorizado):
            llamada()
    assert len(repo.datos) == 1 and repo.datos[s.id].activo


@pytest.mark.ac("BR-04")
def test_rol_del_contexto_no_basta_hay_que_tener_membresia(mundo):
    api, _r, _adm, _c, _b = mundo
    falso = Contexto(uuid4(), LAV_A, Rol.ADMINISTRADOR)
    with pytest.raises(SinPerfilEnLavadero):
        api["crear"](CrearServicioCmd("A", 30), falso)


@pytest.mark.ac("AC-010-06")
def test_otro_lavadero_no_ve_ni_modifica(mundo):
    """BR-17 / P0-07: el admin de B no ve ni toca servicios de A; id ajeno = NoEncontrado."""
    api, repo, adm, _c, adm_b = mundo
    s = api["crear"](CrearServicioCmd("De A", 30), adm)
    for llamada in (
        lambda: api["ver"](s.id, adm_b),
        lambda: api["editar"](EditarServicioCmd(s.id, "Hack", 5), adm_b),
        lambda: api["desactivar"](s.id, adm_b),
        lambda: api["activar"](s.id, adm_b),
        lambda: api["lectura"].servicio(LAV_B, s.id),
    ):
        with pytest.raises(NoEncontrado):
            llamada()
    assert api["listar"](adm_b).total_items == 0
    assert api["lectura"].servicios_activos(LAV_B) == []
    assert api["lectura"].servicios_por_ids(LAV_B, {s.id}) == {}
    assert repo.datos[s.id].nombre == "De A" and repo.datos[s.id].activo
    # contexto falsificado: el admin de B diciendo ser de A
    with pytest.raises(SinPerfilEnLavadero):
        api["desactivar"](s.id, Contexto(adm_b.usuario_id, LAV_A, Rol.ADMINISTRADOR))
