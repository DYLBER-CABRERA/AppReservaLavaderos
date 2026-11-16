"""SPEC-009 con repositorios en memoria (dominio + casos de uso)."""
from __future__ import annotations

from datetime import time
from uuid import UUID, uuid4

import pytest

from src.modules.configuracion.application import (
    ActualizarDatosCmd,
    ActualizarDatosLavadero,
    ConfigurarHorario,
    ConfigurarHorarioCmd,
    ConfigurarReglas,
    ConfigurarReglasCmd,
    ConsultarConfiguracion,
    DiaHorarioDto,
    ExisteLavadero,
    TramoDto,
    VerConfiguracion,
)
from src.modules.configuracion.domain.errores import (
    DatosLavaderoInvalidos,
    ErrorGuardado,
    HorarioInvalido,
    ReglasInvalidas,
)
from src.modules.configuracion.domain.modelo import DatosLavadero, ReglasReserva, Tramo
from src.modules.identidad_acceso.application import Autorizacion
from src.modules.identidad_acceso.domain.modelo import Membresia, MembresiaDesactivada, SinPerfilEnLavadero
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado, NoEncontrado

LAV_A, LAV_B = uuid4(), uuid4()
REGLAS_DEF = ReglasReserva(2, 30, 2, 24, 1)


class Almacen:
    def __init__(self) -> None:
        self.datos: dict[UUID, DatosLavadero] = {}
        self.reglas: dict[UUID, ReglasReserva] = {}
        self.horario: dict[UUID, list[Tramo]] = {}
        self.membresias: dict[tuple[UUID, UUID], Membresia] = {}
        self.falla_al_guardar = False
        self.bloqueos = 0


class _Repo:
    def __init__(self, a: Almacen) -> None:
        self.a = a

    def obtener(self, lavadero_id, bloquear=False):
        if lavadero_id not in self.a.datos:
            return None
        self.a.bloqueos += bloquear
        return self.a.datos[lavadero_id], self.a.reglas[lavadero_id]

    def listar_horario(self, lavadero_id):
        return list(self.a.horario.get(lavadero_id, []))

    def _guardar(self, f):
        if self.a.falla_al_guardar:
            raise ErrorGuardado("fallo")
        f()

    def guardar_datos(self, lavadero_id, nombre, zona_horaria):
        self._guardar(lambda: self.a.datos.__setitem__(lavadero_id, DatosLavadero(lavadero_id, nombre, zona_horaria)))

    def guardar_reglas(self, lavadero_id, reglas):
        self._guardar(lambda: self.a.reglas.__setitem__(lavadero_id, reglas))

    def reemplazar_horario(self, lavadero_id, tramos):
        self._guardar(lambda: self.a.horario.__setitem__(lavadero_id, list(tramos)))


class _Uow:
    def __init__(self, a: Almacen) -> None:
        self.repo = _Repo(a)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def commit(self):
        return None


class _Membresias:
    def __init__(self, a: Almacen) -> None:
        self.a = a

    def obtener(self, usuario_id, lavadero_id):
        return self.a.membresias.get((usuario_id, lavadero_id))


class _UowIdentidad:
    def __init__(self, a: Almacen) -> None:
        self.membresias = _Membresias(a)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None


ADMIN_A, ADMIN_B, EMPLEADO_A, CLIENTE_A = uuid4(), uuid4(), uuid4(), uuid4()


@pytest.fixture
def alm() -> Almacen:
    a = Almacen()
    for lav, nombre in ((LAV_A, "Lavadero A"), (LAV_B, "Lavadero B")):
        a.datos[lav] = DatosLavadero(lav, nombre, "America/Bogota")
        a.reglas[lav] = REGLAS_DEF
    for usuario, lav, rol, activo in (
        (ADMIN_A, LAV_A, Rol.ADMINISTRADOR, True), (ADMIN_B, LAV_B, Rol.ADMINISTRADOR, True),
        (EMPLEADO_A, LAV_A, Rol.EMPLEADO, True), (CLIENTE_A, LAV_A, Rol.CLIENTE, True),
    ):
        a.membresias[(usuario, lav)] = Membresia(uuid4(), usuario, lav, rol, activo)
    return a


@pytest.fixture
def casos(alm):
    def uow():
        return _Uow(alm)

    autz = Autorizacion(lambda: _UowIdentidad(alm))
    return {
        "ver": VerConfiguracion(uow, autz),
        "datos": ActualizarDatosLavadero(uow, autz),
        "horario": ConfigurarHorario(uow, autz),
        "reglas": ConfigurarReglas(uow, autz),
        "consultar": ConsultarConfiguracion(uow),
        "existe": ExisteLavadero(uow),
    }


CTX_ADMIN = Contexto(ADMIN_A, LAV_A, Rol.ADMINISTRADOR)


def _dia(d, *tramos):
    return DiaHorarioDto(d, tuple(TramoDto(a, c) for a, c in tramos))


def _horario(*dias):
    return ConfigurarHorarioCmd(tuple(dias))


def _reglas(**kw):
    base = {"min_anticipacion_horas": 2, "max_anticipacion_dias": 30, "limite_cambio_horas": 2,
            "aviso_1_horas": 24, "aviso_2_horas": 1}
    return ConfigurarReglasCmd(**{**base, **kw})


# ------------------------------------------------------------------ HU-A01 horario

@pytest.mark.ac("AC-009-01")
@pytest.mark.parametrize(
    "apertura,cierre", [(time(18), time(8)), (time(8), time(8)), (time(0), time(0))]
)
def test_cierre_menor_o_igual_a_apertura_se_rechaza(casos, alm, apertura, cierre):
    with pytest.raises(HorarioInvalido):
        casos["horario"](_horario(_dia(0, (apertura, cierre))), CTX_ADMIN)
    assert alm.horario.get(LAV_A) is None


@pytest.mark.ac("AC-009-01")
def test_tramos_solapados_se_rechazan_y_no_se_guarda_nada(casos, alm):
    cmd = _horario(_dia(1, (time(8), time(12)), (time(11), time(18))), _dia(2, (time(8), time(12))))
    with pytest.raises(HorarioInvalido):
        casos["horario"](cmd, CTX_ADMIN)
    assert alm.horario.get(LAV_A) is None


@pytest.mark.ac("AC-009-01")
def test_varios_tramos_por_dia_contiguos_o_separados_se_guardan(casos):
    cmd = _horario(
        _dia(0, (time(14), time(18)), (time(8), time(12))),
        _dia(5, (time(8), time(12)), (time(12), time(16))),  # contiguos: no se solapan
    )
    h = casos["horario"](cmd, CTX_ADMIN)
    assert [d.dia_semana for d in h.dias] == [0, 5]
    assert h.tramos_del_dia(0) == (TramoDto(time(8), time(12)), TramoDto(time(14), time(18)))
    assert h.tramos_del_dia(3) == ()
    leido = casos["consultar"].horario(LAV_A)
    assert leido.dias == h.dias


@pytest.mark.ac("AC-009-01")
def test_reemplaza_el_horario_anterior(casos):
    casos["horario"](_horario(_dia(0, (time(8), time(12)))), CTX_ADMIN)
    casos["horario"](_horario(_dia(1, (time(9), time(10)))), CTX_ADMIN)
    assert [d.dia_semana for d in casos["consultar"].horario(LAV_A).dias] == [1]


@pytest.mark.ac("AC-009-02")
@pytest.mark.parametrize(
    "dia", [_dia(0, (None, time(12))), _dia(0, (time(8), None)), _dia(7, (time(8), time(12))),
            _dia(-1, (time(8), time(12))), _dia(None, (time(8), time(12)))]
)
def test_horario_con_datos_faltantes_o_dia_invalido(casos, dia):
    with pytest.raises(HorarioInvalido):
        casos["horario"](_horario(dia), CTX_ADMIN)


# ------------------------------------------------------------------ HU-A01 datos

@pytest.mark.ac("AC-009-02")
@pytest.mark.parametrize(
    "nombre,zona",
    [(None, "America/Bogota"), ("", "America/Bogota"), ("   ", "America/Bogota"), ("Lav", None),
     ("Lav", ""), ("Lav", "Mars/Olympus"), ("x" * 121, "America/Bogota"), ("a\x00b", "America/Bogota")],
)
def test_datos_obligatorios_o_invalidos_se_rechazan(casos, alm, nombre, zona):
    with pytest.raises(DatosLavaderoInvalidos):
        casos["datos"](ActualizarDatosCmd(nombre, zona), CTX_ADMIN)
    assert alm.datos[LAV_A].nombre == "Lavadero A"


@pytest.mark.ac("AC-009-02")
def test_datos_validos_se_normalizan_y_guardan(casos, alm):
    r = casos["datos"](ActualizarDatosCmd("  Auto   Spa  ", "America/Mexico_City"), CTX_ADMIN)
    assert (r.nombre, r.zona_horaria) == ("Auto Spa", "America/Mexico_City")
    assert alm.datos[LAV_A].nombre == "Auto Spa"
    assert casos["consultar"](LAV_A).zona_horaria == "America/Mexico_City"


# ------------------------------------------------------------------ HU-A07 reglas

@pytest.mark.ac("AC-009-03")
@pytest.mark.parametrize(
    "kw", [{"min_anticipacion_horas": 24 * 31}, {"min_anticipacion_horas": 24 * 30},
           {"max_anticipacion_dias": 1, "min_anticipacion_horas": 25}],
)
def test_minimo_mayor_o_igual_al_maximo_se_rechaza(casos, alm, kw):
    with pytest.raises(ReglasInvalidas):
        casos["reglas"](_reglas(**kw), CTX_ADMIN)
    assert alm.reglas[LAV_A] == REGLAS_DEF


@pytest.mark.ac("AC-009-04")
@pytest.mark.parametrize(
    "kw",
    [{"min_anticipacion_horas": 0}, {"max_anticipacion_dias": 0}, {"limite_cambio_horas": -1},
     {"aviso_1_horas": 0}, {"aviso_2_horas": -3}, {"aviso_1_horas": None}, {"aviso_2_horas": True},
     {"min_anticipacion_horas": 1.5}],
)
def test_valores_no_positivos_o_recordatorio_posterior_a_la_cita(casos, alm, kw):
    with pytest.raises(ReglasInvalidas):
        casos["reglas"](_reglas(**kw), CTX_ADMIN)
    assert alm.reglas[LAV_A] == REGLAS_DEF


@pytest.mark.ac("AC-009-03")
@pytest.mark.ac("AC-009-04")
def test_reglas_validas_se_guardan_y_se_leen(casos):
    r = casos["reglas"](_reglas(min_anticipacion_horas=4, max_anticipacion_dias=14, aviso_1_horas=48), CTX_ADMIN)
    assert (r.min_anticipacion_horas, r.max_anticipacion_dias, r.aviso_1_horas) == (4, 14, 48)
    assert casos["consultar"].reglas(LAV_A) == r
    assert casos["consultar"].reglas(LAV_B).min_anticipacion_horas == 2  # B no cambia


# ------------------------------------------------------------------ errores de guardado

@pytest.mark.ac("AC-009-01")
@pytest.mark.ac("AC-009-03")
def test_error_al_guardar_se_informa_y_permite_reintentar(casos, alm):
    alm.falla_al_guardar = True
    for llamada in (
        lambda: casos["horario"](_horario(_dia(0, (time(8), time(12)))), CTX_ADMIN),
        lambda: casos["reglas"](_reglas(), CTX_ADMIN),
        lambda: casos["datos"](ActualizarDatosCmd("X", "America/Bogota"), CTX_ADMIN),
    ):
        with pytest.raises(ErrorGuardado):
            llamada()
    alm.falla_al_guardar = False  # reintento
    assert casos["reglas"](_reglas(aviso_1_horas=12), CTX_ADMIN).aviso_1_horas == 12


# ------------------------------------------------------------------ autorizacion y otro lavadero (BR-04, P0-07)

@pytest.mark.ac("AC-009-01")
def test_solo_el_administrador_configura(casos):
    for usuario, rol in ((EMPLEADO_A, Rol.EMPLEADO), (CLIENTE_A, Rol.CLIENTE)):
        ctx = Contexto(usuario, LAV_A, rol)
        with pytest.raises(NoAutorizado):
            casos["ver"](ctx)
        with pytest.raises(NoAutorizado):
            casos["datos"](ActualizarDatosCmd("X", "America/Bogota"), ctx)
        with pytest.raises(NoAutorizado):
            casos["horario"](_horario(), ctx)
        with pytest.raises(NoAutorizado):
            casos["reglas"](_reglas(), ctx)


@pytest.mark.ac("AC-009-01")
@pytest.mark.ac("AC-009-03")
def test_otro_lavadero_admin_de_a_no_ve_ni_modifica_b(casos, alm):
    antes = (alm.datos[LAV_B], alm.reglas[LAV_B], list(alm.horario.get(LAV_B, [])))
    # ctx falsificado: rol de administrador pero apuntando a B (su membresia es de A)
    falso = Contexto(ADMIN_A, LAV_B, Rol.ADMINISTRADOR)
    for llamada in (
        lambda: casos["ver"](falso),
        lambda: casos["datos"](ActualizarDatosCmd("Hack", "America/Bogota"), falso),
        lambda: casos["horario"](_horario(_dia(0, (time(8), time(9)))), falso),
        lambda: casos["reglas"](_reglas(aviso_1_horas=5), falso),
    ):
        with pytest.raises(SinPerfilEnLavadero):
            llamada()
    assert (alm.datos[LAV_B], alm.reglas[LAV_B], list(alm.horario.get(LAV_B, []))) == antes
    # y el administrador de B solo ve lo de B
    assert casos["ver"](Contexto(ADMIN_B, LAV_B, Rol.ADMINISTRADOR)).nombre == "Lavadero B"
    assert casos["ver"](CTX_ADMIN).nombre == "Lavadero A"


@pytest.mark.ac("AC-009-01")
def test_membresia_desactivada_no_configura(casos, alm):
    alm.membresias[(ADMIN_A, LAV_A)] = Membresia(uuid4(), ADMIN_A, LAV_A, Rol.ADMINISTRADOR, False)
    with pytest.raises(MembresiaDesactivada):
        casos["reglas"](_reglas(), CTX_ADMIN)


@pytest.mark.ac("AC-009-01")
def test_escrituras_bloquean_la_fila_del_lavadero(casos, alm):
    casos["reglas"](_reglas(), CTX_ADMIN)
    casos["horario"](_horario(), CTX_ADMIN)
    assert alm.bloqueos == 2


# ------------------------------------------------------------------ API de lectura para otros modulos

@pytest.mark.ac("AC-009-01")
def test_api_de_lectura_existe_y_no_encontrado(casos):
    assert casos["existe"](LAV_A) is True
    assert casos["existe"](uuid4()) is False
    with pytest.raises(NoEncontrado):
        casos["consultar"](uuid4())
    c = casos["consultar"](LAV_A)
    assert (c.zona_horaria, c.reglas.max_anticipacion_dias, c.reglas.aviso_2_horas) == ("America/Bogota", 30, 1)
