"""E2E SPEC-005 (Notificaciones): avisos de confirmacion, recordatorio, cambio y cancelacion.

Handlers REALES de reservar (`rv:*`), Mis reservas (`mr:*`) y agenda (`ag:*`) compuestos con la `NotificacionesApi`
real (como `crear_aplicacion`) + PostgreSQL real (outbox `recordatorio`) + el job de envio real
(`NotificacionesApi.procesador` con `EnviadorTelegram`) sobre un bot de Telegram falso que puede lanzar las
excepciones reales de python-telegram-bot (`Forbidden`, `TimedOut`, `NetworkError`). El reloj falso controla cuando
vence cada aviso. Arnes: `tests/lote_c_helpers` (todos los handlers de `app.py`; sin UUID, callback_data <= 64,
mensajes <= 4096 y sin mojibake en CADA mensaje).

Escenario: lunes 2030-03-04 08:00 Bogota; horario 08:00-18:00; 1 puesto; "Lavado" 60 min, "Auto", $50.000;
avisos por defecto 24 h y 1 h. Cierra AC-004-19 y los avisos de AC-004-01, AC-004-06 y AC-008-17.
"""
from __future__ import annotations

import asyncio
import logging
import re
import threading
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, text
from telegram.error import Forbidden, NetworkError, TimedOut

from src.bootstrap.container import componer_notificaciones
from src.interfaces.telegram import mensajes, teclados
from src.interfaces.telegram.avisos import detener_avisos, iniciar_avisos
from src.modules.notificaciones.application import INTERVALO_SEGUNDOS
from tests.helpers_telegram import TextoVisible, normalizar_texto
from tests.lote_a_helpers import reserva, tg_de
from tests.lote_b_helpers import estado_de, fila, nombrar
from tests.lote_c_helpers import (
    BotC,
    TelegramFalso,
    avisos,
    bot_c,
    notificaciones_de,
    pendientes,
    tick,
    tipos,
    total_avisos,
)
from tests.spec003_helpers import AHORA, Escenario, crear_escenario, local

UUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
MR_MOD, MR_MD, MR_H, MR_MOK = teclados.CB_MR_MOD, teclados.CB_MR_MFECHA, teclados.CB_MR_HORA, teclados.CB_MR_MOK
MR_CX, MR_COK = teclados.CB_MR_CX, teclados.CB_MR_COK
H24, H1 = timedelta(hours=24), timedelta(hours=1)


# ------------------------------------------------------------------ fixtures y ayudas
def _preparar(e: Escenario) -> Escenario:
    e.sql("UPDATE servicio SET nombre = 'Lavado' WHERE id = :s", s=e.servicio)
    e.sql("UPDATE tipo_vehiculo SET nombre = 'Auto' WHERE id = :t", t=e.tipo)
    e.sql("UPDATE lavadero SET nombre = 'Lavadero Central' WHERE id = :l", l=e.lav)
    return e


@pytest.fixture
def esc(engine):
    e = _preparar(crear_escenario(engine, puestos=3))
    yield e
    e.limpiar()


@pytest.fixture
def esc_c(pg_url):
    eng = create_engine(pg_url, pool_size=20, max_overflow=0, connect_args={"connect_timeout": 2})
    e = _preparar(crear_escenario(eng, puestos=3))
    yield e
    e.limpiar()
    eng.dispose()


@pytest.fixture
def ana(esc):
    return nombrar(esc, esc.nuevo_usuario("cliente"), "Ana Pérez")


@pytest.fixture
def cliente(esc, ana):
    return bot_c(esc, ana)


def reservar(bot: BotC, esc: Escenario, n: int, hhmm: str) -> str:
    """Flujo real de reservar (SPEC-003) hasta Confirmar; devuelve el id de la reserva creada."""
    bot.toca(teclados.CB_RV_MENU)
    bot.toca(f"{teclados.CB_RV_TIPO}{esc.tipo}")
    bot.toca(f"{teclados.CB_RV_SERV}{esc.servicio}")
    bot.toca(f"{teclados.CB_RV_FECHA}{local(n, 0).date().isoformat()}")
    if f"{teclados.CB_RV_HORA}{hhmm}" not in bot.botones and f"{teclados.CB_RV_HORA_PAG}1" in bot.botones:
        bot.toca(f"{teclados.CB_RV_HORA_PAG}1")
    bot.toca(f"{teclados.CB_RV_HORA}{hhmm}")
    bot.toca(teclados.CB_RV_OMITIR)
    ok = next(b for b in bot.botones if b.startswith(teclados.CB_RV_OK))
    bot.toca(ok)
    assert bot.texto.startswith("Reserva confirmada"), bot.texto
    bot.__dict__["ultimo_ok"] = ok
    return str(esc.escalar(
        "SELECT r.id FROM reserva r JOIN membresia m ON m.id = r.cliente_membresia_id "
        "JOIN usuario u ON u.id = m.usuario_id WHERE u.telegram_id = :t AND r.clave_idempotencia = :k",
        t=bot.tid, k=ok.removeprefix(teclados.CB_RV_OK)))


def mover(bot: BotC, rid, n: int, hhmm: str) -> str:
    """Flujo real de Mis reservas -> Modificar fecha (SPEC-004); devuelve el boton de confirmar."""
    bot.toca(f"{MR_MOD}{rid}")
    bot.toca(f"{MR_MD}{local(n, 0).date().isoformat()}")
    if f"{MR_H}{hhmm}" not in bot.botones and f"{teclados.CB_MR_HORA_PAG}1" in bot.botones:
        bot.toca(f"{teclados.CB_MR_HORA_PAG}1")
    bot.toca(f"{MR_H}{hhmm}")
    mok = next(b for b in bot.botones if b.startswith(f"{MR_MOK}{rid}:"))
    bot.toca(mok)
    return mok


def estados(esc: Escenario, rid) -> list[tuple[str, str]]:
    return sorted((t, e) for t, e, *_ in avisos(esc, rid))


# ================================================================== AC-005-01 confirmacion
@pytest.mark.ac("AC-005-01")
@pytest.mark.ac("AC-005-08")
@pytest.mark.ac("AC-005-14")
def test_e2e_al_reservar_se_programa_la_confirmacion_y_el_job_la_entrega_solo_al_dueno_una_vez(esc, ana, cliente):
    rid = reservar(cliente, esc, 2, "1000")
    p = pendientes(esc, rid)
    assert p == {"confirmacion": AHORA, "recordatorio_1": local(2, 10) - H24, "recordatorio_2": local(2, 10) - H1}
    tg = TelegramFalso()
    tick(notificaciones_de(esc), tg)
    assert [c for c, _ in tg.enviados] == [tg_de(esc, ana)]  # solo al cliente dueno
    (texto,) = tg.a(tg_de(esc, ana))
    assert texto == ("Tu reserva quedó confirmada.\nLavadero: Lavadero Central\nServicio: Lavado\nVehículo: Auto\n"
                     "Fecha: 06/03/2030 10:00\nPrecio: $50.000")
    assert not UUID_RE.search(texto) and len(texto) <= 4096
    conf = [a for a in avisos(esc, rid) if a[0] == "confirmacion"]
    assert [(e, n, env) for _, e, _, n, env in conf] == [("enviado", 1, AHORA)]  # AC-005-08
    tick(notificaciones_de(esc), tg)
    assert len(tg.enviados) == 1  # no se vuelve a enviar


@pytest.mark.ac("AC-005-01")
def test_e2e_doble_toque_en_confirmar_no_pide_un_segundo_aviso(esc, ana, cliente):
    rid = reservar(cliente, esc, 2, "1000")
    antes = avisos(esc, rid)
    cliente.toca(cliente.__dict__["ultimo_ok"])  # el mismo boton de Confirmar otra vez
    assert cliente.texto.startswith("Tu reserva ya estaba registrada")
    assert avisos(esc, rid) == antes and tipos(esc, rid).count("confirmacion") == 1


# ================================================================== AC-005-02 recordatorios 24 h y 1 h
@pytest.mark.ac("AC-005-02")
@pytest.mark.ac("AC-005-14")
def test_e2e_los_recordatorios_de_24_h_y_1_h_salen_en_el_primer_tick_tras_su_hora(esc, ana, cliente):
    rid = reservar(cliente, esc, 2, "1000")
    inicio = local(2, 10)
    tg = TelegramFalso()
    tick(notificaciones_de(esc), tg)  # confirmacion
    tg.enviados.clear()
    esc.reloj.fijar(inicio - H24 - timedelta(seconds=1))
    tick(notificaciones_de(esc), tg)
    assert tg.enviados == []  # un segundo antes no sale
    esc.reloj.fijar(inicio - H24 + timedelta(seconds=30))  # el tick de 30 s llega a lo sumo 30 s tarde
    tick(notificaciones_de(esc), tg)
    (r1,) = tg.a(tg_de(esc, ana))
    assert r1.startswith("Recordatorio de tu reserva.") and "Fecha: 06/03/2030 10:00" in r1 and "Precio" not in r1
    esc.reloj.fijar(inicio - H1)
    tick(notificaciones_de(esc), tg)
    assert len(tg.a(tg_de(esc, ana))) == 2 and tg.a(tg_de(esc, ana))[1].startswith("Recordatorio de tu reserva.")
    envio = {t: env for t, e, _, _, env in avisos(esc, rid) if e == "enviado"}
    assert envio["recordatorio_1"] - (inicio - H24) <= timedelta(seconds=60)
    assert envio["recordatorio_2"] == inicio - H1


@pytest.mark.ac("AC-005-05")
def test_e2e_cita_a_1_h_30_solo_programa_el_recordatorio_de_1_h(esc, cliente):
    esc.sql("UPDATE lavadero SET min_anticipacion_horas = 1 WHERE id = :l", l=esc.lav)
    rid = reservar(cliente, esc, 0, "0930")
    assert pendientes(esc, rid) == {"confirmacion": AHORA, "recordatorio_2": local(0, 8, 30)}


@pytest.mark.ac("AC-005-05")
def test_e2e_cita_exactamente_a_24_h_programa_el_recordatorio_1_para_ahora(esc, ana, cliente):
    rid = reservar(cliente, esc, 1, "0800")
    p = pendientes(esc, rid)
    assert p["recordatorio_1"] == AHORA and p["recordatorio_2"] == local(1, 7)
    tg = TelegramFalso()
    tick(notificaciones_de(esc), tg)
    assert sorted((t.split("\n")[0] for t in tg.a(tg_de(esc, ana))), key=normalizar_texto) == ["Recordatorio de tu reserva.",
                                                                        "Tu reserva quedó confirmada."]


@pytest.mark.ac("AC-005-06")
def test_e2e_usa_los_avisos_configurados_y_cambiarlos_despues_no_reprograma(esc, cliente):
    esc.sql("UPDATE lavadero SET aviso_1_horas = 48, aviso_2_horas = 3 WHERE id = :l", l=esc.lav)
    rid = reservar(cliente, esc, 4, "1000")
    p = pendientes(esc, rid)
    assert (p["recordatorio_1"], p["recordatorio_2"]) == (local(4, 10) - timedelta(hours=48), local(4, 7))
    esc.sql("UPDATE lavadero SET aviso_1_horas = 24, aviso_2_horas = 1 WHERE id = :l", l=esc.lav)
    assert pendientes(esc, rid) == p


# ================================================================== AC-005-03 / AC-005-04 cambio (cliente)
@pytest.mark.ac("AC-005-03")
@pytest.mark.ac("AC-005-04")
@pytest.mark.ac("AC-004-01")
@pytest.mark.ac("AC-004-19")
def test_e2e_modificar_anula_los_recordatorios_pendientes_crea_nuevos_y_avisa_el_cambio(esc, ana, cliente):
    rid = reservar(cliente, esc, 2, "1000")
    tg = TelegramFalso()
    tick(notificaciones_de(esc), tg)  # la confirmacion ya se envio: no se toca
    mok = mover(cliente, rid, 3, "1400")
    assert cliente.texto.startswith(mensajes.MR_MOD_HECHA) and fila(esc, rid)[1] == local(3, 14)
    p = pendientes(esc, rid)  # nunca dos pendientes del mismo tipo
    assert p == {"cambio": AHORA, "recordatorio_1": local(3, 14) - H24, "recordatorio_2": local(3, 14) - H1}
    assert estados(esc, rid) == sorted([("confirmacion", "enviado"), ("recordatorio_1", "anulado"),
                                        ("recordatorio_2", "anulado"), ("cambio", "pendiente"),
                                        ("recordatorio_1", "pendiente"), ("recordatorio_2", "pendiente")])
    cliente.toca(mok)  # doble toque: "ya estaba modificada" y ningun aviso nuevo (AC-004-19)
    assert cliente.texto.startswith(mensajes.MR_MOD_YA) and tipos(esc, rid).count("cambio") == 1
    tick(notificaciones_de(esc), tg)
    (cambio,) = tg.a(tg_de(esc, ana))[1:]
    assert cambio.startswith("Tu reserva cambió de fecha.") and "Nueva fecha: 07/03/2030 14:00" in cambio


@pytest.mark.ac("AC-005-04")
def test_e2e_modificar_no_toca_un_recordatorio_ya_enviado(esc, ana, cliente):
    esc.sql("UPDATE lavadero SET limite_cambio_horas = 1 WHERE id = :l", l=esc.lav)
    rid = reservar(cliente, esc, 1, "1000")
    tg = TelegramFalso()
    esc.reloj.fijar(local(1, 10) - H24)
    tick(notificaciones_de(esc), tg)  # confirmacion y recordatorio_1
    mover(cliente, rid, 2, "1000")
    assert ("recordatorio_1", "enviado") in estados(esc, rid)
    assert pendientes(esc, rid)["recordatorio_1"] == local(2, 10) - H24


# ================================================================== AC-005-03 / AC-005-04 cancelacion (cliente)
@pytest.mark.ac("AC-005-03")
@pytest.mark.ac("AC-005-04")
@pytest.mark.ac("AC-004-06")
@pytest.mark.ac("AC-004-19")
def test_e2e_cancelar_anula_los_recordatorios_y_avisa_la_cancelacion_aunque_llegue_tarde(esc, ana, cliente):
    rid = reservar(cliente, esc, 2, "1000")
    cliente.toca(f"{MR_CX}{rid}")
    cliente.toca(f"{MR_COK}{rid}")
    assert cliente.texto.startswith(mensajes.MR_CX_HECHA) and estado_de(esc, rid) == "cancelada"
    assert estados(esc, rid) == sorted([("confirmacion", "pendiente"), ("recordatorio_1", "anulado"),
                                        ("recordatorio_2", "anulado"), ("cancelacion", "pendiente")])
    cliente.toca(f"{MR_COK}{rid}")  # doble toque: ningun aviso nuevo
    assert cliente.texto.startswith(mensajes.MR_CX_YA) and tipos(esc, rid).count("cancelacion") == 1
    esc.reloj.avanzar(timedelta(hours=3))  # el job estuvo detenido: la cancelacion sale igual
    tg = TelegramFalso()
    tick(notificaciones_de(esc), tg)
    textos = sorted((t.split("\n")[0] for t in tg.a(tg_de(esc, ana))), key=normalizar_texto)
    assert textos == ["Tu reserva fue cancelada.", "Tu reserva quedó confirmada."]


@pytest.mark.ac("AC-005-03")
@pytest.mark.ac("AC-005-04")
@pytest.mark.ac("AC-008-17")
def test_e2e_cambio_y_cancelacion_del_administrador_llegan_al_cliente(esc, ana, cliente):
    rid = reservar(cliente, esc, 2, "1000")
    admin = bot_c(esc, esc.nuevo_usuario("administrador"))
    admin.toca(f"{teclados.CB_AG_DIA}{local(2, 0).date().isoformat()}:0")
    admin.toca(f"{teclados.CB_AG_VER}{rid}")
    admin.toca(f"{teclados.CB_AG_MOD}{rid}")
    admin.toca(f"{teclados.CB_AG_MFECHA}{local(2, 0).date().isoformat()}")
    admin.toca(f"{teclados.CB_AG_HORA}1200")
    admin.toca(next(b for b in admin.botones if b.startswith(teclados.CB_AG_MOK)))
    assert pendientes(esc, rid)["recordatorio_2"] == local(2, 11)
    admin.toca(f"{teclados.CB_AG_CX}{rid}")
    admin.toca(f"{teclados.CB_AG_COK}{rid}")
    assert pendientes(esc, rid).keys() == {"confirmacion", "cambio", "cancelacion"}  # sin recordatorios pendientes
    tg = TelegramFalso()
    tick(notificaciones_de(esc), tg)
    primeras = sorted((t.split("\n")[0] for t in tg.a(tg_de(esc, ana))), key=normalizar_texto)
    assert primeras == ["Tu reserva cambió de fecha.", "Tu reserva fue cancelada.", "Tu reserva quedó confirmada."]
    assert [c for c, _ in tg.enviados] == [tg_de(esc, ana)] * 3


# ================================================================== AC-005-16 / AC-004-19 el aviso no revierte
@pytest.mark.ac("AC-005-16")
@pytest.mark.ac("AC-004-19")
@pytest.mark.parametrize("accion", ["confirmar", "modificar", "cancelar"])
def test_e2e_si_falla_programar_el_aviso_el_cambio_se_mantiene_y_se_registra(esc, ana, accion, caplog):
    def roto(*_a, **_k):
        raise RuntimeError("TRAZA-SECRETA")

    notif = replace(notificaciones_de(esc), al_confirmar=roto, al_modificar=roto, al_cancelar=roto)
    bot = bot_c(esc, ana, notificaciones=notif)
    caplog.set_level(logging.WARNING)
    rid = reserva(esc, ana, local(2, 10)) if accion != "confirmar" else None
    if accion == "confirmar":
        rid = reservar(bot, esc, 2, "1000")  # la respuesta exitosa la verifica `reservar`
        assert estado_de(esc, rid) == "confirmada"
    elif accion == "modificar":
        mover(bot, rid, 3, "1000")
        assert bot.texto.startswith(mensajes.MR_MOD_HECHA) and fila(esc, rid)[1] == local(3, 10)
    else:
        bot.toca(f"{MR_CX}{rid}")
        bot.toca(f"{MR_COK}{rid}")
        assert bot.texto.startswith(mensajes.MR_CX_HECHA) and estado_de(esc, rid) == "cancelada"
    assert total_avisos(esc) == 0
    assert any("aviso" in r.getMessage() and "RuntimeError" in r.getMessage() for r in caplog.records)
    assert not any("TRAZA-SECRETA" in r.getMessage() or "Ana" in r.getMessage() for r in caplog.records)


# ================================================================== AC-005-07 vigencia al enviar
@pytest.mark.ac("AC-005-07")
@pytest.mark.parametrize("estado", ["en atencion", "finalizada", "cancelada"])
def test_e2e_recordatorio_de_una_reserva_que_ya_no_esta_confirmada_se_anula_sin_enviar(esc, cliente, estado):
    rid = reservar(cliente, esc, 2, "1000")
    tg = TelegramFalso()
    tick(notificaciones_de(esc), tg)
    esc.sql("UPDATE reserva SET estado = :e WHERE id = :r", e=estado, r=rid)  # p. ej. atendida antes de hora
    esc.reloj.fijar(local(2, 10) - H24)
    tick(notificaciones_de(esc), tg)
    assert len(tg.enviados) == 1  # solo la confirmacion
    assert ("recordatorio_1", "anulado") in estados(esc, rid)


@pytest.mark.ac("AC-005-07")
def test_e2e_recordatorio_cuya_cita_ya_paso_se_anula(esc, cliente):
    rid = reservar(cliente, esc, 2, "1000")
    esc.sql("UPDATE recordatorio SET programado_para = :p WHERE reserva_id = :r AND tipo = 'recordatorio_2'",
            p=local(2, 10, 5), r=rid)  # forzado a despues de la cita
    esc.reloj.fijar(local(2, 10, 10))
    tg = TelegramFalso()
    tick(notificaciones_de(esc), tg)
    assert ("recordatorio_2", "anulado") in estados(esc, rid)
    assert not any(t.startswith("Recordatorio") for _, t in tg.enviados)


# ================================================================== AC-005-09 / AC-005-10 bloqueado vs transitorio
@pytest.mark.ac("AC-005-09")
@pytest.mark.ac("AC-005-10")
def test_e2e_bot_bloqueado_queda_fallido_sin_reintentos_y_error_transitorio_reintenta_a_los_60_s(esc, caplog):
    caplog.set_level(logging.INFO)
    cli = {n: nombrar(esc, esc.nuevo_usuario("cliente"), n) for n in ("Ana", "Beto", "Carla")}
    rid = {n: reservar(bot_c(esc, c), esc, 2, h) for (n, c), h in zip(cli.items(), ("1000", "1100", "1200"), strict=True)}
    tid = {n: tg_de(esc, c) for n, c in cli.items()}
    tg = TelegramFalso()
    tg.fallar(tid["Ana"], Forbidden("Forbidden: bot was blocked by the user"))
    tg.fallar(tid["Beto"], TimedOut())
    tick(notificaciones_de(esc), tg)
    conf = {n: next(a for a in avisos(esc, r) if a[0] == "confirmacion") for n, r in rid.items()}
    assert conf["Ana"][1:4:2] == ("fallido", 1)  # bloqueado: fallido al primer intento
    assert conf["Beto"][1:4:2] == ("pendiente", 1) and conf["Beto"][2] == AHORA + timedelta(seconds=60)
    assert conf["Carla"][1] == "enviado" and len(tg.a(tid["Carla"])) == 1  # la cola sigue con las demas
    esc.reloj.avanzar(timedelta(seconds=30))
    tick(notificaciones_de(esc), tg)
    assert tg.a(tid["Beto"]) == []  # todavia no toca el reintento
    esc.reloj.avanzar(timedelta(seconds=30))
    tick(notificaciones_de(esc), tg)
    assert len(tg.a(tid["Beto"])) == 1  # el segundo intento funciona: un solo mensaje
    beto = next(a for a in avisos(esc, rid["Beto"]) if a[0] == "confirmacion")
    assert beto[1:4:2] == ("enviado", 2)
    esc.reloj.avanzar(timedelta(minutes=10))
    tick(notificaciones_de(esc), tg)
    assert tg.a(tid["Ana"]) == [] and len(tg.a(tid["Beto"])) == 1
    assert tg.intentos == 4  # Ana 1 + Beto 2 + Carla 1: ningun reintento a Ana
    for r in caplog.records:  # sin datos personales en el log
        assert "Ana" not in r.getMessage() and str(tid["Ana"]) not in r.getMessage()


@pytest.mark.ac("AC-005-10")
def test_e2e_tres_errores_transitorios_dejan_la_fila_fallida(esc, ana, cliente):
    rid = reservar(cliente, esc, 2, "1000")
    tg = TelegramFalso()
    tg.fallar(tg_de(esc, ana), NetworkError("red caida"), TimedOut(), NetworkError("502 Bad Gateway"))
    for _ in range(3):
        tick(notificaciones_de(esc), tg)
        esc.reloj.avanzar(timedelta(seconds=60))
    conf = next(a for a in avisos(esc, rid) if a[0] == "confirmacion")
    assert conf[1:4:2] == ("fallido", 3)
    tick(notificaciones_de(esc), tg)
    assert tg.enviados == [] and tg.intentos == 3


# ================================================================== AC-005-11 reinicio con filas pendientes
@pytest.mark.ac("AC-005-11")
def test_e2e_tras_un_reinicio_se_anula_el_recordatorio_atrasado_y_se_envian_confirmacion_y_cancelacion(esc, ana, cliente):
    r1 = reservar(cliente, esc, 2, "1000")
    r2 = reservar(cliente, esc, 2, "1500")
    cliente.toca(f"{MR_CX}{r2}")
    cliente.toca(f"{MR_COK}{r2}")
    # el bot estuvo caido: arranca 20 min despues de la hora del recordatorio de 24 h de r1
    esc.reloj.fijar(local(2, 10) - H24 + timedelta(minutes=20))
    nuevo = componer_notificaciones(esc.sf, esc.identidad, esc.configuracion, esc.reservas, esc.reloj)
    tg = TelegramFalso()
    tick(nuevo, tg)
    assert ("recordatorio_1", "anulado") in estados(esc, r1) and ("recordatorio_1", "enviado") not in estados(esc, r1)
    primeras = sorted((t.split("\n")[0] for t in tg.a(tg_de(esc, ana))), key=normalizar_texto)
    assert primeras == ["Tu reserva fue cancelada.", "Tu reserva quedó confirmada.", "Tu reserva quedó confirmada."]


# ================================================================== AC-005-12 ticks simultaneos
@pytest.mark.ac("AC-005-12")
@pytest.mark.concurrency
def test_e2e_dos_ticks_simultaneos_envian_cada_fila_una_sola_vez(esc_c):
    esc = esc_c
    clientes = [esc.nuevo_usuario("cliente") for _ in range(6)]
    for i, c in enumerate(clientes):
        reservar(bot_c(esc, c), esc, 2 + i // 3, f"{10 + i % 3}00")
    tg = TelegramFalso()
    barrera = threading.Barrier(2)

    def correr():
        barrera.wait()
        tick(notificaciones_de(esc), tg)

    hilos = [threading.Thread(target=correr) for _ in range(2)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(30)
    destinos = sorted(c for c, _ in tg.enviados)
    assert destinos == sorted(tg_de(esc, c) for c in clientes)  # 6 confirmaciones, ninguna duplicada


# ================================================================== AC-005-13 aislamiento entre lavaderos
@pytest.mark.ac("AC-005-13")
def test_e2e_cada_aviso_se_compone_con_su_lavadero_y_una_fila_con_reserva_ajena_se_anula(esc, ana, cliente):
    lav_b = esc.otro_lavadero()
    esc.sql("UPDATE lavadero SET nombre = 'Lavadero Norte' WHERE id = :l", l=lav_b)
    cli_b = esc.nuevo_usuario("cliente", lav=lav_b)
    rb = reserva(esc, cli_b, local(2, 9), lav=lav_b)
    ra = reservar(cliente, esc, 2, "1000")
    with esc.engine.begin() as cx:  # fila del lavadero A que apunta a una reserva de B (la FK impide una inexistente)
        cx.execute(text("INSERT INTO recordatorio (lavadero_id, reserva_id, tipo, programado_para) "
                        "VALUES (:l, :r, 'cambio', :p)"), {"l": esc.lav, "r": rb, "p": AHORA})
    admin_b = esc.nuevo_usuario("administrador", lav=lav_b)
    assert notificaciones_de(esc).al_confirmar(cli_b, rb).creados  # aviso del propio lavadero B
    tg = TelegramFalso()
    tick(notificaciones_de(esc), tg)
    (texto_a,) = tg.a(tg_de(esc, ana))
    (texto_b,) = tg.a(tg_de(esc, cli_b))
    assert "Lavadero: Lavadero Central" in texto_a and "Lavadero: Lavadero Norte" in texto_b
    assert tg_de(esc, admin_b) not in [c for c, _ in tg.enviados]
    ajenas = esc.escalar("SELECT count(*) FROM recordatorio WHERE lavadero_id = :l AND tipo = 'cambio' "
                         "AND estado = 'anulado'", l=esc.lav)
    assert ajenas == 1 and ("confirmacion", "enviado") in estados(esc, ra)


# ================================================================== AC-005-14 zona horaria vigente
@pytest.mark.ac("AC-005-14")
def test_e2e_el_aviso_usa_la_zona_horaria_del_lavadero_al_enviar(esc, ana, cliente):
    reservar(cliente, esc, 2, "1000")  # 10:00 Bogota = 15:00 UTC
    esc.sql("UPDATE lavadero SET zona_horaria = 'America/Mexico_City' WHERE id = :l", l=esc.lav)
    tg = TelegramFalso()
    tick(notificaciones_de(esc), tg)
    (texto,) = tg.a(tg_de(esc, ana))
    assert "Fecha: 06/03/2030 09:00" in texto  # 15:00 UTC en Ciudad de Mexico (UTC-6)


# ================================================================== AC-005-15 el job del bot
@pytest.mark.ac("AC-005-15")
def test_e2e_el_job_arrancado_por_el_bot_sigue_tras_un_error_y_entrega_los_avisos(esc, ana, cliente):
    assert INTERVALO_SEGUNDOS == 30
    reservar(cliente, esc, 2, "1000")
    real = notificaciones_de(esc)
    llamadas = {"n": 0}

    def reclamar(limite=20):
        llamadas["n"] += 1
        if llamadas["n"] == 1:
            raise RuntimeError("fallo inesperado en el primer tick")
        return real.reclamar_pendientes(limite)

    notif = replace(real, reclamar_pendientes=reclamar)
    tg = TelegramFalso()
    app = SimpleNamespace(bot=tg, bot_data={})

    async def principal() -> None:
        iniciar_avisos(app, notif, intervalo=0.05, primera_espera=0)
        for _ in range(200):
            if tg.enviados:
                break
            await asyncio.sleep(0.02)
        await detener_avisos(app)

    asyncio.run(principal())
    assert llamadas["n"] >= 2 and len(tg.a(tg_de(esc, ana))) == 1
    assert app.bot_data == {}  # la tarea se cancelo al detener


# ================================================================== AC-005-17 tipos y estados validos
@pytest.mark.ac("AC-005-17")
def test_e2e_las_filas_creadas_tienen_tipos_y_estados_validos_y_lavadero(esc, ana, cliente):
    r1 = reservar(cliente, esc, 2, "1000")
    mover(cliente, r1, 3, "1000")
    r2 = reservar(cliente, esc, 2, "1100")
    cliente.toca(f"{MR_CX}{r2}")
    cliente.toca(f"{MR_COK}{r2}")
    tg = TelegramFalso()
    tg.fallar(tg_de(esc, ana), Forbidden("blocked"))
    tick(notificaciones_de(esc), tg)
    with esc.engine.connect() as cx:
        filas = cx.execute(text("SELECT tipo, estado, lavadero_id FROM recordatorio WHERE reserva_id IN (:a, :b)"),
                           {"a": r1, "b": r2}).all()
    assert {t for t, _, _ in filas} == {"confirmacion", "recordatorio_1", "recordatorio_2", "cambio", "cancelacion"}
    assert {e for _, e, _ in filas} <= {"pendiente", "enviado", "fallido", "anulado"}
    assert {e for _, e, _ in filas} >= {"pendiente", "fallido", "anulado", "enviado"}
    assert {lav for *_, lav in filas} == {esc.lav}


# ================================================================== pruebas anadidas por la verificacion por mutacion
@pytest.mark.ac("AC-005-08")
@pytest.mark.ac("AC-005-09")
def test_e2e_si_falla_registrar_el_resultado_de_un_aviso_el_tick_sigue_con_los_demas(esc):
    """Mutante N03 (bucle.py: `continue` -> `raise`): un fallo al registrar un resultado no corta el lote."""
    c1, c2 = (nombrar(esc, esc.nuevo_usuario("cliente"), n) for n in ("Ana", "Beto"))
    r1, r2 = reservar(bot_c(esc, c1), esc, 2, "1000"), reservar(bot_c(esc, c2), esc, 2, "1100")
    real = notificaciones_de(esc)
    llamadas = {"n": 0}

    def registrar(aviso, resultado):
        llamadas["n"] += 1
        if llamadas["n"] == 1:
            raise RuntimeError("base caida un instante")
        return real.registrar_resultado(aviso, resultado)

    tg = TelegramFalso()
    tick(replace(real, registrar_resultado=registrar), tg)
    assert sorted(c for c, _ in tg.enviados) == sorted([tg_de(esc, c1), tg_de(esc, c2)])
    conf = sorted(next(a for a in avisos(esc, r) if a[0] == "confirmacion")[1] for r in (r1, r2))
    assert conf == ["enviado", "pendiente"]  # el no registrado queda arrendado y se reintentara (al menos una vez)


@pytest.mark.ac("AC-005-10")
def test_e2e_si_no_se_puede_leer_la_reserva_tres_veces_la_fila_queda_fallida(esc, cliente):
    """Mutante N06 (`intentos + 1 >= MAX_INTENTOS` -> `>`): la lectura de la reserva que falla cuenta como intento."""
    rid = reservar(cliente, esc, 2, "1000")

    def roto(*_a, **_k):
        raise RuntimeError("lectura de la reserva caida")

    rota = componer_notificaciones(esc.sf, esc.identidad, esc.configuracion,
                                   replace(esc.reservas, obtener_para_aviso=roto), esc.reloj)
    tg = TelegramFalso()
    for _ in range(3):
        tick(rota, tg)
        esc.reloj.avanzar(timedelta(seconds=60))
    conf = next(a for a in avisos(esc, rid) if a[0] == "confirmacion")
    assert conf[1:4:2] == ("fallido", 3) and tg.enviados == []


class _TelegramQueModificaAlEnviar(TelegramFalso):
    """Mientras se envia el primer recordatorio, la clienta mueve la reserva (y se anulan sus pendientes); el envio
    en curso termina con un error transitorio."""

    def __init__(self, al_enviar) -> None:
        super().__init__()
        self.al_enviar = al_enviar

    async def send_message(self, chat_id: int, text: str, **k) -> None:
        if TextoVisible(text).startswith("Recordatorio") and self.al_enviar is not None:
            accion, self.al_enviar = self.al_enviar, None
            accion()
            raise TimedOut()
        await super().send_message(chat_id, text, **k)


@pytest.mark.ac("AC-005-04")
@pytest.mark.ac("AC-005-07")
def test_e2e_un_recordatorio_anulado_mientras_se_enviaba_no_revive_tras_un_error_transitorio(esc, ana, cliente):
    """Mutante N07 (`solo_si_pendiente=True` -> `False`): el resultado del envio no pisa una fila ya `anulado`."""
    from src.modules.reservas.application import ModificarReservaCmd

    rid = reservar(cliente, esc, 2, "1000")
    tick(notificaciones_de(esc), TelegramFalso())  # confirmacion
    esc.reloj.fijar(local(2, 10) - H24)

    def mover_ahora() -> None:
        esc.reservas.confirmar_modificacion(ModificarReservaCmd(rid, local(3, 10)), ana)
        notificaciones_de(esc).al_modificar(ana, rid)

    tg = _TelegramQueModificaAlEnviar(mover_ahora)
    tick(notificaciones_de(esc), tg)
    assert fila(esc, rid)[1] == local(3, 10)
    p = pendientes(esc, rid)  # falla si quedan dos `recordatorio_1` pendientes
    assert p["recordatorio_1"] == local(3, 10) - H24
    viejo = [a for a in avisos(esc, rid) if a[0] == "recordatorio_1" and a[2] != local(3, 10) - H24]
    assert [(a[1], a[3]) for a in viejo] == [("anulado", 1)]  # el arrendado en vuelo sigue anulado


@pytest.mark.ac("AC-005-12")
def test_e2e_cada_tick_reclama_un_lote_de_20_y_el_resto_sale_en_el_siguiente(esc):
    """Mutante N17 (LOTE 20 -> 19): DEC-083 fija lotes de 20 filas por tick."""
    esc.sql("UPDATE lavadero SET puestos = 25 WHERE id = :l", l=esc.lav)
    notif = notificaciones_de(esc)
    for _ in range(21):
        c = esc.nuevo_usuario("cliente")
        notif.al_confirmar(c, esc.confirmar(local(2, 10), ctx=c).reserva.id)
    tg = TelegramFalso()
    tick(notif, tg)
    assert len(tg.enviados) == 20
    tick(notif, tg)
    assert len(tg.enviados) == 21
