"""SPEC-006 con repositorios en memoria: `ListarMisReservas` y `ObtenerMiReserva` (reservas)."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from src.modules.catalogo.application import ConsultarCatalogo
from src.modules.catalogo.domain.modelo import Servicio, TipoVehiculo
from src.modules.identidad_acceso.application import Autorizacion
from src.modules.identidad_acceso.domain.modelo import Membresia, MembresiaDesactivada, SinPerfilEnLavadero
from src.modules.reservas.application import (
    ESTADOS_ACTIVOS,
    EstadoReserva,
    ListarMisReservas,
    ObtenerMiReserva,
    SolicitudInvalida,
    VistaReservas,
)
from src.modules.reservas.domain.modelo import Reserva
from src.shared.clock import RelojFalso
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado, NoEncontrado

LAV_A, LAV_B = uuid4(), uuid4()
AHORA = datetime(2030, 3, 4, 13, 0, tzinfo=UTC)
SRV_A, SRV_INACTIVO, TIPO_A = uuid4(), uuid4(), uuid4()
USR_1, USR_2, EMPLEADO, ADMIN, BAJA = (uuid4() for _ in range(5))
MEM = {u: uuid4() for u in (USR_1, USR_2, EMPLEADO, ADMIN, BAJA)}


def _reserva(mem: UUID, inicio: datetime, estado=EstadoReserva.CONFIRMADA, lav=LAV_A, srv=SRV_A, **kw) -> Reserva:
    return Reserva(
        kw.get("id", uuid4()), lav, mem, srv, TIPO_A, inicio, inicio + timedelta(minutes=60), 2, 60,
        Decimal("50000.00"), estado, kw.get("obs"), uuid4().hex,
    )


class _Repo:
    """Implementa los filtros del puerto en memoria y registra los argumentos recibidos."""

    def __init__(self, datos: list[Reserva]) -> None:
        self.datos, self.llamadas = datos, []

    def _filtrar(self, lav, mem, estados, fin_despues_de):
        return [r for r in self.datos if r.lavadero_id == lav and r.cliente_membresia_id == mem
                and (estados is None or r.estado in estados)
                and (fin_despues_de is None or r.fin > fin_despues_de)]

    def contar_por_cliente(self, lav, mem, *, estados=None, fin_despues_de=None):
        return len(self._filtrar(lav, mem, estados, fin_despues_de))

    def listar_por_cliente(self, lav, mem, *, estados=None, fin_despues_de=None, orden="desc", offset=0, limite=5):
        self.llamadas.append({"lav": lav, "mem": mem, "estados": estados, "fin_despues_de": fin_despues_de,
                              "orden": orden, "offset": offset, "limite": limite})
        r = sorted(self._filtrar(lav, mem, estados, fin_despues_de), key=lambda x: (x.inicio, x.id),
                   reverse=orden == "desc")
        return r[offset: offset + limite]

    def obtener(self, lav, reserva_id, bloquear=False):
        return next((r for r in self.datos if r.id == reserva_id and r.lavadero_id == lav), None)


class _Uow:
    def __init__(self, repo: _Repo) -> None:
        self.repo = repo

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None


class _UowCatalogo:
    def __init__(self) -> None:
        self.servicios = SimpleNamespace(
            obtener=lambda lav, i: {SRV_A: Servicio(SRV_A, LAV_A, "Lavado completo", None, 60, True),
                                    SRV_INACTIVO: Servicio(SRV_INACTIVO, LAV_A, "Pulido", None, 90, False)
                                    }.get(i) if lav == LAV_A else None,
            listar=lambda lav, solo_activos=False: [
                Servicio(SRV_A, LAV_A, "Lavado completo", None, 60, True),
                Servicio(SRV_INACTIVO, LAV_A, "Pulido", None, 90, False)] if lav == LAV_A else [])
        self.tipos = SimpleNamespace(
            obtener=lambda lav, i: TipoVehiculo(TIPO_A, LAV_A, "Moto", False) if lav == LAV_A and i == TIPO_A else None,
            listar=lambda lav, solo_activos=False: [TipoVehiculo(TIPO_A, LAV_A, "Moto", False)] if lav == LAV_A else [])

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None


class _UowIdentidad:
    def __init__(self) -> None:
        roles = {USR_1: Rol.CLIENTE, USR_2: Rol.CLIENTE, EMPLEADO: Rol.EMPLEADO, ADMIN: Rol.ADMINISTRADOR,
                 BAJA: Rol.CLIENTE}
        m = {(u, LAV_A): Membresia(MEM[u], u, LAV_A, rol, u != BAJA) for u, rol in roles.items()}
        self.membresias = SimpleNamespace(obtener=lambda u, lav: m.get((u, lav)))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None


def _casos(datos: list[Reserva]):
    repo = _Repo(datos)
    cat = ConsultarCatalogo(lambda: _UowCatalogo())  # type: ignore[arg-type]
    cfg = SimpleNamespace(consultar=lambda lav: SimpleNamespace(zona_horaria="America/Bogota"))
    args = (lambda: _Uow(repo), cat, cfg, Autorizacion(lambda: _UowIdentidad()), RelojFalso(AHORA))
    return ListarMisReservas(*args), ObtenerMiReserva(*args), repo  # type: ignore[arg-type]


def ctx(usuario=USR_1, rol=Rol.CLIENTE, lav=LAV_A) -> Contexto:
    return Contexto(usuario, lav, rol)


def _doce() -> list[Reserva]:
    return [_reserva(MEM[USR_1], AHORA + timedelta(days=d)) for d in range(1, 13)]


# ------------------------------------------------------------------ AC-006-01 paginacion

@pytest.mark.ac("AC-006-01")
def test_pagina_de_a_5_con_anterior_y_siguiente():
    listar, _o, _r = _casos(_doce())
    p0, p1, p2 = (listar(ctx(), VistaReservas.HISTORIAL, n) for n in range(3))
    assert [len(p.items) for p in (p0, p1, p2)] == [5, 5, 2]
    assert (p0.total_paginas, p0.total_items) == (3, 12)
    assert (p0.hay_anterior, p0.hay_siguiente, p2.hay_anterior, p2.hay_siguiente) == (False, True, True, False)
    assert {r.id for r in p0.items}.isdisjoint({r.id for r in p1.items})


@pytest.mark.ac("AC-006-01")
@pytest.mark.parametrize("pedida,esperada", [(3, 2), (99, 2), (-1, 0), (-100, 0)])
def test_pagina_fuera_de_rango_devuelve_la_ultima_o_la_primera(pedida, esperada):
    listar, _o, _r = _casos(_doce())
    p = listar(ctx(), VistaReservas.HISTORIAL, pedida)
    assert p.pagina == esperada and len(p.items) == (2 if esperada == 2 else 5)


@pytest.mark.ac("AC-006-01")
def test_tamano_de_pagina_menor_que_1_se_rechaza():
    listar, _o, _r = _casos(_doce())
    with pytest.raises(SolicitudInvalida):
        listar(ctx(), VistaReservas.HISTORIAL, 0, 0)


# ------------------------------------------------------------------ AC-006-02 solo propias

@pytest.mark.ac("AC-006-02")
def test_solo_se_consulta_la_membresia_y_el_lavadero_del_contexto():
    otras = [_reserva(MEM[USR_2], AHORA + timedelta(days=1)), _reserva(uuid4(), AHORA, lav=LAV_B)]
    listar, _o, repo = _casos(_doce() + otras)
    p = listar(ctx(), VistaReservas.HISTORIAL, 0, 50)
    assert p.total_items == 12 and all(r.lavadero_id == LAV_A for r in p.items)
    assert (repo.llamadas[0]["lav"], repo.llamadas[0]["mem"]) == (LAV_A, MEM[USR_1])
    assert listar(ctx(USR_2), VistaReservas.HISTORIAL).total_items == 1


# ------------------------------------------------------------------ AC-006-03 vacio

@pytest.mark.ac("AC-006-03")
def test_cliente_sin_reservas_obtiene_pagina_vacia_sin_consultar_listado():
    listar, _o, repo = _casos([])
    p = listar(ctx(), VistaReservas.HISTORIAL)
    assert (p.items, p.total_items, p.total_paginas, p.pagina) == ((), 0, 1, 0)
    assert repo.llamadas == []


# ------------------------------------------------------------------ AC-006-04..06 vistas

@pytest.mark.ac("AC-006-04")
def test_historial_incluye_todos_los_estados_por_inicio_descendente():
    datos = [_reserva(MEM[USR_1], AHORA + timedelta(hours=h), e) for h, e in enumerate(EstadoReserva)]
    listar, _o, repo = _casos(datos)
    p = listar(ctx(), VistaReservas.HISTORIAL)
    assert repo.llamadas[0]["estados"] is None and repo.llamadas[0]["orden"] == "desc"
    assert [r.estado for r in p.items] == ["cancelada", "finalizada", "en atencion", "confirmada"]


@pytest.mark.ac("AC-006-05")
def test_solo_realizadas_filtra_finalizadas():
    datos = [_reserva(MEM[USR_1], AHORA + timedelta(hours=h), e) for h, e in enumerate(EstadoReserva)]
    listar, _o, repo = _casos(datos)
    p = listar(ctx(), VistaReservas.REALIZADAS)
    assert repo.llamadas[0]["estados"] == (EstadoReserva.FINALIZADA,) and repo.llamadas[0]["orden"] == "desc"
    assert [r.estado for r in p.items] == ["finalizada"]


@pytest.mark.ac("AC-006-06")
def test_proximas_usa_estados_activos_fin_posterior_a_ahora_y_orden_ascendente():
    datos = [_reserva(MEM[USR_1], AHORA + timedelta(days=d)) for d in (3, 1, 2)]
    datos.append(_reserva(MEM[USR_1], AHORA - timedelta(days=2)))  # ya termino
    datos.append(_reserva(MEM[USR_1], AHORA + timedelta(days=1), EstadoReserva.CANCELADA))
    listar, _o, repo = _casos(datos)
    p = listar(ctx(), VistaReservas.PROXIMAS)
    ll = repo.llamadas[0]
    assert (ll["estados"], ll["fin_despues_de"], ll["orden"]) == (ESTADOS_ACTIVOS, AHORA, "asc")
    assert [r.inicio for r in p.items] == sorted(r.inicio for r in p.items) and len(p.items) == 3


# ------------------------------------------------------------------ AC-006-07 detalle

@pytest.mark.ac("AC-006-07")
def test_detalle_trae_servicio_tipo_fechas_locales_duracion_precio_estado_y_observaciones():
    r = _reserva(MEM[USR_1], datetime(2030, 3, 5, 15, 0, tzinfo=UTC), obs="Lavar tapicería")
    _l, obtener, _r = _casos([r])
    d = obtener(ctx(), r.id)
    assert (d.servicio_nombre, d.tipo_vehiculo_nombre) == ("Lavado completo", "Moto")
    assert (d.inicio.hour, d.fin.hour, d.zona_horaria) == (10, 11, "America/Bogota")  # Bogota = UTC-5
    assert (d.duracion_minutos, d.precio, d.estado, d.observaciones) == (60, Decimal("50000.00"), "confirmada",
                                                                         "Lavar tapicería")
    assert not hasattr(d, "historial_estado") and not hasattr(d, "historial")


# ------------------------------------------------------------------ AC-006-08 aislamiento

@pytest.mark.ac("AC-006-08")
def test_reserva_de_otro_cliente_de_otro_lavadero_o_inexistente_responden_igual():
    ajena = _reserva(MEM[USR_2], AHORA + timedelta(days=1))
    de_b = _reserva(uuid4(), AHORA + timedelta(days=1), lav=LAV_B)
    _l, obtener, _r = _casos([ajena, de_b])
    mensajes = set()
    for rid in (ajena.id, de_b.id, uuid4()):
        with pytest.raises(NoEncontrado) as e:
            obtener(ctx(), rid)
        mensajes.add(e.value.mensaje)
    assert len(mensajes) == 1  # no revela si existe


@pytest.mark.ac("AC-006-08")
def test_si_el_repositorio_devolviera_una_reserva_de_otro_lavadero_se_rechaza():
    de_b = _reserva(MEM[USR_1], AHORA + timedelta(days=1), lav=LAV_B)
    _l, obtener, repo = _casos([de_b])
    repo.obtener = lambda lav, rid, bloquear=False: de_b  # type: ignore[method-assign]
    with pytest.raises(NoEncontrado):
        obtener(ctx(), de_b.id)


# ------------------------------------------------------------------ AC-006-09 solo clientes

@pytest.mark.ac("AC-006-09")
@pytest.mark.parametrize("usuario,rol,error", [
    (EMPLEADO, Rol.EMPLEADO, NoAutorizado),
    (ADMIN, Rol.ADMINISTRADOR, NoAutorizado),
    (uuid4(), Rol.CLIENTE, SinPerfilEnLavadero),
    (BAJA, Rol.CLIENTE, MembresiaDesactivada),
    (USR_1, Rol.ADMINISTRADOR, SinPerfilEnLavadero),  # rol del contexto que no es el de la membresia
])
def test_solo_el_cliente_activo_usa_mis_reservas(usuario, rol, error):
    r = _reserva(MEM[USR_1], AHORA + timedelta(days=1))
    listar, obtener, repo = _casos([r])
    with pytest.raises(error):
        listar(ctx(usuario, rol), VistaReservas.HISTORIAL)
    with pytest.raises(error):
        obtener(ctx(usuario, rol), r.id)
    assert repo.llamadas == []


# ------------------------------------------------------------------ AC-006-10 / AC-006-11

@pytest.mark.ac("AC-006-10")
def test_el_estado_del_dto_es_un_valor_de_estado_reserva_para_los_cuatro_estados():
    datos = [_reserva(MEM[USR_1], AHORA + timedelta(hours=h), e) for h, e in enumerate(EstadoReserva)]
    listar, _o, _r = _casos(datos)
    vistos = {EstadoReserva(r.estado) for r in listar(ctx(), VistaReservas.HISTORIAL).items}
    assert vistos == set(EstadoReserva)


@pytest.mark.ac("AC-006-11")
def test_servicio_y_tipo_desactivados_se_muestran_con_su_nombre_y_los_datos_guardados():
    r = _reserva(MEM[USR_1], AHORA + timedelta(days=1), srv=SRV_INACTIVO)  # servicio y tipo inactivos
    listar, obtener, _r = _casos([r])
    for d in (listar(ctx(), VistaReservas.HISTORIAL).items[0], obtener(ctx(), r.id)):
        assert (d.servicio_nombre, d.tipo_vehiculo_nombre) == ("Pulido", "Moto")
        assert (d.duracion_minutos, d.precio) == (60, Decimal("50000.00"))  # lo guardado, no los 90 min actuales
