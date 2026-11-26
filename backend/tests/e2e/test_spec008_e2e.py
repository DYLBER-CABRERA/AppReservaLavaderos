"""E2E SPEC-008 (Gestion de reservas por el negocio): el administrador modifica y cancela desde la agenda.

Handlers REALES `ag:*` (agenda con `configuracion`, `reloj` y `notificaciones`, como en `app.py`) + casos de uso
reales `*_negocio` (politica de administrador) + `NotificacionesApi` real + PostgreSQL real. Cada prueba verifica
el estado persistido (reserva, `historial_estado` y la outbox `recordatorio`), no solo el texto del bot. Arnes:
`tests/lote_c_helpers.BotC` (todos los handlers de `app.py` en su orden; comprobaciones transversales sin UUID,
callback_data <= 64 bytes, mensajes <= 4096 y sin mojibake en CADA mensaje).

Escenario: reloj falso lunes 2030-03-04 08:00 Bogota; horario 08:00-18:00 todos los dias; 1 puesto; servicio
"Lavado" de 60 min, tipo "Auto", tarifa 50 000. Las reservas se insertan por SQL salvo que se indique.
"""
from __future__ import annotations

import threading
from dataclasses import replace
from datetime import timedelta

import pytest
from sqlalchemy import create_engine

from src.interfaces.telegram import errores, mensajes, teclados
from src.modules.reservas.domain.errores import ErrorGuardado
from src.modules.reservas.infrastructure.sql import ReservaSql
from tests.lote_a_helpers import foto_reservas, membresia_de, reserva, tg_de
from tests.lote_b_helpers import con_fallas, estado_de, fila, historial, n_historial, nombrar, total_historial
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

DIA, VER = teclados.CB_AG_DIA, teclados.CB_AG_VER
MOD, MD, MDP = teclados.CB_AG_MOD, teclados.CB_AG_MFECHA, teclados.CB_AG_MFECHA_PAG
H, HP, ALT, MOK = teclados.CB_AG_HORA, teclados.CB_AG_HORA_PAG, teclados.CB_AG_ALT, teclados.CB_AG_MOK
CX, COK, CANCELAR = teclados.CB_AG_CX, teclados.CB_AG_COK, teclados.CB_CANCELAR
INEXISTENTE = "00000000-0000-4000-8000-000000000001"


# ------------------------------------------------------------------ fixtures y ayudas
def _preparar(e: Escenario) -> Escenario:
    e.sql("UPDATE servicio SET nombre = 'Lavado' WHERE id = :s", s=e.servicio)
    e.sql("UPDATE tipo_vehiculo SET nombre = 'Auto' WHERE id = :t", t=e.tipo)
    e.sql("UPDATE lavadero SET nombre = 'Lavadero Central' WHERE id = :l", l=e.lav)
    return e


@pytest.fixture
def esc(engine):
    e = _preparar(crear_escenario(engine, puestos=1))
    yield e
    e.limpiar()


@pytest.fixture
def esc_c(pg_url):
    """Pool amplio para los hilos de concurrencia."""
    eng = create_engine(pg_url, pool_size=40, max_overflow=0, connect_args={"connect_timeout": 2})
    e = _preparar(crear_escenario(eng, puestos=1))
    yield e
    e.limpiar()
    eng.dispose()


@pytest.fixture
def adm(esc):
    return nombrar(esc, esc.nuevo_usuario("administrador"), "Admin")


@pytest.fixture
def admin(esc, adm):
    return bot_c(esc, adm)


@pytest.fixture
def ana(esc):
    return nombrar(esc, esc.nuevo_usuario("cliente"), "Ana Pérez")


def dia(n: int) -> str:
    return local(n, 0).date().isoformat()


def detalle(bot: BotC, rid, n: int, listada: bool = True) -> None:
    """Agenda del dia `n` -> detalle de la reserva (la agenda solo lista confirmadas y en atencion; una finalizada
    se abre con el boton de un mensaje anterior)."""
    bot.toca(f"{DIA}{dia(n)}:0")
    assert (f"{VER}{rid}" in bot.botones) == listada, "la reserva no aparece en la agenda"
    bot.toca(f"{VER}{rid}")


def elegir_hora(bot: BotC, hhmm: str) -> None:
    """Toca una hora OFRECIDA (12 por pagina; si no esta en la primera pasa a la segunda)."""
    if f"{H}{hhmm}" not in bot.botones and f"{HP}1" in bot.botones:
        bot.toca(f"{HP}1")
    assert f"{H}{hhmm}" in bot.botones, f"la hora {hhmm} no se ofrece: {bot.botones}"
    bot.toca(f"{H}{hhmm}")


def hasta_horas(bot: BotC, rid, n_origen: int, n_destino: int) -> None:
    detalle(bot, rid, n_origen)
    bot.toca(f"{MOD}{rid}")
    pagina = n_destino // 7
    if pagina:
        bot.toca(f"{MDP}{pagina}")
    assert f"{MD}{dia(n_destino)}" in bot.botones, f"el dia {n_destino} no se ofrece"
    bot.toca(f"{MD}{dia(n_destino)}")


def hasta_resumen(bot: BotC, rid, n_origen: int, n_destino: int, hhmm: str) -> None:
    hasta_horas(bot, rid, n_origen, n_destino)
    elegir_hora(bot, hhmm)


def boton_mok(bot: BotC, rid) -> str:
    return next(b for b in bot.botones if b.startswith(f"{MOK}{rid}:"))


def horas_en(bot: BotC) -> list[str]:
    return [b.removeprefix(H) for b in bot.botones if b.startswith(H)]


def snap(esc: Escenario) -> tuple:
    return foto_reservas(esc), total_historial(esc), total_avisos(esc)


def sin_cambios(esc: Escenario, antes: tuple) -> None:
    assert snap(esc) == antes, "la reserva, su historial o sus avisos cambiaron"


class Espia:
    """Cuenta las llamadas a un caso de uso real."""

    def __init__(self, real) -> None:
        self.real, self.llamadas = real, 0

    def __call__(self, *a, **k):
        self.llamadas += 1
        return self.real(*a, **k)


def _historial_roto(monkeypatch) -> None:
    """El UPDATE ya corrio dentro de la transaccion y la fila de historial falla: debe haber rollback completo."""
    original = ReservaSql.registrar_historial

    def roto(self, *a, **k):
        original(self, *a, **k)
        raise ErrorGuardado("fallo simulado")

    monkeypatch.setattr(ReservaSql, "registrar_historial", roto)


# ================================================================== AC-008-01 cancelar (incluso a menos de 2 h)
@pytest.mark.ac("AC-008-01")
@pytest.mark.ac("AC-008-14")
@pytest.mark.ac("AC-008-15")
@pytest.mark.ac("AC-008-17")
def test_e2e_admin_cancela_a_1_h_de_la_cita_con_resumen_del_cliente_libera_el_cupo_registra_al_admin_y_avisa(esc, adm, admin, ana):
    rid = reserva(esc, ana, local(0, 9))  # cita a 1 h: el cliente ya no podria cancelarla
    beto = nombrar(esc, esc.nuevo_usuario("cliente"), "Beto")
    r_beto = reserva(esc, beto, local(0, 11))
    detalle(admin, rid, 0)
    assert "Cliente: Ana Pérez" in admin.texto  # AC-008-15: el administrador ve y gestiona la de cualquier cliente
    assert f"{MOD}{rid}" in admin.botones and f"{CX}{rid}" in admin.botones
    antes = snap(esc)
    admin.toca(f"{CX}{rid}")
    assert admin.texto.startswith("Vas a cancelar la reserva de Ana Pérez:")  # AC-008-14: resumen con el nombre
    assert "Fecha: 04/03/2030 09:00" in admin.texto and f"{COK}{rid}" in admin.botones and CANCELAR in admin.botones
    sin_cambios(esc, antes)  # nada cambia hasta confirmar
    admin.toca(f"{COK}{rid}")
    assert admin.texto.startswith(mensajes.AG_CX_HECHA)
    assert estado_de(esc, rid) == "cancelada"
    assert historial(esc, rid) == [("confirmada", "cancelada", membresia_de(esc, adm), AHORA)]
    # el cupo de las 09:00 queda libre: la reserva de Beto se puede mover ahi (1 puesto)
    hasta_horas(admin, r_beto, 0, 0)
    assert "0900" in horas_en(admin)
    elegir_hora(admin, "0900")
    admin.toca(boton_mok(admin, r_beto))
    assert fila(esc, r_beto)[1] == local(0, 9)
    # AC-008-17: se pidio el aviso de cancelacion al cliente y el job lo entrega solo a Ana
    assert tipos(esc, rid) == ["cancelacion"]
    tg = TelegramFalso()
    tick(notificaciones_de(esc), tg)
    textos = tg.a(tg_de(esc, ana))
    assert len(textos) == 1 and textos[0].startswith("Tu reserva fue cancelada.")
    assert "Lavadero Central" in textos[0] and "04/03/2030 09:00" in textos[0]
    assert tg.a(tg_de(esc, adm)) == []  # el administrador no recibe avisos (DEC-077)


# ================================================================== AC-008-02 modificar
@pytest.mark.ac("AC-008-02")
@pytest.mark.ac("AC-008-14")
@pytest.mark.ac("AC-008-17")
def test_e2e_admin_modifica_con_resumen_antes_despues_conserva_los_datos_registra_responsable_y_avisa_el_cambio(esc, adm, admin, ana):
    rid = reserva(esc, ana, local(1, 10), obs="Sin cera")
    antes_fila = fila(esc, rid)
    hasta_resumen(admin, rid, 1, 2, "1400")
    t = admin.texto
    assert t.startswith("Vas a mover la reserva de Ana Pérez:")
    assert "Antes: 05/03/2030 10:00" in t and "Después: 06/03/2030 14:00" in t and "Servicio: Lavado" in t
    assert fila(esc, rid) == antes_fila and n_historial(esc, rid) == 0 and total_avisos(esc) == 0
    admin.toca(boton_mok(admin, rid))
    assert admin.texto.startswith(mensajes.AG_MOD_HECHA) and "Inicio: 06/03/2030 14:00" in admin.texto
    estado, inicio, fin, franjas, dur, precio, srv, tip, mem, lav = fila(esc, rid)
    assert (inicio, fin) == (local(2, 14), local(2, 15))
    assert (estado, franjas, dur, precio, srv, tip, mem, lav) == ("confirmada", *antes_fila[3:])
    assert historial(esc, rid) == [("confirmada", "confirmada", membresia_de(esc, adm), AHORA)]
    # AC-008-17: aviso `cambio` y recordatorios con el NUEVO inicio
    p = pendientes(esc, rid)
    assert set(p) == {"cambio", "recordatorio_1", "recordatorio_2"}
    assert p["recordatorio_1"] == local(2, 14) - timedelta(hours=24)
    assert p["recordatorio_2"] == local(2, 14) - timedelta(hours=1)
    tg = TelegramFalso()
    tick(notificaciones_de(esc), tg)
    (texto,) = tg.a(tg_de(esc, ana))
    assert texto.startswith("Tu reserva cambió de fecha.") and "Nueva fecha: 06/03/2030 14:00" in texto


# ================================================================== AC-008-07 sin limite de 2 h ni de 30 dias
@pytest.mark.ac("AC-008-07")
def test_e2e_admin_mueve_una_cita_vencida_sin_atender_a_menos_de_2_h_y_luego_a_mas_de_30_dias(esc, admin, ana):
    rid = reserva(esc, ana, local(0, 7))  # confirmada y vencida (07:00 < 08:00)
    detalle(admin, rid, 0)
    assert f"{MOD}{rid}" in admin.botones and f"{CX}{rid}" in admin.botones
    admin.toca(f"{MOD}{rid}")
    assert admin.botones[0] == f"{MD}{dia(0)}"  # las fechas empiezan hoy (sin la ventana de 2 h)
    admin.toca(f"{MD}{dia(0)}")
    assert horas_en(admin)[0] == "0830"  # la primera hora futura, a 30 min de ahora
    elegir_hora(admin, "0830")
    admin.toca(boton_mok(admin, rid))
    assert admin.texto.startswith(mensajes.AG_MOD_HECHA) and fila(esc, rid)[1] == local(0, 8, 30)
    # a mas de 30 dias: la pagina 6 de fechas ofrece el dia 45
    hasta_resumen(admin, rid, 0, 45, "1000")
    admin.toca(boton_mok(admin, rid))
    assert admin.texto.startswith(mensajes.AG_MOD_HECHA) and fila(esc, rid)[1] == local(45, 10)
    assert n_historial(esc, rid) == 2


@pytest.mark.ac("AC-008-07")
@pytest.mark.ac("AC-008-01")
def test_e2e_admin_cancela_una_cita_vencida_sin_atender(esc, admin, ana):
    rid = reserva(esc, ana, local(0, 7))
    detalle(admin, rid, 0)
    admin.toca(f"{CX}{rid}")
    admin.toca(f"{COK}{rid}")
    assert admin.texto.startswith(mensajes.AG_CX_HECHA) and estado_de(esc, rid) == "cancelada"


# ================================================================== AC-008-06 nueva fecha pasada o igual a ahora
@pytest.mark.ac("AC-008-06")
@pytest.mark.parametrize("hhmm", ["0800", "0730"])
def test_e2e_nueva_fecha_igual_a_ahora_o_pasada_se_rechaza_y_la_reserva_no_cambia(esc, admin, ana, hhmm):
    rid = reserva(esc, ana, local(1, 10))
    hasta_horas(admin, rid, 1, 0)
    assert "0800" not in horas_en(admin)  # ahora mismo no se ofrece
    antes = snap(esc)
    admin.toca(f"{H}{hhmm}")  # boton forjado
    assert mensajes.RV_EN_EL_PASADO in admin.textos
    assert f"{MD}{dia(0)}" in admin.botones  # vuelve a elegir fecha
    sin_cambios(esc, antes)


@pytest.mark.ac("AC-008-06")
def test_e2e_nueva_fecha_un_segundo_despues_de_ahora_se_acepta(esc, admin, ana):
    esc.reloj.fijar(AHORA - timedelta(seconds=1))  # 07:59:59: las 08:00 quedan 1 s en el futuro
    rid = reserva(esc, ana, local(1, 10))
    hasta_resumen(admin, rid, 1, 0, "0800")
    admin.toca(boton_mok(admin, rid))
    assert admin.texto.startswith(mensajes.AG_MOD_HECHA) and fila(esc, rid)[1] == local(0, 8)


# ================================================================== AC-008-04 sin cupo: hasta 5 alternativas
@pytest.mark.ac("AC-008-04")
def test_e2e_sin_cupo_al_elegir_hora_ofrece_5_alternativas_del_mismo_dia_y_conserva_la_original(esc, admin, ana):
    rid = reserva(esc, ana, local(1, 10))
    hasta_horas(admin, rid, 1, 2)
    assert "1200" in horas_en(admin)
    beto = esc.nuevo_usuario("cliente")
    esc.confirmar(local(2, 12), ctx=beto)  # otro cliente ocupa las 12:00 mientras el administrador mira
    antes = snap(esc)
    admin.toca(f"{H}1200")
    assert admin.texto == mensajes.RV_SIN_CUPO_ALTERNATIVAS
    alts = [b for b in admin.botones if b.startswith(ALT)]
    etiquetas = [e for e, b in zip(admin.etiquetas, admin.botones, strict=True) if b.startswith(ALT)]
    assert len(alts) == 5 and alts == [f"{ALT}{i}" for i in range(5)]
    assert {"11:00", "13:00"} <= set(etiquetas)  # las mas cercanas a las 12:00
    assert not {"11:30", "12:00", "12:30"} & set(etiquetas)  # solapan con la de Beto (1 puesto)
    assert f"{HP}0" in admin.botones and CANCELAR in admin.botones  # "Elegir otra hora"
    sin_cambios(esc, antes)  # la original intacta y sin historial
    admin.toca(f"{ALT}{etiquetas.index('13:00')}")
    assert "Después: 06/03/2030 13:00" in admin.texto
    admin.toca(boton_mok(admin, rid))
    assert fila(esc, rid)[1] == local(2, 13)


@pytest.mark.ac("AC-008-04")
@pytest.mark.ac("AC-008-16")
def test_e2e_sin_cupo_al_confirmar_mantiene_la_original_sin_historial(esc, admin, ana):
    rid = reserva(esc, ana, local(1, 10))
    hasta_resumen(admin, rid, 1, 2, "1500")
    esc.confirmar(local(2, 15), ctx=esc.nuevo_usuario("cliente"))
    antes = snap(esc)
    admin.toca(boton_mok(admin, rid))
    assert admin.texto == mensajes.RV_SIN_CUPO_ALTERNATIVAS
    assert 1 <= len([b for b in admin.botones if b.startswith(ALT)]) <= 5
    sin_cambios(esc, antes)
    assert fila(esc, rid)[1] == local(1, 10)


# ================================================================== AC-008-08 la propia reserva no cuenta
@pytest.mark.ac("AC-008-08")
def test_e2e_la_propia_reserva_no_ocupa_cupo_al_moverla_media_hora(esc, admin, ana):
    rid = reserva(esc, ana, local(1, 10))  # 10:00-11:00, 1 puesto
    hasta_horas(admin, rid, 1, 1)
    assert "1030" in horas_en(admin) and "1000" in horas_en(admin)
    elegir_hora(admin, "1030")
    admin.toca(boton_mok(admin, rid))
    assert fila(esc, rid)[1:3] == (local(1, 10, 30), local(1, 11, 30))


@pytest.mark.ac("AC-008-08")
def test_e2e_con_un_tercero_en_11_00_la_media_hora_se_rechaza(esc, admin, ana):
    rid = reserva(esc, ana, local(1, 10))
    reserva(esc, esc.nuevo_usuario("cliente"), local(1, 11), dur=30)  # tercero 11:00-11:30
    hasta_horas(admin, rid, 1, 1)
    assert "1030" not in horas_en(admin)
    antes = snap(esc)
    admin.toca(f"{H}1030")  # forjado
    assert admin.texto in (mensajes.RV_SIN_CUPO_ALTERNATIVAS, mensajes.RV_SIN_CUPO_SIN_ALTERNATIVAS)
    sin_cambios(esc, antes)


# ================================================================== AC-008-09 alineacion, cierre y dia sin atencion
@pytest.mark.ac("AC-008-09")
@pytest.mark.parametrize(("hhmm", "msg"), [("1015", mensajes.RV_NO_ALINEADO), ("1730", mensajes.RV_FUERA_DE_HORARIO),
                                          ("1800", mensajes.RV_FUERA_DE_HORARIO), ("0700", mensajes.RV_FUERA_DE_HORARIO)])
def test_e2e_hora_no_alineada_o_que_pasa_el_cierre_se_rechaza_y_conserva_la_original(esc, admin, ana, hhmm, msg):
    rid = reserva(esc, ana, local(1, 10))
    hasta_horas(admin, rid, 1, 2)
    assert "1700" in horas_en(admin) or f"{HP}1" in admin.botones
    antes = snap(esc)
    admin.toca(f"{H}{hhmm}")  # boton forjado
    assert msg in admin.textos
    assert any(b.startswith(H) for b in admin.botones)  # vuelve a las horas del mismo dia
    sin_cambios(esc, antes)


@pytest.mark.ac("AC-008-09")
def test_e2e_la_ultima_hora_que_termina_al_cierre_se_acepta(esc, admin, ana):
    rid = reserva(esc, ana, local(1, 10))
    hasta_horas(admin, rid, 1, 2)
    admin.toca(f"{HP}1")
    assert horas_en(admin)[-1] == "1700"  # 17:00-18:00 termina justo al cierre; 17:30 no se ofrece
    elegir_hora(admin, "1700")
    admin.toca(boton_mok(admin, rid))
    assert fila(esc, rid)[1:3] == (local(2, 17), local(2, 18))


@pytest.mark.ac("AC-008-09")
def test_e2e_un_dia_sin_atencion_no_se_ofrece_y_forjado_no_tiene_horas(esc, admin, ana):
    jueves = local(3, 0).weekday()
    esc.sql("DELETE FROM horario_atencion WHERE lavadero_id = :l AND dia_semana = :d", l=esc.lav, d=jueves)
    rid = reserva(esc, ana, local(1, 10))
    detalle(admin, rid, 1)
    admin.toca(f"{MOD}{rid}")
    assert f"{MD}{dia(3)}" not in admin.botones and f"{MD}{dia(2)}" in admin.botones and f"{MD}{dia(4)}" in admin.botones
    antes = snap(esc)
    admin.toca(f"{MD}{dia(3)}")  # forjado
    assert mensajes.rv_sin_franjas(local(3, 0).date()) in admin.textos
    assert not any(b.startswith(H) for b in admin.botones)
    sin_cambios(esc, antes)


# ================================================================== AC-008-03 / AC-008-05 / AC-008-18 estados
@pytest.mark.ac("AC-008-18")
@pytest.mark.ac("AC-008-03")
@pytest.mark.ac("AC-008-05")
@pytest.mark.parametrize("estado", ["confirmada", "en atencion", "finalizada"])
def test_e2e_los_botones_de_gestion_solo_aparecen_en_confirmada_y_miden_lo_que_dice_la_spec(esc, admin, ana, estado):
    rid = reserva(esc, ana, local(0, 9), estado=estado)
    detalle(admin, rid, 0, listada=estado != "finalizada")
    assert "Cliente: Ana Pérez" in admin.texto
    gestion = {f"{MOD}{rid}", f"{CX}{rid}"}
    if estado == "confirmada":
        assert gestion <= set(admin.botones)
        assert (len(f"{MOD}{rid}".encode()), len(f"{CX}{rid}".encode()), len(f"{COK}{rid}".encode())) == (43, 42, 43)
        admin.toca(f"{CX}{rid}")
        assert f"{COK}{rid}" in admin.botones
    else:
        assert not gestion & set(admin.botones)
    assert str(rid) not in admin.texto


@pytest.mark.ac("AC-008-03")
@pytest.mark.ac("AC-008-05")
@pytest.mark.parametrize("estado", ["en atencion", "finalizada"])
def test_e2e_en_atencion_o_finalizada_con_callbacks_forjados_no_se_modifica_ni_cancela(esc, admin, ana, estado):
    rid = reserva(esc, ana, local(0, 9), estado=estado)
    admin.toca(f"{DIA}{dia(0)}:0")
    antes = snap(esc)
    admin.toca(f"{MOD}{rid}")
    assert mensajes.RESERVA_NO_MODIFICABLE in admin.textos and not any(b.startswith(MD) for b in admin.botones)
    admin.toca(f"{CX}{rid}")
    assert admin.texto == mensajes.RESERVA_NO_MODIFICABLE and f"{COK}{rid}" not in admin.botones
    admin.toca(f"{COK}{rid}")
    assert admin.texto == mensajes.RESERVA_NO_MODIFICABLE
    sin_cambios(esc, antes)


@pytest.mark.ac("AC-008-03")
def test_e2e_si_pasa_a_en_atencion_mientras_el_admin_confirma_el_cambio_se_impide(esc, admin, ana):
    rid = reserva(esc, ana, local(0, 9))
    hasta_resumen(admin, rid, 0, 1, "1000")
    mok = boton_mok(admin, rid)
    empleado = bot_c(esc, esc.nuevo_usuario("empleado"))
    empleado.toca(f"{DIA}{dia(0)}:0")
    empleado.toca(f"{VER}{rid}")
    empleado.toca(f"{teclados.CB_AG_INI}{rid}")  # el empleado inicia la atencion
    assert estado_de(esc, rid) == "en atencion"
    antes = snap(esc)
    admin.toca(mok)
    assert mensajes.RESERVA_NO_MODIFICABLE in admin.textos and "Estado: En atención" in admin.texto
    sin_cambios(esc, antes)
    assert fila(esc, rid)[1] == local(0, 9)


@pytest.mark.ac("AC-008-05")
@pytest.mark.ac("AC-008-12")
def test_e2e_cancelada_responde_ya_estaba_cancelada_al_cancelar_y_no_se_modifica(esc, admin, ana):
    rid = reserva(esc, ana, local(1, 9), estado="cancelada")
    admin.toca(f"{DIA}{dia(1)}:0")
    antes = snap(esc)
    admin.toca(f"{COK}{rid}")
    assert admin.texto.startswith(mensajes.AG_CX_YA)
    admin.toca(f"{MOD}{rid}")
    assert mensajes.RESERVA_NO_ACTIVA in admin.textos
    admin.toca(f"{CX}{rid}")
    assert admin.texto == mensajes.RESERVA_NO_MODIFICABLE
    sin_cambios(esc, antes)  # sin historial ni aviso de cancelacion extra


# ================================================================== AC-008-12 doble toque
@pytest.mark.ac("AC-008-12")
@pytest.mark.ac("AC-008-17")
def test_e2e_doble_toque_en_cancelar_responde_ya_estaba_cancelada_sin_historial_ni_aviso_extra(esc, admin, ana):
    rid = reserva(esc, ana, local(1, 9))
    detalle(admin, rid, 1)
    admin.toca(f"{CX}{rid}")
    admin.toca(f"{COK}{rid}")
    assert admin.texto.startswith(mensajes.AG_CX_HECHA)
    antes = snap(esc)
    admin.toca(f"{COK}{rid}")
    assert admin.texto.startswith(mensajes.AG_CX_YA)
    sin_cambios(esc, antes)
    assert n_historial(esc, rid) == 1 and tipos(esc, rid) == ["cancelacion"]


@pytest.mark.ac("AC-008-12")
@pytest.mark.ac("AC-008-17")
def test_e2e_doble_toque_en_confirmar_modificacion_responde_ya_estaba_modificada_sin_historial_ni_aviso_extra(esc, admin, ana):
    rid = reserva(esc, ana, local(1, 9))
    hasta_resumen(admin, rid, 1, 2, "1000")
    mok = boton_mok(admin, rid)
    admin.toca(mok)
    assert admin.texto.startswith(mensajes.AG_MOD_HECHA)
    antes = snap(esc)
    admin.toca(mok)
    assert admin.texto.startswith(mensajes.AG_MOD_YA)
    sin_cambios(esc, antes)
    assert n_historial(esc, rid) == 1 and tipos(esc, rid).count("cambio") == 1


# ================================================================== token de hora obsoleto (BUG-004-01 en SPEC-008)
@pytest.mark.ac("AC-008-14")
def test_e2e_un_resumen_viejo_responde_sin_llamar_al_backend_y_no_mueve_a_otra_hora(esc, adm, ana):
    espia = Espia(esc.reservas.confirmar_modificacion_negocio)
    admin = bot_c(esc, adm, reservas=con_fallas(esc, confirmar_modificacion_negocio=espia))
    rid = reserva(esc, ana, local(1, 9))
    hasta_resumen(admin, rid, 1, 2, "1000")
    viejo = boton_mok(admin, rid)
    admin.toca(f"{H}1100")  # el administrador toca otra hora en el mensaje anterior
    nuevo = boton_mok(admin, rid)
    assert viejo != nuevo and "Después: 06/03/2030 11:00" in admin.texto
    antes = snap(esc)
    admin.toca(viejo)
    assert not admin.respondio and admin.aviso.args[0] == mensajes.AG_NO_VIGENTE and admin.aviso.kwargs["show_alert"]
    assert espia.llamadas == 0
    sin_cambios(esc, antes)
    admin.toca(f"{MOK}{INEXISTENTE}:203003061100")  # otra reserva con la hora vigente: tampoco llega al backend
    assert not admin.respondio and espia.llamadas == 0
    admin.toca(nuevo)
    assert espia.llamadas == 1 and fila(esc, rid)[1] == local(2, 11)


# ================================================================== AC-008-14 Cancelar (navegacion) aborta
@pytest.mark.ac("AC-008-14")
@pytest.mark.parametrize("paso", ["fechas", "horas", "resumen_mod", "resumen_cx"])
def test_e2e_cancelar_en_cualquier_paso_aborta_sin_cambios_y_vuelve_al_detalle(esc, admin, ana, paso):
    rid = reserva(esc, ana, local(1, 9))
    detalle(admin, rid, 1)
    if paso == "resumen_cx":
        admin.toca(f"{CX}{rid}")
    else:
        admin.toca(f"{MOD}{rid}")
        if paso != "fechas":
            admin.toca(f"{MD}{dia(2)}")
        if paso == "resumen_mod":
            elegir_hora(admin, "1000")
    viejo = boton_mok(admin, rid) if paso == "resumen_mod" else f"{COK}{rid}"
    antes = snap(esc)
    admin.toca(CANCELAR)
    assert admin.textos[0] == mensajes.CANCELADO_SIN_CAMBIOS
    assert "Cliente: Ana Pérez" in admin.texto and f"{MOD}{rid}" in admin.botones  # sube al detalle
    sin_cambios(esc, antes)
    if paso == "resumen_mod":  # el resumen abandonado ya no ejecuta nada
        admin.toca(viejo)
        assert not admin.respondio
        sin_cambios(esc, antes)


# ================================================================== AC-008-10 permisos
@pytest.mark.ac("AC-008-10")
@pytest.mark.parametrize("rol", ["cliente", "empleado"])
def test_e2e_cliente_o_empleado_con_callbacks_conocidos_son_denegados(esc, ana, rol):
    rid = reserva(esc, ana, local(1, 9))
    ctx = ana if rol == "cliente" else esc.nuevo_usuario("empleado")
    bot = bot_c(esc, ctx)
    antes = snap(esc)
    for cb in (f"{MOD}{rid}", f"{CX}{rid}", f"{COK}{rid}"):
        bot.toca(cb)
        assert errores.NO_AUTORIZADO in bot.textos, cb
    # confirmar forjado con un estado de modificacion inventado: llega al backend y este lo deniega
    inicio = local(2, 10)
    bot.data["ag_mod"] = {"rid": str(rid), "lista": teclados.CB_AG_HOY, "zona": "America/Bogota",
                          "servicio": "x", "cliente": "x", "actual": local(1, 9).isoformat(),
                          "fecha": inicio.date().isoformat(), "inicio": inicio.isoformat()}
    bot.toca(teclados.ag_mok_callback(str(rid), inicio))
    assert errores.NO_AUTORIZADO in bot.textos
    sin_cambios(esc, antes)


@pytest.mark.ac("AC-008-10")
def test_e2e_administrador_desactivado_con_la_sesion_abierta_es_denegado(esc, adm, admin, ana):
    rid = reserva(esc, ana, local(1, 9))
    detalle(admin, rid, 1)
    admin.toca(f"{CX}{rid}")
    esc.sql("UPDATE membresia SET activo = false WHERE usuario_id = :u", u=adm.usuario_id)
    antes = snap(esc)
    admin.toca(f"{COK}{rid}")
    assert errores.DESACTIVADO in admin.textos
    admin.toca(f"{MOD}{rid}")
    assert errores.DESACTIVADO in admin.textos
    sin_cambios(esc, antes)


# ================================================================== AC-008-13 otro lavadero
@pytest.mark.ac("AC-008-13")
def test_e2e_id_de_otro_lavadero_responde_igual_que_uno_inexistente_y_no_cambia_nada(esc, admin, ana):
    lav_b = esc.otro_lavadero()
    cli_b = esc.nuevo_usuario("cliente", lav=lav_b)
    rb = reserva(esc, cli_b, local(1, 9), lav=lav_b)
    foto_b, hist_b = foto_reservas(esc, lav_b), total_historial(esc, lav_b)
    admin.toca(f"{DIA}{dia(1)}:0")
    for prefijo in (VER, MOD, CX, COK):
        admin.toca(f"{prefijo}{rb}")
        ajena = admin.textos
        admin.toca(f"{prefijo}{INEXISTENTE}")
        assert admin.textos == ajena and ajena[0] == errores.NO_ENCONTRADO, prefijo
    assert foto_reservas(esc, lav_b) == foto_b and total_historial(esc, lav_b) == hist_b


@pytest.mark.ac("AC-008-13")
def test_e2e_las_horas_y_alternativas_solo_cuentan_reservas_del_lavadero_del_admin(esc, admin, ana):
    lav_b = esc.otro_lavadero(puestos=1)
    cli_b = esc.nuevo_usuario("cliente", lav=lav_b)
    for h in range(8, 18):  # el lavadero B lleno todo el dia 2
        reserva(esc, cli_b, local(2, h), lav=lav_b)
    rid = reserva(esc, ana, local(1, 9))
    hasta_horas(admin, rid, 1, 2)
    admin.toca(f"{HP}1")
    pagina2 = horas_en(admin)
    admin.toca(f"{HP}0")
    assert len(horas_en(admin)) + len(pagina2) == 19  # 08:00 ... 17:00: B no ocupa cupo de A
    reserva(esc, esc.nuevo_usuario("cliente"), local(2, 12))  # ahora si se ocupa en A
    admin.toca(f"{H}1200")
    etiquetas = [e for e, b in zip(admin.etiquetas, admin.botones, strict=True) if b.startswith(ALT)]
    assert len(etiquetas) == 5 and {"11:00", "13:00"} <= set(etiquetas)


# ================================================================== AC-008-11 concurrencia
@pytest.mark.ac("AC-008-11")
@pytest.mark.concurrency
def test_e2e_modificacion_del_admin_y_del_cliente_por_el_ultimo_cupo_gana_exactamente_una(esc_c):
    esc = esc_c
    adm = nombrar(esc, esc.nuevo_usuario("administrador"), "Admin")
    ana = nombrar(esc, esc.nuevo_usuario("cliente"), "Ana")
    beto = nombrar(esc, esc.nuevo_usuario("cliente"), "Beto")
    r_ana = reserva(esc, ana, local(1, 9))
    r_beto = reserva(esc, beto, local(3, 9))
    admin, cliente = bot_c(esc, adm), bot_c(esc, beto)
    hasta_resumen(admin, r_ana, 1, 2, "1200")
    cliente.toca(f"{teclados.CB_MR_MOD}{r_beto}")
    cliente.toca(f"{teclados.CB_MR_MFECHA}{dia(2)}")
    cliente.toca(f"{teclados.CB_MR_HORA}1200")
    mok_cli = next(b for b in cliente.botones if b.startswith(f"{teclados.CB_MR_MOK}{r_beto}:"))
    mok_adm = boton_mok(admin, r_ana)
    barrera = threading.Barrier(2)
    fallos: list[BaseException] = []

    def correr(bot, cb):
        try:
            barrera.wait()
            bot.toca(cb)
        except BaseException as exc:  # noqa: BLE001
            fallos.append(exc)

    hilos = [threading.Thread(target=correr, args=(admin, mok_adm)), threading.Thread(target=correr, args=(cliente, mok_cli))]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(30)
    assert not fallos
    en_12 = [r for r in (r_ana, r_beto) if fila(esc, r)[1] == local(2, 12)]
    assert len(en_12) == 1  # exactamente una gana
    ganador_admin = en_12 == [r_ana]
    assert admin.texto.startswith(mensajes.AG_MOD_HECHA) == ganador_admin
    assert cliente.texto.startswith(mensajes.MR_MOD_HECHA) == (not ganador_admin)
    perdedor = cliente if ganador_admin else admin
    assert perdedor.texto in (mensajes.RV_SIN_CUPO_ALTERNATIVAS, mensajes.RV_SIN_CUPO_SIN_ALTERNATIVAS)
    assert n_historial(esc, r_ana) + n_historial(esc, r_beto) == 1


@pytest.mark.ac("AC-008-11")
@pytest.mark.concurrency
@pytest.mark.parametrize("ronda", range(3))
def test_e2e_cancelar_del_admin_y_del_cliente_a_la_vez_se_serializan_con_una_sola_fila_de_historial(esc_c, ronda):
    esc = esc_c
    adm = nombrar(esc, esc.nuevo_usuario("administrador"), "Admin")
    ana = nombrar(esc, esc.nuevo_usuario("cliente"), "Ana")
    rid = reserva(esc, ana, local(1, 9))
    admin, cliente = bot_c(esc, adm), bot_c(esc, ana)
    detalle(admin, rid, 1)
    admin.toca(f"{CX}{rid}")
    cliente.toca(f"{teclados.CB_MR_CX}{rid}")
    barrera = threading.Barrier(2)

    def correr(bot, cb):
        barrera.wait()
        bot.toca(cb)

    hilos = [threading.Thread(target=correr, args=(admin, f"{COK}{rid}")),
             threading.Thread(target=correr, args=(cliente, f"{teclados.CB_MR_COK}{rid}"))]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(30)
    assert estado_de(esc, rid) == "cancelada"
    filas = historial(esc, rid)
    assert len(filas) == 1 and filas[0][:2] == ("confirmada", "cancelada")
    hechas = [admin.texto.startswith(mensajes.AG_CX_HECHA), cliente.texto.startswith(mensajes.MR_CX_HECHA)]
    ya = [admin.texto.startswith(mensajes.AG_CX_YA), cliente.texto.startswith(mensajes.MR_CX_YA)]
    assert sorted(hechas) == [False, True] and sorted(ya) == [False, True]
    assert filas[0][2] == membresia_de(esc, adm if hechas[0] else ana)  # responsable = quien gano
    assert tipos(esc, rid) == ["cancelacion"]  # un solo aviso


# ================================================================== AC-008-16 fallo tecnico
@pytest.mark.ac("AC-008-16")
def test_e2e_error_guardado_al_modificar_muestra_el_texto_con_reintentar_y_la_reserva_queda_intacta(esc, admin, ana, monkeypatch):
    rid = reserva(esc, ana, local(1, 9))
    hasta_resumen(admin, rid, 1, 2, "1000")
    mok = boton_mok(admin, rid)
    antes = snap(esc)
    _historial_roto(monkeypatch)
    admin.toca(mok)
    assert admin.texto == mensajes.AG_MOD_ERROR_GUARDADO
    assert "Reintentar" in admin.etiquetas and mok in admin.botones
    sin_cambios(esc, antes)  # rollback: ni el UPDATE ni la fila de historial ni avisos
    monkeypatch.undo()
    admin.toca(mok)  # Reintentar
    assert admin.texto.startswith(mensajes.AG_MOD_HECHA) and fila(esc, rid)[1] == local(2, 10)
    assert n_historial(esc, rid) == 1


@pytest.mark.ac("AC-008-16")
def test_e2e_error_guardado_al_cancelar_muestra_el_texto_con_reintentar_y_la_reserva_queda_intacta(esc, admin, ana, monkeypatch):
    rid = reserva(esc, ana, local(1, 9))
    detalle(admin, rid, 1)
    admin.toca(f"{CX}{rid}")
    antes = snap(esc)
    _historial_roto(monkeypatch)
    admin.toca(f"{COK}{rid}")
    assert admin.texto == mensajes.AG_CX_ERROR_GUARDADO
    assert "Reintentar" in admin.etiquetas and f"{COK}{rid}" in admin.botones
    sin_cambios(esc, antes)
    assert estado_de(esc, rid) == "confirmada"
    monkeypatch.undo()
    admin.toca(f"{COK}{rid}")
    assert admin.texto.startswith(mensajes.AG_CX_HECHA) and estado_de(esc, rid) == "cancelada"


# ================================================================== AC-008-17 el aviso es de mejor esfuerzo
@pytest.mark.ac("AC-008-17")
def test_e2e_cliente_que_bloqueo_el_bot_el_cambio_se_mantiene_y_la_fila_queda_fallida(esc, admin, ana):
    from telegram.error import Forbidden

    rid = reserva(esc, ana, local(1, 9))
    detalle(admin, rid, 1)
    admin.toca(f"{CX}{rid}")
    admin.toca(f"{COK}{rid}")
    tg = TelegramFalso()
    tg.fallar(tg_de(esc, ana), Forbidden("bot was blocked by the user"))
    tick(notificaciones_de(esc), tg)
    assert estado_de(esc, rid) == "cancelada"
    assert [(t, e, n) for t, e, _, n, _ in avisos(esc, rid)] == [("cancelacion", "fallido", 1)]
    tick(notificaciones_de(esc), tg)  # sin reintentos
    assert tg.intentos == 1


@pytest.mark.ac("AC-008-17")
@pytest.mark.parametrize("accion", ["modificar", "cancelar"])
def test_e2e_si_falla_pedir_el_aviso_el_cambio_se_mantiene_y_el_admin_ve_el_exito(esc, adm, ana, accion):
    def roto(*_a, **_k):
        raise RuntimeError("notificaciones caidas")

    notif = replace(notificaciones_de(esc), al_modificar=roto, al_cancelar=roto)
    admin = bot_c(esc, adm, notificaciones=notif)
    rid = reserva(esc, ana, local(1, 9))
    if accion == "modificar":
        hasta_resumen(admin, rid, 1, 2, "1000")
        admin.toca(boton_mok(admin, rid))
        assert admin.texto.startswith(mensajes.AG_MOD_HECHA) and fila(esc, rid)[1] == local(2, 10)
    else:
        detalle(admin, rid, 1)
        admin.toca(f"{CX}{rid}")
        admin.toca(f"{COK}{rid}")
        assert admin.texto.startswith(mensajes.AG_CX_HECHA) and estado_de(esc, rid) == "cancelada"
    assert n_historial(esc, rid) == 1 and total_avisos(esc) == 0
