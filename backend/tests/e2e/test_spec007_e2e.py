"""E2E SPEC-007 (Agenda y atencion del servicio): handlers REALES `ag:*` (Update falso) + casos de uso reales + PostgreSQL
real. Cada prueba verifica el estado persistido (reserva, ocupacion de franjas, estados e `historial_estado`), no solo
el texto del bot. Arnes: `tests/lote_b_helpers.BotB` (mismo despacho y orden de registro que `app.py`, con
`navegacion.abrir_pantalla`/`entrada` y `navegacion.CONVERSACIONES` activos; comprobaciones transversales sin UUID,
callback_data <= 64 bytes, mensajes <= 4096 y sin mojibake en CADA mensaje de CADA prueba).

Escenario: reloj falso lunes 2030-03-04 08:00 Bogota; horario 08:00-18:00; 1 puesto; servicio "Lavado" de 60 min,
tipo "Auto", tarifa 50 000. Las reservas "de agenda" se insertan por SQL con el estado deseado.
"""
from __future__ import annotations

import re
import threading
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import create_engine, text

from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.handlers import comun
from src.interfaces.telegram.handlers.agenda import FLUJO as AG_FLUJO
from src.interfaces.telegram.handlers.agenda import LISTA as AG_LISTA
from src.modules.reservas.application import ConsultarFranjasCmd, EstadoReserva, SinCupo, TransicionInvalida
from src.modules.reservas.domain.errores import ErrorGuardado
from src.modules.reservas.infrastructure.sql import ReservaSql, ReservasUowSql
from src.shared.errores import NoAutorizado
from tests.lote_a_helpers import foto_reservas, membresia_de, reserva, tg_de
from tests.lote_b_helpers import (
    BotB,
    Inestable,
    bot_b,
    con_fallas,
    estado_de,
    fila,
    historial,
    mok,
    n_historial,
    nombrar,
    reserva_uc,
    total_historial,
)
from tests.spec003_helpers import AHORA, Escenario, crear_escenario, local

HOY, DIA, OTRA = teclados.CB_AG_HOY, teclados.CB_AG_DIA, teclados.CB_AG_OTRA
VER, INI, FIN = teclados.CB_AG_VER, teclados.CB_AG_INI, teclados.CB_AG_FIN
MOD, MD, MH, MOK = teclados.CB_MR_MOD, teclados.CB_MR_MFECHA, teclados.CB_MR_HORA, teclados.CB_MR_MOK
CX, COK = teclados.CB_MR_CX, teclados.CB_MR_COK
CANCELAR = teclados.CB_CANCELAR
UUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
INEXISTENTE = "00000000-0000-4000-8000-000000000001"


# ------------------------------------------------------------------ fixtures y ayudas
def _preparar(e: Escenario) -> Escenario:
    e.sql("UPDATE servicio SET nombre = 'Lavado' WHERE id = :s", s=e.servicio)
    e.sql("UPDATE tipo_vehiculo SET nombre = 'Auto' WHERE id = :t", t=e.tipo)
    return e


@pytest.fixture
def esc(engine):
    e = _preparar(crear_escenario(engine, puestos=1))
    yield e
    e.limpiar()


@pytest.fixture
def esc_c(pg_url):
    """Pool amplio: N hilos esperando el bloqueo retienen una conexion cada uno."""
    eng = create_engine(pg_url, pool_size=80, max_overflow=0, connect_args={"connect_timeout": 2})
    e = _preparar(crear_escenario(eng, puestos=1))
    yield e
    e.limpiar()
    eng.dispose()


@pytest.fixture
def emp(esc):
    return esc.nuevo_usuario("empleado")


@pytest.fixture
def empleado(esc, emp):
    return bot_b(esc, emp)


def dia(n: int) -> str:
    return local(n, 0).date().isoformat()


def agenda_cb(n: int = 0, pagina: int = 0) -> str:
    return f"{DIA}{dia(n)}:{pagina}"


def cliente_nombrado(esc: Escenario, nombre: str, lav=None):
    return nombrar(esc, esc.nuevo_usuario("cliente", lav=lav), nombre)


def ids_en(bot: BotB, prefijo: str = VER) -> list[str]:
    return [b.removeprefix(prefijo) for b in bot.botones if b.startswith(prefijo)]


def lineas(bot: BotB) -> list[str]:
    return [x for x in bot.texto.splitlines() if " · " in x]


def ids_bd(esc: Escenario, n: int, lav=None, zona: str = "America/Bogota") -> list[str]:
    """Ids que debe mostrar la agenda del dia `n` segun la base: confirmada y en atencion, por inicio y luego id."""
    with esc.engine.connect() as cx:
        return [str(r[0]) for r in cx.execute(text(
            "SELECT id FROM reserva WHERE lavadero_id = :l AND estado IN ('confirmada', 'en atencion') "
            "AND (inicio AT TIME ZONE :z)::date = CAST(:d AS date) ORDER BY inicio, id"),
            {"l": lav or esc.lav, "z": zona, "d": dia(n)}).all()]


def snap(esc: Escenario) -> tuple:
    return foto_reservas(esc), total_historial(esc)


def sin_cambios(esc: Escenario, antes: tuple) -> None:
    assert snap(esc) == antes, "la reserva o su historial cambiaron"


def conv_de(bot: BotB, nombre: str):
    return next(h for h in bot.handlers if getattr(h, "name", None) == nombre)


# ================================================================== AC-007-01 agenda por fecha
@pytest.mark.ac("AC-007-01")
def test_e2e_la_agenda_de_hoy_lista_solo_confirmadas_y_en_atencion_de_ese_dia_por_inicio_ascendente(esc, empleado):
    ana, beto, cris = (cliente_nombrado(esc, n) for n in ("Ana", "Beto", "Cris"))
    r_tarde = reserva(esc, cris, local(0, 15), estado="confirmada")
    r_manana = reserva(esc, ana, local(0, 9), estado="confirmada")
    r_atencion = reserva(esc, beto, local(0, 11), estado="en atencion")
    reserva(esc, ana, local(0, 10), estado="finalizada")
    reserva(esc, ana, local(0, 12), estado="cancelada")
    reserva(esc, ana, local(1, 9))  # manana
    reserva(esc, ana, local(-1, 9))  # ayer
    lav_b = esc.otro_lavadero()
    reserva(esc, cliente_nombrado(esc, "Zoe", lav=lav_b), local(0, 9), lav=lav_b)  # otro lavadero
    empleado.toca(HOY)
    assert ids_en(empleado) == [str(r_manana), str(r_atencion), str(r_tarde)] == ids_bd(esc, 0)
    assert lineas(empleado) == [
        "09:00-10:00 · Lavado · Auto · Ana · Confirmada",
        "11:00-12:00 · Lavado · Auto · Beto · En atención",
        "15:00-16:00 · Lavado · Auto · Cris · Confirmada",
    ]
    assert empleado.texto.startswith("Agenda del ") and "04/03/2030 (3 en total)" in empleado.texto
    assert "Zoe" not in empleado.texto
    assert estado_de(esc, r_tarde) == "confirmada"  # consultar no cambia nada


@pytest.mark.ac("AC-007-01")
def test_e2e_la_agenda_se_pagina_de_a_8_y_cada_pagina_coincide_con_el_orden_de_la_base(esc, empleado):
    cli = cliente_nombrado(esc, "Ana")
    for i in range(19):  # 19 reservas; varias con el mismo inicio (empate resuelto por id)
        reserva(esc, cli, local(0, 8 + (i // 2), 0 if i % 2 == 0 else 30), estado="en atencion" if i % 5 == 0 else "confirmada")
    esperado = ids_bd(esc, 0)
    assert len(esperado) == 19
    empleado.toca(HOY)
    assert ids_en(empleado) == esperado[:8] and "Página 1 de 3." in empleado.texto
    assert f"{DIA}{dia(0)}:1" in empleado.botones and "◀️ Anterior" not in empleado.etiquetas
    empleado.toca(f"{DIA}{dia(0)}:1")
    assert ids_en(empleado) == esperado[8:16] and "Página 2 de 3." in empleado.texto
    assert "◀️ Anterior" in empleado.etiquetas and "Siguiente ▶️" in empleado.etiquetas
    empleado.toca(f"{DIA}{dia(0)}:2")
    assert ids_en(empleado) == esperado[16:] and len(ids_en(empleado)) == 3
    empleado.toca(f"{DIA}{dia(0)}:99")  # pagina fuera de rango: la ultima
    assert ids_en(empleado) == esperado[16:] and "Página 3 de 3." in empleado.texto
    assert all(len(m) <= 4096 for m in empleado.textos)


@pytest.mark.ac("AC-007-01")
def test_e2e_exactamente_8_reservas_caben_en_una_pagina_sin_botones_de_paginas(esc, empleado):
    cli = cliente_nombrado(esc, "Ana")
    for i in range(8):
        reserva(esc, cli, local(0, 9 + i))
    empleado.toca(HOY)
    assert len(ids_en(empleado)) == 8 and "Página" not in empleado.texto
    assert not [e for e in empleado.etiquetas if "Anterior" in e or "Siguiente" in e]


@pytest.mark.ac("AC-007-01")
def test_e2e_el_dia_de_la_reserva_es_el_dia_local_del_lavadero_no_el_utc(esc, empleado):
    esc.sql("UPDATE lavadero SET zona_horaria = 'America/Mexico_City' WHERE id = :l", l=esc.lav)  # UTC-6 en 2030
    mx = ZoneInfo("America/Mexico_City")
    cli = cliente_nombrado(esc, "Ana")
    tarde = reserva(esc, cli, datetime(2030, 3, 4, 23, 30, tzinfo=mx))   # 05:30 UTC del dia 5
    madrugada = reserva(esc, cli, datetime(2030, 3, 5, 0, 30, tzinfo=mx))  # 06:30 UTC del dia 5
    empleado.toca(HOY)  # el reloj marca 07:00 en Mexico: hoy = 4 de marzo
    assert ids_en(empleado) == [str(tarde)] == ids_bd(esc, 0, zona="America/Mexico_City")
    assert "23:30-00:30 · Lavado · Auto · Ana" in empleado.texto  # fin 00:30 del dia siguiente, hora local
    empleado.toca(agenda_cb(1))
    assert ids_en(empleado) == [str(madrugada)] == ids_bd(esc, 1, zona="America/Mexico_City")
    assert "00:30-01:30" in empleado.texto


@pytest.mark.ac("AC-007-01")
def test_e2e_nombres_largos_no_superan_4096_caracteres_ni_rompen_los_botones(esc, empleado):
    sid = esc.nuevo_servicio()
    esc.sql("UPDATE servicio SET nombre = :n WHERE id = :s", n="S" * 120, s=sid)
    tid = esc.nuevo_tipo()
    esc.sql("UPDATE tipo_vehiculo SET nombre = :n WHERE id = :t", n="T" * 120, t=tid)
    for i in range(8):
        cli = cliente_nombrado(esc, f"{i}" + "C" * 118)
        reserva(esc, cli, local(0, 9 + i), srv=sid, tip=tid)
    empleado.toca(HOY)
    assert len(ids_en(empleado)) == 8 and len(empleado.texto) <= 4096
    assert all(len(e) <= 40 for e in empleado.etiquetas[:8])
    empleado.toca(f"{VER}{ids_en(empleado)[0]}")
    assert len(empleado.texto) <= 4096


@pytest.mark.ac("AC-007-01")
def test_e2e_el_empleado_de_b_solo_ve_la_agenda_de_b(esc):
    lav_b = esc.otro_lavadero()
    emp_b = esc.nuevo_usuario("empleado", lav=lav_b)
    r_a = reserva(esc, cliente_nombrado(esc, "Ana"), local(0, 9))
    r_b = reserva(esc, cliente_nombrado(esc, "Zoe", lav=lav_b), local(0, 9), lav=lav_b)
    b = bot_b(esc, emp_b)
    b.toca(HOY)
    assert ids_en(b) == [str(r_b)] == ids_bd(esc, 0, lav=lav_b)
    assert str(r_a) not in ids_en(b) and "Ana" not in b.texto and "Zoe" in b.texto


@pytest.mark.ac("AC-007-15")
def test_e2e_con_2_puestos_dos_reservas_a_la_misma_hora_salen_en_la_agenda_y_la_tercera_cabe_solo_al_finalizar_una(esc, empleado):
    esc.sql("UPDATE lavadero SET puestos = 2 WHERE id = :l", l=esc.lav)  # DEC-032: dos reservas a la misma hora
    ana, beto, cris = (cliente_nombrado(esc, n) for n in ("Ana", "Beto", "Cris"))
    r1, r2 = reserva_uc(esc, ana, local(0, 10)), reserva_uc(esc, beto, local(0, 10))
    with pytest.raises(SinCupo):  # la tercera a la misma hora se rechaza
        esc.confirmar(local(0, 10), ctx=cris)
    empleado.toca(HOY)
    assert sorted(lineas(empleado)) == ["10:00-11:00 · Lavado · Auto · Ana · Confirmada",
                                         "10:00-11:00 · Lavado · Auto · Beto · Confirmada"]
    assert set(ids_en(empleado)) == {str(r1), str(r2)}
    empleado.toca(f"{INI}{r1}")
    with pytest.raises(SinCupo):  # en atencion sigue ocupando uno de los 2 puestos
        esc.confirmar(local(0, 10), ctx=cris)
    empleado.toca(f"{FIN}{r1}")  # al finalizar se libera un puesto
    r3 = esc.confirmar(local(0, 10), ctx=cris).reserva.id
    assert [estado_de(esc, r) for r in (r1, r2, r3)] == ["finalizada", "confirmada", "confirmada"]


# ================================================================== AC-007-02 detalle
@pytest.mark.ac("AC-007-02")
def test_e2e_el_detalle_muestra_cliente_vehiculo_servicio_horas_duracion_precio_observaciones_y_estado(esc, empleado):
    ana = cliente_nombrado(esc, "Ana Pérez")
    rid = reserva(esc, ana, local(0, 9), precio=42000, dur=90, obs="Rayón en la puerta")
    esc.tarifa(esc.servicio, esc.tipo, precio=99999)  # la tarifa vigente no cuenta: se muestra la guardada
    empleado.toca(HOY)
    empleado.toca(f"{VER}{rid}")
    assert empleado.texto == (
        "Cliente: Ana Pérez\nVehículo: Auto\nServicio: Lavado\nInicio: 04/03/2030 09:00\nFin: 04/03/2030 10:30\n"
        "Duración: 1 h 30 min\nPrecio: $42.000\nEstado: Confirmada\nObservaciones: Rayón en la puerta")
    assert f"{INI}{rid}" in empleado.botones and f"{FIN}{rid}" not in empleado.botones
    assert "Volver a la agenda" in empleado.etiquetas and agenda_cb(0) in empleado.botones


@pytest.mark.ac("AC-007-02")
def test_e2e_el_detalle_sin_observaciones_dice_ninguna_y_en_atencion_ofrece_solo_finalizar(esc, empleado):
    rid = reserva(esc, cliente_nombrado(esc, "Ana"), local(0, 9), estado="en atencion")
    empleado.toca(f"{VER}{rid}")
    assert "Observaciones: ninguna" in empleado.texto and "Estado: En atención" in empleado.texto
    assert f"{FIN}{rid}" in empleado.botones and f"{INI}{rid}" not in empleado.botones


# ================================================================== AC-007-03 y AC-007-04 iniciar y finalizar
@pytest.mark.ac("AC-007-03")
def test_e2e_iniciar_atencion_cambia_el_estado_registra_historial_y_la_reserva_sigue_ocupando_cupo(esc, emp, empleado):
    rid = reserva_uc(esc, cliente_nombrado(esc, "Ana"), local(0, 10))
    original = fila(esc, rid)
    empleado.toca(HOY)
    empleado.toca(f"{VER}{rid}")
    empleado.toca(f"{INI}{rid}")
    assert empleado.textos[0] == mensajes.AG_INICIADA and empleado.textos[0] == "Listo, la reserva quedó en atención."
    assert "Estado: En atención" in empleado.textos[1]  # P07-11: el detalle se redibuja con el estado real
    assert f"{FIN}{rid}" in empleado.botones and f"{INI}{rid}" not in empleado.botones
    despues = fila(esc, rid)
    assert despues[0] == "en atencion" and despues[1:] == original[1:]
    mem_emp, mem_cli = membresia_de(esc, emp), original[8]
    assert [(a, n, m) for a, n, m, _ in historial(esc, rid)] == [
        (None, "confirmada", mem_cli), ("confirmada", "en atencion", mem_emp)]
    assert {f for *_, f in historial(esc, rid)} == {AHORA}
    with pytest.raises(SinCupo):  # en atencion sigue ocupando cupo (1 puesto)
        esc.confirmar(local(0, 10), ctx=esc.nuevo_usuario())


@pytest.mark.ac("AC-007-04")
def test_e2e_finalizar_cambia_el_estado_registra_historial_libera_el_cupo_y_sale_de_la_agenda(esc, emp, empleado):
    rid = reserva_uc(esc, cliente_nombrado(esc, "Ana"), local(0, 10))
    empleado.toca(f"{INI}{rid}")
    empleado.toca(f"{FIN}{rid}")
    assert empleado.textos[0] == mensajes.AG_FINALIZADA and empleado.textos[0] == "Listo, el servicio quedó finalizado."
    assert "Estado: Finalizada" in empleado.textos[1]
    assert not [b for b in empleado.botones if b.startswith((INI, FIN))]  # finalizada: sin acciones
    assert estado_de(esc, rid) == "finalizada"
    mem_emp = membresia_de(esc, emp)
    filas = historial(esc, rid)
    assert [(a, n) for a, n, *_ in filas] == [(None, "confirmada"), ("confirmada", "en atencion"), ("en atencion", "finalizada")]
    assert filas[2][2] == mem_emp and filas[1][2] == mem_emp  # (en atencion, finalizada) y (confirmada, en atencion)
    assert {f for *_, f in filas[1:]} == {AHORA}
    empleado.toca(HOY)
    assert str(rid) not in ids_en(empleado) and mensajes.AG_VACIA in empleado.texto  # la agenda solo lista activas
    nueva = esc.confirmar(local(0, 10), ctx=esc.nuevo_usuario()).reserva  # el cupo quedo libre
    assert estado_de(esc, nueva.id) == "confirmada"


@pytest.mark.ac("AC-007-03")
def test_e2e_cualquier_empleado_activo_del_lavadero_puede_cambiar_el_estado_de_cualquier_reserva(esc):
    e1, e2 = esc.nuevo_usuario("empleado"), esc.nuevo_usuario("empleado")
    rid = reserva(esc, cliente_nombrado(esc, "Ana"), local(0, 10))
    bot_b(esc, e1).toca(f"{INI}{rid}")
    b2 = bot_b(esc, e2)
    b2.toca(f"{FIN}{rid}")  # otro empleado la finaliza (DEC-017: no hay asignacion)
    assert estado_de(esc, rid) == "finalizada"
    filas = historial(esc, rid)
    assert {(a, n): m for a, n, m, _ in filas} == {
        ("confirmada", "en atencion"): membresia_de(esc, e1), ("en atencion", "finalizada"): membresia_de(esc, e2)}


# ================================================================== AC-007-05 transiciones prohibidas
@pytest.mark.ac("AC-007-05")
@pytest.mark.parametrize(
    ("estado", "accion"),
    [("confirmada", FIN), ("finalizada", INI)],
)
def test_e2e_saltar_o_retroceder_se_rechaza_y_el_detalle_muestra_el_estado_vigente(esc, empleado, estado, accion):
    rid = reserva(esc, cliente_nombrado(esc, "Ana"), local(0, 10), estado=estado)
    antes = snap(esc)
    empleado.toca(f"{accion}{rid}")  # callback forjado: el detalle no ofrece ese boton
    assert empleado.textos[0] == mensajes.TRANSICION_INVALIDA
    assert len(empleado.textos) == 2 and "Estado: " in empleado.textos[1]  # redibuja el detalle vigente
    sin_cambios(esc, antes)
    assert estado_de(esc, rid) == estado


@pytest.mark.ac("AC-007-05")
@pytest.mark.parametrize("accion", [INI, FIN])
def test_e2e_una_reserva_cancelada_no_cambia_de_estado_y_la_agenda_se_redibuja(esc, empleado, accion):
    rid = reserva(esc, cliente_nombrado(esc, "Ana"), local(0, 10), estado="cancelada")
    otra = reserva(esc, cliente_nombrado(esc, "Beto"), local(0, 11))
    antes = snap(esc)
    empleado.toca(f"{accion}{rid}")
    assert empleado.textos[0] == mensajes.TRANSICION_INVALIDA
    assert empleado.textos[1] == mensajes.RESERVA_NO_ACTIVA and "Ana" not in "".join(empleado.textos)
    assert ids_en(empleado) == [str(otra)]  # se vuelve a la agenda
    sin_cambios(esc, antes)


@pytest.mark.ac("AC-007-05")
def test_e2e_los_destinos_permitidos_del_empleado_son_solo_en_atencion_y_finalizada(esc, emp):
    rid = reserva(esc, cliente_nombrado(esc, "Ana"), local(0, 10))
    antes = snap(esc)
    for destino in (EstadoReserva.CANCELADA, EstadoReserva.CONFIRMADA, EstadoReserva.FINALIZADA):
        with pytest.raises(TransicionInvalida):
            esc.reservas.cambiar_estado_reserva(emp, rid, destino)
    sin_cambios(esc, antes)
    esc.reservas.cambiar_estado_reserva(emp, rid, EstadoReserva.EN_ATENCION)
    antes = snap(esc)
    for destino in (EstadoReserva.CANCELADA, EstadoReserva.CONFIRMADA):  # retroceder o cancelar una en atencion
        with pytest.raises(TransicionInvalida):
            esc.reservas.cambiar_estado_reserva(emp, rid, destino)
    sin_cambios(esc, antes)
    assert estado_de(esc, rid) == "en atencion"


@pytest.mark.ac("AC-007-05")
def test_e2e_finalizada_y_cancelada_no_pasan_a_ningun_otro_estado(esc, emp):
    fin = reserva(esc, cliente_nombrado(esc, "Ana"), local(0, 10), estado="finalizada")
    can = reserva(esc, cliente_nombrado(esc, "Beto"), local(0, 11), estado="cancelada")
    antes = snap(esc)
    for rid in (fin, can):
        for destino in (EstadoReserva.EN_ATENCION, EstadoReserva.CONFIRMADA, EstadoReserva.CANCELADA):
            with pytest.raises(TransicionInvalida):
                esc.reservas.cambiar_estado_reserva(emp, rid, destino)
    sin_cambios(esc, antes)


# ================================================================== AC-007-06 empleado desactivado o de otro lavadero
@pytest.mark.ac("AC-007-06")
def test_e2e_el_empleado_desactivado_con_la_sesion_abierta_pierde_el_acceso_en_su_siguiente_accion(esc, emp, empleado):
    rid = reserva(esc, cliente_nombrado(esc, "Ana"), local(0, 10))
    empleado.toca(HOY)
    assert ids_en(empleado) == [str(rid)]  # la sesion funciona
    esc.sql("UPDATE membresia SET activo = false WHERE usuario_id = :u AND lavadero_id = :l", u=emp.usuario_id, l=esc.lav)
    antes = snap(esc)
    for cb in (f"{VER}{rid}", f"{INI}{rid}", f"{FIN}{rid}", HOY, agenda_cb(0), agenda_cb(1), OTRA):
        empleado.toca(cb)
        assert empleado.texto == errores.DESACTIVADO, cb
        assert "Ana" not in "".join(empleado.textos)
    sin_cambios(esc, antes)
    assert estado_de(esc, rid) == "confirmada"


@pytest.mark.ac("AC-007-06")
def test_e2e_un_empleado_de_otro_lavadero_no_consulta_ni_cambia_estados_de_este(esc):
    lav_b = esc.otro_lavadero()
    emp_b = esc.nuevo_usuario("empleado", lav=lav_b)
    rid = reserva(esc, cliente_nombrado(esc, "Ana"), local(0, 10))
    antes = snap(esc)
    intruso = BotB(esc, tg_de(esc, emp_b), data={comun.LAVADERO_ACTIVO: str(esc.lav)})  # sesion apuntando al lavadero A
    for cb in (HOY, agenda_cb(0), f"{VER}{rid}", f"{INI}{rid}", f"{FIN}{rid}"):
        intruso.toca(cb)
        assert intruso.texto == errores.SIN_PERFIL, cb
    sin_cambios(esc, antes)
    assert estado_de(esc, rid) == "confirmada"


@pytest.mark.ac("AC-007-06")
def test_e2e_un_empleado_de_b_con_el_id_de_una_reserva_de_a_en_su_propio_lavadero_recibe_no_encontrado(esc):
    lav_b = esc.otro_lavadero()
    emp_b = esc.nuevo_usuario("empleado", lav=lav_b)
    rid = reserva(esc, cliente_nombrado(esc, "Ana"), local(0, 10))
    antes = snap(esc)
    b = bot_b(esc, emp_b)
    for cb in (f"{VER}{rid}", f"{INI}{rid}", f"{FIN}{rid}"):
        b.toca(cb)
        assert b.textos[0] == errores.NO_ENCONTRADO and "Ana" not in "".join(b.textos), cb
    sin_cambios(esc, antes)


@pytest.mark.ac("AC-007-06")
def test_e2e_sin_perfil_en_el_lavadero_se_pide_el_enlace_y_no_se_revela_la_agenda(esc):
    ajeno = esc.nuevo_usuario("empleado", lav=esc.otro_lavadero())
    reserva(esc, cliente_nombrado(esc, "Ana"), local(0, 10))
    b = BotB(esc, tg_de(esc, ajeno), data={comun.LAVADERO_ACTIVO: str(esc.lav)})
    b.toca(HOY)
    assert b.texto == errores.SIN_PERFIL and "Ana" not in b.texto


# ================================================================== AC-007-07 dia sin reservas
@pytest.mark.ac("AC-007-07")
def test_e2e_un_dia_sin_reservas_dice_no_hay_actividad_y_ofrece_los_botones_de_fecha(esc, empleado):
    reserva(esc, cliente_nombrado(esc, "Ana"), local(0, 9), estado="finalizada")  # no cuenta
    reserva(esc, cliente_nombrado(esc, "Ana"), local(0, 10), estado="cancelada")
    empleado.toca(HOY)
    assert "No hay actividad para ese día." in empleado.texto and not ids_en(empleado)
    assert {"◀️ Ayer", "Mañana ▶️", "🔁 Otra fecha", "🔄 Actualizar"} <= {str(e) for e in empleado.etiquetas}
    assert {agenda_cb(-1), agenda_cb(1), OTRA, agenda_cb(0)} <= set(empleado.botones)


# ================================================================== AC-007-08 cancelada y finalizada
@pytest.mark.ac("AC-007-08")
def test_e2e_el_detalle_de_una_cancelada_dice_que_ya_no_esta_activa_sin_mostrar_datos_y_vuelve_a_la_agenda(esc, empleado):
    rid = reserva(esc, cliente_nombrado(esc, "Ana"), local(0, 9), estado="cancelada", obs="secreto")
    otra = reserva(esc, cliente_nombrado(esc, "Beto"), local(0, 11))
    antes = snap(esc)
    empleado.toca(f"{VER}{rid}")  # boton viejo
    assert empleado.textos[0] == mensajes.RESERVA_NO_ACTIVA and empleado.textos[0] == "La reserva ya no está activa."
    todo = "".join(empleado.textos)
    assert "Ana" not in todo and "secreto" not in todo and "Lavado" not in empleado.textos[0]
    assert ids_en(empleado) == [str(otra)]
    sin_cambios(esc, antes)


@pytest.mark.ac("AC-007-08")
def test_e2e_el_detalle_de_una_finalizada_se_muestra_sin_botones_de_accion(esc, empleado):
    rid = reserva(esc, cliente_nombrado(esc, "Ana"), local(0, 9), estado="finalizada")
    empleado.toca(f"{VER}{rid}")
    assert "Cliente: Ana" in empleado.texto and "Estado: Finalizada" in empleado.texto
    assert not [b for b in empleado.botones if b.startswith((INI, FIN))]
    antes = snap(esc)
    empleado.toca(f"{FIN}{rid}")  # forzar finalizar una finalizada: doble toque, no es error
    assert empleado.textos[0] == mensajes.AG_YA_FINALIZADA
    sin_cambios(esc, antes)


# ================================================================== AC-007-09 navegacion de fecha
@pytest.mark.ac("AC-007-09")
def test_e2e_ayer_manana_y_actualizar_muestran_la_agenda_de_esa_fecha(esc, empleado):
    ana = cliente_nombrado(esc, "Ana")
    r_ayer, r_hoy, r_man = (reserva(esc, ana, local(d, 9)) for d in (-1, 0, 1))
    empleado.toca(HOY)
    assert ids_en(empleado) == [str(r_hoy)]
    ayer = next(b for b, e in zip(empleado.botones, empleado.etiquetas, strict=True) if e == "◀️ Ayer")
    man = next(b for b, e in zip(empleado.botones, empleado.etiquetas, strict=True) if e == "Mañana ▶️")
    assert ayer == agenda_cb(-1) and man == agenda_cb(1)
    empleado.toca(ayer)
    assert ids_en(empleado) == [str(r_ayer)] and "03/03/2030" in empleado.texto
    empleado.toca(man)
    empleado.toca(man)
    assert ids_en(empleado) == [str(r_man)] and "05/03/2030" in empleado.texto
    esc.sql("UPDATE reserva SET estado = 'cancelada' WHERE id = :r", r=r_man)
    act = next(b for b, e in zip(empleado.botones, empleado.etiquetas, strict=True) if e == "Actualizar")
    empleado.toca(act)  # DEC-072: cada consulta lee la base en vivo
    assert not ids_en(empleado) and mensajes.AG_VACIA in empleado.texto


@pytest.mark.ac("AC-007-09")
def test_e2e_otra_fecha_valida_muestra_esa_agenda_y_cierra_el_paso_de_texto(esc, empleado):
    r10 = reserva(esc, cliente_nombrado(esc, "Ana"), local(6, 9))
    empleado.toca(HOY)
    empleado.toca(OTRA)
    assert empleado.texto == mensajes.AG_PEDIR_FECHA and CANCELAR in empleado.botones
    assert AG_FLUJO in empleado.data
    empleado.escribe("10/03/2030")
    assert ids_en(empleado) == [str(r10)] and "10/03/2030" in empleado.texto
    assert AG_FLUJO not in empleado.data and empleado.estado_de(conv_de(empleado, "ag")) is None
    assert not empleado.hay_handler(texto="11/03/2030")  # ya no espera texto
    empleado.toca(OTRA)
    empleado.escribe(" 29/02/2032 ")  # bisiesto valido (con espacios)
    assert "29/02/2032" in empleado.texto and mensajes.AG_VACIA in empleado.texto


@pytest.mark.ac("AC-007-09")
@pytest.mark.parametrize(
    "malo", ["31/02/2030", "hola", "2030-03-05", "5/3/2030", "10-03-2030", "10/03/30", "29/02/2031", "00/01/2030", "13/13/2030"])
def test_e2e_otra_fecha_invalida_pide_el_formato_y_no_cambia_la_pantalla(esc, empleado, malo):
    reserva(esc, cliente_nombrado(esc, "Ana"), local(0, 9))
    empleado.toca(HOY)
    lista_antes = empleado.data[AG_LISTA]
    empleado.toca(OTRA)
    empleado.escribe(malo)
    assert empleado.textos == [mensajes.AG_FECHA_INVALIDA] and CANCELAR in empleado.botones
    assert empleado.data[AG_LISTA] == lista_antes  # la agenda mostrada no cambio
    assert AG_FLUJO in empleado.data and empleado.estado_de(conv_de(empleado, "ag")) is not None  # sigue esperando
    empleado.escribe("04/03/2030")  # se puede corregir
    assert "04/03/2030" in empleado.texto and len(ids_en(empleado)) == 1


@pytest.mark.ac("AC-007-09")
def test_e2e_otra_fecha_valida_pero_fuera_de_rango_se_trata_como_invalida_p07_13(esc, empleado):
    empleado.toca(HOY)
    empleado.toca(OTRA)
    empleado.escribe("31/12/9999")  # el backend rechaza el dia (SolicitudInvalida): se repregunta
    assert empleado.textos == [mensajes.AG_FECHA_INVALIDA]
    assert empleado.estado_de(conv_de(empleado, "ag")) is not None
    empleado.escribe("05/03/2030")
    assert "05/03/2030" in empleado.texto


@pytest.mark.ac("BUG-007-01")
def test_e2e_bug_007_01_la_fecha_01_01_0001_revienta_al_dibujar_el_boton_ayer(esc, empleado):
    """BUG-007-01 (docs/evidencia/bugs.md): P07-13 supone que el backend rechaza el anio 0001, pero en una zona al oeste
    de UTC (Bogota) lo acepta y `teclados._ag_fechas` fallaba con OverflowError al calcular "Ayer". Corregido: una
    fecha fuera de rango se trata como invalida (AC-007-09): se repregunta, sin excepcion."""
    empleado.toca(HOY)
    empleado.toca(OTRA)
    empleado.escribe("01/01/0001")
    assert empleado.textos == [mensajes.AG_FECHA_INVALIDA]
    assert empleado.estado_de(conv_de(empleado, "ag")) is not None  # el paso de texto sigue abierto
    empleado.escribe("05/03/2030")  # el usuario puede continuar
    assert "05/03/2030" in empleado.texto


@pytest.mark.ac("AC-007-09")
def test_e2e_un_boton_de_fecha_forjado_fuera_de_rango_o_mal_formado_no_rompe_la_agenda(esc, empleado):
    empleado.toca("ag:d:9999-12-31:0")
    assert empleado.textos == [mensajes.AG_FECHA_INVALIDA]
    empleado.toca("ag:d:2030-02-31:0")  # fecha inexistente que el patron del callback acepta
    assert empleado.aviso.args[0] == mensajes.AG_NO_VIGENTE and empleado.aviso.kwargs["show_alert"]


@pytest.mark.ac("BUG-007-01")
def test_e2e_bug_007_01_el_boton_forjado_con_el_anio_0001_tambien_revienta(esc, empleado):
    """BUG-007-01: mismo defecto por el callback `ag:d:0001-01-01:0`; corregido: fecha invalida, sin excepcion."""
    empleado.toca("ag:d:0001-01-01:0")
    assert empleado.textos == [mensajes.AG_FECHA_INVALIDA]


@pytest.mark.ac("AC-007-09")
def test_e2e_cancelar_en_el_paso_de_otra_fecha_vuelve_a_la_agenda_con_el_aviso(esc, empleado):
    rid = reserva(esc, cliente_nombrado(esc, "Ana"), local(1, 9))
    empleado.toca(agenda_cb(1))
    empleado.toca(OTRA)
    empleado.toca(CANCELAR)
    assert empleado.textos[0] == mensajes.CANCELADO_SIN_CAMBIOS
    assert ids_en(empleado) == [str(rid)] and "05/03/2030" in empleado.texto  # la misma agenda de la que venia
    assert AG_FLUJO not in empleado.data and empleado.estado_de(conv_de(empleado, "ag")) is None
    assert not empleado.hay_handler(texto="10/03/2030")


# ================================================================== AC-007-10 roles
@pytest.mark.ac("AC-007-10")
def test_e2e_un_cliente_no_usa_los_callbacks_de_la_agenda_ni_de_atencion(esc):
    rid = reserva(esc, esc.cliente, local(0, 10))
    cli = bot_b(esc, esc.cliente)
    antes = snap(esc)
    for cb in (HOY, agenda_cb(0), f"{VER}{rid}", f"{INI}{rid}", f"{FIN}{rid}", OTRA):
        cli.toca(cb)
        assert cli.texto == errores.NO_AUTORIZADO and cli.texto == "No puedes hacer esto con tu rol.", cb
        assert not ids_en(cli)
    sin_cambios(esc, antes)
    assert not cli.hay_handler(texto="10/03/2030")


@pytest.mark.ac("AC-007-10")
def test_e2e_el_administrador_ve_la_agenda_y_el_detalle_sin_botones_de_cambio_de_estado(esc):
    adm = esc.nuevo_usuario("administrador")
    ana = cliente_nombrado(esc, "Ana")
    r1 = reserva(esc, ana, local(0, 9))
    r2 = reserva(esc, ana, local(0, 11), estado="en atencion")
    b = bot_b(esc, adm)
    b.toca(HOY)
    assert ids_en(b) == [str(r1), str(r2)] and "09:00-10:00 · Lavado · Auto · Ana · Confirmada" in b.texto
    for rid in (r1, r2):
        b.toca(f"{VER}{rid}")
        assert "Cliente: Ana" in b.texto
        assert not [x for x in b.botones if x.startswith((INI, FIN))]  # solo lectura (DEC-066)


@pytest.mark.ac("AC-007-10")
def test_e2e_el_administrador_no_cambia_estados_ni_con_callbacks_forjados(esc):
    adm = esc.nuevo_usuario("administrador")
    r1 = reserva(esc, cliente_nombrado(esc, "Ana"), local(0, 9))
    r2 = reserva(esc, cliente_nombrado(esc, "Beto"), local(0, 11), estado="en atencion")
    b = bot_b(esc, adm)
    antes = snap(esc)
    for cb in (f"{INI}{r1}", f"{FIN}{r2}", f"{FIN}{r1}"):
        b.toca(cb)
        assert b.texto == errores.NO_AUTORIZADO, cb
    sin_cambios(esc, antes)
    assert (estado_de(esc, r1), estado_de(esc, r2)) == ("confirmada", "en atencion")
    with pytest.raises(NoAutorizado):  # y el caso de uso lo deniega por si mismo (BR-05)
        esc.reservas.cambiar_estado_reserva(adm, r1, EstadoReserva.EN_ATENCION)


@pytest.mark.ac("AC-007-10")
def test_e2e_los_menus_del_empleado_y_del_administrador_abren_la_agenda_real(esc, emp):
    adm = esc.nuevo_usuario("administrador")
    for ctx, entradas in ((emp, {"Agenda del dia", "Atender reservas"}), (adm, {"Agenda del dia"})):
        b = bot_b(esc, ctx, data={})
        b.toca(CANCELAR)  # sin estado en memoria: el menu principal del rol
        for etiqueta in entradas:
            assert etiqueta in b.etiquetas
            assert b.botones[b.etiquetas.index(etiqueta)] == HOY
        assert not [e for e in b.etiquetas if "Agenda" in e and "proximamente" in e]
        assert not [e for e in b.etiquetas if e == "Atender reservas (proximamente)"]


# ================================================================== AC-007-11 doble toque
@pytest.mark.ac("AC-007-11")
def test_e2e_doble_toque_en_iniciar_responde_ya_estaba_en_atencion_con_una_sola_fila(esc, empleado):
    rid = reserva_uc(esc, cliente_nombrado(esc, "Ana"), local(0, 10))
    empleado.toca(f"{INI}{rid}")
    assert empleado.textos[0] == mensajes.AG_INICIADA and n_historial(esc, rid) == 2
    foto = fila(esc, rid)
    empleado.toca(f"{INI}{rid}")  # el boton viejo sigue en el chat
    assert empleado.textos[0] == mensajes.AG_YA_INICIADA and empleado.textos[0] == "La reserva ya estaba en atención."
    assert n_historial(esc, rid) == 2 and fila(esc, rid) == foto


@pytest.mark.ac("AC-007-11")
def test_e2e_doble_toque_en_finalizar_responde_ya_estaba_finalizada_con_una_sola_fila(esc, empleado):
    rid = reserva_uc(esc, cliente_nombrado(esc, "Ana"), local(0, 10))
    empleado.toca(f"{INI}{rid}")
    empleado.toca(f"{FIN}{rid}")
    assert n_historial(esc, rid) == 3
    foto = fila(esc, rid)
    empleado.toca(f"{FIN}{rid}")
    assert empleado.textos[0] == mensajes.AG_YA_FINALIZADA and empleado.textos[0] == "La reserva ya estaba finalizada."
    assert n_historial(esc, rid) == 3 and fila(esc, rid) == foto


@pytest.mark.concurrency
@pytest.mark.ac("AC-007-11")
def test_e2e_doble_toque_simultaneo_en_iniciar_deja_una_sola_fila(esc_c):
    esc = esc_c
    rid = reserva_uc(esc, cliente_nombrado(esc, "Ana"), local(0, 10))
    empleados = [esc.nuevo_usuario("empleado") for _ in range(6)]
    bots = [bot_b(esc, e) for e in empleados]
    res = _en_paralelo([lambda b=b: b.toca(f"{INI}{rid}") for b in bots])
    assert not [x for x in res if isinstance(x, Exception)], res
    textos = sorted(b.textos[0] for b in bots)
    assert textos == sorted([mensajes.AG_INICIADA] + [mensajes.AG_YA_INICIADA] * 5)
    assert n_historial(esc, rid) == 2 and estado_de(esc, rid) == "en atencion"


# ================================================================== AC-007-12 sin restriccion horaria
@pytest.mark.ac("AC-007-12")
def test_e2e_se_puede_iniciar_antes_de_la_hora_y_finalizar_en_otra_fecha_pero_no_retroceder(esc, emp, empleado):
    futura = reserva_uc(esc, cliente_nombrado(esc, "Ana"), local(20, 10))  # dentro de 20 dias
    empleado.toca(f"{INI}{futura}")  # mucho antes de la hora programada
    assert empleado.textos[0] == mensajes.AG_INICIADA and estado_de(esc, futura) == "en atencion"
    esc.reloj.avanzar(timedelta(days=40))  # ahora es 36 dias despues de la cita
    empleado.toca(f"{FIN}{futura}")  # mucho despues de la hora programada, otra fecha
    assert empleado.textos[0] == mensajes.AG_FINALIZADA and estado_de(esc, futura) == "finalizada"
    assert {f for _, n, _, f in historial(esc, futura) if n != "confirmada"} == {AHORA, AHORA + timedelta(days=40)}
    antes = snap(esc)
    empleado.toca(f"{INI}{futura}")  # no se reabre
    assert empleado.textos[0] == mensajes.TRANSICION_INVALIDA
    sin_cambios(esc, antes)
    with pytest.raises(TransicionInvalida):
        esc.reservas.cambiar_estado_reserva(emp, futura, EstadoReserva.CONFIRMADA)
    assert estado_de(esc, futura) == "finalizada"


@pytest.mark.ac("AC-007-12")
def test_e2e_una_confirmada_pasada_que_no_se_atendio_queda_confirmada_y_sigue_en_la_agenda_de_su_dia(esc, empleado):
    rid = reserva(esc, cliente_nombrado(esc, "Ana"), local(0, 9))
    esc.reloj.avanzar(timedelta(days=3))  # la cita ya paso; nadie la atendio
    empleado.toca(agenda_cb(0))
    assert ids_en(empleado) == [str(rid)] and estado_de(esc, rid) == "confirmada"  # BR-05: no hay "no se presento"


@pytest.mark.ac("AC-007-12")
def test_e2e_la_fecha_del_historial_es_la_del_reloj_inyectado_al_cambiar_el_estado(esc, empleado):
    rid = reserva(esc, cliente_nombrado(esc, "Ana"), local(0, 9))
    esc.reloj.avanzar(timedelta(hours=5, minutes=7))
    empleado.toca(f"{INI}{rid}")
    assert {f for *_, f in historial(esc, rid)} == {AHORA + timedelta(hours=5, minutes=7)}


# ================================================================== AC-007-13 concurrencia
def _en_paralelo(tareas: list) -> list:
    """Ejecuta las tareas a la vez (barrera); devuelve el resultado o la excepcion de cada una."""
    res: list = [None] * len(tareas)
    barrera = threading.Barrier(len(tareas))

    def correr(i: int) -> None:
        try:
            barrera.wait(timeout=10)
            res[i] = tareas[i]()
        except Exception as exc:  # noqa: BLE001
            res[i] = exc

    hilos = [threading.Thread(target=correr, args=(i,)) for i in range(len(tareas))]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(timeout=60)
    assert not any(h.is_alive() for h in hilos), "interbloqueo: hay hilos sin terminar"
    return res


def _sin_errores_tecnicos(bots: list[BotB]) -> None:
    for b in bots:
        for t in b.textos:
            assert t not in (mensajes.MR_MOD_ERROR_GUARDADO, mensajes.MR_CX_ERROR_GUARDADO,
                             mensajes.SERVICIO_NO_DISPONIBLE, mensajes.CFG_ERROR_GUARDADO), t


@pytest.mark.concurrency
@pytest.mark.ac("AC-007-13")
@pytest.mark.parametrize("ronda", range(3))
def test_e2e_iniciar_atencion_y_cancelar_a_la_vez_dan_uno_de_dos_estados_validos_sin_interbloqueo(esc_c, ronda):
    esc = esc_c
    esc.sql("UPDATE lavadero SET puestos = 10 WHERE id = :l", l=esc.lav)
    emp = esc.nuevo_usuario("empleado")
    pares = []
    for i in range(10):
        cli = cliente_nombrado(esc, f"Cli{i}")
        rid = reserva_uc(esc, cli, local(2, 8 + i))
        b_emp, b_cli = bot_b(esc, emp), bot_b(esc, cli)
        b_cli.toca(f"{CX}{rid}")  # el cliente ya vio el resumen y solo falta "Si, cancelar"
        pares.append((rid, b_emp, b_cli))
    tareas = []
    for rid, b_emp, b_cli in pares:
        tareas += [lambda b=b_emp, r=rid: b.toca(f"{INI}{r}"), lambda b=b_cli, r=rid: b.toca(f"{COK}{r}")]
    res = _en_paralelo(tareas)
    assert not [x for x in res if isinstance(x, Exception)], res
    _sin_errores_tecnicos([p[1] for p in pares] + [p[2] for p in pares])
    ini_gano = canc_gano = 0
    for rid, b_emp, b_cli in pares:
        estado = estado_de(esc, rid)
        filas = historial(esc, rid)
        assert len(filas) == 2  # alta + exactamente un cambio, nunca dos filas contradictorias
        if estado == "en atencion":  # el inicio gano: la cancelacion se rechazo
            ini_gano += 1
            assert b_emp.textos[0] == mensajes.AG_INICIADA
            assert b_cli.texto == mensajes.RESERVA_NO_MODIFICABLE
            assert ("confirmada", "en atencion") == filas[1][:2]
        else:  # la cancelacion gano: el inicio se rechazo
            canc_gano += 1
            assert estado == "cancelada"
            assert b_cli.texto.startswith(mensajes.MR_CX_HECHA)
            assert b_emp.textos[0] == mensajes.TRANSICION_INVALIDA
            assert ("confirmada", "cancelada") == filas[1][:2]
    assert ini_gano + canc_gano == 10
    # ninguna cancelada ocupa cupo; ninguna en atencion lo libera
    assert esc.escalar("SELECT count(*) FROM reserva WHERE lavadero_id = :l AND estado = 'cancelada' AND id IN "
                       "(SELECT reserva_id FROM historial_estado WHERE estado_nuevo = 'en atencion')", l=esc.lav) == 0


@pytest.mark.concurrency
@pytest.mark.ac("AC-007-13")
def test_e2e_finalizar_y_cancelar_a_la_vez_una_reserva_en_atencion_siempre_gana_finalizar(esc_c):
    esc = esc_c
    esc.sql("UPDATE lavadero SET puestos = 8 WHERE id = :l", l=esc.lav)
    emp = esc.nuevo_usuario("empleado")
    pares = []
    for i in range(6):
        cli = cliente_nombrado(esc, f"Cli{i}")
        rid = reserva_uc(esc, cli, local(2, 8 + i))
        esc.sql("UPDATE reserva SET estado = 'en atencion' WHERE id = :r", r=rid)
        pares.append((rid, bot_b(esc, emp), bot_b(esc, cli)))
    tareas = []
    for rid, b_emp, b_cli in pares:
        tareas += [lambda b=b_emp, r=rid: b.toca(f"{FIN}{r}"), lambda b=b_cli, r=rid: b.toca(f"{COK}{r}")]
    res = _en_paralelo(tareas)
    assert not [x for x in res if isinstance(x, Exception)], res
    for rid, b_emp, b_cli in pares:
        assert estado_de(esc, rid) == "finalizada"
        assert b_emp.textos[0] == mensajes.AG_FINALIZADA and b_cli.texto == mensajes.RESERVA_NO_MODIFICABLE
        assert n_historial(esc, rid) == 2


@pytest.mark.concurrency
@pytest.mark.ac("AC-007-13")
def test_e2e_tormenta_de_iniciar_finalizar_cancelar_y_modificar_a_la_vez_termina_sin_interbloqueo_y_consistente(esc_c):
    esc = esc_c
    esc.sql("UPDATE lavadero SET puestos = 10 WHERE id = :l", l=esc.lav)
    emp = esc.nuevo_usuario("empleado")
    grupos = []
    for i in range(8):
        cli = cliente_nombrado(esc, f"Cli{i}")
        rid = reserva_uc(esc, cli, local(2, 8 + i))
        b_mod, b_cx = bot_b(esc, cli), bot_b(esc, cli)
        b_mod.toca(f"{MOD}{rid}")
        b_mod.toca(f"{MD}{dia(4)}")
        b_mod.toca(f"{MH}1000")
        b_cx.toca(f"{CX}{rid}")
        grupos.append((rid, bot_b(esc, emp), bot_b(esc, emp), b_mod, b_cx))
    tareas = []
    for rid, b_ini, b_fin, b_mod, b_cx in grupos:
        tareas += [
            lambda b=b_ini, r=rid: b.toca(f"{INI}{r}"), lambda b=b_fin, r=rid: b.toca(f"{FIN}{r}"),
            lambda b=b_mod, r=rid: b.toca(mok(b, r)), lambda b=b_cx, r=rid: b.toca(f"{COK}{r}"),
        ]
    res = _en_paralelo(tareas)
    assert not [x for x in res if isinstance(x, Exception)], res
    _sin_errores_tecnicos([b for g in grupos for b in g[1:]])
    for rid, *_ in grupos:
        estado = estado_de(esc, rid)
        pares = {(a, n) for a, n, *_ in historial(esc, rid)}
        assert estado in ("en atencion", "finalizada", "cancelada")
        assert pares <= {(None, "confirmada"), ("confirmada", "confirmada"), ("confirmada", "en atencion"),
                         ("en atencion", "finalizada"), ("confirmada", "cancelada")}
        assert not ({("confirmada", "cancelada")} & pares and {("confirmada", "en atencion")} & pares)
        assert {"en atencion": ("confirmada", "en atencion"), "finalizada": ("en atencion", "finalizada"),
                "cancelada": ("confirmada", "cancelada")}[estado] in pares
        assert n_historial(esc, rid) == len(pares)  # ninguna transicion duplicada
        if estado == "cancelada":
            assert ("en atencion", "finalizada") not in pares


# ================================================================== AC-007-14 aislamiento por lavadero
@pytest.mark.ac("AC-007-14")
def test_e2e_el_id_de_una_reserva_de_otro_lavadero_responde_igual_que_uno_inexistente_y_no_cambia_nada(esc, empleado):
    lav_b = esc.otro_lavadero()
    r_b = reserva(esc, cliente_nombrado(esc, "Zoe", lav=lav_b), local(0, 9), lav=lav_b)
    propia = reserva(esc, cliente_nombrado(esc, "Ana"), local(0, 11))
    foto_a = snap(esc)
    foto_b = (foto_reservas(esc, lav_b), total_historial(esc, lav_b))
    for prefijo in (VER, INI, FIN):
        ajena = empleado.toca(f"{prefijo}{r_b}") or (empleado.textos, empleado.etiquetas)
        inexistente = empleado.toca(f"{prefijo}{INEXISTENTE}") or (empleado.textos, empleado.etiquetas)
        assert ajena == inexistente, prefijo
        assert empleado.textos[0] == errores.NO_ENCONTRADO and "Zoe" not in "".join(empleado.textos)
        assert ids_en(empleado) == [str(propia)]  # vuelve a la agenda de su propio lavadero
    assert snap(esc) == foto_a and (foto_reservas(esc, lav_b), total_historial(esc, lav_b)) == foto_b
    assert estado_de(esc, r_b) == "confirmada"


@pytest.mark.ac("AC-007-14")
def test_e2e_un_id_mal_formado_en_el_callback_responde_no_encontrado(esc, empleado):
    for cb in (f"{VER}{'a' * 36}", f"{INI}{'-' * 36}", f"{FIN}{'z' * 36}"):
        if empleado.hay_handler(data=cb):
            empleado.toca(cb)
            assert empleado.textos[0] == errores.NO_ENCONTRADO
        else:
            assert not empleado.hay_handler(data=cb)  # el patron del callback ni lo despacha


# ================================================================== AC-007-15 ocupacion de cupo por estado
@pytest.mark.ac("AC-007-15")
@pytest.mark.parametrize(("estado", "ocupa"), [("confirmada", True), ("en atencion", True), ("finalizada", False),
                                                ("cancelada", False)])
def test_e2e_solo_confirmada_y_en_atencion_ocupan_cupo(esc, estado, ocupa):
    reserva(esc, cliente_nombrado(esc, "Ana"), local(2, 10), estado=estado)
    libres = esc.reservas.consultar_franjas_libres
    dto = libres(ConsultarFranjasCmd(esc.servicio, esc.tipo, local(2, 0).date()), esc.cliente)
    inicios = {i.astimezone(local(2, 0).tzinfo).strftime("%H:%M") for i in dto.inicios}
    if ocupa:
        assert not {"09:30", "10:00", "10:30"} & inicios and {"09:00", "11:00"} <= inicios
        with pytest.raises(SinCupo):
            esc.confirmar(local(2, 10), ctx=esc.nuevo_usuario())
    else:
        assert {"09:30", "10:00", "10:30"} <= inicios
        assert esc.confirmar(local(2, 10), ctx=esc.nuevo_usuario()).reserva.id


@pytest.mark.ac("AC-007-15")
def test_e2e_al_finalizar_o_cancelar_por_los_handlers_el_cupo_queda_libre_y_al_iniciar_sigue_ocupado(esc, empleado):
    uno = reserva_uc(esc, cliente_nombrado(esc, "Ana"), local(2, 10))
    empleado.toca(f"{INI}{uno}")
    with pytest.raises(SinCupo):
        esc.confirmar(local(2, 10), ctx=esc.nuevo_usuario())
    empleado.toca(f"{FIN}{uno}")
    otro = esc.confirmar(local(2, 10), ctx=esc.nuevo_usuario()).reserva  # libre tras finalizar
    assert estado_de(esc, uno) == "finalizada" and estado_de(esc, otro.id) == "confirmada"


# ================================================================== AC-007-16 errores tecnicos
@pytest.mark.ac("AC-007-16")
@pytest.mark.parametrize("que", ["agenda", "detalle", "iniciar", "finalizar"])
def test_e2e_un_fallo_del_backend_da_mensaje_claro_sin_trazas_ofrece_reintentar_y_no_cambia_el_estado(esc, emp, que):
    rid = reserva(esc, cliente_nombrado(esc, "Ana"), local(0, 10), estado="en atencion" if que == "finalizar" else "confirmada")
    fallo = Inestable(esc.reservas.consultar_agenda), Inestable(esc.reservas.obtener_reserva_de_agenda), Inestable(
        esc.reservas.cambiar_estado_reserva)
    bot = bot_b(esc, emp, reservas=con_fallas(
        esc, consultar_agenda=fallo[0], obtener_reserva_de_agenda=fallo[1], cambiar_estado_reserva=fallo[2]))
    antes = snap(esc)
    cb, inestable = {
        "agenda": (HOY, fallo[0]), "detalle": (f"{VER}{rid}", fallo[1]),
        "iniciar": (f"{INI}{rid}", fallo[2]), "finalizar": (f"{FIN}{rid}", fallo[2]),
    }[que]
    inestable.roto = True
    bot.toca(cb)
    assert bot.texto == mensajes.SERVICIO_NO_DISPONIBLE and "TRAZA-SECRETA" not in bot.texto
    assert "Reintentar" in bot.etiquetas and cb in bot.botones  # Reintentar repite el mismo callback
    sin_cambios(esc, antes)
    inestable.roto = False
    bot.toca(cb)  # Reintentar
    if que in ("iniciar", "finalizar"):
        assert estado_de(esc, rid) == ("en atencion" if que == "iniciar" else "finalizada")
    else:
        assert str(rid) in "".join(bot.botones) or "Cliente: Ana" in bot.texto


@pytest.mark.ac("AC-007-16")
@pytest.mark.ac("BUG-007-02")
@pytest.mark.parametrize("que", ["historial", "commit"])
def test_e2e_error_al_guardar_el_cambio_de_estado_revierte_todo_y_reintentar_funciona(esc, emp, empleado, monkeypatch, que):
    rid = reserva_uc(esc, cliente_nombrado(esc, "Ana"), local(0, 10))
    antes = snap(esc)
    if que == "historial":
        original = ReservaSql.registrar_historial

        def roto(self, *a, **k):  # el UPDATE y el INSERT ya corrieron dentro de la transaccion
            original(self, *a, **k)
            raise ErrorGuardado("fallo simulado")

        monkeypatch.setattr(ReservaSql, "registrar_historial", roto)
    else:
        def commit_roto(self):
            raise ErrorGuardado("commit simulado")

        monkeypatch.setattr(ReservasUowSql, "commit", commit_roto)
    empleado.toca(f"{INI}{rid}")
    assert empleado.texto == mensajes.AG_ERROR_GUARDADO  # mensaje claro, sin trazas y sin boton "Guardar"
    # BUG-007-02 corregido: AC-007-16 pide "Reintentar" tambien ante un ErrorGuardado, con el mismo callback.
    assert "Reintentar" in empleado.etiquetas and f"{INI}{rid}" in empleado.botones
    assert "Guardar" not in empleado.texto
    sin_cambios(esc, antes)  # estado y historial intactos: rollback completo
    assert estado_de(esc, rid) == "confirmada"
    monkeypatch.undo()
    empleado.toca(f"{INI}{rid}")  # Reintentar
    assert empleado.textos[0] == mensajes.AG_INICIADA and estado_de(esc, rid) == "en atencion"
    assert n_historial(esc, rid) == 2
    empleado.toca(f"{INI}{rid}")  # un segundo Reintentar es idempotente: "ya estaba", sin error
    assert empleado.textos[0] == mensajes.AG_YA_INICIADA and n_historial(esc, rid) == 2


# ================================================================== AC-007-17 callbacks, UUID y Cancelar por niveles
@pytest.mark.ac("AC-007-17")
def test_e2e_los_callbacks_de_agenda_miden_lo_que_dice_la_spec_y_ninguna_pantalla_muestra_uuid(esc, empleado):
    rid = reserva_uc(esc, cliente_nombrado(esc, "Ana"), local(0, 10))
    empleado.toca(HOY)
    empleado.toca(f"{VER}{rid}")
    empleado.toca(f"{INI}{rid}")
    empleado.toca(f"{FIN}{rid}")
    empleado.toca("ag:d:2030-03-04:99")
    longitudes = {p: {len(b) for b in empleado.vistos if b.startswith(p)} for p in (VER, INI, FIN)}
    assert longitudes[VER] == {43} and longitudes[INI] == {43} and longitudes[FIN] == {43}
    assert len("ag:d:2030-03-04:99") == 18
    assert {len(b) for b in empleado.vistos if b.startswith(DIA)} <= {18, 17}
    assert max(len(b.encode()) for b in empleado.vistos) <= 64
    assert not [t for t in empleado.textos if UUID_RE.search(t)]


@pytest.mark.ac("AC-007-17")
def test_e2e_cancelar_sube_un_nivel_detalle_agenda_menu_principal_sin_cambiar_datos(esc, emp, empleado):
    rid = reserva(esc, cliente_nombrado(esc, "Ana"), local(1, 10))
    antes = snap(esc)
    empleado.toca(agenda_cb(1))
    agenda = (empleado.texto, empleado.botones)
    empleado.toca(f"{VER}{rid}")
    assert "Cliente: Ana" in empleado.texto
    empleado.toca(CANCELAR)  # detalle -> la agenda de la que vino
    assert (empleado.texto, empleado.botones) == agenda
    empleado.toca(CANCELAR)  # agenda -> menu principal del rol
    assert empleado.texto == mensajes.MENU_PRINCIPAL
    assert "Agenda del dia" in empleado.etiquetas and "Atender reservas" in empleado.etiquetas
    sin_cambios(esc, antes)


@pytest.mark.ac("AC-007-17")
def test_e2e_cancelar_desde_el_detalle_vuelve_a_la_misma_pagina_de_la_agenda(esc, empleado):
    cli = cliente_nombrado(esc, "Ana")
    for i in range(10):
        reserva(esc, cli, local(0, 8 + i))
    esperado = ids_bd(esc, 0)
    empleado.toca(agenda_cb(0, 1))
    assert ids_en(empleado) == esperado[8:]
    empleado.toca(f"{VER}{esperado[9]}")
    empleado.toca(CANCELAR)
    assert ids_en(empleado) == esperado[8:] and "Página 2 de 2." in empleado.texto


@pytest.mark.ac("AC-007-17")
def test_e2e_sin_estado_en_memoria_cancelar_muestra_el_menu_de_su_rol_real(esc, emp):
    adm = esc.nuevo_usuario("administrador")
    for ctx, esperado in ((emp, "Atender reservas"), (adm, "Servicios y tarifas")):
        b = bot_b(esc, ctx, data={})
        b.toca(CANCELAR)
        assert b.texto == mensajes.MENU_PRINCIPAL and esperado in b.etiquetas


@pytest.mark.ac("AC-007-17")
def test_e2e_cancelar_con_el_estado_de_navegacion_de_la_agenda_no_muestra_la_agenda_a_otro_rol(esc):
    rid = reserva(esc, esc.cliente, local(0, 10))
    cli = bot_b(esc, esc.cliente, data={"nav_cancelar": {"actual": f"ag:d:{dia(0)}:0", "aborta": False}})
    cli.data[comun.LAVADERO_ACTIVO] = str(esc.lav)
    cli.toca(CANCELAR)  # estado de navegacion de la agenda en la sesion de un cliente: sube al padre = principal
    assert cli.texto == mensajes.MENU_PRINCIPAL and "Mis reservas" in cli.etiquetas
    assert str(rid) not in "".join(cli.botones)


# ================================================================== descarte de flujos al abrir otra pantalla
@pytest.mark.ac("AC-007-17")
@pytest.mark.parametrize("otra", [teclados.CB_HP_MENU, teclados.CB_CFG_MENU, teclados.CB_CAT_MENU, teclados.CB_EMP_MENU])
def test_e2e_abrir_otra_pantalla_descarta_el_paso_pendiente_de_otra_fecha(esc, otra):
    adm = esc.nuevo_usuario("administrador")
    b = bot_b(esc, adm)
    b.toca(HOY)
    b.toca(OTRA)
    assert AG_FLUJO in b.data and b.hay_handler(texto="10/03/2030")
    b.toca(otra)  # el administrador abre otra pantalla con el paso de texto pendiente
    assert AG_FLUJO not in b.data and b.estado_de(conv_de(b, "ag")) is None
    assert not b.hay_handler(texto="10/03/2030")  # el texto ya no lo recibe "Otra fecha"


@pytest.mark.ac("AC-007-17")
@pytest.mark.parametrize("cb", [HOY, f"{DIA}{local(0, 0).date().isoformat()}:0", OTRA])
def test_e2e_abrir_la_agenda_descarta_los_pasos_pendientes_de_otros_flujos(esc, cb):
    adm = esc.nuevo_usuario("administrador")
    b = bot_b(esc, adm)
    hp = conv_de(b, "hp")
    estado_texto = next(iter(hp.states))  # un paso que espera texto (valor de puestos)
    b.forzar(hp, estado_texto)
    b.data["hp_flujo"] = {"paso": "x"}
    assert b.hay_handler(texto="5")
    b.toca(cb)
    assert b.estado_de(hp) is None and "hp_flujo" not in b.data
    if cb != OTRA:
        assert not b.hay_handler(texto="5")  # un numero suelto ya no cae en puestos
    else:
        assert b.hay_handler(texto="10/03/2030") and b.estado_de(conv_de(b, "ag")) is not None


@pytest.mark.ac("AC-007-17")
def test_e2e_un_texto_suelto_sin_paso_vigente_no_tiene_handler_y_no_cambia_nada(esc, empleado):
    rid = reserva(esc, cliente_nombrado(esc, "Ana"), local(0, 10))
    antes = snap(esc)
    assert not empleado.hay_handler(texto="10/03/2030")
    empleado.toca(f"{VER}{rid}")
    assert not empleado.hay_handler(texto="10/03/2030")
    sin_cambios(esc, antes)


@pytest.mark.ac("AC-007-09")
def test_e2e_un_boton_de_la_agenda_dentro_del_paso_de_otra_fecha_lo_atiende_y_cierra_el_paso(esc, empleado):
    rid = reserva(esc, cliente_nombrado(esc, "Ana"), local(0, 10))
    empleado.toca(HOY)
    empleado.toca(OTRA)
    empleado.toca(f"{VER}{rid}")  # en vez de escribir la fecha, abre un detalle
    assert "Cliente: Ana" in empleado.texto
    assert empleado.estado_de(conv_de(empleado, "ag")) is None
    assert not empleado.hay_handler(texto="10/03/2030")


# ================================================================== consistencia con SPEC-006 (el cliente ve el cambio)
@pytest.mark.ac("AC-007-04")
def test_e2e_el_cliente_ve_en_su_historial_los_estados_que_marco_el_empleado(esc, empleado):
    rid = reserva_uc(esc, esc.cliente, local(0, 10))
    cli = bot_b(esc, esc.cliente)
    cli.toca(teclados.CB_MR_PROX + "0")
    assert "Confirmada" in cli.texto
    empleado.toca(f"{INI}{rid}")
    cli.toca(teclados.CB_MR_PROX + "0")
    assert "En atención" in cli.texto and f"{teclados.CB_MR_DET}{rid}" in cli.botones
    cli.toca(f"{teclados.CB_MR_DET}{rid}")
    assert not [b for b in cli.botones if b.startswith((MOD, CX))]  # en atencion: ya no se modifica ni cancela
    empleado.toca(f"{FIN}{rid}")
    cli.toca(teclados.CB_MR_HIST + "r:0")
    assert "Finalizada" in cli.texto
