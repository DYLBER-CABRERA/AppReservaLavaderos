"""SPEC-014 contra PostgreSQL real: Resumen del administrador (cuatro secciones, solo lectura)."""
from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.bootstrap.container import componer_consultas
from src.modules.consultas.application import (
    ErrorReporte,
    GenerarReporte,
    OpcionPeriodo,
    PeriodoInvalido,
)
from src.modules.consultas.infrastructure.sql import ReportesSql, ReportesUowSql
from src.shared.contexto import Contexto
from src.shared.errores import NoAutorizado
from src.shared.paginacion import LIMITE_TELEGRAM, paginar_texto
from tests.spec003_helpers import ZONA, Escenario, crear_escenario, local

HOY = local(0, 0).date()  # lunes 2030-03-04 en Bogota


@pytest.fixture
def esc(engine):
    e = crear_escenario(engine, puestos=1)
    e.admin = e.nuevo_usuario("administrador")  # type: ignore[attr-defined]
    e.consultas = componer_consultas(e.sf, e.identidad, e.configuracion, e.reloj)  # type: ignore[attr-defined]
    yield e
    e.limpiar()


def _rep(esc: Escenario, desde: date, hasta: date, ctx: Contexto | None = None):
    return esc.consultas.generar_reporte(ctx or esc.admin, desde, hasta)  # type: ignore[attr-defined]


def _mem(esc: Escenario, ctx: Contexto):
    return esc.escalar("SELECT id FROM membresia WHERE usuario_id = :u AND lavadero_id = :l",
                       u=ctx.usuario_id, l=ctx.lavadero_id)


def _res(esc: Escenario, inicio: datetime, estado: str = "confirmada", franjas: int = 2, servicio=None,
         cancelo: Contexto | None = None, lav=None, cliente: Contexto | None = None, tipo=None):
    """Reserva insertada por SQL (sin reglas de horario) y, si `cancelo`, su fila de historial a cancelada."""
    lav = lav or esc.lav
    c = cliente or esc.cliente
    rid = esc._uno(
        "INSERT INTO reserva (lavadero_id, cliente_membresia_id, servicio_id, tipo_vehiculo_id, inicio, fin, franjas, "
        "duracion_minutos, precio, estado, clave_idempotencia) VALUES (:l, :m, :s, :t, :i, :f, :n, :d, 1000, :e, :c) "
        "RETURNING id",
        l=lav, m=_mem(esc, c), s=servicio or esc.servicio, t=tipo or esc.tipo, i=inicio,
        f=inicio + timedelta(minutes=30 * franjas), n=franjas, d=30 * franjas, e=estado, c=uuid4().hex)
    if cancelo is not None:
        esc.sql("INSERT INTO historial_estado (reserva_id, lavadero_id, estado_anterior, estado_nuevo, "
                "responsable_membresia_id, fecha) VALUES (:r, :l, 'confirmada', 'cancelada', :m, now())",
                r=rid, l=lav, m=_mem(esc, cancelo))
    return rid


def _por_estado(rep) -> dict[str, int]:
    return {c.estado: c.cantidad for c in rep.por_estado}


# ------------------------------------------------------------------ AC-014-03 / 06 / 11

@pytest.mark.ac("AC-014-03")
@pytest.mark.ac("AC-014-06")
def test_resumen_con_cuatro_secciones_y_desglose_que_suma_el_total(esc: Escenario):
    _res(esc, local(0, 9))
    _res(esc, local(0, 11), "en atencion")
    _res(esc, local(1, 9), "finalizada")
    _res(esc, local(1, 12), "cancelada", cancelo=esc.cliente)
    rep = _rep(esc, HOY, HOY + timedelta(days=6))
    assert rep.total_reservas == 4
    assert _por_estado(rep) == {"confirmada": 1, "en atencion": 1, "finalizada": 1, "cancelada": 1}
    assert [c.estado for c in rep.por_estado] == ["confirmada", "en atencion", "finalizada", "cancelada"]
    assert len(rep.por_dia) == 7 and sum(d.cantidad for d in rep.por_dia) == rep.total_reservas
    assert [(d.dia, d.cantidad) for d in rep.por_dia[:2]] == [(HOY, 2), (HOY + timedelta(days=1), 2)]
    assert rep.servicios_mas_solicitados[0].reservas == 3
    assert rep.ocupacion.franjas_ocupadas == 6
    assert rep.cancelaciones.total == 1 and rep.sin_reservas is False


@pytest.mark.ac("AC-014-11")
def test_periodo_sin_reservas_muestra_ceros(esc: Escenario):
    rep = _rep(esc, HOY, HOY)
    assert rep.sin_reservas and rep.total_reservas == 0
    assert set(_por_estado(rep).values()) == {0}
    assert [d.cantidad for d in rep.por_dia] == [0]
    assert rep.servicios_mas_solicitados == ()
    assert (rep.ocupacion.franjas_ocupadas, rep.ocupacion.porcentaje) == (0, Decimal("0.0"))
    assert (rep.cancelaciones.total, rep.cancelaciones.porcentaje) == (0, Decimal("0.0"))


# ------------------------------------------------------------------ AC-014-05 bordes

@pytest.mark.ac("AC-014-05")
def test_bordes_del_periodo_en_la_zona_del_lavadero(esc: Escenario):
    desde, hasta = HOY + timedelta(days=1), HOY + timedelta(days=3)
    dentro = [datetime.combine(desde, datetime.min.time(), tzinfo=ZONA),
              datetime.combine(hasta, datetime.min.time(), tzinfo=ZONA) + timedelta(hours=23, minutes=30)]
    fuera = [datetime.combine(hasta + timedelta(days=1), datetime.min.time(), tzinfo=ZONA),
             datetime.combine(desde, datetime.min.time(), tzinfo=ZONA) - timedelta(minutes=30)]
    for i in dentro + fuera:
        _res(esc, i, franjas=1)
    rep = _rep(esc, desde, hasta)
    assert rep.total_reservas == 2
    assert [(d.dia, d.cantidad) for d in rep.por_dia] == [(desde, 1), (desde + timedelta(days=1), 0), (hasta, 1)]


# ------------------------------------------------------------------ AC-014-07 servicios

@pytest.mark.ac("AC-014-07")
def test_top_5_por_reservas_no_canceladas_empate_por_nombre_e_inactivos(esc: Escenario):
    nombres = {}
    for nombre, n in [("Zeta", 3), ("Alfa", 3), ("Beta", 2), ("Gamma", 1), ("Delta", 1), ("Epsilon", 1)]:
        sid = esc._uno("INSERT INTO servicio (lavadero_id, nombre, duracion_min, activo) VALUES (:l, :n, 60, :a) "
                       "RETURNING id", l=esc.lav, n=nombre, a=nombre != "Zeta")
        nombres[nombre] = sid
        for k in range(n):
            _res(esc, local(1, 8) + timedelta(minutes=30 * k), servicio=sid)
    for _ in range(5):  # las canceladas no cuentan
        _res(esc, local(1, 9), "cancelada", servicio=nombres["Gamma"])
    rep = _rep(esc, HOY, HOY + timedelta(days=2))
    assert [(s.nombre, s.reservas) for s in rep.servicios_mas_solicitados] == [
        ("Alfa", 3), ("Zeta", 3), ("Beta", 2), ("Delta", 1), ("Epsilon", 1)]


@pytest.mark.ac("AC-014-07")
def test_menos_de_5_servicios_muestra_los_que_hay(esc: Escenario):
    _res(esc, local(1, 9))
    _res(esc, local(1, 10), "cancelada")
    assert [(s.nombre, s.reservas) for s in _rep(esc, HOY, HOY + timedelta(days=1)).servicios_mas_solicitados] == [
        ("Srv", 1)]


# ------------------------------------------------------------------ AC-014-08 / 09 ocupacion

def _horario_un_dia(esc: Escenario, dia: date, apertura: str, cierre: str) -> None:
    esc.sql("DELETE FROM horario_atencion WHERE lavadero_id = :l", l=esc.lav)
    esc.sql("INSERT INTO horario_atencion (lavadero_id, dia_semana, apertura, cierre) VALUES (:l, :d, :a, :c)",
            l=esc.lav, d=dia.weekday(), a=apertura, c=cierre)


@pytest.mark.ac("AC-014-08")
def test_ocupacion_50_con_1_puesto_y_25_con_2(esc: Escenario):
    _horario_un_dia(esc, HOY, "08:00", "10:00")
    _res(esc, local(0, 8))
    _res(esc, local(0, 9), "cancelada")
    rep = _rep(esc, HOY, HOY)
    assert (rep.ocupacion.franjas_ocupadas, rep.ocupacion.franjas_disponibles, rep.ocupacion.porcentaje) == (
        2, 4, Decimal("50.0"))
    esc.sql("UPDATE lavadero SET puestos = 2 WHERE id = :l", l=esc.lav)
    assert _rep(esc, HOY, HOY).ocupacion.porcentaje == Decimal("25.0")


@pytest.mark.ac("AC-014-08")
def test_ocupacion_un_decimal_y_sin_tope(esc: Escenario):
    _horario_un_dia(esc, HOY, "08:00", "09:30")  # 3 franjas
    _res(esc, local(0, 8), franjas=1)
    assert _rep(esc, HOY, HOY).ocupacion.porcentaje == Decimal("33.3")
    _res(esc, local(0, 8), franjas=3)
    _res(esc, local(0, 8), franjas=2)
    assert _rep(esc, HOY, HOY).ocupacion.porcentaje == Decimal("200.0")


@pytest.mark.ac("AC-014-09")
def test_sin_horario_de_atencion_no_divide_por_cero(esc: Escenario):
    esc.sql("DELETE FROM horario_atencion WHERE lavadero_id = :l", l=esc.lav)
    _res(esc, local(0, 8))
    rep = _rep(esc, HOY, HOY + timedelta(days=6))
    assert rep.ocupacion.sin_horario and rep.ocupacion.porcentaje is None
    assert rep.ocupacion.franjas_ocupadas == 2


@pytest.mark.ac("AC-014-09")
def test_las_canceladas_no_ocupan(esc: Escenario):
    _res(esc, local(0, 8), "cancelada")
    rep = _rep(esc, HOY, HOY)
    assert rep.ocupacion.franjas_ocupadas == 0 and rep.ocupacion.porcentaje == Decimal("0.0")


# ------------------------------------------------------------------ AC-014-10 cancelaciones

@pytest.mark.ac("AC-014-10")
def test_cancelaciones_por_cliente_y_por_negocio_con_los_casos_de_uso(esc: Escenario):
    r1 = esc.confirmar(local(2, 10)).reserva
    r2 = esc.confirmar(local(2, 12)).reserva
    r3 = esc.confirmar(local(2, 14)).reserva
    esc.confirmar(local(2, 16))
    esc.reservas.confirmar_cancelacion(r1.id, esc.cliente)  # type: ignore[attr-defined]
    esc.reservas.confirmar_cancelacion_negocio(r2.id, esc.admin)  # type: ignore[attr-defined]
    esc.reservas.confirmar_cancelacion_negocio(r3.id, esc.admin)  # type: ignore[attr-defined]
    c = _rep(esc, HOY, HOY + timedelta(days=6)).cancelaciones
    assert (c.total, c.porcentaje, c.por_cliente, c.por_negocio, c.sin_responsable) == (
        3, Decimal("75.0"), 1, 2, 0)


@pytest.mark.ac("AC-014-10")
def test_cancelada_sin_fila_de_historial_queda_sin_responsable(esc: Escenario):
    _res(esc, local(1, 9), "cancelada")
    _res(esc, local(1, 10), "confirmada")
    _res(esc, local(1, 11), "confirmada")
    c = _rep(esc, HOY, HOY + timedelta(days=1)).cancelaciones
    assert (c.total, c.porcentaje, c.por_cliente, c.por_negocio, c.sin_responsable) == (
        1, Decimal("33.3"), 0, 0, 1)


# ------------------------------------------------------------------ AC-014-12 / 13 permisos y aislamiento

@pytest.mark.ac("AC-014-12")
@pytest.mark.parametrize("rol", ["cliente", "empleado"])
def test_solo_el_administrador_genera_reportes(esc: Escenario, rol: str):
    ctx = esc.cliente if rol == "cliente" else esc.nuevo_usuario("empleado")
    with pytest.raises(NoAutorizado):
        _rep(esc, HOY, HOY, ctx)
    with pytest.raises(NoAutorizado):
        esc.consultas.periodo_rapido(ctx, OpcionPeriodo.HOY)  # type: ignore[attr-defined]


@pytest.mark.ac("AC-014-13")
def test_datos_de_otro_lavadero_no_se_cuentan(esc: Escenario):
    otro = esc.otro_lavadero()
    srv_b, tipo_b = esc.nuevo_servicio(lav=otro), esc.nuevo_tipo(lav=otro)
    cli_b = esc.nuevo_usuario(lav=otro)
    admin_b = esc.nuevo_usuario("administrador", lav=otro)
    esc.sql("UPDATE servicio SET nombre = 'Ajeno' WHERE id = :s", s=srv_b)
    for h in (8, 10, 12):
        _res(esc, local(0, h), lav=otro, servicio=srv_b, tipo=tipo_b, cliente=cli_b)
    _res(esc, local(0, 14), "cancelada", lav=otro, servicio=srv_b, tipo=tipo_b, cliente=cli_b, cancelo=admin_b)
    _res(esc, local(0, 9))
    rep = _rep(esc, HOY, HOY)
    assert rep.total_reservas == 1
    assert [s.nombre for s in rep.servicios_mas_solicitados] == ["Srv"]
    assert rep.ocupacion.franjas_ocupadas == 2
    assert rep.cancelaciones.total == 0 and rep.cancelaciones.por_negocio == 0


# ------------------------------------------------------------------ AC-014-14 lectura en vivo

@pytest.mark.ac("AC-014-14")
def test_actualizar_incluye_una_cancelacion_posterior(esc: Escenario):
    r = esc.confirmar(local(2, 10)).reserva
    antes = _rep(esc, HOY, HOY + timedelta(days=6))
    esc.reservas.confirmar_cancelacion(r.id, esc.cliente)  # type: ignore[attr-defined]
    despues = _rep(esc, HOY, HOY + timedelta(days=6))
    assert (antes.cancelaciones.total, despues.cancelaciones.total) == (0, 1)
    assert despues.cancelaciones.por_cliente == 1


# ------------------------------------------------------------------ AC-014-15 periodos rapidos

@pytest.mark.ac("AC-014-15")
def test_periodos_rapidos_con_la_fecha_local_del_lavadero(esc: Escenario):
    esc.reloj.fijar(datetime(2030, 3, 15, 3, 0, tzinfo=UTC))
    hoy = date(2030, 3, 14)  # 03:00 UTC = 22:00 del dia anterior en Bogota
    pr = esc.consultas.periodo_rapido  # type: ignore[attr-defined]
    assert (pr(esc.admin, OpcionPeriodo.HOY).desde, pr(esc.admin, OpcionPeriodo.HOY).hasta) == (hoy, hoy)  # type: ignore[attr-defined]
    p7 = pr(esc.admin, OpcionPeriodo.ULTIMOS_7)  # type: ignore[attr-defined]
    p30 = pr(esc.admin, OpcionPeriodo.ULTIMOS_30)  # type: ignore[attr-defined]
    pm = pr(esc.admin, OpcionPeriodo.ESTE_MES)  # type: ignore[attr-defined]
    assert (p7.desde, p7.hasta) == (date(2030, 3, 8), hoy)
    assert (p30.desde, p30.hasta) == (date(2030, 2, 13), hoy)
    assert (pm.desde, pm.hasta) == (date(2030, 3, 1), hoy)


# ------------------------------------------------------------------ AC-014-02 / 04 periodo invalido

@pytest.mark.ac("AC-014-02")
def test_fin_anterior_al_inicio_no_genera_nada(esc: Escenario):
    with pytest.raises(PeriodoInvalido):
        _rep(esc, HOY, HOY - timedelta(days=1))


@pytest.mark.ac("AC-014-04")
def test_mas_de_366_dias_se_rechaza_y_366_se_acepta(esc: Escenario):
    with pytest.raises(PeriodoInvalido):
        _rep(esc, HOY, HOY + timedelta(days=366))
    assert len(_rep(esc, HOY, HOY + timedelta(days=365)).por_dia) == 366


# ------------------------------------------------------------------ AC-014-01 paginas

@pytest.mark.ac("AC-014-01")
def test_detalle_por_dia_de_366_dias_se_pagina_sin_superar_4096(esc: Escenario):
    rep = _rep(esc, HOY, HOY + timedelta(days=365))
    lineas = [f"{d.dia:%d/%m/%Y}: {d.cantidad} reservas" for d in rep.por_dia]
    paginas = paginar_texto(lineas)
    assert len(paginas) > 1 and all(len(p) <= LIMITE_TELEGRAM for p in paginas)


@pytest.mark.ac("AC-014-17")
def test_el_reporte_no_contiene_uuid(esc: Escenario):
    _res(esc, local(0, 9), "cancelada", cancelo=esc.admin)  # type: ignore[attr-defined]
    rep = _rep(esc, HOY, HOY)
    texto = repr(rep)
    assert str(esc.lav) not in texto and str(esc.servicio) not in texto


# ------------------------------------------------------------------ AC-014-16 error tecnico

class _RepoRoto(ReportesSql):
    """Falla en la ULTIMA seccion, despues de haber leido las otras tres."""

    def cancelaciones_por_rol(self, *a, **k):  # type: ignore[no-untyped-def]
        return ReportesSql.servicios_mas_solicitados(self, *a, **k, limite=-1)  # LIMIT negativo: error SQL


class _UowRoto(ReportesUowSql):
    def __enter__(self):  # type: ignore[no-untyped-def]
        super().__enter__()
        self.repo = _RepoRoto(self._s)
        return self


@pytest.mark.ac("AC-014-16")
def test_error_tecnico_no_devuelve_datos_parciales(esc: Escenario):
    _res(esc, local(0, 9))
    gen = GenerarReporte(lambda: _UowRoto(esc.sf), esc.configuracion.lectura,  # type: ignore[attr-defined]
                         esc.identidad.autorizacion, esc.reloj)  # type: ignore[attr-defined]
    with pytest.raises(ErrorReporte):
        gen(esc.admin, HOY, HOY)  # type: ignore[attr-defined]


@pytest.mark.ac("AC-014-16")
def test_base_de_datos_caida_responde_error_de_reporte(esc: Escenario, pg_url: str):
    caida = create_engine("postgresql+psycopg://x:y@127.0.0.1:1/nada", connect_args={"connect_timeout": 1})
    gen = GenerarReporte(lambda: ReportesUowSql(sessionmaker(caida)), esc.configuracion.lectura,  # type: ignore[attr-defined]
                         esc.identidad.autorizacion, esc.reloj)  # type: ignore[attr-defined]
    with pytest.raises(ErrorReporte):
        gen(esc.admin, HOY, HOY)  # type: ignore[attr-defined]
    caida.dispose()
