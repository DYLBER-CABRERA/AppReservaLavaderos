"""E2E SPEC-006 (Historial del cliente): handlers REALES `mr:*` de Mis reservas (Update falso) + casos de uso reales +
PostgreSQL real. Cada prueba verifica el estado persistido (la consulta es de solo lectura) y compara lo mostrado con lo
que hay en la base. Arnes y comprobaciones transversales (sin UUID, callback_data <= 64 bytes, mensajes <= 4096, sin
mojibake): `tests/lote_a_helpers.py`. Reloj falso: lunes 2030-03-04 08:00 Bogota.

Datos base: servicio "Lavado completo" (45 min), tipo "Auto"; las reservas se insertan por SQL con el estado deseado.
"""
from __future__ import annotations

import re
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.handlers import comun
from src.modules.reservas.application import EstadoReserva
from src.shared.contexto import Contexto, Rol
from tests.helpers_telegram import TextoVisible, normalizar_texto, visibles
from tests.lote_a_helpers import (
    Bot,
    bot_de,
    foto_reservas,
    membresia_de,
    reserva,
    servicio,
    tipo,
)
from tests.spec003_helpers import Escenario, crear_escenario, local

PROX, HIST, DET = teclados.CB_MR_PROX, teclados.CB_MR_HIST, teclados.CB_MR_DET
TODAS = f"{HIST}a:0"
REALIZADAS = f"{HIST}r:0"
LINEA = re.compile(r"^(\d+)\. (\d\d/\d\d/\d{4} \d\d:\d\d) - (.+) \((.+)\) - (.+) - (\$[\d.]+)$")


@pytest.fixture
def esc(engine):
    e = crear_escenario(engine, puestos=3)
    e.sql("UPDATE servicio SET nombre = 'Lavado completo', duracion_min = 45 WHERE id = :s", s=e.servicio)
    e.sql("UPDATE tipo_vehiculo SET nombre = 'Auto' WHERE id = :t", t=e.tipo)
    yield e
    e.limpiar()


@pytest.fixture
def cliente(esc):
    return bot_de(esc, esc.cliente)


def ids_bd(esc: Escenario, cli: Contexto, orden: str = "DESC", estados: tuple[str, ...] | None = None) -> list[UUID]:
    """Ids de las reservas del cliente segun la base: inicio (orden) y empate por id ascendente."""
    filtro = "AND estado = ANY(:e)" if estados else ""
    with esc.engine.connect() as cx:
        return [r[0] for r in cx.execute(text(
            f"SELECT id FROM reserva WHERE cliente_membresia_id = :m AND lavadero_id = :l {filtro} "
            f"ORDER BY inicio {orden}, id ASC"),
            {"m": membresia_de(esc, cli), "l": cli.lavadero_id, **({"e": list(estados)} if estados else {})}).all()]


def ids_en_pantalla(bot: Bot) -> list[str]:
    return [b.removeprefix(DET) for b in bot.botones if b.startswith(DET)]


def lineas(bot: Bot) -> list[str]:
    return [x for x in bot.texto.splitlines() if re.match(r"^\d+\. ", x)]


def ver_historial(bot: Bot, destino: str = TODAS) -> None:
    bot.toca(teclados.CB_MR_MENU)
    bot.toca(destino)


class Inestable:
    """Envuelve un caso de uso: mientras `roto` sea True lanza un error con una traza secreta."""

    def __init__(self, real) -> None:
        self.real, self.roto = real, False

    def __call__(self, *a, **k):
        if self.roto:
            raise RuntimeError("TRAZA-SECRETA db caida")
        return self.real(*a, **k)


def cliente_en_a_y_b(esc: Escenario):
    """El mismo usuario con membresia de cliente en A y en B (DEC-018: un rol por usuario por lavadero)."""
    lav_b = esc.otro_lavadero()
    en_a = esc.nuevo_usuario("cliente")
    esc.sql("INSERT INTO membresia (usuario_id, lavadero_id, rol) VALUES (:u, :l, 'cliente')", u=en_a.usuario_id, l=lav_b)
    return en_a, Contexto(en_a.usuario_id, lav_b, Rol.CLIENTE), lav_b


# ================================================================== menu
@pytest.mark.ac("AC-006-01")
def test_e2e_mis_reservas_abre_un_menu_con_proximas_e_historial(esc, cliente):
    cliente.toca(teclados.CB_MR_MENU)
    assert cliente.texto == mensajes.MR_MENU
    assert cliente.botones == [f"{PROX}0", TODAS, teclados.CB_CANCELAR]
    assert cliente.etiquetas == ["Próximas", "Historial", "Cancelar"]
    bot = bot_de(esc, esc.cliente, data={})
    bot.toca(teclados.CB_CANCELAR)  # menu principal del rol real
    assert teclados.CB_MR_MENU in bot.botones and "Mis reservas" in bot.etiquetas
    assert not [e for e in bot.etiquetas if "proximamente" in e.lower()]


# ================================================================== AC-006-01 paginacion de a 5
@pytest.mark.ac("AC-006-01")
def test_e2e_historial_pagina_de_a_5_con_anterior_siguiente_y_pagina_fuera_de_rango_muestra_la_ultima(esc, cliente):
    for i in range(12):
        reserva(esc, esc.cliente, local(i + 1, 10))
    esperado = [str(x) for x in ids_bd(esc, esc.cliente)]
    assert len(esperado) == 12
    ver_historial(cliente)
    assert ids_en_pantalla(cliente) == esperado[:5]
    assert "Página 1 de 3." in cliente.texto and len(cliente.texto) <= 4096
    assert f"{HIST}a:1" in cliente.botones and "◀️ Anterior" not in cliente.etiquetas
    cliente.toca(f"{HIST}a:1")
    assert ids_en_pantalla(cliente) == esperado[5:10] and "Página 2 de 3." in cliente.texto
    assert f"{HIST}a:0" in cliente.botones and f"{HIST}a:2" in cliente.botones
    cliente.toca(f"{HIST}a:2")
    assert ids_en_pantalla(cliente) == esperado[10:] and "Siguiente ▶️" not in cliente.etiquetas
    cliente.toca(f"{HIST}a:99")  # fuera de rango: la ultima
    assert ids_en_pantalla(cliente) == esperado[10:] and "Página 3 de 3." in cliente.texto
    assert f"{HIST}a:3" not in cliente.botones and f"{HIST}a:99" not in cliente.botones
    cliente.toca(f"{PROX}99")  # tambien en Proximas (las 12 son futuras): la ultima
    assert ids_en_pantalla(cliente) == [str(x) for x in ids_bd(esc, esc.cliente, "ASC")][10:]
    assert "Página 3 de 3." in cliente.texto


@pytest.mark.ac("AC-006-01")
def test_e2e_exactamente_5_reservas_caben_en_una_pagina_sin_botones_de_navegacion(esc, cliente):
    for i in range(5):
        reserva(esc, esc.cliente, local(i + 1, 10))
    ver_historial(cliente)
    assert len(ids_en_pantalla(cliente)) == 5 and "Página" not in cliente.texto
    assert not [b for b in cliente.botones if b.startswith(HIST) and b != REALIZADAS]
    reserva(esc, esc.cliente, local(9, 10))  # la sexta crea la pagina 2
    cliente.toca(TODAS)
    assert "Página 1 de 2." in cliente.texto and f"{HIST}a:1" in cliente.botones


@pytest.mark.ac("AC-006-01")
def test_e2e_nombres_largos_no_superan_4096_caracteres_por_mensaje(esc, cliente):
    srv = servicio(esc, "S" * 120, 30)
    tip = tipo(esc, "T" * 60)
    for i in range(6):
        reserva(esc, esc.cliente, local(i + 1, 10), srv=srv, tip=tip, obs="o" * 300)
    ver_historial(cliente)
    assert len(cliente.texto) <= 4096 and len(lineas(cliente)) == 5
    cliente.toca(f"{DET}{ids_en_pantalla(cliente)[0]}")
    assert len(cliente.texto) <= 4096 and "o" * 300 in cliente.texto  # el detalle muestra las observaciones completas


# ================================================================== AC-006-02 solo las propias
@pytest.mark.ac("AC-006-02")
def test_e2e_historial_solo_muestra_las_reservas_de_su_membresia(esc, cliente):
    otro = esc.nuevo_usuario("cliente")  # otro cliente del MISMO lavadero
    lav_b = esc.otro_lavadero()
    en_b = esc.nuevo_usuario("cliente", lav_b)
    for d in (1, 2, 3):
        reserva(esc, esc.cliente, local(d, 10), precio=11000)
    for d in (1, 2, 3, 4):
        reserva(esc, otro, local(d, 12), precio=22000)
    for d in (1, 2):
        reserva(esc, en_b, local(d, 14), precio=33000, lav=lav_b)
    ver_historial(cliente)
    assert ids_en_pantalla(cliente) == [str(x) for x in ids_bd(esc, esc.cliente)]
    assert len(ids_en_pantalla(cliente)) == 3
    assert "$22.000" not in cliente.texto and "$33.000" not in cliente.texto
    assert all("$11.000" in x for x in lineas(cliente))
    # y a la inversa: el otro cliente ve sus 4 y ninguna de las demas
    bot_otro = bot_de(esc, otro)
    ver_historial(bot_otro)
    assert ids_en_pantalla(bot_otro) == [str(x) for x in ids_bd(esc, otro)] and len(lineas(bot_otro)) == 4
    assert "$11.000" not in bot_otro.texto


@pytest.mark.ac("AC-006-02")
def test_e2e_cliente_con_perfil_en_dos_lavaderos_ve_solo_las_del_lavadero_actual(esc):
    en_a, en_b, lav_b = cliente_en_a_y_b(esc)
    reserva(esc, en_a, local(1, 10), precio=11000)
    reserva(esc, en_b, local(1, 11), precio=33000, lav=lav_b)
    reserva(esc, en_b, local(2, 11), precio=34000, lav=lav_b)
    bot_a = bot_de(esc, en_a)
    ver_historial(bot_a)
    assert len(lineas(bot_a)) == 1 and "$11.000" in bot_a.texto and "$33.000" not in bot_a.texto
    bot_b = bot_de(esc, en_b)  # el mismo usuario, sesion en B
    assert bot_b.tid == bot_a.tid
    ver_historial(bot_b)
    assert len(lineas(bot_b)) == 2 and "$11.000" not in bot_b.texto
    assert ids_en_pantalla(bot_b) == [str(x) for x in ids_bd(esc, en_b)]
    # la vista Proximas respeta lo mismo
    bot_a.toca(f"{PROX}0")
    assert len(lineas(bot_a)) == 1 and "$11.000" in bot_a.texto


# ================================================================== AC-006-03 sin reservas
@pytest.mark.ac("AC-006-03")
def test_e2e_cliente_sin_reservas_ve_aun_no_tienes_reservas_y_puede_volver(esc, cliente):
    otro = esc.nuevo_usuario("cliente")
    reserva(esc, otro, local(1, 10))  # hay reservas en el lavadero, pero no del cliente
    ver_historial(cliente)
    assert cliente.texto == "Aún no tienes reservas."
    assert cliente.etiquetas == ["Volver"] and cliente.botones == [teclados.CB_CANCELAR]
    cliente.toca(teclados.CB_CANCELAR)  # Volver: sube al menu "Mis reservas"
    assert cliente.texto == mensajes.MR_MENU
    cliente.toca(f"{PROX}0")
    assert cliente.texto == "No tienes reservas próximas."
    cliente.toca(REALIZADAS)
    assert cliente.texto == "Aún no tienes servicios realizados."
    assert len(foto_reservas(esc)) == 1  # nada se creo ni se borro


# ================================================================== AC-006-04 orden, estados, formato
@pytest.mark.ac("AC-006-04")
def test_e2e_historial_incluye_todos_los_estados_la_mas_reciente_primero_con_fecha_local_y_precio(esc, cliente):
    reserva(esc, esc.cliente, local(2, 10), estado="finalizada", precio=15000)
    reserva(esc, esc.cliente, local(3, 10), estado="cancelada", precio=16000)
    reserva(esc, esc.cliente, local(4, 10), estado="en atencion", precio=17000)
    reserva(esc, esc.cliente, local(5, 9, 30), estado="confirmada", precio=1250000)
    ver_historial(cliente)
    esperado = lineas(cliente)
    assert esperado == [
        "1. 09/03/2030 09:30 - Lavado completo (Auto) - Confirmada - $1.250.000",
        "2. 08/03/2030 10:00 - Lavado completo (Auto) - En atención - $17.000",
        "3. 07/03/2030 10:00 - Lavado completo (Auto) - Cancelada - $16.000",
        "4. 06/03/2030 10:00 - Lavado completo (Auto) - Finalizada - $15.000",
    ]
    assert all(LINEA.match(x) for x in esperado)
    # la hora sale en la zona del lavadero (Bogota), no en UTC (15:00 en la base)
    utc = esc.escalar("SELECT to_char(min(inicio) AT TIME ZONE 'UTC', 'HH24:MI') FROM reserva WHERE lavadero_id = :l", l=esc.lav)
    assert utc == "15:00" and "15:00" not in cliente.texto
    assert ids_en_pantalla(cliente) == [str(x) for x in ids_bd(esc, esc.cliente)]


@pytest.mark.ac("AC-006-04")
def test_e2e_empate_de_inicio_se_resuelve_por_id_de_forma_estable_entre_paginas(esc, cliente):
    for _ in range(8):  # 8 reservas con el MISMO inicio
        reserva(esc, esc.cliente, local(2, 10))
    esperado = [str(x) for x in ids_bd(esc, esc.cliente)]
    ver_historial(cliente)
    primera = ids_en_pantalla(cliente)
    cliente.toca(f"{HIST}a:1")
    segunda = ids_en_pantalla(cliente)
    assert primera + segunda == esperado and len(set(primera + segunda)) == 8  # sin repetidos ni faltantes
    cliente.toca(TODAS)
    assert ids_en_pantalla(cliente) == primera  # y repetible


@pytest.mark.ac("AC-006-04")
def test_e2e_la_hora_sale_en_la_zona_horaria_del_lavadero(esc, cliente):
    esc.sql("UPDATE lavadero SET zona_horaria = 'America/Mexico_City' WHERE id = :l", l=esc.lav)  # UTC-6 en 2030
    rid = reserva(esc, esc.cliente, datetime(2030, 3, 6, 16, 0, tzinfo=UTC), dur=60)
    ver_historial(cliente)
    assert "06/03/2030 10:00 - Lavado completo" in cliente.texto and "16:00" not in cliente.texto
    cliente.toca(f"{DET}{rid}")
    assert "Inicio: 06/03/2030 10:00" in cliente.texto and "Fin: 06/03/2030 11:00" in cliente.texto


@pytest.mark.ac("AC-006-04")
def test_e2e_la_hora_de_una_reserva_cerca_de_medianoche_local_conserva_el_dia_local(esc, cliente):
    reserva(esc, esc.cliente, local(2, 23, 30), dur=30)  # 23:30 Bogota = 04:30 UTC del dia siguiente
    ver_historial(cliente)
    assert "06/03/2030 23:30" in cliente.texto and "07/03/2030" not in cliente.texto


# ================================================================== AC-006-05 solo realizadas
@pytest.mark.ac("AC-006-05")
def test_e2e_solo_realizadas_lista_unicamente_finalizadas_y_ver_todas_vuelve_al_completo(esc, cliente):
    reserva(esc, esc.cliente, local(2, 10), estado="finalizada", precio=15000)
    reserva(esc, esc.cliente, local(3, 10), estado="finalizada", precio=16000)
    for est in ("confirmada", "en atencion", "cancelada"):
        reserva(esc, esc.cliente, local(4, 10), estado=est, precio=19000)
    ver_historial(cliente)
    assert len(lineas(cliente)) == 5 and "Solo realizadas" in cliente.etiquetas
    cliente.toca(REALIZADAS)
    assert len(lineas(cliente)) == 2 and all("Finalizada" in x for x in lineas(cliente))
    assert ids_en_pantalla(cliente) == [str(x) for x in ids_bd(esc, esc.cliente, estados=("finalizada",))]
    assert "Ver todas" in cliente.etiquetas and "Solo realizadas" not in cliente.etiquetas
    assert "$19.000" not in cliente.texto
    cliente.toca(TODAS)  # "Ver todas"
    assert len(lineas(cliente)) == 5


@pytest.mark.ac("AC-006-05")
def test_e2e_solo_realizadas_sin_finalizadas_informa_y_ofrece_ver_todas(esc, cliente):
    reserva(esc, esc.cliente, local(2, 10), estado="confirmada")
    reserva(esc, esc.cliente, local(3, 10), estado="cancelada")
    ver_historial(cliente, REALIZADAS)
    assert cliente.texto == "Aún no tienes servicios realizados."
    assert cliente.botones == [TODAS, teclados.CB_CANCELAR] and cliente.etiquetas[0] == "Ver todas"
    cliente.toca(TODAS)
    assert len(lineas(cliente)) == 2


@pytest.mark.ac("AC-006-05")
def test_e2e_solo_realizadas_tambien_se_pagina_de_a_5(esc, cliente):
    for i in range(7):
        reserva(esc, esc.cliente, local(i + 1, 10), estado="finalizada")
    reserva(esc, esc.cliente, local(9, 10), estado="confirmada")
    ver_historial(cliente, REALIZADAS)
    assert len(lineas(cliente)) == 5 and f"{HIST}r:1" in cliente.botones and "Página 1 de 2." in cliente.texto
    cliente.toca(f"{HIST}r:1")
    assert len(lineas(cliente)) == 2 and f"{HIST}r:0" in cliente.botones


# ================================================================== AC-006-06 proximas
@pytest.mark.ac("AC-006-06")
def test_e2e_proximas_solo_activas_que_no_terminaron_por_inicio_ascendente(esc, cliente):
    # ahora = lunes 08:00 Bogota
    r_manana = reserva(esc, esc.cliente, local(1, 10), precio=11000)  # manana
    r_curso = reserva(esc, esc.cliente, local(0, 7, 30), precio=12000)  # en curso: 07:30-08:30 -> incluida
    reserva(esc, esc.cliente, local(0, 7), precio=13000)  # termina EXACTAMENTE ahora (08:00) -> excluida
    reserva(esc, esc.cliente, local(0, 6), precio=13500)  # ya termino
    reserva(esc, esc.cliente, local(-1, 10), estado="finalizada", precio=14000)
    reserva(esc, esc.cliente, local(1, 15), estado="cancelada", precio=15000)
    r_atencion = reserva(esc, esc.cliente, local(0, 9), estado="en atencion", precio=16000)  # hoy 09:00
    r_tres_dias = reserva(esc, esc.cliente, local(3, 10), precio=17000)
    reserva(esc, esc.cliente, local(2, 10), estado="finalizada", precio=18000)  # futura pero finalizada
    cliente.toca(teclados.CB_MR_MENU)
    cliente.toca(f"{PROX}0")
    precios = [LINEA.match(x).group(6) for x in lineas(cliente)]
    assert precios == ["$12.000", "$16.000", "$11.000", "$17.000"]  # 07:30, 09:00, manana 10:00, +3 d
    estados = visibles(LINEA.match(x).group(5) for x in lineas(cliente))
    assert estados == ["Confirmada", "En atención", "Confirmada", "Confirmada"]
    assert ids_en_pantalla(cliente) == [str(x) for x in (r_curso, r_atencion, r_manana, r_tres_dias)]
    for malo in ("$13.000", "$13.500", "$14.000", "$15.000", "$18.000"):
        assert malo not in cliente.texto


@pytest.mark.ac("AC-006-06")
def test_e2e_proximas_sin_reservas_informa_no_tienes_reservas_proximas(esc, cliente):
    reserva(esc, esc.cliente, local(-1, 10), estado="finalizada")
    reserva(esc, esc.cliente, local(1, 10), estado="cancelada")
    cliente.toca(teclados.CB_MR_MENU)
    cliente.toca(f"{PROX}0")
    assert cliente.texto == "No tienes reservas próximas."
    assert cliente.botones == [teclados.CB_CANCELAR]


@pytest.mark.ac("AC-006-06")
def test_e2e_proximas_se_pagina_de_a_5_en_orden_ascendente(esc, cliente):
    for i in range(7):
        reserva(esc, esc.cliente, local(i + 1, 10), precio=10000 + i * 1000)
    cliente.toca(teclados.CB_MR_MENU)
    cliente.toca(f"{PROX}0")
    assert [LINEA.match(x).group(6) for x in lineas(cliente)] == [f"${10 + i}.000" for i in range(5)]
    assert f"{PROX}1" in cliente.botones
    cliente.toca(f"{PROX}1")
    assert [LINEA.match(x).group(6) for x in lineas(cliente)] == ["$15.000", "$16.000"]


# ================================================================== AC-006-07 detalle
@pytest.mark.ac("AC-006-07")
def test_e2e_detalle_muestra_servicio_tipo_inicio_fin_duracion_precio_estado_y_observaciones(esc, cliente):
    rid = reserva(esc, esc.cliente, local(2, 10), dur=45, precio=15000, obs="Llevo el carro sucio")
    esc.sql("INSERT INTO historial_estado (reserva_id, lavadero_id, estado_anterior, estado_nuevo, "
            "responsable_membresia_id, fecha) VALUES (:r, :l, NULL, 'confirmada', :m, now())",
            r=rid, l=esc.lav, m=esc.escalar("SELECT id FROM membresia WHERE usuario_id = :u", u=esc.cliente.usuario_id))
    ver_historial(cliente)
    cliente.toca(f"{DET}{rid}")
    assert cliente.texto == (
        "Servicio: Lavado completo\nVehículo: Auto\nInicio: 06/03/2030 10:00\nFin: 06/03/2030 11:00\n"
        "Duración: 45 min\nPrecio: $15.000\nEstado: Confirmada\nObservaciones: Llevo el carro sucio")
    assert "istorial" not in cliente.texto and str(rid) not in cliente.texto  # sin historial_estado ni UUID
    # DEC-062 (SPEC-004): una confirmada ofrece primero Modificar/Cancelar esta reserva; se busca cada boton por callback
    assert cliente.botones == [f"{teclados.CB_MR_MOD}{rid}", f"{teclados.CB_MR_CX}{rid}", TODAS, teclados.CB_CANCELAR]
    assert cliente.etiquetas == ["Modificar fecha", "Cancelar esta reserva", "Volver a la lista", "Cancelar"]
    assert cliente.etiquetas[cliente.botones.index(TODAS)] == "Volver a la lista"


@pytest.mark.ac("AC-004-18")
def test_e2e_detalle_de_reserva_no_confirmada_no_ofrece_modificar_ni_cancelar_esta_reserva(esc, cliente):
    for est in ("en atencion", "finalizada", "cancelada"):
        rid = reserva(esc, esc.cliente, local(2, 10), estado=est)
        cliente.toca(f"{DET}{rid}")
        assert "Servicio: Lavado completo" in cliente.texto
        assert not [b for b in cliente.botones if b.startswith((teclados.CB_MR_MOD, teclados.CB_MR_CX))], est
        assert "Modificar fecha" not in cliente.etiquetas and "Cancelar esta reserva" not in cliente.etiquetas, est
        assert cliente.botones[-1] == teclados.CB_CANCELAR


@pytest.mark.ac("AC-006-07")
def test_e2e_detalle_sin_observaciones_dice_ninguna_y_cada_estado_se_ve_en_el_detalle(esc, cliente):
    for est, etiqueta in (("confirmada", "Confirmada"), ("en atencion", "En atención"),
                          ("finalizada", "Finalizada"), ("cancelada", "Cancelada")):
        rid = reserva(esc, esc.cliente, local(2, 10), estado=est, dur=60)
        cliente.toca(f"{DET}{rid}")
        assert f"Estado: {etiqueta}" in cliente.texto and "Observaciones: ninguna" in cliente.texto
        assert "Duración: 1 h" in cliente.texto


# ================================================================== AC-006-08 otro cliente / otro lavadero
@pytest.mark.ac("AC-006-08")
def test_e2e_reserva_de_otro_cliente_de_otro_lavadero_o_inexistente_responde_lo_mismo(esc, cliente):
    otro = esc.nuevo_usuario("cliente")
    lav_b = esc.otro_lavadero()
    en_b = esc.nuevo_usuario("cliente", lav_b)
    propia = reserva(esc, esc.cliente, local(1, 10), precio=11000)
    de_otro = reserva(esc, otro, local(1, 11), precio=22000)
    de_b = reserva(esc, en_b, local(1, 12), precio=33000, lav=lav_b)
    antes = foto_reservas(esc)
    antes_b = foto_reservas(esc, lav_b)
    ver_historial(cliente)
    respuestas = []
    for rid in (de_otro, de_b, uuid4()):
        cliente.toca(f"{DET}{rid}")
        respuestas.append(list(cliente.textos))
        assert cliente.textos[0] == errores.NO_ENCONTRADO
        assert "$22.000" not in "".join(cliente.textos) and "$33.000" not in "".join(cliente.textos)
        assert ids_en_pantalla(cliente) == [str(propia)]  # vuelve a SU lista
    assert respuestas[0] == respuestas[1] == respuestas[2]  # ajena, de otro lavadero o inexistente: indistinguibles
    cliente.toca(f"{DET}{'a' * 36}")  # id mal formado en el callback
    assert cliente.textos == [errores.NO_ENCONTRADO]
    assert foto_reservas(esc) == antes and foto_reservas(esc, lav_b) == antes_b
    cliente.toca(f"{DET}{propia}")  # la propia si
    assert "$11.000" in cliente.texto


@pytest.mark.ac("AC-006-08")
def test_e2e_cliente_de_b_no_ve_la_reserva_de_a_aunque_conozca_el_id(esc):
    reserva_a = reserva(esc, esc.cliente, local(1, 10), precio=11000)
    lav_b = esc.otro_lavadero()
    bot_b = bot_de(esc, esc.nuevo_usuario("cliente", lav_b))
    bot_b.toca(f"{DET}{reserva_a}")
    assert bot_b.textos[0] == errores.NO_ENCONTRADO
    assert "$11.000" not in "".join(bot_b.textos) and "Lavado completo" not in "".join(bot_b.textos)


@pytest.mark.ac("AC-006-08")
def test_e2e_estado_perdido_en_el_detalle_ajeno_vuelve_a_una_lista_valida(esc, cliente):
    otro = esc.nuevo_usuario("cliente")
    ajena = reserva(esc, otro, local(1, 10))
    cliente.data.clear()
    cliente.data["lavadero_activo"] = str(esc.lav)
    cliente.toca(f"{DET}{ajena}")  # sin estado de lista: vuelve al historial por omision
    assert cliente.textos[0] == errores.NO_ENCONTRADO
    assert cliente.texto == "Aún no tienes reservas."


# ================================================================== AC-006-09 permisos por rol
@pytest.mark.ac("AC-006-09")
@pytest.mark.parametrize("rol", ["empleado", "administrador"])
def test_e2e_empleado_y_administrador_no_ven_reservas_ni_con_callbacks_conocidos(esc, rol):
    rid = reserva(esc, esc.cliente, local(1, 10), precio=11000)
    antes = foto_reservas(esc)
    bot = bot_de(esc, esc.nuevo_usuario(rol))
    for cb in (f"{PROX}0", TODAS, REALIZADAS, f"{HIST}a:3", f"{DET}{rid}"):
        bot.toca(cb)
        assert bot.texto == errores.NO_AUTORIZADO, cb
        assert bot.botones == []
        assert "$11.000" not in bot.texto and "Lavado completo" not in bot.texto
    assert foto_reservas(esc) == antes


@pytest.mark.ac("AC-006-09")
@pytest.mark.parametrize("rol", ["empleado", "administrador"])
def test_e2e_el_menu_mis_reservas_es_una_pantalla_estatica_que_no_revela_datos_a_otro_rol(esc, rol):
    # BUG-006-01 (corregido): `mr:menu` exige rol cliente como las listas y el detalle (mismo mensaje).
    bot = bot_de(esc, esc.nuevo_usuario(rol))
    bot.toca(teclados.CB_MR_MENU)
    assert bot.texto == errores.NO_AUTORIZADO
    assert bot.botones == [] and mensajes.MR_MENU not in bot.textos
    bot.toca(f"{PROX}0")
    assert bot.texto == errores.NO_AUTORIZADO
    bot2 = bot_de(esc, esc.nuevo_usuario(rol), data={})
    bot2.toca(teclados.CB_CANCELAR)  # y los menus de esos roles no ofrecen el boton
    assert teclados.CB_MR_MENU not in bot2.botones and "Mis reservas" not in bot2.etiquetas


@pytest.mark.ac("AC-006-09")
def test_e2e_sin_perfil_o_membresia_desactivada_no_ve_reservas_y_se_pide_el_enlace(esc):
    reserva(esc, esc.cliente, local(1, 10), precio=11000)
    lav_b = esc.otro_lavadero()
    de_b = esc.nuevo_usuario("cliente", lav_b)  # perfil solo en B, sesion apuntando a A
    bot = bot_de(esc, de_b, data={comun.LAVADERO_ACTIVO: str(esc.lav)})
    for cb in (f"{PROX}0", TODAS):
        bot.toca(cb)
        assert bot.texto == errores.SIN_PERFIL and "enlace" in bot.texto.lower()
    desconocido = Bot(esc, 9_100_000_000 + uuid4().int % 1_000_000, data={})
    desconocido.toca(TODAS)
    assert "enlace" in desconocido.texto.lower() and "$" not in desconocido.texto
    esc.sql("UPDATE membresia SET activo = false WHERE usuario_id = :u AND lavadero_id = :l",
            u=esc.cliente.usuario_id, l=esc.lav)
    desactivado = bot_de(esc, esc.cliente)
    desactivado.toca(TODAS)
    assert desactivado.texto == errores.DESACTIVADO and "$" not in desactivado.texto


# ================================================================== AC-006-10 etiquetas de estado
@pytest.mark.ac("AC-006-10")
def test_e2e_los_cuatro_estados_se_imprimen_con_su_etiqueta_derivada_de_estado_reserva(esc, cliente):
    esperado = {EstadoReserva.CONFIRMADA: "Confirmada", EstadoReserva.EN_ATENCION: "En atención",
                EstadoReserva.FINALIZADA: "Finalizada", EstadoReserva.CANCELADA: "Cancelada"}
    for i, est in enumerate(EstadoReserva):
        reserva(esc, esc.cliente, local(i + 1, 10), estado=est.value)
    ver_historial(cliente)
    mostradas = {normalizar_texto(LINEA.match(x).group(5)) for x in lineas(cliente)}
    assert mostradas == {normalizar_texto(v) for v in esperado.values()}
    for est, etiqueta in esperado.items():
        assert TextoVisible(mensajes.mr_estado(est.value)) == etiqueta
    assert "en atencion" not in cliente.texto and "confirmada" not in cliente.texto  # nunca el valor crudo


@pytest.mark.ac("AC-006-10")
def test_e2e_la_interfaz_no_escribe_cadenas_de_estado_a_mano():
    raiz = Path(__file__).resolve().parents[2] / "src" / "interfaces"
    crudo = re.compile(r"""["'](confirmada|en atencion|en atención|finalizada|cancelada)["']""")
    ofensores = [f"{p.relative_to(raiz)}:{n}" for p in raiz.rglob("*.py")
                 for n, linea in enumerate(p.read_text(encoding="utf-8").splitlines(), 1) if crudo.search(linea)]
    assert ofensores == []


# ================================================================== AC-006-11 snapshot
@pytest.mark.ac("AC-006-11")
def test_e2e_reserva_conserva_precio_duracion_y_nombres_aunque_el_catalogo_cambie_o_se_desactive(esc, cliente):
    rid = reserva(esc, esc.cliente, local(2, 10), dur=45, precio=15000)
    antes = foto_reservas(esc)
    esc.sql("UPDATE servicio SET activo = false, duracion_min = 120 WHERE id = :s", s=esc.servicio)
    esc.sql("UPDATE tipo_vehiculo SET activo = false WHERE id = :t", t=esc.tipo)
    esc.sql("UPDATE tarifa SET precio = 99999 WHERE servicio_id = :s AND tipo_vehiculo_id = :t", s=esc.servicio, t=esc.tipo)
    ver_historial(cliente)
    assert lineas(cliente) == ["1. 06/03/2030 10:00 - Lavado completo (Auto) - Confirmada - $15.000"]
    cliente.toca(f"{DET}{rid}")
    assert "Precio: $15.000" in cliente.texto and "$99.999" not in cliente.texto
    assert "Duración: 45 min" in cliente.texto and "2 h" not in cliente.texto
    assert "Servicio: Lavado completo" in cliente.texto and "Vehículo: Auto" in cliente.texto
    assert foto_reservas(esc) == antes
    cliente.toca(f"{PROX}0")  # tambien en Proximas
    assert "$15.000" in cliente.texto


@pytest.mark.ac("AC-006-11")
def test_e2e_cambiar_el_nombre_del_servicio_se_refleja_pero_no_el_precio_guardado(esc, cliente):
    reserva(esc, esc.cliente, local(2, 10), precio=15000)
    esc.sql("UPDATE servicio SET nombre = 'Renombrado' WHERE id = :s", s=esc.servicio)
    ver_historial(cliente)
    assert "Renombrado (Auto) - Confirmada - $15.000" in cliente.texto


# ================================================================== AC-006-12 sin UUID y callback_data <= 64
@pytest.mark.ac("AC-006-12")
def test_e2e_callbacks_de_detalle_miden_41_bytes_y_los_de_pagina_12_y_ninguna_pantalla_muestra_uuid(esc, cliente):
    rid = reserva(esc, esc.cliente, local(2, 10))
    for i in range(6):
        reserva(esc, esc.cliente, local(i + 3, 10), estado="finalizada")
    ver_historial(cliente)
    cliente.toca(f"{HIST}r:12")
    cliente.toca(f"{DET}{rid}")
    cliente.toca(teclados.CB_CANCELAR)
    cliente.toca(f"{PROX}0")
    assert f"{DET}{rid}" in cliente.vistos and len(f"{DET}{rid}".encode()) == 41
    assert f"{HIST}r:12" == "mr:hist:r:12" and len(b"mr:hist:r:12") == 12
    assert max(len(c.encode()) for c in cliente.vistos) <= 64
    assert cliente.enviados >= 6  # el arnes reviso UUID, 4096 y mojibake en cada mensaje


# ================================================================== AC-006-13 error con Reintentar
@pytest.mark.ac("AC-006-13")
@pytest.mark.parametrize("destino", [f"{PROX}0", TODAS, REALIZADAS, f"{HIST}a:1"])
def test_e2e_error_al_listar_da_mensaje_claro_sin_trazas_y_reintentar_repite_la_consulta(esc, destino):
    for i in range(7):
        reserva(esc, esc.cliente, local(i + 1, 10), estado="finalizada" if destino == REALIZADAS else "confirmada")
    inestable = Inestable(esc.reservas.listar_mis_reservas)
    bot = bot_de(esc, esc.cliente, reservas=replace(esc.reservas, listar_mis_reservas=inestable))
    bot.toca(teclados.CB_MR_MENU)
    inestable.roto = True
    bot.toca(destino)
    assert bot.texto == mensajes.SERVICIO_NO_DISPONIBLE
    assert "TRAZA" not in bot.texto and "Traceback" not in bot.texto and "RuntimeError" not in bot.texto
    assert bot.botones == [destino, teclados.CB_CANCELAR] and bot.etiquetas[0] == "Reintentar"
    inestable.roto = False
    bot.toca(bot.botones[0])  # Reintentar
    assert len(lineas(bot)) >= 1


@pytest.mark.ac("AC-006-13")
def test_e2e_error_al_abrir_el_detalle_ofrece_reintentar_con_el_mismo_callback(esc):
    rid = reserva(esc, esc.cliente, local(2, 10), precio=15000)
    inestable = Inestable(esc.reservas.obtener_mi_reserva)
    bot = bot_de(esc, esc.cliente, reservas=replace(esc.reservas, obtener_mi_reserva=inestable))
    ver_historial(bot)
    inestable.roto = True
    bot.toca(f"{DET}{rid}")
    assert bot.texto == mensajes.SERVICIO_NO_DISPONIBLE and "TRAZA" not in bot.texto
    assert bot.botones[0] == f"{DET}{rid}" and bot.etiquetas[0] == "Reintentar"
    inestable.roto = False
    bot.toca(bot.botones[0])
    assert "Precio: $15.000" in bot.texto


# ================================================================== AC-006-14 Cancelar
@pytest.mark.ac("AC-006-14")
def test_e2e_cancelar_sube_detalle_lista_menu_y_menu_del_cliente_sin_cambiar_datos(esc, cliente):
    rid = reserva(esc, esc.cliente, local(2, 10))
    antes = foto_reservas(esc)
    cliente.toca(teclados.CB_MR_MENU)
    cliente.toca(TODAS)
    cliente.toca(f"{DET}{rid}")
    assert cliente.texto.startswith("Servicio: Lavado completo")
    cliente.toca(teclados.CB_CANCELAR)  # detalle -> lista
    assert cliente.texto.startswith("Historial de reservas")
    cliente.toca(teclados.CB_CANCELAR)  # lista -> menu Mis reservas
    assert cliente.texto == mensajes.MR_MENU
    cliente.toca(teclados.CB_CANCELAR)  # menu -> menu del cliente
    assert cliente.texto == mensajes.MENU_PRINCIPAL and teclados.CB_MR_MENU in cliente.botones
    assert foto_reservas(esc) == antes


@pytest.mark.ac("AC-006-14")
def test_e2e_cancelar_desde_el_detalle_vuelve_a_la_misma_lista_y_pagina(esc, cliente):
    for i in range(8):
        reserva(esc, esc.cliente, local(i + 1, 10), estado="finalizada")
    ver_historial(cliente, REALIZADAS)
    cliente.toca(f"{HIST}r:1")  # pagina 2 del filtro "solo realizadas"
    rid = ids_en_pantalla(cliente)[0]
    cliente.toca(f"{DET}{rid}")
    cliente.toca(teclados.CB_CANCELAR)
    assert cliente.texto.startswith("Servicios realizados") and "Página 2 de 2." in cliente.texto
    assert "Ver todas" in cliente.etiquetas
    cliente.toca(teclados.CB_CANCELAR)
    assert cliente.texto == mensajes.MR_MENU
    # desde Proximas
    reserva(esc, esc.cliente, local(2, 10))
    cliente.toca(f"{PROX}0")
    cliente.toca(f"{DET}{ids_en_pantalla(cliente)[0]}")
    cliente.toca(teclados.CB_CANCELAR)
    assert cliente.texto.startswith("Próximas reservas")


@pytest.mark.ac("AC-006-14")
def test_e2e_cancelar_en_la_pantalla_vacia_sube_al_menu_mis_reservas(esc, cliente):
    ver_historial(cliente)
    assert cliente.texto == "Aún no tienes reservas."
    cliente.toca(teclados.CB_CANCELAR)
    assert cliente.texto == mensajes.MR_MENU


@pytest.mark.ac("AC-006-14")
def test_e2e_sin_estado_en_memoria_cancelar_muestra_el_menu_principal_del_rol(esc):
    cliente = bot_de(esc, esc.cliente, data={})
    cliente.toca(teclados.CB_CANCELAR)
    assert cliente.texto == mensajes.MENU_PRINCIPAL
    assert cliente.botones[:3] == [teclados.CB_RV_MENU, teclados.CB_MR_MENU, teclados.CB_TF_MENU]
    adm = bot_de(esc, esc.nuevo_usuario("administrador"), data={})
    adm.toca(teclados.CB_CANCELAR)
    assert teclados.CB_MR_MENU not in adm.botones


@pytest.mark.ac("AC-006-14")
def test_e2e_estado_perdido_en_el_detalle_vuelve_al_historial_por_omision_y_cancelar_sube(esc, cliente):
    rid = reserva(esc, esc.cliente, local(2, 10))
    ver_historial(cliente, f"{PROX}0")
    cliente.data.pop("mr_flujo")  # el bot reinicio y perdio la lista de origen
    cliente.toca(f"{DET}{rid}")
    assert "Servicio: Lavado completo" in cliente.texto
    assert TODAS in cliente.botones  # sin la lista de origen, "Volver a la lista" va al historial
    assert cliente.etiquetas[cliente.botones.index(TODAS)] == "Volver a la lista"
    assert teclados.CB_CANCELAR in cliente.botones
    cliente.toca(teclados.CB_CANCELAR)
    assert cliente.texto.startswith("Historial de reservas")


@pytest.mark.ac("AC-006-14")
def test_e2e_cancelar_no_cambia_ninguna_reserva_aunque_se_pulse_en_cada_pantalla(esc, cliente):
    ids = [reserva(esc, esc.cliente, local(i + 1, 10), estado=e) for i, e in
           enumerate(("confirmada", "en atencion", "finalizada", "cancelada"))]
    antes = foto_reservas(esc)
    cliente.toca(teclados.CB_MR_MENU)
    cliente.toca(teclados.CB_CANCELAR)
    for destino in (f"{PROX}0", TODAS, REALIZADAS):
        cliente.toca(teclados.CB_MR_MENU)
        cliente.toca(destino)
        cliente.toca(teclados.CB_CANCELAR)
    for rid in ids:
        cliente.toca(teclados.CB_MR_MENU)
        cliente.toca(TODAS)
        cliente.toca(f"{DET}{rid}")
        cliente.toca(teclados.CB_CANCELAR)
    assert foto_reservas(esc) == antes
