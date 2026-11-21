"""SPEC-003 contra PostgreSQL real: casos de uso de reservas con catalogo, configuracion e identidad reales."""
from __future__ import annotations

import re
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from src.modules.reservas.application import (
    ConsultarFranjasCmd,
    FueraDeHorario,
    FueraDeVentana,
    InicioEnElPasado,
    InicioNoAlineado,
    ObservacionesInvalidas,
    ServicioInactivo,
    SinCupo,
    SinTarifa,
    SolicitudInvalida,
    TipoVehiculoInactivo,
)
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado, NoEncontrado
from tests.spec003_helpers import AHORA, ZONA, Escenario, crear_escenario, local, token


@pytest.fixture
def esc(engine):
    e = crear_escenario(engine, puestos=1)
    yield e
    e.limpiar()


# ---------------------------------------------------------------- AC-003-01 y AC-003-09

@pytest.mark.ac("AC-003-01")
def test_confirmar_crea_reserva_confirmada_con_snapshot_e_historial(esc: Escenario):
    inicio = local(2, 10, 0)
    r = esc.confirmar(inicio, observaciones="  lavar con cuidado ")
    assert r.ya_registrada is False
    res = r.reserva
    assert res.estado == "confirmada"
    assert (res.precio, res.duracion_minutos, res.observaciones) == (Decimal("50000"), 60, "lavar con cuidado")
    assert res.inicio == inicio and res.fin == local(2, 11, 0)
    assert res.zona_horaria == "America/Bogota"
    fila = esc.escalar("SELECT estado FROM reserva WHERE id = :i", i=res.id)
    assert fila == "confirmada"
    assert esc.escalar("SELECT duracion_minutos FROM reserva WHERE id = :i", i=res.id) == 60
    assert esc.escalar("SELECT franjas FROM reserva WHERE id = :i", i=res.id) == 2
    assert esc.escalar("SELECT count(*) FROM historial_estado WHERE reserva_id = :i AND estado_anterior IS NULL "
                       "AND estado_nuevo = 'confirmada'", i=res.id) == 1
    assert esc.escalar("SELECT count(*) FROM recordatorio WHERE lavadero_id = :l", l=esc.lav) == 0  # DEC-040


@pytest.mark.ac("AC-003-01")
def test_duracion_45_ocupa_2_franjas_y_fin_es_inicio_mas_franjas(esc: Escenario):
    srv = esc.nuevo_servicio(45)
    esc.tarifa(srv, esc.tipo)
    r = esc.confirmar(local(2, 10, 0), servicio=srv).reserva
    assert r.duracion_minutos == 45
    assert r.fin == local(2, 11, 0)  # DEC-041


@pytest.mark.ac("AC-003-09")
def test_preparar_devuelve_resumen_y_token_sin_crear_nada(esc: Escenario):
    res = esc.preparar(local(2, 10, 30), "obs")
    assert len(res.token) == 32 and int(res.token, 16) >= 0
    assert (res.tipo_vehiculo_nombre, res.servicio_nombre) == ("Tipo", "Srv")
    assert res.inicio == local(2, 10, 30) and res.fin == local(2, 11, 30)
    assert (res.precio, res.duracion_minutos, res.observaciones) == (Decimal("50000"), 60, "obs")
    assert esc.total_reservas() == 0  # BR-08: no se crea nada hasta confirmar
    assert esc.preparar(local(2, 10, 30)).token != res.token
    assert esc.escalar("SELECT count(*) FROM historial_estado WHERE lavadero_id = :l", l=esc.lav) == 0


@pytest.mark.ac("AC-003-09")
def test_cancelar_tras_preparar_no_deja_rastro_y_confirmar_con_el_token_si_crea(esc: Escenario):
    resumen = esc.preparar(local(2, 10, 0))
    assert esc.total_reservas() == 0
    r = esc.confirmar(local(2, 10, 0), tok=resumen.token)
    assert esc.total_reservas() == 1 and r.reserva.inicio == resumen.inicio


@pytest.mark.ac("AC-003-09")
def test_preparar_valida_sin_persistir(esc: Escenario):
    esc.reservar_directo(local(2, 10, 0))
    with pytest.raises(SinCupo):
        esc.preparar(local(2, 10, 0))
    with pytest.raises(FueraDeVentana):
        esc.preparar(local(0, 9, 0))
    assert esc.total_reservas() == 1


# ---------------------------------------------------------------- AC-003-02 idempotencia

@pytest.mark.ac("AC-003-02")
def test_doble_envio_devuelve_la_misma_reserva_con_aviso_y_hay_una_sola(esc: Escenario):
    t = token()
    a = esc.confirmar(local(2, 10, 0), tok=t)
    b = esc.confirmar(local(2, 10, 0), tok=t)
    assert (a.ya_registrada, b.ya_registrada) == (False, True)
    assert a.reserva.id == b.reserva.id
    assert b.reserva == a.reserva
    assert esc.total_reservas() == 1


@pytest.mark.ac("AC-003-02")
def test_reenvio_tardio_no_revalida_la_ventana(esc: Escenario):
    t = token()
    a = esc.confirmar(local(0, 10, 0), tok=t)  # exactamente +2 h
    esc.reloj.avanzar(timedelta(hours=1))  # ahora la franja esta a 1 h: ya no seria valida
    b = esc.confirmar(local(0, 10, 0), tok=t)
    assert b.ya_registrada and b.reserva.id == a.reserva.id
    assert esc.total_reservas() == 1


@pytest.mark.ac("AC-003-02")
def test_indice_unico_lavadero_clave_lo_garantiza_en_la_base(esc: Escenario):
    esc.confirmar(local(2, 10, 0), tok="b" * 32)
    mem = esc.escalar("SELECT cliente_membresia_id FROM reserva WHERE lavadero_id = :l", l=esc.lav)
    with pytest.raises(IntegrityError):
        esc.sql(
            "INSERT INTO reserva (lavadero_id, cliente_membresia_id, servicio_id, tipo_vehiculo_id, inicio, fin, "
            "franjas, precio, clave_idempotencia) VALUES (:l, :m, :s, :t, now(), now() + interval '30 minutes', "
            "1, 1, :c)", l=esc.lav, m=mem, s=esc.servicio, t=esc.tipo, c="b" * 32)


@pytest.mark.ac("AC-003-02")
def test_token_usado_por_otro_cliente_responde_no_encontrado(esc: Escenario):
    t = token()
    esc.confirmar(local(2, 10, 0), tok=t)
    otro = esc.nuevo_usuario()
    with pytest.raises(NoEncontrado):
        esc.confirmar(local(2, 10, 0), tok=t, ctx=otro)
    assert esc.total_reservas() == 1


@pytest.mark.ac("AC-003-02")
def test_token_invalido_se_rechaza(esc: Escenario):
    for malo in ("", "abc", "z" * 32, "a" * 31):
        with pytest.raises(SolicitudInvalida):
            esc.confirmar(local(2, 10, 0), tok=malo)
    assert esc.total_reservas() == 0


@pytest.mark.ac("AC-003-02")
def test_dos_reservas_distintas_a_la_misma_hora_del_mismo_cliente_son_validas_con_cupo(engine):
    """DEC-032: sin regla de duplicado por contenido."""
    e = crear_escenario(engine, puestos=2)
    try:
        e.confirmar(local(2, 10, 0))
        e.confirmar(local(2, 10, 0))
        assert e.total_reservas() == 2
    finally:
        e.limpiar()


@pytest.mark.ac("AC-003-02")
def test_misma_clave_en_otro_lavadero_es_independiente(engine):
    a, b = crear_escenario(engine), crear_escenario(engine)
    try:
        t = token()
        ra = a.confirmar(local(2, 10, 0), tok=t)
        rb = b.confirmar(local(2, 10, 0), tok=t)
        assert not ra.ya_registrada and not rb.ya_registrada
        assert ra.reserva.id != rb.reserva.id
    finally:
        a.limpiar()
        b.limpiar()


# ---------------------------------------------------------------- AC-003-03 cupo y alternativas

@pytest.mark.ac("AC-003-03")
def test_cupo_ocupado_rechaza_y_ofrece_hasta_5_franjas_del_mismo_dia(esc: Escenario):
    esc.reservar_directo(local(2, 10, 0))  # ocupa 10:00-11:00; puestos = 1
    with pytest.raises(SinCupo) as exc:
        esc.confirmar(local(2, 10, 0))
    alt = exc.value.alternativas
    assert exc.value.mensaje == "Franja no disponible"
    assert 1 <= len(alt) <= 5
    assert all(a.astimezone(ZONA).date() == local(2, 0).date() for a in alt)
    assert list(alt) == sorted(alt)
    assert local(2, 10, 0) not in alt and local(2, 10, 30) not in alt and local(2, 9, 30) not in alt
    assert local(2, 9, 0) in alt and local(2, 11, 0) in alt
    assert esc.total_reservas() == 1  # nada nuevo


@pytest.mark.ac("AC-003-03")
def test_el_cupo_se_ocupa_entre_preparar_y_confirmar(esc: Escenario):
    resumen = esc.preparar(local(2, 14, 0))
    esc.reservar_directo(local(2, 14, 0))  # otro cliente se adelanta
    with pytest.raises(SinCupo):
        esc.confirmar(local(2, 14, 0), tok=resumen.token)
    assert esc.total_reservas() == 1


@pytest.mark.ac("AC-003-03")
def test_capacidad_por_franjas_solapadas_con_dos_puestos(engine):
    e = crear_escenario(engine, puestos=2)
    try:
        e.confirmar(local(2, 10, 0))  # 10:00-11:00
        e.confirmar(local(2, 10, 30))  # 10:30-11:30 (franja 10:30 con 2 activas)
        with pytest.raises(SinCupo):
            e.confirmar(local(2, 10, 30))  # la franja 10:30 ya esta llena aunque la 10:00 no
        with pytest.raises(SinCupo):
            e.confirmar(local(2, 10, 0))  # 10:00-11:00 pisa la franja 10:30 llena
        e.confirmar(local(2, 11, 0))  # 11:00-12:00: la 11:00 tiene 1 y la 11:30 esta libre
        assert e.total_reservas() == 3
    finally:
        e.limpiar()


@pytest.mark.ac("AC-003-03")
def test_segunda_franja_llena_rechaza_servicio_de_dos_franjas(esc: Escenario):
    esc.reservar_directo(local(2, 10, 30), franjas=1)
    with pytest.raises(SinCupo):
        esc.confirmar(local(2, 10, 0))
    esc.confirmar(local(2, 9, 0))  # 9:00-10:00 no toca la franja ocupada
    assert esc.total_reservas() == 2


@pytest.mark.ac("AC-003-03")
def test_reservas_canceladas_y_finalizadas_no_cuentan_para_el_cupo(esc: Escenario):
    esc.reservar_directo(local(2, 10, 0))
    esc.sql("UPDATE reserva SET estado = 'cancelada' WHERE lavadero_id = :l", l=esc.lav)
    esc.confirmar(local(2, 10, 0))
    assert esc.total_reservas() == 2


@pytest.mark.ac("AC-003-03")
def test_consultar_franjas_libres_excluye_las_que_pisan_reservas_y_el_cierre(esc: Escenario):
    esc.reservar_directo(local(2, 10, 0))
    fecha = local(2, 0).date()
    r = esc.reservas.consultar_franjas_libres(  # type: ignore[attr-defined]
        ConsultarFranjasCmd(esc.servicio, esc.tipo, fecha), esc.cliente)
    assert (r.duracion_minutos, r.precio, r.zona_horaria) == (60, Decimal("50000"), "America/Bogota")
    assert local(2, 9, 0) in r.inicios and local(2, 11, 0) in r.inicios
    assert not {local(2, 9, 30), local(2, 10, 0), local(2, 10, 30)} & set(r.inicios)
    assert r.inicios[-1] == local(2, 17, 0)  # BR-22: 17:30 terminaria a las 18:30


# ---------------------------------------------------------------- AC-003-04 ventana (con reloj falso)

@pytest.mark.ac("AC-003-04")
def test_exactamente_2_horas_de_anticipacion_es_valido_y_menos_no(esc: Escenario):
    esc.confirmar(local(0, 10, 0))  # ahora 08:00 + 2 h exactas
    with pytest.raises(FueraDeVentana):
        esc.confirmar(local(0, 9, 30))
    esc.reloj.fijar(AHORA + timedelta(minutes=1))  # 08:01: 11:00 es valido, 10:00 ya no
    esc.confirmar(local(0, 11, 0))
    with pytest.raises(FueraDeVentana):
        esc.confirmar(local(0, 10, 0))


@pytest.mark.ac("AC-003-04")
def test_exactamente_30_dias_es_valido_y_un_minuto_mas_no(esc: Escenario):
    esc.confirmar(local(30, 8, 0))  # ahora (08:00) + 30 d
    with pytest.raises(FueraDeVentana):
        esc.confirmar(local(30, 8, 30))
    with pytest.raises(FueraDeVentana):
        esc.confirmar(local(31, 10, 0))


@pytest.mark.ac("AC-003-04")
def test_la_ventana_sale_de_la_configuracion_del_lavadero(esc: Escenario):
    esc.sql("UPDATE lavadero SET min_anticipacion_horas = 5, max_anticipacion_dias = 3 WHERE id = :l", l=esc.lav)
    with pytest.raises(FueraDeVentana):
        esc.confirmar(local(0, 12, 30))  # 4.5 h
    esc.confirmar(local(0, 13, 0))  # 5 h exactas
    esc.confirmar(local(3, 8, 0))  # 3 d exactos
    with pytest.raises(FueraDeVentana):
        esc.confirmar(local(3, 8, 30))


@pytest.mark.ac("AC-003-04")
def test_ventana_evaluada_en_la_zona_horaria_del_lavadero(esc: Escenario):
    esc.sql("UPDATE lavadero SET zona_horaria = 'Asia/Tokyo' WHERE id = :l", l=esc.lav)
    tokio = ZoneInfo("Asia/Tokyo")
    ahora_tokio = AHORA.astimezone(tokio)  # 22:00 del lunes 4 en Tokyo
    inicio = datetime.combine((ahora_tokio + timedelta(days=2)).date(), time(10, 0), tzinfo=tokio)
    r = esc.confirmar(inicio.astimezone(UTC)).reserva  # el horario 08-18 es hora de Tokyo
    assert r.zona_horaria == "Asia/Tokyo" and r.inicio == inicio
    with pytest.raises(FueraDeHorario):  # 08:00 Bogota = 22:00 Tokyo: fuera del horario local
        esc.confirmar(local(2, 10, 0))


# ---------------------------------------------------------------- AC-003-05 tarifa

@pytest.mark.ac("AC-003-05")
def test_par_sin_tarifa_no_se_puede_reservar(esc: Escenario):
    tipo2 = esc.nuevo_tipo()
    with pytest.raises(SinTarifa):
        esc.confirmar(local(2, 10, 0), tipo=tipo2)
    with pytest.raises(SinTarifa):
        esc.preparar(local(2, 10, 0), tipo=tipo2)
    assert esc.total_reservas() == 0


# ---------------------------------------------------------------- AC-003-07 inactivos

@pytest.mark.ac("AC-003-07")
def test_servicio_o_tipo_inactivo_no_se_reserva_y_las_reservas_existentes_no_cambian(esc: Escenario):
    r = esc.confirmar(local(2, 10, 0)).reserva
    esc.sql("UPDATE servicio SET activo = false WHERE id = :s", s=esc.servicio)
    with pytest.raises(ServicioInactivo):
        esc.confirmar(local(3, 10, 0))
    with pytest.raises(ServicioInactivo):
        esc.preparar(local(3, 10, 0))
    esc.sql("UPDATE servicio SET activo = true WHERE id = :s", s=esc.servicio)
    esc.sql("UPDATE tipo_vehiculo SET activo = false WHERE id = :t", t=esc.tipo)
    with pytest.raises(TipoVehiculoInactivo):
        esc.confirmar(local(3, 10, 0))
    assert esc.total_reservas() == 1
    assert esc.escalar("SELECT estado FROM reserva WHERE id = :i", i=r.id) == "confirmada"
    assert esc.escalar("SELECT precio FROM reserva WHERE id = :i", i=r.id) == Decimal("50000.00")


@pytest.mark.ac("AC-003-07")
def test_el_reenvio_de_una_reserva_ya_creada_sigue_valido_si_el_servicio_se_desactivo(esc: Escenario):
    t = token()
    a = esc.confirmar(local(2, 10, 0), tok=t)
    esc.sql("UPDATE servicio SET activo = false WHERE id = :s", s=esc.servicio)
    b = esc.confirmar(local(2, 10, 0), tok=t)
    assert b.ya_registrada and b.reserva.id == a.reserva.id


# ---------------------------------------------------------------- AC-003-08 horario, pasado, alineacion

@pytest.mark.ac("AC-003-08")
def test_termina_exactamente_al_cierre_es_valido_y_una_franja_despues_no(esc: Escenario):
    esc.confirmar(local(2, 17, 0))  # 17:00-18:00
    with pytest.raises(FueraDeHorario):
        esc.confirmar(local(2, 17, 30))
    with pytest.raises(FueraDeHorario):
        esc.confirmar(local(2, 7, 30))
    assert esc.total_reservas() == 1


@pytest.mark.ac("AC-003-08")
def test_dia_cerrado_se_rechaza(esc: Escenario):
    esc.sql("DELETE FROM horario_atencion WHERE lavadero_id = :l AND dia_semana = :d", l=esc.lav,
            d=local(2, 0).weekday())
    with pytest.raises(FueraDeHorario):
        esc.confirmar(local(2, 10, 0))


@pytest.mark.ac("AC-003-08")
def test_pasado_y_no_alineado_se_rechazan(esc: Escenario):
    with pytest.raises(InicioEnElPasado):
        esc.confirmar(local(-1, 10, 0))
    with pytest.raises(InicioNoAlineado):
        esc.confirmar(local(2, 10, 15))
    with pytest.raises(InicioNoAlineado):
        esc.preparar(local(2, 10, 45))
    assert esc.total_reservas() == 0


@pytest.mark.ac("AC-003-08")
def test_fecha_sin_zona_horaria_se_rechaza(esc: Escenario):
    with pytest.raises(SolicitudInvalida):
        esc.confirmar(local(2, 10, 0).replace(tzinfo=None))


# ---------------------------------------------------------------- AC-003-10 otro lavadero (P0-07)

@pytest.mark.ac("AC-003-10")
def test_servicio_o_tipo_de_otro_lavadero_es_no_encontrado_y_no_crea_nada(esc: Escenario):
    otro = esc.otro_lavadero()
    srv_b = esc.nuevo_servicio(lav=otro)
    tipo_b = esc.nuevo_tipo(lav=otro)
    esc.tarifa(srv_b, tipo_b, lav=otro)
    for kw in ({"servicio": srv_b}, {"tipo": tipo_b}, {"servicio": srv_b, "tipo": tipo_b}):
        with pytest.raises(NoEncontrado):
            esc.confirmar(local(2, 10, 0), **kw)
        with pytest.raises(NoEncontrado):
            esc.preparar(local(2, 10, 0), **kw)
    with pytest.raises(NoEncontrado):
        esc.reservas.consultar_franjas_libres(  # type: ignore[attr-defined]
            ConsultarFranjasCmd(srv_b, tipo_b, local(2, 0).date()), esc.cliente)
    assert esc.total_reservas() == 0 and esc.total_reservas(otro) == 0


@pytest.mark.ac("AC-003-10")
def test_servicio_y_tipo_inexistentes_son_no_encontrado_sin_ids_en_el_mensaje(esc: Escenario):
    with pytest.raises(NoEncontrado) as exc:
        esc.confirmar(local(2, 10, 0), servicio=uuid4())
    assert re.search(r"[0-9a-f]{8}-[0-9a-f]{4}", exc.value.mensaje) is None


@pytest.mark.ac("AC-003-10")
def test_cliente_de_a_no_puede_reservar_en_b_con_ctx_falsificado(esc: Escenario):
    otro = esc.otro_lavadero()
    falsificado = Contexto(esc.cliente.usuario_id, otro, Rol.CLIENTE)
    with pytest.raises(Exception) as exc:  # SinPerfilEnLavadero: sin membresia en B
        esc.confirmar(local(2, 10, 0), ctx=falsificado)
    assert isinstance(exc.value, NoAutorizado)
    assert esc.total_reservas(otro) == 0


@pytest.mark.ac("AC-003-10")
def test_las_reservas_de_un_lavadero_no_ocupan_cupo_en_otro(engine):
    a, b = crear_escenario(engine), crear_escenario(engine)
    try:
        a.reservar_directo(local(2, 10, 0))
        b.confirmar(local(2, 10, 0))  # mismo horario, otro lavadero con 1 puesto: hay cupo
        assert a.total_reservas() == 1 and b.total_reservas() == 1
    finally:
        a.limpiar()
        b.limpiar()


# ---------------------------------------------------------------- AC-003-11 snapshot

@pytest.mark.ac("AC-003-11")
def test_cambios_posteriores_de_tarifa_y_duracion_no_alteran_la_reserva(esc: Escenario):
    t = token()
    r = esc.confirmar(local(2, 10, 0), tok=t).reserva
    esc.tarifa(esc.servicio, esc.tipo, precio=99000)
    esc.sql("UPDATE servicio SET duracion_min = 30 WHERE id = :s", s=esc.servicio)
    fila = esc.escalar("SELECT precio FROM reserva WHERE id = :i", i=r.id)
    assert fila == Decimal("50000.00")
    assert esc.escalar("SELECT duracion_minutos FROM reserva WHERE id = :i", i=r.id) == 60
    assert esc.escalar("SELECT fin - inicio FROM reserva WHERE id = :i", i=r.id) == timedelta(minutes=60)
    otra = esc.confirmar(local(2, 14, 0)).reserva  # la nueva toma los valores nuevos
    assert (otra.precio, otra.duracion_minutos) == (Decimal("99000"), 30)
    b = esc.confirmar(local(2, 10, 0), tok=t)  # el reenvio devuelve el snapshot, no el catalogo vigente
    assert (b.reserva.precio, b.reserva.duracion_minutos) == (Decimal("50000"), 60)


# ---------------------------------------------------------------- AC-003-12 observaciones y rol

@pytest.mark.ac("AC-003-12")
def test_observaciones_de_301_caracteres_se_rechazan_y_300_se_aceptan(esc: Escenario):
    with pytest.raises(ObservacionesInvalidas):
        esc.confirmar(local(2, 10, 0), observaciones="x" * 301)
    with pytest.raises(ObservacionesInvalidas):
        esc.preparar(local(2, 10, 0), observaciones="x" * 301)
    assert esc.total_reservas() == 0
    r = esc.confirmar(local(2, 10, 0), observaciones="x" * 300).reserva
    assert len(r.observaciones or "") == 300


@pytest.mark.ac("AC-003-12")
@pytest.mark.parametrize("rol", ["empleado", "administrador"])
def test_empleado_y_administrador_no_pueden_reservar(esc: Escenario, rol: str):
    otro = esc.nuevo_usuario(rol)
    with pytest.raises(NoAutorizado):
        esc.confirmar(local(2, 10, 0), ctx=otro)
    with pytest.raises(NoAutorizado):
        esc.preparar(local(2, 10, 0), ctx=otro)
    with pytest.raises(NoAutorizado):
        esc.reservas.consultar_franjas_libres(  # type: ignore[attr-defined]
            ConsultarFranjasCmd(esc.servicio, esc.tipo, local(2, 0).date()), otro)
    assert esc.total_reservas() == 0


@pytest.mark.ac("AC-003-12")
def test_la_reserva_queda_a_nombre_del_propio_cliente(esc: Escenario):
    r = esc.confirmar(local(2, 10, 0)).reserva
    dueno = esc.escalar(
        "SELECT m.usuario_id FROM reserva r JOIN membresia m ON m.id = r.cliente_membresia_id WHERE r.id = :i",
        i=r.id)
    assert dueno == esc.cliente.usuario_id


@pytest.mark.ac("AC-003-12")
def test_membresia_desactivada_no_puede_reservar(esc: Escenario):
    esc.sql("UPDATE membresia SET activo = false WHERE usuario_id = :u", u=esc.cliente.usuario_id)
    with pytest.raises(NoAutorizado):
        esc.confirmar(local(2, 10, 0))


# ---------------------------------------------------------------- DEC-039 puestos (lectura de configuracion)

@pytest.mark.ac("AC-003-06")
def test_configuracion_expone_los_puestos_en_su_lectura(esc: Escenario):
    lectura = esc.configuracion.lectura  # type: ignore[attr-defined]
    assert lectura.consultar(esc.lav).puestos == 1
    assert lectura.consultar.puestos(esc.lav) == 1
    esc.sql("UPDATE lavadero SET puestos = 4 WHERE id = :l", l=esc.lav)
    assert lectura.consultar(esc.lav).puestos == 4


@pytest.mark.ac("AC-003-06")
def test_bajar_puestos_no_cancela_reservas_y_cierra_cupo_nuevo(engine):
    """BR-23: las reservas existentes se conservan; las nuevas ven la capacidad vigente."""
    e = crear_escenario(engine, puestos=2)
    try:
        e.confirmar(local(2, 10, 0))
        e.confirmar(local(2, 10, 0))
        e.sql("UPDATE lavadero SET puestos = 1 WHERE id = :l", l=e.lav)
        with pytest.raises(SinCupo):
            e.confirmar(local(2, 10, 0))
        assert e.total_reservas() == 2
        assert e.escalar("SELECT count(*) FROM reserva WHERE lavadero_id = :l AND estado = 'confirmada'",
                         l=e.lav) == 2
    finally:
        e.limpiar()


def test_la_migracion_agrega_duracion_minutos_aditiva(esc: Escenario):
    """Las filas insertadas sin la columna (datos previos) se leen con duracion = franjas x 30."""
    esc.reservar_directo(local(2, 10, 0))
    esc.sql("UPDATE reserva SET duracion_minutos = NULL WHERE lavadero_id = :l", l=esc.lav)
    with pytest.raises(IntegrityError):
        esc.sql("UPDATE reserva SET duracion_minutos = 500 WHERE lavadero_id = :l", l=esc.lav)
    with esc.engine.connect() as cx:
        n = cx.execute(text("SELECT count(*) FROM reserva WHERE lavadero_id = :l AND duracion_minutos IS NULL"),
                       {"l": esc.lav}).scalar_one()
    assert n == 1
