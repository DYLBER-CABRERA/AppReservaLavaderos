"""SPEC-002 contra PostgreSQL real: consulta de disponibilidad del cliente y fechas sugeridas."""
from __future__ import annotations

from datetime import time, timedelta
from uuid import uuid4

import pytest

from src.modules.reservas.application import (
    FueraDeHorario,
    FueraDeVentana,
    PrepararReservaCmd,
    ServicioInactivo,
    SinCupo,
)
from src.shared.contexto import Contexto
from src.shared.errores import ErrorDominio, NoAutorizado, NoEncontrado
from tests.spec003_helpers import Escenario, crear_escenario, local


@pytest.fixture
def esc(engine):
    e = crear_escenario(engine, puestos=1)
    yield e
    e.limpiar()


def _horario(esc: Escenario, tramos: list[tuple[str, str]]) -> None:
    esc.sql("DELETE FROM horario_atencion WHERE lavadero_id = :l", l=esc.lav)
    for d in range(7):
        for a, c in tramos:
            esc.sql("INSERT INTO horario_atencion (lavadero_id, dia_semana, apertura, cierre) VALUES (:l,:d,:a,:c)",
                    l=esc.lav, d=d, a=a, c=c)


def _disp(esc: Escenario, dias: int, servicio=None, ctx: Contexto | None = None):
    return esc.reservas.consultar_disponibilidad(  # type: ignore[attr-defined]
        ctx or esc.cliente, servicio or esc.servicio, local(dias, 0).date())


def _sug(esc: Escenario, dias: int, servicio=None, ctx: Contexto | None = None):
    return esc.reservas.sugerir_fechas_con_cupo(  # type: ignore[attr-defined]
        ctx or esc.cliente, servicio or esc.servicio, local(dias, 0).date())


def _horas(dto) -> list[str]:
    return [i.strftime("%H:%M") for i in dto.inicios]


# ------------------------------------------------------------------ AC-002-01 ejemplo de la SPEC

@pytest.mark.ac("AC-002-01")
def test_ejemplo_de_la_spec_con_1_y_2_puestos(esc: Escenario):
    _horario(esc, [("08:00", "12:00")])
    esc.reservar_directo(local(2, 9, 0))  # 09:00-10:00
    d = _disp(esc, 2)
    assert _horas(d) == ["08:00", "10:00", "10:30", "11:00"]
    assert (d.servicio_nombre, d.duracion_minutos, d.zona_horaria) == ("Srv", 60, "America/Bogota")
    assert d.sin_cupo is False
    esc.sql("UPDATE lavadero SET puestos = 2 WHERE id = :l", l=esc.lav)
    assert _horas(_disp(esc, 2)) == ["08:00", "08:30", "09:00", "09:30", "10:00", "10:30", "11:00"]


# ------------------------------------------------------------------ AC-002-02 / 03 sugerencias

@pytest.mark.ac("AC-002-02")
def test_dia_lleno_sugiere_5_fechas_cercanas_en_orden(esc: Escenario):
    esc.reservar_directo(local(10, 8, 0), franjas=20)  # dia 10 lleno (08:00-18:00)
    assert _disp(esc, 10).sin_cupo is True
    sug = _sug(esc, 10)
    esperadas = [local(d, 0).date() for d in (8, 9, 11, 12)]
    assert list(sug.fechas) == sorted(sug.fechas) and len(sug.fechas) == 5
    assert set(esperadas) <= set(sug.fechas) and local(10, 0).date() not in sug.fechas
    # empate a 2 dias (8 y 12): las mas tempranas primero -> 8, 9, 11, 12 y luego 7 (empata con 13)
    assert local(7, 0).date() in sug.fechas and local(13, 0).date() not in sug.fechas


@pytest.mark.ac("AC-002-02")
def test_sugerencias_saltan_dias_llenos_y_sin_atencion(esc: Escenario):
    for d in (9, 11):
        esc.reservar_directo(local(d, 8, 0), franjas=20)
    domingo = next(d for d in range(1, 30) if local(d, 0).weekday() == 6)
    esc.sql("DELETE FROM horario_atencion WHERE lavadero_id = :l AND dia_semana = 6", l=esc.lav)
    sug = _sug(esc, 10)
    assert local(9, 0).date() not in sug.fechas and local(11, 0).date() not in sug.fechas
    assert local(domingo, 0).date() not in sug.fechas


@pytest.mark.ac("AC-002-03")
def test_ningun_dia_con_cupo_devuelve_sin_fechas_y_los_dias_de_la_ventana(esc: Escenario):
    esc.sql("UPDATE lavadero SET max_anticipacion_dias = 3 WHERE id = :l", l=esc.lav)
    for d in range(0, 4):
        esc.reservar_directo(local(d, 8, 0), franjas=20)
    sug = _sug(esc, 1)
    assert sug.fechas == () and sug.dias_ventana == 3 and sug.sin_disponibilidad


# ------------------------------------------------------------------ AC-002-04 / 05 franjas y horario

@pytest.mark.ac("AC-002-04")
@pytest.mark.parametrize("duracion,n", [(30, 20), (31, 19), (45, 19), (60, 19)])
def test_duracion_ocupa_ceil_franjas(esc: Escenario, duracion: int, n: int):
    srv = esc.nuevo_servicio(duracion)
    d = _disp(esc, 2, servicio=srv)
    assert len(d.inicios) == n and d.duracion_minutos == duracion
    esc.reservar_directo(local(2, 9, 0), franjas=1)  # 09:00-09:30
    horas = _horas(_disp(esc, 2, servicio=srv))
    assert "09:00" not in horas
    assert ("08:30" in horas) is (duracion == 30)


@pytest.mark.ac("AC-002-05")
def test_apertura_no_alineada_y_dos_tramos(esc: Escenario):
    _horario(esc, [("08:10", "12:00"), ("14:00", "18:00")])
    horas = _horas(_disp(esc, 2))
    assert horas[0] == "08:30" and all(h.endswith((":00", ":30")) for h in horas)
    assert "11:30" not in horas and "12:00" not in horas and "13:30" not in horas  # no cruza el mediodia
    assert "14:00" in horas and horas[-1] == "17:00"


# ------------------------------------------------------------------ AC-002-06 ventana

@pytest.mark.ac("AC-002-06")
def test_ventana_minima_y_maxima_inclusivas(esc: Escenario):
    hoy = _horas(_disp(esc, 0))  # ahora 08:00: minimo 10:00 inclusivo
    assert hoy[0] == "10:00"
    ultimo = _disp(esc, 30)  # ahora + 30 dias = 08:00 de ese dia, inclusivo
    assert _horas(ultimo) == ["08:00"]
    with pytest.raises(FueraDeVentana):
        _disp(esc, 31)
    with pytest.raises(FueraDeVentana):
        _disp(esc, -1)


# ------------------------------------------------------------------ AC-002-07 / 08 estados y puestos

@pytest.mark.ac("AC-002-07")
@pytest.mark.parametrize("estado,ocupa", [("confirmada", True), ("en atencion", True), ("cancelada", False),
                                          ("finalizada", False)])
def test_solo_confirmada_y_en_atencion_ocupan(esc: Escenario, estado: str, ocupa: bool):
    esc.reservar_directo(local(2, 10, 0))
    esc.sql("UPDATE reserva SET estado = :e WHERE lavadero_id = :l", e=estado, l=esc.lav)
    assert ("10:00" not in _horas(_disp(esc, 2))) is ocupa


@pytest.mark.ac("AC-002-08")
def test_usa_los_puestos_vigentes(esc: Escenario):
    esc.reservar_directo(local(2, 10, 0))
    assert "10:00" not in _horas(_disp(esc, 2))
    esc.sql("UPDATE lavadero SET puestos = 2 WHERE id = :l", l=esc.lav)
    assert "10:00" in _horas(_disp(esc, 2))
    esc.sql("UPDATE lavadero SET puestos = 1 WHERE id = :l", l=esc.lav)
    assert "10:00" not in _horas(_disp(esc, 2))


# ------------------------------------------------------------------ AC-002-09 / 10 / 11

@pytest.mark.ac("AC-002-09")
def test_servicio_inactivo_inexistente_o_ajeno_y_sin_tarifa(esc: Escenario):
    inactivo = esc.nuevo_servicio(activo=False)
    with pytest.raises(ServicioInactivo):
        _disp(esc, 2, servicio=inactivo)
    with pytest.raises(ServicioInactivo):
        _sug(esc, 2, servicio=inactivo)
    ajeno = esc.nuevo_servicio(lav=esc.otro_lavadero())
    for sid in (ajeno, uuid4()):
        with pytest.raises(NoEncontrado):
            _disp(esc, 2, servicio=sid)
        with pytest.raises(NoEncontrado):
            _sug(esc, 2, servicio=sid)
    sin_tarifa = esc.nuevo_servicio(90)  # no exige tipo ni tarifa
    assert len(_disp(esc, 2, servicio=sin_tarifa).inicios) == 18


@pytest.mark.ac("AC-002-10")
@pytest.mark.parametrize("rol", ["empleado", "administrador"])
def test_empleado_o_administrador_no_consultan(esc: Escenario, rol: str):
    ctx = esc.nuevo_usuario(rol)
    with pytest.raises(NoAutorizado):
        _disp(esc, 2, ctx=ctx)
    with pytest.raises(NoAutorizado):
        _sug(esc, 2, ctx=ctx)


@pytest.mark.ac("AC-002-11")
def test_reservas_de_otro_lavadero_no_ocupan(esc: Escenario):
    otro = esc.otro_lavadero()
    srv_b, tipo_b = esc.nuevo_servicio(lav=otro), esc.nuevo_tipo(lav=otro)
    cli_b = esc.nuevo_usuario(lav=otro)
    mem = esc.escalar("SELECT id FROM membresia WHERE usuario_id = :u", u=cli_b.usuario_id)
    esc.sql("INSERT INTO reserva (lavadero_id, cliente_membresia_id, servicio_id, tipo_vehiculo_id, inicio, fin, "
            "franjas, duracion_minutos, precio, estado, clave_idempotencia) VALUES (:l,:m,:s,:t,:i,:f,20,600,1000,"
            "'confirmada','x')", l=otro, m=mem, s=srv_b, t=tipo_b, i=local(2, 8, 0), f=local(2, 18, 0))
    assert len(_disp(esc, 2).inicios) == 19
    assert local(2, 0).date() in _sug(esc, 3).fechas


@pytest.mark.ac("AC-002-06")
def test_dia_sin_atencion_se_rechaza(esc: Escenario):
    dia = local(3, 0)
    esc.sql("DELETE FROM horario_atencion WHERE lavadero_id = :l AND dia_semana = :d", l=esc.lav, d=dia.weekday())
    with pytest.raises(FueraDeHorario):
        _disp(esc, 3)


# ------------------------------------------------------------------ AC-002-12 / 14 coherencia con SPEC-003

@pytest.mark.ac("AC-002-12")
def test_cupo_mostrado_y_ocupado_despues_se_rechaza_al_reservar_y_actualizar_ya_no_lo_ofrece(esc: Escenario):
    assert "10:00" in _horas(_disp(esc, 2))
    resumen = esc.preparar(local(2, 10, 0))
    esc.confirmar(local(2, 10, 0), ctx=esc.nuevo_usuario())  # otro cliente lo toma
    with pytest.raises(SinCupo):
        esc.confirmar(local(2, 10, 0), tok=resumen.token)
    assert "10:00" not in _horas(_disp(esc, 2))


@pytest.mark.ac("AC-002-14")
def test_todo_inicio_ofrecido_lo_acepta_preparar_reserva_y_ningun_otro(esc: Escenario):
    _horario(esc, [("08:00", "12:00"), ("14:00", "18:00")])
    esc.reservar_directo(local(1, 9, 0))
    esc.reloj.fijar(local(0, 23, 0) - timedelta(hours=14))  # ahora 09:00: el dia 0 queda parcialmente en ventana
    for dias in (0, 1):
        ofrecidos = set(_disp(esc, dias).inicios)
        for minutos in range(0, 24 * 60, 30):
            inicio = local(dias, 0) + timedelta(minutes=minutos)
            try:
                esc.reservas.preparar_reserva(  # type: ignore[attr-defined]
                    PrepararReservaCmd(esc.servicio, esc.tipo, inicio), esc.cliente)
                aceptado = True
            except ErrorDominio:
                aceptado = False
            assert aceptado is (inicio in ofrecidos), inicio
    assert time(9) not in {i.time() for i in _disp(esc, 1).inicios}
