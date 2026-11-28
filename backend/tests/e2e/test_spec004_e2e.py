"""E2E SPEC-004 (Modificacion y cancelacion de reservas del cliente): handlers REALES `mr:mod`, `mr:md`, `mr:h`, `mr:mok`,
`mr:cx` y `mr:cok` (Update falso) + casos de uso reales + PostgreSQL real. Cada prueba verifica el estado persistido
(reserva, ocupacion de franjas, precio y duracion guardados, estado e `historial_estado`), no solo el texto del bot.
Arnes: `tests/lote_b_helpers.py` (mismo despacho y orden de registro que `app.py`; comprobaciones transversales sin
UUID, callback_data <= 64 bytes, mensajes <= 4096 y sin mojibake en CADA mensaje de CADA prueba).

Escenario: reloj falso lunes 2030-03-04 08:00 Bogota; horario 08:00-18:00 todos los dias; 1 puesto salvo que se
indique; servicio "Lavado" de 60 min (2 franjas), tipo "Auto", tarifa 50 000.
AC-004-19 (aviso a SPEC-005) queda pendiente: SPEC-005 no esta implementada y no se simula el aviso.
"""
from __future__ import annotations

import re
import threading
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import create_engine

from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.handlers.mis_reservas import MOD as MOD_KEY
from src.interfaces.telegram.handlers.reservas import FLUJO as RV_FLUJO
from src.interfaces.telegram.handlers.reservas import OBS as RV_OBS
from src.modules.reservas.application import EstadoReserva, SinCupo
from src.modules.reservas.domain.errores import ErrorGuardado
from src.modules.reservas.infrastructure.sql import ReservaSql, ReservasUowSql
from tests.lote_a_helpers import foto_reservas, membresia_de, reserva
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
    reserva_uc,
    total_historial,
)
from tests.spec003_helpers import AHORA, Escenario, crear_escenario, local

MOD, MD, MDP = teclados.CB_MR_MOD, teclados.CB_MR_MFECHA, teclados.CB_MR_MFECHA_PAG
MH, MHP, ALT = teclados.CB_MR_HORA, teclados.CB_MR_HORA_PAG, teclados.CB_MR_ALT
MOK, CX, COK, DET = teclados.CB_MR_MOK, teclados.CB_MR_CX, teclados.CB_MR_COK, teclados.CB_MR_DET
CANCELAR = teclados.CB_CANCELAR
UUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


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
def esc2(engine):
    e = _preparar(crear_escenario(engine, puestos=2))
    yield e
    e.limpiar()


@pytest.fixture
def esc_c(pg_url):
    """Pool amplio: N hilos esperando el bloqueo retienen una conexion cada uno."""
    eng = create_engine(pg_url, pool_size=40, max_overflow=0, connect_args={"connect_timeout": 2})
    e = _preparar(crear_escenario(eng, puestos=1))
    yield e
    e.limpiar()
    eng.dispose()


@pytest.fixture
def cliente(esc):
    return bot_b(esc, esc.cliente)


def dia(n: int) -> str:
    """Fecha (AAAA-MM-DD, zona del lavadero) `n` dias despues de la del reloj falso."""
    return local(n, 0).date().isoformat()


def snap(esc: Escenario) -> tuple:
    """Foto completa de las reservas del lavadero y del total de filas de historial."""
    return foto_reservas(esc), total_historial(esc)


def hasta_horas(bot: BotB, rid, inicio: datetime) -> None:
    """Detalle -> Modificar fecha -> la fecha de `inicio` (queda en la lista de horas)."""
    bot.toca(f"{MOD}{rid}")
    bot.toca(f"{MD}{inicio.date().isoformat()}")


def elegir_hora(bot: BotB, hhmm: str) -> None:
    """Toca la hora; si no esta en la pagina actual (12 por pagina) pasa a la segunda y comprueba que se ofrece."""
    if f"{MH}{hhmm}" not in bot.botones and f"{MHP}1" in bot.botones:
        bot.toca(f"{MHP}1")
    assert f"{MH}{hhmm}" in bot.botones, f"la hora {hhmm} no se ofrece"
    bot.toca(f"{MH}{hhmm}")


def hasta_resumen(bot: BotB, rid, inicio: datetime) -> None:
    hasta_horas(bot, rid, inicio)
    elegir_hora(bot, f"{inicio:%H%M}")


def modificar(bot: BotB, rid, inicio: datetime) -> None:
    hasta_resumen(bot, rid, inicio)
    bot.toca(mok(bot, rid))


def horas_ofrecidas(bot: BotB) -> list[str]:
    return [b.removeprefix(MH) for b in bot.botones if b.startswith(MH)]


def alternativas(bot: BotB) -> list[str]:
    return [e for b, e in zip(bot.botones, bot.etiquetas, strict=False) if b.startswith(ALT)]


def sin_cambios(esc: Escenario, antes: tuple) -> None:
    assert snap(esc) == antes, "la reserva o su historial cambiaron"


# ================================================================== AC-004-01 modificar con exito
@pytest.mark.ac("AC-004-01")
def test_e2e_modificar_fecha_actualiza_inicio_y_fin_conserva_datos_libera_el_cupo_anterior_y_registra_historial(esc, cliente):
    rid = reserva_uc(esc, esc.cliente, local(3, 10), obs="Con cera")
    original = fila(esc, rid)
    assert original[0] == "confirmada" and n_historial(esc, rid) == 1
    nuevo = local(4, 14)
    cliente.toca(f"{DET}{rid}")
    assert f"{MOD}{rid}" in cliente.botones and "Modificar fecha" in cliente.etiquetas
    cliente.toca(f"{MOD}{rid}")
    assert "Reserva actual: 07/03/2030 10:00" in cliente.texto
    assert f"{MD}{nuevo.date().isoformat()}" in cliente.botones
    cliente.toca(f"{MD}{nuevo.date().isoformat()}")
    elegir_hora(cliente, "1400")
    assert cliente.texto == (
        "Vas a mover tu reserva:\nServicio: Lavado\nVehículo: Auto\nAntes: 07/03/2030 10:00\n"
        "Después: 08/03/2030 14:00\nPrecio: $50.000\n¿Confirmas?")
    assert mok(cliente, rid) in cliente.botones and CANCELAR in cliente.botones
    assert fila(esc, rid) == original and n_historial(esc, rid) == 1  # el resumen no persiste (BR-08)
    cliente.toca(mok(cliente, rid))
    assert cliente.texto.startswith(mensajes.MR_MOD_HECHA)
    assert "Inicio: 08/03/2030 14:00" in cliente.texto and "Fin: 08/03/2030 15:00" in cliente.texto
    despues = fila(esc, rid)
    assert despues[0] == "confirmada"
    assert despues[1] == nuevo and despues[2] == nuevo + timedelta(minutes=60)  # fin = inicio + franjas x 30 min
    assert despues[3:] == original[3:]  # franjas, duracion, precio, servicio, tipo, dueno y lavadero intactos
    assert esc.escalar("SELECT observaciones FROM reserva WHERE id = :r", r=rid) == "Con cera"
    filas = historial(esc, rid)
    mem = membresia_de(esc, esc.cliente)
    assert [(a, n, m) for a, n, m, _ in filas] == [(None, "confirmada", mem), ("confirmada", "confirmada", mem)]
    assert {f for *_, f in filas} == {AHORA}  # la fecha del cambio es la del reloj inyectado
    # el cupo anterior queda libre y el nuevo, ocupado (1 puesto)
    otro = esc.nuevo_usuario()
    esc.confirmar(local(3, 10), ctx=otro)
    with pytest.raises(SinCupo):
        esc.confirmar(nuevo, ctx=esc.nuevo_usuario())


@pytest.mark.ac("AC-004-01")
def test_e2e_modificar_usa_la_zona_horaria_del_lavadero(esc, cliente):
    esc.sql("UPDATE lavadero SET zona_horaria = 'America/Mexico_City' WHERE id = :l", l=esc.lav)  # UTC-6 en 2030
    mx = ZoneInfo("America/Mexico_City")
    original = datetime(2030, 3, 7, 10, 0, tzinfo=mx)
    nuevo = datetime(2030, 3, 8, 14, 0, tzinfo=mx)
    rid = reserva(esc, esc.cliente, original)
    cliente.toca(f"{MOD}{rid}")
    assert "Reserva actual: 07/03/2030 10:00" in cliente.texto
    cliente.toca(f"{MD}2030-03-08")
    assert f"{MH}0800" in cliente.botones  # 08:00 locales: la apertura en la zona del lavadero
    elegir_hora(cliente, "1400")
    assert "Después: 08/03/2030 14:00" in cliente.texto
    cliente.toca(mok(cliente, rid))
    f = fila(esc, rid)
    assert f[1] == nuevo and f[1].astimezone(ZoneInfo("UTC")).hour == 20  # 14:00 en Mexico = 20:00 UTC
    assert f[2] == nuevo + timedelta(hours=1)
    assert "Inicio: 08/03/2030 14:00" in cliente.texto


@pytest.mark.ac("AC-004-01")
def test_e2e_las_horas_se_paginan_de_a_12_y_se_puede_elegir_una_de_la_segunda_pagina(esc, cliente):
    rid = reserva(esc, esc.cliente, local(3, 10))
    cliente.toca(f"{MOD}{rid}")
    cliente.toca(f"{MD}{dia(4)}")
    assert len(horas_ofrecidas(cliente)) == 12 and f"{MHP}1" in cliente.botones
    assert "Página 1 de 2" in cliente.texto
    cliente.toca(f"{MHP}1")
    segunda = horas_ofrecidas(cliente)
    assert segunda == ["1400", "1430", "1500", "1530", "1600", "1630", "1700"]  # 08:00..17:00 son 19 inicios
    assert "Página 2 de 2" in cliente.texto
    cliente.toca(f"{MH}1630")
    cliente.toca(mok(cliente, rid))
    assert fila(esc, rid)[1] == local(4, 16, 30)


@pytest.mark.ac("AC-004-01")
def test_e2e_las_fechas_se_paginan_de_a_7_y_cubren_exactamente_la_ventana_de_30_dias(esc, cliente):
    rid = reserva(esc, esc.cliente, local(3, 10))
    cliente.toca(f"{MOD}{rid}")
    fechas = [b.removeprefix(MD) for b in cliente.botones if b.startswith(MD)]
    assert fechas == [dia(d) for d in range(7)]  # hoy (ahora + 2 h cae hoy) .. +6
    assert f"{MDP}1" in cliente.botones
    ultima = []
    pagina = 1
    while True:
        cliente.toca(f"{MDP}{pagina}")
        ultima = [b.removeprefix(MD) for b in cliente.botones if b.startswith(MD)]
        if f"{MDP}{pagina + 1}" not in cliente.botones:
            break
        pagina += 1
    assert pagina == 4 and ultima[-1] == dia(30)  # +30 d, inclusive
    assert dia(31) not in ultima


# ================================================================== AC-004-02 estados no modificables
@pytest.mark.ac("AC-004-02")
@pytest.mark.parametrize("estado", ["en atencion", "finalizada", "cancelada"])
def test_e2e_forzar_modificar_una_reserva_no_confirmada_se_rechaza_y_no_cambia_nada(esc, cliente, estado):
    rid = reserva(esc, esc.cliente, local(3, 10), estado=estado)
    antes = snap(esc)
    cliente.toca(f"{MOD}{rid}")  # callback forjado: el detalle no ofrece el boton
    cliente.toca(f"{MD}{dia(4)}")
    assert cliente.texto == mensajes.RESERVA_NO_MODIFICABLE
    assert not horas_ofrecidas(cliente)
    sin_cambios(esc, antes)
    assert estado_de(esc, rid) == estado
    cliente.toca(mok(cliente, rid))  # el estado de la modificacion se descarto
    assert cliente.aviso.args[0] == mensajes.MR_NO_VIGENTE
    sin_cambios(esc, antes)


@pytest.mark.ac("AC-004-02")
def test_e2e_si_la_reserva_pasa_a_en_atencion_tras_el_resumen_confirmar_se_rechaza(esc, cliente):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    hasta_resumen(cliente, rid, local(4, 14))
    esc.sql("UPDATE reserva SET estado = 'en atencion' WHERE id = :r", r=rid)  # el empleado la inicio
    antes = snap(esc)
    cliente.toca(mok(cliente, rid))
    assert cliente.texto == mensajes.RESERVA_NO_MODIFICABLE
    sin_cambios(esc, antes)
    assert fila(esc, rid)[1] == local(3, 10)
    assert estado_de(esc, rid) == "en atencion"


@pytest.mark.ac("AC-004-02")
def test_e2e_la_lista_de_horas_no_se_muestra_si_la_reserva_ya_no_esta_confirmada(esc, cliente):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    hasta_horas(cliente, rid, local(4, 14))
    assert f"{MH}1000" in cliente.botones
    esc.sql("UPDATE reserva SET estado = 'finalizada' WHERE id = :r", r=rid)
    antes = snap(esc)
    cliente.toca(f"{MHP}0")  # repinta las horas: el backend vuelve a validar el estado
    assert cliente.texto == mensajes.RESERVA_NO_MODIFICABLE
    sin_cambios(esc, antes)


# ================================================================== AC-004-03 sin cupo
@pytest.mark.ac("AC-004-03")
def test_e2e_nueva_fecha_sin_cupo_ofrece_hasta_5_alternativas_del_mismo_dia_y_conserva_la_original(esc, cliente):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    hasta_horas(cliente, rid, local(4, 14))
    cliente.toca(f"{MHP}1")
    assert "1400" in horas_ofrecidas(cliente)
    reserva(esc, esc.nuevo_usuario(), local(4, 14))  # otro cliente toma 14:00-15:00 mientras el cliente elige
    antes = snap(esc)
    cliente.toca(f"{MH}1400")
    assert cliente.texto == mensajes.RV_SIN_CUPO_ALTERNATIVAS
    alts = alternativas(cliente)
    assert len(alts) == 5  # hasta 5 del mismo dia
    assert not {"13:30", "14:00", "14:30"} & set(alts)  # las que pisan 14:00-15:00 no se ofrecen
    assert all("08:00" <= a <= "17:00" for a in alts)
    assert cliente.botones[:5] == [f"{ALT}{i}" for i in range(5)]
    sin_cambios(esc, antes)  # la reserva original se mantiene y no se escribe historial
    assert fila(esc, rid)[1] == local(3, 10) and n_historial(esc, rid) == 1
    # elegir una alternativa lleva al resumen y se puede confirmar
    elegida = alts[0]
    cliente.toca(f"{ALT}0")
    assert f"Después: 08/03/2030 {elegida}" in cliente.texto
    cliente.toca(mok(cliente, rid))
    assert fila(esc, rid)[1].astimezone(local(4, 0).tzinfo).strftime("%H:%M") == elegida
    assert n_historial(esc, rid) == 2


@pytest.mark.ac("AC-004-03")
def test_e2e_si_el_cupo_se_agota_entre_el_resumen_y_confirmar_se_rechaza_con_alternativas(esc, cliente):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    hasta_resumen(cliente, rid, local(4, 14))
    reserva(esc, esc.nuevo_usuario(), local(4, 14))
    antes = snap(esc)
    cliente.toca(mok(cliente, rid))
    assert cliente.texto == mensajes.RV_SIN_CUPO_ALTERNATIVAS and alternativas(cliente)
    sin_cambios(esc, antes)


@pytest.mark.ac("AC-004-03")
def test_e2e_dia_sin_cupo_no_ofrece_horas_y_si_se_llena_mientras_elige_no_hay_alternativas(esc, cliente):
    rid = reserva(esc, esc.cliente, local(3, 10))
    otro = esc.nuevo_usuario()
    antes = snap(esc)
    hasta_horas(cliente, rid, local(4, 10))  # el dia todavia tiene horas libres
    assert horas_ofrecidas(cliente)
    for h in range(8, 18):  # 08:00..17:00, una hora cada una: el unico puesto ocupado todo el dia
        reserva(esc, otro, local(4, h))
    antes_llenas = snap(esc)
    cliente.toca(f"{MH}1000")  # la hora que el cliente habia visto libre
    assert cliente.texto == mensajes.RV_SIN_CUPO_SIN_ALTERNATIVAS
    assert not alternativas(cliente) and "Elegir otra hora" in cliente.etiquetas
    sin_cambios(esc, antes_llenas)
    assert fila(esc, rid)[1] == local(3, 10) and antes[1] == total_historial(esc)
    # con el dia completo, volver a elegir esa fecha ya no ofrece horas
    cliente.toca(f"{MHP}0")
    assert cliente.textos[0] == mensajes.rv_sin_franjas(local(4, 0).date())
    assert not horas_ofrecidas(cliente)
    sin_cambios(esc, antes_llenas)


# ================================================================== DEC-032 / AC-004-03: 2 puestos
@pytest.mark.ac("AC-004-03")
def test_e2e_con_2_puestos_dos_reservas_a_la_misma_hora_son_validas_y_la_tercera_no_se_ofrece_ni_se_acepta(esc2):
    a, b, c = esc2.cliente, esc2.nuevo_usuario(), esc2.nuevo_usuario()
    ra = reserva_uc(esc2, a, local(3, 10))
    rb = reserva_uc(esc2, b, local(4, 9))
    rc = reserva_uc(esc2, c, local(4, 16))
    # B mueve su reserva a las 10:00 del jueves donde ya esta A: con 2 puestos es valida
    modificar(bot_b(esc2, b), rb, local(3, 10))
    assert fila(esc2, rb)[1] == local(3, 10) and fila(esc2, ra)[1] == local(3, 10)
    assert estado_de(esc2, ra) == estado_de(esc2, rb) == "confirmada"
    # C ya no puede: las dos franjas de 10:00 y 10:30 estan completas
    bc = bot_b(esc2, c)
    bc.toca(f"{MOD}{rc}")
    bc.toca(f"{MD}{dia(3)}")
    ofrecidas = horas_ofrecidas(bc)
    assert not {"0930", "1000", "1030"} & set(ofrecidas) and {"0900", "1100"} <= set(ofrecidas)
    antes = snap(esc2)
    bc.toca(f"{MH}1000")  # forzada
    assert bc.texto in (mensajes.RV_SIN_CUPO_ALTERNATIVAS, mensajes.RV_SIN_CUPO_SIN_ALTERNATIVAS)
    sin_cambios(esc2, antes)
    assert fila(esc2, rc)[1] == local(4, 16)
    # confirmar forzando tampoco: el backend revalida
    esc2.sql("UPDATE reserva SET estado = 'confirmada' WHERE id = :r", r=rc)
    with pytest.raises(SinCupo):
        esc2.confirmar(local(3, 10), ctx=esc2.nuevo_usuario())


# ================================================================== AC-004-04 limite de cambio (inclusivo)
@pytest.mark.ac("AC-004-04")
def test_e2e_modificar_con_exactamente_2_horas_de_antelacion_se_permite(esc, cliente):
    rid = reserva(esc, esc.cliente, local(0, 10))  # hoy 10:00; el reloj marca 08:00 -> faltan exactamente 2 h
    assert esc.reloj.ahora() == AHORA
    modificar(cliente, rid, local(1, 10))
    assert cliente.texto.startswith(mensajes.MR_MOD_HECHA)
    assert fila(esc, rid)[1] == local(1, 10)
    assert n_historial(esc, rid) == 1  # solo la modificacion (la reserva se sembro por SQL)


@pytest.mark.ac("AC-004-04")
def test_e2e_modificar_con_un_segundo_menos_que_el_limite_se_rechaza(esc, cliente):
    rid = reserva(esc, esc.cliente, local(0, 10))
    esc.reloj.fijar(AHORA + timedelta(seconds=1))  # faltan 1 h 59 min 59 s
    antes = snap(esc)
    cliente.toca(f"{MOD}{rid}")
    cliente.toca(f"{MD}{dia(1)}")
    assert cliente.texto == mensajes.fuera_de_limite(2) and cliente.texto == (
        "Solo puedes modificar o cancelar una reserva con al menos 2 horas de anticipación.")
    sin_cambios(esc, antes)


@pytest.mark.ac("AC-004-04")
def test_e2e_el_limite_se_revalida_al_confirmar_y_se_mide_sobre_la_cita_original(esc, cliente):
    rid = reserva(esc, esc.cliente, local(0, 10))
    hasta_resumen(cliente, rid, local(1, 10))  # a las 08:00 todavia se permite
    esc.reloj.fijar(AHORA + timedelta(seconds=1))
    antes = snap(esc)
    cliente.toca(mok(cliente, rid))
    assert cliente.texto == mensajes.fuera_de_limite(2)
    sin_cambios(esc, antes)


@pytest.mark.ac("AC-004-04")
@pytest.mark.parametrize(("limite", "faltan_min", "permitido"), [(4, 240, True), (4, 239, False), (1, 60, True)])
def test_e2e_el_limite_es_el_configurado_limite_cambio_horas(esc, cliente, limite, faltan_min, permitido):
    esc.sql("UPDATE lavadero SET limite_cambio_horas = :h WHERE id = :l", h=limite, l=esc.lav)
    rid = reserva(esc, esc.cliente, AHORA + timedelta(minutes=faltan_min))
    antes = snap(esc)
    cliente.toca(f"{MOD}{rid}")
    cliente.toca(f"{MD}{dia(2)}")
    if permitido:
        assert f"{MH}1000" in cliente.botones
        cliente.toca(f"{MH}1000")
        cliente.toca(mok(cliente, rid))
        assert fila(esc, rid)[1] == local(2, 10)
    else:
        assert cliente.texto == mensajes.fuera_de_limite(limite)
        sin_cambios(esc, antes)


# ================================================================== AC-004-05 ventana de la NUEVA fecha
@pytest.mark.ac("AC-004-05")
def test_e2e_exactamente_el_minimo_de_anticipacion_se_acepta(esc, cliente):
    rid = reserva(esc, esc.cliente, local(5, 10))
    cliente.toca(f"{MOD}{rid}")
    cliente.toca(f"{MD}{dia(0)}")
    assert horas_ofrecidas(cliente)[0] == "1000"  # ahora + 2 h = 10:00: la primera hora ofrecida
    cliente.toca(f"{MH}1000")
    cliente.toca(mok(cliente, rid))
    assert cliente.texto.startswith(mensajes.MR_MOD_HECHA)
    assert fila(esc, rid)[1] == local(0, 10)


@pytest.mark.ac("AC-004-05")
def test_e2e_exactamente_el_maximo_de_30_dias_se_acepta_y_es_la_unica_hora_del_ultimo_dia(esc, cliente):
    rid = reserva(esc, esc.cliente, local(5, 10))
    cliente.toca(f"{MOD}{rid}")
    cliente.toca(f"{MDP}4")
    cliente.toca(f"{MD}{dia(30)}")  # 2030-04-03: ahora + 30 d = 08:00
    assert horas_ofrecidas(cliente) == ["0800"]
    cliente.toca(f"{MH}0800")
    cliente.toca(mok(cliente, rid))
    assert fila(esc, rid)[1] == local(30, 8) == AHORA + timedelta(days=30)


@pytest.mark.ac("AC-004-05")
@pytest.mark.parametrize(
    ("dias", "hhmm", "mensaje"),
    [
        (0, "0930", mensajes.RV_FUERA_DE_VENTANA),   # un instante antes de ahora + 2 h (10:00)
        (0, "0730", mensajes.RV_EN_EL_PASADO),       # ya paso (el reloj marca 08:00)
        (0, "0800", mensajes.RV_FUERA_DE_VENTANA),   # exactamente ahora: antes del minimo
        (30, "0830", mensajes.RV_FUERA_DE_VENTANA),  # un instante despues de ahora + 30 d (04-03 08:00)
    ],
)
def test_e2e_nueva_fecha_fuera_de_la_ventana_se_rechaza_sin_cambiar_la_reserva(esc, cliente, dias, hhmm, mensaje):
    rid = reserva(esc, esc.cliente, local(5, 10))
    antes = snap(esc)
    cliente.toca(f"{MOD}{rid}")
    cliente.toca(f"{MD}{dia(dias)}")  # la fecha 31 no se ofrece, el callback se fuerza
    cliente.toca(f"{MH}{hhmm}")  # hora forzada: el backend valida
    assert cliente.textos[0] == mensaje
    sin_cambios(esc, antes)
    assert fila(esc, rid)[1] == local(5, 10)
    assert cliente.botones and any(b.startswith(MD) for b in cliente.botones)  # vuelve a elegir fecha


@pytest.mark.ac("AC-004-05")
def test_e2e_el_dia_31_no_ofrece_horas_y_forzar_una_hora_no_actua(esc, cliente):
    rid = reserva(esc, esc.cliente, local(5, 10))
    antes = snap(esc)
    cliente.toca(f"{MOD}{rid}")
    cliente.toca(f"{MD}{dia(31)}")  # fecha fuera de la ventana (se fuerza el callback)
    assert cliente.textos[0] == mensajes.rv_sin_franjas(local(31, 0).date())
    assert not horas_ofrecidas(cliente) and any(b.startswith(MD) for b in cliente.botones)
    cliente.toca(f"{MH}1000")
    assert cliente.aviso.args[0] == mensajes.MR_NO_VIGENTE
    sin_cambios(esc, antes)


# ================================================================== AC-004-06 cancelar con exito
@pytest.mark.ac("AC-004-06")
def test_e2e_cancelar_pasa_a_cancelada_registra_historial_y_libera_el_cupo(esc, cliente):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    cliente.toca(f"{DET}{rid}")
    assert f"{CX}{rid}" in cliente.botones and "Cancelar esta reserva" in cliente.etiquetas
    cliente.toca(f"{CX}{rid}")
    assert cliente.texto == (
        "Vas a cancelar esta reserva:\nServicio: Lavado\nVehículo: Auto\nFecha: 07/03/2030 10:00\n"
        "Precio: $50.000\n¿Confirmas?")
    assert f"{COK}{rid}" in cliente.botones and "Sí, cancelar reserva" in cliente.etiquetas
    assert estado_de(esc, rid) == "confirmada" and n_historial(esc, rid) == 1  # el resumen no cambia nada
    original = fila(esc, rid)
    cliente.toca(f"{COK}{rid}")
    assert cliente.texto.startswith(mensajes.MR_CX_HECHA)
    assert "Servicio: Lavado" in cliente.texto and "Fecha: 07/03/2030 10:00" in cliente.texto
    despues = fila(esc, rid)
    assert despues[0] == "cancelada" and despues[1:] == original[1:]  # solo cambia el estado
    mem = membresia_de(esc, esc.cliente)
    filas = historial(esc, rid)
    assert [(a, n, m) for a, n, m, _ in filas] == [(None, "confirmada", mem), ("confirmada", "cancelada", mem)]
    assert {f for *_, f in filas} == {AHORA}
    # el cupo queda libre: otro cliente reserva exactamente esa franja (1 puesto)
    nueva = esc.confirmar(local(3, 10), ctx=esc.nuevo_usuario()).reserva
    assert estado_de(esc, nueva.id) == "confirmada"


@pytest.mark.ac("AC-004-06")
def test_e2e_cancelar_con_exactamente_2_horas_se_permite(esc, cliente):
    rid = reserva(esc, esc.cliente, local(0, 10))  # faltan exactamente 2 h
    cliente.toca(f"{CX}{rid}")
    cliente.toca(f"{COK}{rid}")
    assert cliente.texto.startswith(mensajes.MR_CX_HECHA)
    assert estado_de(esc, rid) == "cancelada" and n_historial(esc, rid) == 1


# ================================================================== AC-004-07 cancelar en estados no permitidos
@pytest.mark.ac("AC-004-07")
@pytest.mark.parametrize("estado", ["en atencion", "finalizada"])
def test_e2e_forzar_cancelar_una_reserva_en_atencion_o_finalizada_se_rechaza_y_no_cambia(esc, cliente, estado):
    rid = reserva(esc, esc.cliente, local(3, 10), estado=estado)
    antes = snap(esc)
    cliente.toca(f"{CX}{rid}")  # callback forjado: el detalle no ofrece el boton
    assert cliente.texto == mensajes.RESERVA_NO_MODIFICABLE
    cliente.toca(f"{COK}{rid}")  # confirmar forjado sin pasar por el resumen
    assert cliente.texto == mensajes.RESERVA_NO_MODIFICABLE
    sin_cambios(esc, antes)
    assert estado_de(esc, rid) == estado


@pytest.mark.ac("AC-004-07")
def test_e2e_si_el_empleado_inicia_la_atencion_tras_el_resumen_confirmar_cancelacion_se_rechaza(esc, cliente):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    cliente.toca(f"{CX}{rid}")
    esc.sql("UPDATE reserva SET estado = 'en atencion' WHERE id = :r", r=rid)
    antes = snap(esc)
    cliente.toca(f"{COK}{rid}")
    assert cliente.texto == mensajes.RESERVA_NO_MODIFICABLE
    sin_cambios(esc, antes)


@pytest.mark.ac("AC-004-07")
def test_e2e_pedir_cancelar_una_reserva_ya_cancelada_dice_que_no_se_puede_y_no_escribe_historial(esc, cliente):
    rid = reserva(esc, esc.cliente, local(3, 10), estado="cancelada")
    antes = snap(esc)
    cliente.toca(f"{CX}{rid}")  # P04-09: preparar no ofrece confirmar una cancelada
    assert cliente.texto == mensajes.RESERVA_NO_MODIFICABLE
    assert f"{COK}{rid}" not in cliente.botones
    sin_cambios(esc, antes)


# ================================================================== AC-004-08 limite al cancelar
@pytest.mark.ac("AC-004-08")
def test_e2e_cancelar_con_un_segundo_menos_que_el_limite_se_rechaza_al_pedir_y_al_confirmar(esc, cliente):
    rid = reserva(esc, esc.cliente, local(0, 10))
    esc.reloj.fijar(AHORA + timedelta(seconds=1))
    antes = snap(esc)
    cliente.toca(f"{CX}{rid}")
    assert cliente.texto == mensajes.fuera_de_limite(2)
    assert f"{COK}{rid}" not in cliente.botones
    cliente.toca(f"{COK}{rid}")  # confirmar forjado: el backend tambien lo impide
    assert cliente.texto == mensajes.fuera_de_limite(2)
    sin_cambios(esc, antes)
    assert estado_de(esc, rid) == "confirmada"


@pytest.mark.ac("AC-004-08")
def test_e2e_el_limite_al_cancelar_se_revalida_al_confirmar(esc, cliente):
    rid = reserva(esc, esc.cliente, local(0, 10))
    cliente.toca(f"{CX}{rid}")  # a las 08:00 se permite
    esc.reloj.fijar(AHORA + timedelta(seconds=1))
    antes = snap(esc)
    cliente.toca(f"{COK}{rid}")
    assert cliente.texto == mensajes.fuera_de_limite(2)
    sin_cambios(esc, antes)


# ================================================================== AC-004-09 alineacion y cierre
@pytest.mark.ac("AC-004-09")
@pytest.mark.parametrize(
    ("hhmm", "mensaje"),
    [("1015", mensajes.RV_NO_ALINEADO), ("1730", mensajes.RV_FUERA_DE_HORARIO), ("0730", mensajes.RV_FUERA_DE_HORARIO),
     ("1800", mensajes.RV_FUERA_DE_HORARIO)],
)
def test_e2e_hora_no_alineada_o_que_pasa_el_cierre_se_rechaza_y_conserva_la_original(esc, cliente, hhmm, mensaje):
    rid = reserva(esc, esc.cliente, local(3, 10))  # 60 min: 2 franjas
    antes = snap(esc)
    cliente.toca(f"{MOD}{rid}")
    cliente.toca(f"{MD}{dia(4)}")
    cliente.toca(f"{MH}{hhmm}")
    assert cliente.textos[0] == mensaje
    sin_cambios(esc, antes)
    assert fila(esc, rid)[1] == local(3, 10)


@pytest.mark.ac("AC-004-09")
def test_e2e_terminar_exactamente_al_cierre_se_acepta_y_es_la_ultima_hora_ofrecida(esc, cliente):
    rid = reserva(esc, esc.cliente, local(3, 10))
    cliente.toca(f"{MOD}{rid}")
    cliente.toca(f"{MD}{dia(4)}")
    cliente.toca(f"{MHP}1")
    assert horas_ofrecidas(cliente)[-1] == "1700"  # 17:00 + 60 min = 18:00 (cierre)
    cliente.toca(f"{MH}1700")
    cliente.toca(mok(cliente, rid))
    f = fila(esc, rid)
    assert f[1] == local(4, 17) and f[2] == local(4, 18)


@pytest.mark.ac("AC-004-09")
def test_e2e_la_duracion_guardada_de_3_franjas_fija_el_ultimo_inicio_a_las_16_30(esc, cliente):
    rid = reserva(esc, esc.cliente, local(3, 10), dur=90)  # ceil(90 / 30) = 3 franjas
    cliente.toca(f"{MOD}{rid}")
    cliente.toca(f"{MD}{dia(4)}")
    cliente.toca(f"{MHP}1")
    assert horas_ofrecidas(cliente)[-1] == "1630"
    antes = snap(esc)
    cliente.toca(f"{MH}1700")  # 17:00 + 90 min = 18:30 > cierre
    assert cliente.textos[0] == mensajes.RV_FUERA_DE_HORARIO
    sin_cambios(esc, antes)
    cliente.toca(f"{MH}1630")
    cliente.toca(mok(cliente, rid))
    f = fila(esc, rid)
    assert f[1] == local(4, 16, 30) and f[2] == local(4, 18) and f[3] == 3 and f[4] == 90


# ================================================================== AC-004-10 la propia reserva no cuenta
@pytest.mark.ac("AC-004-10")
def test_e2e_mover_la_reserva_sobre_su_propia_franja_se_acepta_con_1_puesto(esc, cliente):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))  # 10:00-11:00
    cliente.toca(f"{MOD}{rid}")
    cliente.toca(f"{MD}{dia(3)}")
    ofrecidas = horas_ofrecidas(cliente)
    assert "1030" in ofrecidas and "1000" in ofrecidas  # 10:30 solapa la propia; 10:00 es la actual (P04-07)
    cliente.toca(f"{MH}1030")
    cliente.toca(mok(cliente, rid))
    assert cliente.texto.startswith(mensajes.MR_MOD_HECHA)
    f = fila(esc, rid)
    assert f[1] == local(3, 10, 30) and f[2] == local(3, 11, 30)
    assert n_historial(esc, rid) == 2
    # la franja 10:00-10:30 quedo libre; 10:30-11:30 ocupada
    esc.confirmar(local(3, 9), ctx=esc.nuevo_usuario())  # 09:00-10:00
    with pytest.raises(SinCupo):
        esc.confirmar(local(3, 11), ctx=esc.nuevo_usuario())  # 11:00-12:00 pisa 11:00-11:30


@pytest.mark.ac("AC-004-10")
def test_e2e_mover_sobre_la_propia_franja_se_rechaza_si_un_tercero_ocupa_la_franja_nueva(esc, cliente):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    tercero = reserva(esc, esc.nuevo_usuario(), local(3, 11), dur=30)  # 11:00-11:30
    antes = snap(esc)
    cliente.toca(f"{MOD}{rid}")
    cliente.toca(f"{MD}{dia(3)}")
    ofrecidas = horas_ofrecidas(cliente)
    assert {"0930", "1000"} <= set(ofrecidas) and not {"1030", "1100"} & set(ofrecidas)
    cliente.toca(f"{MH}1030")  # forzada: 10:30-11:30 pisa al tercero
    assert cliente.texto == mensajes.RV_SIN_CUPO_ALTERNATIVAS and alternativas(cliente)
    sin_cambios(esc, antes)
    assert estado_de(esc, tercero) == "confirmada"


# ================================================================== AC-004-11 concurrencia por los handlers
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


@pytest.mark.concurrency
@pytest.mark.ac("AC-004-11")
def test_e2e_6_clientes_confirman_a_la_vez_la_modificacion_al_ultimo_cupo_exactamente_uno_gana(esc_c):
    esc = esc_c
    clientes = [esc.nuevo_usuario() for _ in range(6)]
    rids = [reserva_uc(esc, c, local(3, 8 + i)) for i, c in enumerate(clientes)]  # 08:00.. una hora c/u
    bots = [bot_b(esc, c) for c in clientes]
    destino = local(5, 15)
    for b, r in zip(bots, rids, strict=True):
        hasta_resumen(b, r, destino)  # los 6 ven el resumen con la franja libre
    historial_antes = total_historial(esc)
    res = _en_paralelo([lambda b=b, r=r: b.toca(mok(b, r)) for b, r in zip(bots, rids, strict=True)])
    assert not [x for x in res if isinstance(x, Exception)], res
    ganadoras = [r for b, r in zip(bots, rids, strict=True) if b.texto.startswith(mensajes.MR_MOD_HECHA)]
    perdedoras = [b for b in bots if b.texto in (mensajes.RV_SIN_CUPO_ALTERNATIVAS, mensajes.RV_SIN_CUPO_SIN_ALTERNATIVAS)]
    assert len(ganadoras) == 1 and len(perdedoras) == 5
    assert esc.escalar(
        "SELECT count(*) FROM reserva WHERE lavadero_id = :l AND inicio = :i AND estado = 'confirmada'",
        l=esc.lav, i=destino) == 1
    assert total_historial(esc) == historial_antes + 1  # una sola fila nueva
    for i, r in enumerate(rids):  # las perdedoras siguen donde estaban
        if r not in ganadoras:
            assert fila(esc, r)[1] == local(3, 8 + i) and n_historial(esc, r) == 1


@pytest.mark.concurrency
@pytest.mark.ac("AC-004-11")
def test_e2e_modificar_y_cancelar_la_misma_reserva_a_la_vez_queda_consistente_sin_interbloqueo(esc_c):
    esc = esc_c
    esc.sql("UPDATE lavadero SET puestos = 8 WHERE id = :l", l=esc.lav)
    clientes = [esc.nuevo_usuario() for _ in range(6)]
    rids = [reserva_uc(esc, c, local(3, 8 + i)) for i, c in enumerate(clientes)]
    pares = []
    for c, r in zip(clientes, rids, strict=True):
        b_mod, b_cx = bot_b(esc, c), bot_b(esc, c)  # el mismo cliente en dos dispositivos
        hasta_resumen(b_mod, r, local(4, 10))
        b_cx.toca(f"{CX}{r}")
        pares.append((b_mod, b_cx, r))
    tareas = []
    for b_mod, b_cx, r in pares:
        tareas += [lambda b=b_mod, r=r: b.toca(mok(b, r)), lambda b=b_cx, r=r: b.toca(f"{COK}{r}")]
    res = _en_paralelo(tareas)
    assert not [x for x in res if isinstance(x, Exception)], res
    for b_mod, b_cx, r in pares:
        assert estado_de(esc, r) == "cancelada"  # cancelar siempre puede (confirmada o recien modificada)
        assert b_cx.texto.startswith(mensajes.MR_CX_HECHA)
        if b_mod.texto == mensajes.RESERVA_NO_MODIFICABLE:  # gano la cancelacion
            assert n_historial(esc, r) == 2
        else:  # modifico y luego cancelo: 3 filas, nunca una cancelada con franjas ocupadas
            assert b_mod.texto.startswith(mensajes.MR_MOD_HECHA) and n_historial(esc, r) == 3
    assert esc.escalar("SELECT count(*) FROM reserva WHERE lavadero_id = :l AND estado <> 'cancelada'", l=esc.lav) == 0


# ================================================================== AC-004-12 idempotencia
@pytest.mark.ac("AC-004-12")
def test_e2e_cancelar_dos_veces_responde_ya_estaba_cancelada_y_deja_una_sola_fila(esc, cliente):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    cliente.toca(f"{CX}{rid}")
    cliente.toca(f"{COK}{rid}")
    assert cliente.texto.startswith(mensajes.MR_CX_HECHA)
    assert n_historial(esc, rid) == 2
    foto = fila(esc, rid)
    cliente.toca(f"{COK}{rid}")  # doble toque
    assert cliente.texto.startswith(mensajes.MR_CX_YA) and "ya estaba cancelada" in cliente.texto
    assert n_historial(esc, rid) == 2 and fila(esc, rid) == foto
    otra_sesion = bot_b(esc, esc.cliente, data={})  # sin estado en memoria: el id viaja en el boton
    otra_sesion.toca(f"{COK}{rid}")
    assert "ya estaba cancelada" in otra_sesion.texto and n_historial(esc, rid) == 2


@pytest.mark.ac("AC-004-12")
def test_e2e_confirmar_dos_veces_la_misma_modificacion_responde_ya_estaba_modificada_y_una_sola_fila(esc, cliente):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    hasta_resumen(cliente, rid, local(4, 14))
    cliente.toca(mok(cliente, rid))
    assert cliente.texto.startswith(mensajes.MR_MOD_HECHA) and n_historial(esc, rid) == 2
    foto = fila(esc, rid)
    cliente.toca(mok(cliente, rid))  # doble toque: P04-14 conserva el estado para llegar al backend
    assert cliente.texto.startswith(mensajes.MR_MOD_YA) and "ya estaba modificada" in cliente.texto
    assert n_historial(esc, rid) == 2 and fila(esc, rid) == foto


@pytest.mark.ac("AC-004-12")
def test_e2e_preparar_con_la_misma_fecha_responde_la_nueva_fecha_es_igual_a_la_actual(esc, cliente):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    antes = snap(esc)
    cliente.toca(f"{MOD}{rid}")
    cliente.toca(f"{MD}{dia(3)}")
    cliente.toca(f"{MH}1000")  # es la hora actual (la lista la ofrece)
    assert cliente.textos[0] == "La nueva fecha es igual a la actual."
    assert horas_ofrecidas(cliente)  # vuelve a la lista de horas
    sin_cambios(esc, antes)


# ================================================================== AC-004-13 aislamiento (otro cliente / otro lavadero)
@pytest.mark.ac("AC-004-13")
def test_e2e_reserva_de_otro_cliente_de_otro_lavadero_o_inexistente_responde_no_encontrado_igual(esc, cliente):
    lav_b = esc.otro_lavadero()
    cli_b = esc.nuevo_usuario("cliente", lav=lav_b)
    r_otro = reserva(esc, esc.nuevo_usuario(), local(3, 10))          # otro cliente del mismo lavadero
    r_b = reserva(esc, cli_b, local(3, 10), lav=lav_b)                # otro lavadero
    r_nada = "00000000-0000-4000-8000-000000000001"                    # inexistente
    foto_a, foto_b = snap(esc), (foto_reservas(esc, lav_b), total_historial(esc, lav_b))
    for destino in (f"{MOD}", f"{CX}", f"{COK}"):
        respuestas = []
        for rid in (r_otro, r_b, r_nada):
            cliente.toca(f"{destino}{rid}")
            respuestas.append((cliente.textos[0], cliente.textos[-1], tuple(cliente.etiquetas)))
        assert respuestas[0] == respuestas[1] == respuestas[2], destino
        assert respuestas[0][0] == errores.NO_ENCONTRADO
    assert snap(esc) == foto_a
    assert (foto_reservas(esc, lav_b), total_historial(esc, lav_b)) == foto_b


@pytest.mark.ac("AC-004-13")
def test_e2e_confirmar_con_el_id_de_una_reserva_ajena_en_el_estado_forjado_no_cambia_nada(esc, cliente):
    lav_b = esc.otro_lavadero()
    r_b = reserva(esc, esc.nuevo_usuario("cliente", lav=lav_b), local(3, 10), lav=lav_b)
    r_otro = reserva(esc, esc.nuevo_usuario(), local(3, 10))
    propia = reserva(esc, esc.cliente, local(5, 10))
    for ajena in (r_b, r_otro):
        hasta_resumen(cliente, propia, local(6, 10))
        cliente.data[MOD_KEY]["rid"] = str(ajena)  # estado manipulado
        foto_a, foto_b = snap(esc), (foto_reservas(esc, lav_b), total_historial(esc, lav_b))
        cliente.toca(f"{MOK}{ajena}:{local(6, 10):%Y%m%d%H%M}")  # hora vigente del resumen, id forjado
        assert cliente.textos[0] == errores.NO_ENCONTRADO
        assert snap(esc) == foto_a and (foto_reservas(esc, lav_b), total_historial(esc, lav_b)) == foto_b
    assert fila(esc, propia)[1] == local(5, 10)


@pytest.mark.ac("AC-004-13")
def test_e2e_el_resumen_de_cancelar_de_otro_cliente_no_revela_servicio_ni_fecha(esc, cliente):
    r_otro = reserva(esc, esc.nuevo_usuario(), local(3, 10), obs="secreto")
    cliente.toca(f"{CX}{r_otro}")
    assert "Lavado" not in cliente.textos[0] and "07/03/2030" not in cliente.textos[0]
    assert f"{COK}{r_otro}" not in cliente.botones


# ================================================================== AC-004-14 empleado y administrador
@pytest.mark.ac("AC-004-14")
@pytest.mark.parametrize("rol", ["empleado", "administrador"])
def test_e2e_empleado_y_administrador_no_pueden_modificar_ni_cancelar_aunque_conozcan_los_callbacks(esc, rol):
    r_cli = reserva_uc(esc, esc.cliente, local(3, 10))
    otro = esc.nuevo_usuario(rol)
    bot = bot_b(esc, otro)
    antes = snap(esc)
    for cb in (f"{MOD}{r_cli}", f"{CX}{r_cli}", f"{COK}{r_cli}"):
        bot.toca(cb)
        assert bot.texto == errores.NO_AUTORIZADO and bot.texto == "No puedes hacer esto con tu rol."
        assert not bot.botones or not any(b.startswith((MD, MOK, COK)) for b in bot.botones)
    sin_cambios(esc, antes)
    # incluso con un estado de modificacion forjado el backend deniega confirmar
    bot.data[MOD_KEY] = {"rid": str(r_cli), "lista": "mr:hist:a:0", "zona": "America/Bogota",
                         "servicio": "Lavado", "actual": local(3, 10).isoformat(), "inicio": local(4, 10).isoformat()}
    bot.toca(f"{MOK}{r_cli}:{local(4, 10):%Y%m%d%H%M}")  # hora del estado forjado
    assert bot.texto == errores.NO_AUTORIZADO
    sin_cambios(esc, antes)
    assert estado_de(esc, r_cli) == "confirmada" and fila(esc, r_cli)[1] == local(3, 10)


@pytest.mark.ac("AC-004-14")
def test_e2e_cliente_con_membresia_desactivada_no_puede_modificar_ni_cancelar(esc, cliente):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    esc.sql("UPDATE membresia SET activo = false WHERE usuario_id = :u AND lavadero_id = :l",
            u=esc.cliente.usuario_id, l=esc.lav)
    antes = snap(esc)
    for cb in (f"{MOD}{rid}", f"{CX}{rid}", f"{COK}{rid}"):
        cliente.toca(cb)
        assert cliente.texto == errores.DESACTIVADO
    sin_cambios(esc, antes)


# ================================================================== AC-004-15 confirmacion previa y Cancelar
@pytest.mark.ac("AC-004-15")
def test_e2e_el_resumen_de_modificar_muestra_antes_y_despues_y_no_cambia_nada_hasta_confirmar(esc, cliente):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    antes = snap(esc)
    hasta_resumen(cliente, rid, local(4, 14))
    assert "Antes: 07/03/2030 10:00" in cliente.texto and "Después: 08/03/2030 14:00" in cliente.texto
    sin_cambios(esc, antes)


@pytest.mark.ac("AC-004-15")
@pytest.mark.parametrize("paso", ["fechas", "horas", "resumen"])
def test_e2e_cancelar_en_cada_paso_de_modificar_aborta_y_vuelve_al_detalle_sin_cambios(esc, cliente, paso):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    antes = snap(esc)
    cliente.toca(f"{DET}{rid}")
    detalle = (cliente.texto, cliente.botones)
    cliente.toca(f"{MOD}{rid}")
    if paso in ("horas", "resumen"):
        cliente.toca(f"{MD}{dia(4)}")
    if paso == "resumen":
        cliente.toca(f"{MH}1400")
    cliente.toca(CANCELAR)
    assert cliente.textos[0] == "Listo, no se hizo ningun cambio." and cliente.textos[0] == mensajes.CANCELADO_SIN_CAMBIOS  # P04-11
    assert (cliente.texto, cliente.botones) == detalle  # vuelve al detalle de la reserva
    sin_cambios(esc, antes)
    assert MOD_KEY not in cliente.data
    cliente.toca(mok(cliente, rid))  # el boton del resumen viejo ya no actua
    assert cliente.aviso.args[0] == mensajes.MR_NO_VIGENTE and cliente.aviso.kwargs["show_alert"]
    sin_cambios(esc, antes)


@pytest.mark.ac("AC-004-15")
def test_e2e_cancelar_en_el_resumen_de_cancelar_reserva_aborta_y_vuelve_al_detalle(esc, cliente):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    antes = snap(esc)
    cliente.toca(f"{DET}{rid}")
    detalle = (cliente.texto, cliente.botones)
    cliente.toca(f"{CX}{rid}")
    cliente.toca(CANCELAR)
    assert cliente.textos[0] == mensajes.CANCELADO_SIN_CAMBIOS
    assert (cliente.texto, cliente.botones) == detalle
    sin_cambios(esc, antes)
    assert estado_de(esc, rid) == "confirmada"


@pytest.mark.ac("AC-004-15")
def test_e2e_comando_cancelar_tambien_aborta_la_modificacion(esc, cliente):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    antes = snap(esc)
    hasta_resumen(cliente, rid, local(4, 14))
    cliente.escribe("/cancelar")
    assert cliente.textos[0] == mensajes.CANCELADO_SIN_CAMBIOS
    sin_cambios(esc, antes)


@pytest.mark.ac("AC-004-15")
@pytest.mark.parametrize("cb", [f"{MD}2030-03-08", f"{MH}1400", f"{MDP}1", f"{MHP}1", f"{ALT}0"])
def test_e2e_botones_de_pasos_no_vigentes_avisan_y_no_actuan(esc, cliente, cb):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    antes = snap(esc)
    cliente.toca(f"{DET}{rid}")
    cliente.toca(cb)  # sin haber tocado "Modificar fecha"
    assert cliente.aviso.args[0] == mensajes.MR_NO_VIGENTE and cliente.aviso.kwargs["show_alert"]
    sin_cambios(esc, antes)


@pytest.mark.ac("AC-004-15")
def test_e2e_mok_forjado_sin_pasar_por_el_resumen_avisa_y_no_modifica(esc, cliente):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    antes = snap(esc)
    cliente.toca(f"{MOK}{rid}:203003071000")
    assert cliente.aviso.args[0] == mensajes.MR_NO_VIGENTE
    cliente.toca(f"{MOD}{rid}")
    cliente.toca(f"{MOK}{rid}:203003071000")  # estado sin fecha elegida
    assert cliente.aviso.args[0] == mensajes.MR_NO_VIGENTE
    sin_cambios(esc, antes)


@pytest.mark.ac("BUG-004-01")
def test_e2e_bug_004_01_el_boton_de_un_resumen_viejo_confirma_el_ultimo_resumen(esc, cliente):
    """BUG-004-01 (docs/evidencia/bugs.md, severidad baja): los resumenes de modificar comparten el mismo callback
    `mr:mok:<id>` y la fecha elegida vive en `user_data`; si el cliente elige otra hora y despues toca el boton del
    primer resumen, se ejecutaba la ULTIMA fecha, no la que mostraba el mensaje tocado (BR-08). Corregido: el callback
    lleva la hora del resumen; un boton viejo responde "pantalla no vigente" sin llamar al backend y el vigente
    confirma exactamente su hora."""
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    hasta_horas(cliente, rid, local(4, 14))
    cliente.toca(f"{MHP}1")
    cliente.toca(f"{MH}1400")
    resumen_1 = cliente.texto
    assert "Después: 08/03/2030 14:00" in resumen_1
    cliente.toca(f"{MH}1500")  # sigue en la misma lista de horas y elige otra
    assert "Después: 08/03/2030 15:00" in cliente.texto
    boton_2 = mok(cliente, rid)  # boton del resumen vigente (15:00)
    cliente.toca(f"{MOK}{rid}:203003081400")  # el cliente toca el boton del PRIMER resumen (14:00)
    assert cliente.aviso.args[0] == mensajes.MR_NO_VIGENTE and cliente.aviso.kwargs["show_alert"]
    assert fila(esc, rid)[1] == local(3, 10)  # el boton viejo no ejecuto nada
    cliente.toca(boton_2)
    assert fila(esc, rid)[1] == local(4, 15)  # el vigente confirma exactamente la hora que mostraba
    assert "Inicio: 08/03/2030 15:00" in cliente.texto
    cliente.toca(boton_2)  # P04-14: el doble toque del MISMO resumen llega al backend ("ya estaba modificada")
    assert cliente.texto.startswith(mensajes.MR_MOD_YA) and fila(esc, rid)[1] == local(4, 15)


# ================================================================== AC-004-16 snapshot de precio y duracion
@pytest.mark.ac("AC-004-16")
def test_e2e_modificar_conserva_precio_y_duracion_guardados_aunque_cambien_o_se_desactiven_servicio_y_tipo(esc, cliente):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))  # 60 min, $50.000
    original = fila(esc, rid)
    esc.tarifa(esc.servicio, esc.tipo, precio=99999)
    esc.sql("UPDATE servicio SET duracion_min = 120, activo = false WHERE id = :s", s=esc.servicio)
    esc.sql("UPDATE tipo_vehiculo SET activo = false WHERE id = :t", t=esc.tipo)
    cliente.toca(f"{MOD}{rid}")
    cliente.toca(f"{MD}{dia(4)}")
    cliente.toca(f"{MHP}1")
    assert horas_ofrecidas(cliente)[-1] == "1700"  # usa las 2 franjas guardadas, no las 4 del servicio actual
    cliente.toca(f"{MH}1400")
    assert "Precio: $50.000" in cliente.texto  # el precio guardado, no la tarifa vigente
    cliente.toca(mok(cliente, rid))
    assert cliente.texto.startswith(mensajes.MR_MOD_HECHA)
    f = fila(esc, rid)
    assert f[1] == local(4, 14) and f[2] == local(4, 15)
    assert (f[3], f[4], f[5], f[6], f[7]) == (original[3], original[4], original[5], original[6], original[7])
    assert f[5] == 50000 and f[4] == 60 and f[3] == 2


@pytest.mark.ac("AC-004-16")
def test_e2e_cancelar_tampoco_exige_servicio_activo_ni_tarifa(esc, cliente):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    esc.sql("UPDATE servicio SET activo = false WHERE id = :s", s=esc.servicio)
    esc.sql("DELETE FROM tarifa WHERE servicio_id = :s", s=esc.servicio)
    cliente.toca(f"{CX}{rid}")
    cliente.toca(f"{COK}{rid}")
    assert cliente.texto.startswith(mensajes.MR_CX_HECHA) and estado_de(esc, rid) == "cancelada"


# ================================================================== AC-004-17 errores tecnicos
@pytest.mark.ac("AC-004-17")
def test_e2e_error_al_guardar_la_modificacion_deja_la_reserva_intacta_sin_historial_parcial_y_reintentar_funciona(
        esc, cliente, monkeypatch):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    hasta_resumen(cliente, rid, local(4, 14))
    antes = snap(esc)
    original = ReservaSql.registrar_historial

    def roto(self, *a, **k):  # el UPDATE y el INSERT ya corrieron dentro de la transaccion
        original(self, *a, **k)
        raise ErrorGuardado("fallo simulado")

    monkeypatch.setattr(ReservaSql, "registrar_historial", roto)
    cliente.toca(mok(cliente, rid))
    assert cliente.texto == mensajes.MR_MOD_ERROR_GUARDADO
    assert "Reintentar" in cliente.etiquetas and mok(cliente, rid) in cliente.botones
    sin_cambios(esc, antes)  # rollback completo: ni el UPDATE ni la fila de historial
    monkeypatch.undo()
    cliente.toca(mok(cliente, rid))  # Reintentar
    assert cliente.texto.startswith(mensajes.MR_MOD_HECHA)
    assert fila(esc, rid)[1] == local(4, 14) and n_historial(esc, rid) == 2


@pytest.mark.ac("AC-004-17")
def test_e2e_error_al_guardar_la_cancelacion_deja_la_reserva_intacta_sin_historial_parcial_y_reintentar_funciona(
        esc, cliente, monkeypatch):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    cliente.toca(f"{CX}{rid}")
    antes = snap(esc)
    original = ReservaSql.registrar_historial

    def roto(self, *a, **k):
        original(self, *a, **k)
        raise ErrorGuardado("fallo simulado")

    monkeypatch.setattr(ReservaSql, "registrar_historial", roto)
    cliente.toca(f"{COK}{rid}")
    assert cliente.texto == mensajes.MR_CX_ERROR_GUARDADO
    assert "Reintentar" in cliente.etiquetas and f"{COK}{rid}" in cliente.botones
    sin_cambios(esc, antes)
    assert estado_de(esc, rid) == "confirmada"
    monkeypatch.undo()
    cliente.toca(f"{COK}{rid}")
    assert cliente.texto.startswith(mensajes.MR_CX_HECHA) and estado_de(esc, rid) == "cancelada"
    assert n_historial(esc, rid) == 2


@pytest.mark.ac("AC-004-17")
@pytest.mark.parametrize("que", ["modificar", "cancelar"])
def test_e2e_error_en_el_commit_revierte_todo(esc, cliente, monkeypatch, que):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    if que == "modificar":
        hasta_resumen(cliente, rid, local(4, 14))
    else:
        cliente.toca(f"{CX}{rid}")
    antes = snap(esc)

    def commit_roto(self):
        raise ErrorGuardado("commit simulado")

    monkeypatch.setattr(ReservasUowSql, "commit", commit_roto)
    cliente.toca(mok(cliente, rid) if que == "modificar" else f"{COK}{rid}")
    assert cliente.texto in (mensajes.MR_MOD_ERROR_GUARDADO, mensajes.MR_CX_ERROR_GUARDADO)
    sin_cambios(esc, antes)


@pytest.mark.ac("AC-004-17")
@pytest.mark.parametrize("que", ["resumen", "confirmar", "cancelar"])
def test_e2e_un_fallo_inesperado_del_backend_no_muestra_trazas_y_ofrece_reintentar(esc, cliente, que):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    prep = Inestable(esc.reservas.preparar_modificacion)
    conf = Inestable(esc.reservas.confirmar_modificacion)
    canc = Inestable(esc.reservas.confirmar_cancelacion)
    bot = bot_b(esc, esc.cliente, reservas=con_fallas(
        esc, preparar_modificacion=prep, confirmar_modificacion=conf, confirmar_cancelacion=canc))
    antes = snap(esc)
    if que == "resumen":
        prep.roto = True
        hasta_resumen(bot, rid, local(4, 14))
        assert bot.texto == mensajes.MR_MOD_ERROR_GUARDADO and "Reintentar" in bot.etiquetas
        prep.roto = False
        bot.toca(f"{MH}1400")  # Reintentar repite la consulta
        assert "Después: 08/03/2030 14:00" in bot.texto
    elif que == "confirmar":
        hasta_resumen(bot, rid, local(4, 14))
        conf.roto = True
        bot.toca(mok(bot, rid))
        assert bot.texto == mensajes.MR_MOD_ERROR_GUARDADO and "Reintentar" in bot.etiquetas
        sin_cambios(esc, antes)
        conf.roto = False
        bot.toca(mok(bot, rid))
        assert bot.texto.startswith(mensajes.MR_MOD_HECHA)
    else:
        bot.toca(f"{CX}{rid}")
        canc.roto = True
        bot.toca(f"{COK}{rid}")
        assert bot.texto == mensajes.MR_CX_ERROR_GUARDADO and "Reintentar" in bot.etiquetas
        sin_cambios(esc, antes)
        canc.roto = False
        bot.toca(f"{COK}{rid}")
        assert bot.texto.startswith(mensajes.MR_CX_HECHA)
    for t in bot.textos:
        assert "TRAZA-SECRETA" not in t and "RuntimeError" not in t


# ================================================================== AC-004-18 pantallas, UUID y callback_data
@pytest.mark.ac("AC-004-18")
def test_e2e_callbacks_de_modificar_y_cancelar_miden_lo_que_dice_la_spec_y_ninguna_pantalla_muestra_uuid(esc, cliente):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    cliente.toca(f"{DET}{rid}")
    cliente.toca(f"{MOD}{rid}")
    cliente.toca(f"{MD}{dia(4)}")
    cliente.toca(f"{MH}1400")
    cliente.toca(mok(cliente, rid))
    cliente.toca(f"{DET}{rid}")
    cliente.toca(f"{CX}{rid}")
    cliente.toca(f"{COK}{rid}")
    por_prefijo = {p: {len(b) for b in cliente.vistos if b.startswith(p)} for p in (MOD, MOK, CX, COK, MH)}
    assert por_prefijo == {MOD: {43}, MOK: {56}, CX: {42}, COK: {43}, MH: {9}}  # mr:h:HHMM
    assert max(len(b.encode()) for b in cliente.vistos) <= 64
    assert not UUID_RE.search(cliente.texto)


@pytest.mark.ac("AC-004-18")
def test_e2e_ni_el_error_ni_las_alternativas_ni_el_resumen_contienen_uuid(esc, cliente):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    reserva(esc, esc.nuevo_usuario(), local(4, 14))
    hasta_horas(cliente, rid, local(4, 14))
    pantallas = list(cliente.textos)
    cliente.toca(f"{MH}1400")
    pantallas += cliente.textos
    cliente.toca(f"{ALT}0")
    pantallas += cliente.textos
    cliente.toca(mok(cliente, rid))
    pantallas += cliente.textos
    assert len(pantallas) >= 4 and not [t for t in pantallas if UUID_RE.search(t)]


# ================================================================== descarte de flujos al abrir otra pantalla
@pytest.mark.ac("AC-004-15")
@pytest.mark.parametrize("prefijo", [MOD, CX, DET])
def test_e2e_abrir_modificar_cancelar_o_detalle_descarta_el_flujo_de_reservar_pendiente(esc, cliente, prefijo):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    rv = next(h for h in cliente.handlers if getattr(h, "name", None) == "rv")
    cliente.forzar(rv, RV_OBS)  # reservar esta esperando el texto de las observaciones
    cliente.data[RV_FLUJO] = {"servicio": "x"}
    assert cliente.hay_handler(texto="hola")
    cliente.toca(f"{prefijo}{rid}")
    assert cliente.estado_de(rv) is None and RV_FLUJO not in cliente.data
    assert not cliente.hay_handler(texto="hola")  # el texto posterior no lo recibe el paso viejo de reservar


# ================================================================== zona horaria y pantallas vacias
@pytest.mark.ac("AC-004-05")
def test_e2e_sin_fechas_con_atencion_dentro_del_plazo_se_informa(esc, cliente):
    rid = reserva(esc, esc.cliente, local(3, 10))
    esc.sql("DELETE FROM horario_atencion WHERE lavadero_id = :l", l=esc.lav)
    antes = snap(esc)
    cliente.toca(f"{MOD}{rid}")
    assert cliente.texto == mensajes.MR_MOD_SIN_FECHAS
    sin_cambios(esc, antes)


# ================================================================== estado y consistencia entre modulos
@pytest.mark.ac("AC-004-06")
def test_e2e_la_cancelada_ya_no_aparece_en_proximas_y_si_en_el_historial_con_su_estado(esc, cliente):
    rid = reserva_uc(esc, esc.cliente, local(3, 10))
    cliente.toca(f"{CX}{rid}")
    cliente.toca(f"{COK}{rid}")
    cliente.toca(teclados.CB_MR_PROX + "0")
    assert mensajes.MR_SIN_PROXIMAS == cliente.texto
    cliente.toca(teclados.CB_MR_HIST + "a:0")
    assert "Cancelada" in cliente.texto and f"{DET}{rid}" in cliente.botones
    assert estado_de(esc, rid) == EstadoReserva.CANCELADA.value
