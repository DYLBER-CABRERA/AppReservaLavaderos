"""SPEC-012 con repositorios en memoria: `ConfigurarPuestos` (configuracion) y `ConsultarSobrecupo` (reservas)."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from sqlalchemy.exc import OperationalError

from src.modules.configuracion.application import (
    ConfigurarPuestos,
    ConfigurarPuestosCmd,
    ErrorGuardado,
    PuestosInvalidos,
    validar_puestos,
)
from src.modules.configuracion.domain.modelo import DatosLavadero, ReglasReserva
from src.modules.configuracion.infrastructure.sql import ConfiguracionSql
from src.modules.identidad_acceso.application import Autorizacion
from src.modules.identidad_acceso.domain.modelo import Membresia, MembresiaDesactivada, SinPerfilEnLavadero
from src.modules.reservas.application import ConsultarSobrecupo
from src.modules.reservas.domain.franjas import Ocupacion, franjas_en_sobrecupo, franjas_ocupadas
from src.shared.clock import RelojFalso
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado

LAV_A, LAV_B = uuid4(), uuid4()
ADMIN_A, ADMIN_B, EMPLEADO_A, CLIENTE_A, ADMIN_BAJA = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
AHORA = datetime(2030, 3, 4, 13, 0, tzinfo=UTC)  # lunes 08:00 en Bogota


class _Almacen:
    def __init__(self) -> None:
        self.puestos: dict[UUID, int] = {LAV_A: 3, LAV_B: 3}
        self.membresias: dict[tuple[UUID, UUID], Membresia] = {}
        self.falla = False
        self.escrituras: list[tuple[UUID, int]] = []
        self.commits = 0
        self.bloqueos = 0
        for usuario, lav, rol, activo in (
            (ADMIN_A, LAV_A, Rol.ADMINISTRADOR, True), (ADMIN_B, LAV_B, Rol.ADMINISTRADOR, True),
            (EMPLEADO_A, LAV_A, Rol.EMPLEADO, True), (CLIENTE_A, LAV_A, Rol.CLIENTE, True),
            (ADMIN_BAJA, LAV_A, Rol.ADMINISTRADOR, False),
        ):
            self.membresias[(usuario, lav)] = Membresia(uuid4(), usuario, lav, rol, activo)


class _RepoCfg:
    def __init__(self, a: _Almacen) -> None:
        self.a = a

    def obtener(self, lavadero_id, bloquear=False):
        if lavadero_id not in self.a.puestos:
            return None
        self.a.bloqueos += bloquear
        return (DatosLavadero(lavadero_id, "L", "America/Bogota", self.a.puestos[lavadero_id]),
                ReglasReserva(2, 30, 2, 24, 1))

    def guardar_puestos(self, lavadero_id, puestos):
        if self.a.falla:
            raise ErrorGuardado("fallo")
        self.a.puestos[lavadero_id] = puestos
        self.a.escrituras.append((lavadero_id, puestos))


class _UowCfg:
    def __init__(self, a: _Almacen) -> None:
        self.a, self.repo = a, _RepoCfg(a)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def commit(self):
        self.a.commits += 1


class _UowIdentidad:
    def __init__(self, a: _Almacen) -> None:
        self.membresias = SimpleNamespace(obtener=lambda u, lav: a.membresias.get((u, lav)))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None


class _RepoRes:
    def __init__(self, datos: dict[UUID, list[Ocupacion]]) -> None:
        self.datos, self.consultas = datos, []

    def ocupaciones_futuras(self, lavadero_id, desde):
        self.consultas.append(lavadero_id)
        return [o for o in self.datos.get(lavadero_id, []) if o.fin > desde]


class _UowRes:
    def __init__(self, repo: _RepoRes) -> None:
        self.repo = repo

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None


@pytest.fixture
def alm() -> _Almacen:
    return _Almacen()


@pytest.fixture
def autz(alm) -> Autorizacion:
    return Autorizacion(lambda: _UowIdentidad(alm))


@pytest.fixture
def puestos(alm, autz) -> ConfigurarPuestos:
    return ConfigurarPuestos(lambda: _UowCfg(alm), autz)


def _reservas_en(lav: UUID, inicio: datetime, n: int, franjas: int = 1) -> list[Ocupacion]:
    return [Ocupacion(inicio, inicio + timedelta(minutes=30 * franjas)) for _ in range(n)]


def _sobrecupo(autz, datos, ahora=AHORA) -> ConsultarSobrecupo:
    repo = _RepoRes(datos)
    cfg = SimpleNamespace(consultar=lambda lav: SimpleNamespace(zona_horaria="America/Bogota"))
    caso = ConsultarSobrecupo(lambda: _UowRes(repo), cfg, autz, RelojFalso(ahora))  # type: ignore[arg-type]
    caso.repo = repo  # type: ignore[attr-defined]
    return caso


CTX_ADMIN = Contexto(ADMIN_A, LAV_A, Rol.ADMINISTRADOR)
MANANA_10 = AHORA + timedelta(days=1, hours=2)  # 10:00 hora local del dia siguiente


# ------------------------------------------------------------------ AC-012-01: franjas = ceil(duracion/30)

@pytest.mark.ac("AC-012-01")
@pytest.mark.parametrize("minutos,franjas", [(45, 2), (60, 2), (61, 3), (30, 1), (1, 1), (1440, 48)])
def test_franjas_ocupadas_es_ceil_de_duracion_sobre_30(minutos, franjas):
    assert franjas_ocupadas(minutos) == franjas


# ------------------------------------------------------------------ AC-012-04: rango de puestos

@pytest.mark.ac("AC-012-04")
@pytest.mark.parametrize("valor", [0, -1, -50, 51, 1000, "0", "-3", "51", "1.5", "2,5", "abc", "", "  ", None,
                                   True, 2.5, "1e1", "１２"])
def test_puestos_invalidos_se_rechazan_en_el_dominio(valor):
    with pytest.raises(PuestosInvalidos):
        validar_puestos(valor)


@pytest.mark.ac("AC-012-04")
@pytest.mark.parametrize("valor,esperado", [(1, 1), (50, 50), ("7", 7), (" 12 ", 12), ("50", 50)])
def test_puestos_validos_de_1_a_50(valor, esperado):
    assert validar_puestos(valor) == esperado


@pytest.mark.ac("AC-012-04")
@pytest.mark.parametrize("valor", [0, -2, 51, "2.5", "", None, "abc"])
def test_configurar_puestos_invalido_conserva_el_valor_anterior(puestos, alm, valor):
    with pytest.raises(PuestosInvalidos):
        puestos(ConfigurarPuestosCmd(valor), CTX_ADMIN)
    assert alm.puestos[LAV_A] == 3
    assert alm.escrituras == [] and alm.commits == 0


# ------------------------------------------------------------------ AC-012-05: igual o mayor, sin advertencia

@pytest.mark.ac("AC-012-05")
def test_mismo_valor_es_sin_cambios_y_no_escribe(puestos, alm):
    r = puestos(ConfigurarPuestosCmd(3), CTX_ADMIN)
    assert (r.puestos, r.anterior, r.cambio, r.reducido) == (3, 3, False, False)
    assert alm.escrituras == [] and alm.commits == 0
    assert alm.bloqueos == 1  # igual toma el bloqueo del lavadero (DEC-045)


@pytest.mark.ac("AC-012-05")
def test_aumentar_guarda_sin_marcar_reduccion(puestos, alm):
    r = puestos(ConfigurarPuestosCmd("5"), CTX_ADMIN)
    assert (r.puestos, r.anterior, r.cambio, r.reducido) == (5, 3, True, False)
    assert alm.puestos[LAV_A] == 5 and alm.commits == 1 and alm.bloqueos == 1


@pytest.mark.ac("AC-012-03")
def test_reducir_se_marca_como_reduccion_y_guarda(puestos, alm):
    r = puestos(ConfigurarPuestosCmd(2), CTX_ADMIN)
    assert (r.puestos, r.anterior, r.cambio, r.reducido) == (2, 3, True, True)
    assert alm.puestos[LAV_A] == 2


# ------------------------------------------------------------------ AC-012-06: calculo del sobrecupo

@pytest.mark.ac("AC-012-06")
def test_activas_igual_a_puestos_nuevos_no_es_sobrecupo(autz):
    caso = _sobrecupo(autz, {LAV_A: _reservas_en(LAV_A, MANANA_10, 2)})
    assert caso(CTX_ADMIN, 2).franjas == ()
    assert caso(CTX_ADMIN, 2).hay_sobrecupo is False


@pytest.mark.ac("AC-012-06")
def test_activas_mayor_que_puestos_nuevos_es_sobrecupo_con_hora_local_y_conteo(autz):
    caso = _sobrecupo(autz, {LAV_A: _reservas_en(LAV_A, MANANA_10, 3)})
    r = caso(CTX_ADMIN, 2)
    assert [(f.inicio.hour, f.inicio.minute, f.activas) for f in r.franjas] == [(10, 0, 3)]
    assert r.franjas[0].inicio.utcoffset() == timedelta(hours=-5)  # zona del lavadero
    assert r.zona_horaria == "America/Bogota" and r.puestos_nuevos == 2


@pytest.mark.ac("AC-012-06")
def test_reserva_de_varias_franjas_cuenta_en_cada_una_y_se_ordena():
    ocupaciones = _reservas_en(LAV_A, MANANA_10, 2, franjas=2) + _reservas_en(LAV_A, MANANA_10 + timedelta(minutes=30), 1)
    f = franjas_en_sobrecupo(ocupaciones, 2, AHORA)
    assert [(x.inicio, x.activas) for x in f] == [(MANANA_10 + timedelta(minutes=30), 3)]
    f1 = franjas_en_sobrecupo(ocupaciones, 1, AHORA)
    assert [x.activas for x in f1] == [2, 3]
    assert [x.inicio for x in f1] == sorted(x.inicio for x in f1)


@pytest.mark.ac("AC-012-06")
def test_franjas_pasadas_no_cuentan_y_la_que_empieza_ahora_si():
    pasada = _reservas_en(LAV_A, AHORA - timedelta(hours=3), 4)
    en_curso = _reservas_en(LAV_A, AHORA - timedelta(minutes=30), 4, franjas=2)  # 2a franja empieza justo ahora
    f = franjas_en_sobrecupo(pasada + en_curso, 1, AHORA)
    assert [(x.inicio, x.activas) for x in f] == [(AHORA, 4)]


@pytest.mark.ac("AC-012-06")
def test_sin_reservas_no_hay_advertencia(autz):
    r = _sobrecupo(autz, {})(CTX_ADMIN, 1)
    assert r.franjas == () and r.hay_sobrecupo is False


# ------------------------------------------------------------------ AC-012-07: solo el administrador

@pytest.mark.ac("AC-012-07")
@pytest.mark.parametrize("usuario,rol,error", [
    (EMPLEADO_A, Rol.EMPLEADO, NoAutorizado),
    (CLIENTE_A, Rol.CLIENTE, NoAutorizado),
    (uuid4(), Rol.ADMINISTRADOR, SinPerfilEnLavadero),
    (ADMIN_BAJA, Rol.ADMINISTRADOR, MembresiaDesactivada),
])
def test_configurar_puestos_y_sobrecupo_denegados_a_quien_no_es_administrador(puestos, alm, autz, usuario, rol, error):
    ctx = Contexto(usuario, LAV_A, rol)
    with pytest.raises(error):
        puestos(ConfigurarPuestosCmd(9), ctx)
    with pytest.raises(error):
        _sobrecupo(autz, {})(ctx, 1)
    assert alm.puestos[LAV_A] == 3 and alm.escrituras == []


@pytest.mark.ac("AC-012-07")
def test_rol_del_contexto_distinto_al_de_la_membresia_se_deniega(puestos, alm):
    mentiroso = Contexto(CLIENTE_A, LAV_A, Rol.ADMINISTRADOR)
    with pytest.raises(SinPerfilEnLavadero):
        puestos(ConfigurarPuestosCmd(9), mentiroso)
    assert alm.escrituras == []


# ------------------------------------------------------------------ AC-012-08: aislamiento entre lavaderos

@pytest.mark.ac("AC-012-08")
def test_administrador_de_a_solo_cambia_los_puestos_de_a(puestos, alm):
    puestos(ConfigurarPuestosCmd(7), CTX_ADMIN)
    assert alm.puestos == {LAV_A: 7, LAV_B: 3}
    assert alm.escrituras == [(LAV_A, 7)]


@pytest.mark.ac("AC-012-08")
def test_administrador_de_b_no_puede_operar_en_el_contexto_de_a(puestos, alm):
    with pytest.raises(SinPerfilEnLavadero):
        puestos(ConfigurarPuestosCmd(7), Contexto(ADMIN_B, LAV_A, Rol.ADMINISTRADOR))
    assert alm.puestos == {LAV_A: 3, LAV_B: 3}


@pytest.mark.ac("AC-012-08")
def test_sobrecupo_cuenta_solo_reservas_del_lavadero_del_contexto(autz):
    datos = {LAV_A: _reservas_en(LAV_A, MANANA_10, 2), LAV_B: _reservas_en(LAV_B, MANANA_10, 9)}
    caso = _sobrecupo(autz, datos)
    assert caso(CTX_ADMIN, 1).franjas[0].activas == 2
    assert caso.repo.consultas == [LAV_A]  # type: ignore[attr-defined]


# ------------------------------------------------------------------ AC-012-09: error al guardar

@pytest.mark.ac("AC-012-09")
def test_error_al_guardar_informa_y_conserva_el_valor_anterior(puestos, alm):
    alm.falla = True
    with pytest.raises(ErrorGuardado):
        puestos(ConfigurarPuestosCmd(9), CTX_ADMIN)
    assert alm.puestos[LAV_A] == 3 and alm.commits == 0
    alm.falla = False  # el reintento funciona
    assert puestos(ConfigurarPuestosCmd(9), CTX_ADMIN).puestos == 9


@pytest.mark.ac("AC-012-09")
def test_adaptador_sql_traduce_el_fallo_tecnico_a_error_guardado():
    sesion = MagicMock()
    sesion.execute.side_effect = OperationalError("UPDATE", {}, Exception("caida"))
    with pytest.raises(ErrorGuardado) as e:
        ConfiguracionSql(sesion).guardar_puestos(LAV_A, 4)
    assert "intenta de nuevo" in e.value.mensaje
