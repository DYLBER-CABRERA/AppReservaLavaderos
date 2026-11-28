"""E2E de interfaz de la rama feat/ui-emojis (fuera de SPEC: sin marca AC, marca `interfaz`).

Con los handlers REALES (`tests/lote_c_helpers.BotC`), casos de uso reales y PostgreSQL real, fija con comparacion
EXACTA (sin normalizar: se lee el texto crudo del mock, no `TextoVisible`) que los indicadores de estado
🟢 Confirmada, 🟡 En atención, ✅ Finalizada y 🔴 Cancelada son los mismos en Mis reservas (proximas, historial y
detalle), en la agenda (lista y detalle) y en el resumen de Reportes; que cada menu principal conserva su orden y sus
callback_data; y que ningun texto de esos recorridos rebasa 4096 unidades UTF-16.
"""
from __future__ import annotations

import re

import pytest

from src.interfaces.telegram import mensajes, teclados
from src.modules.reservas.application import EstadoReserva
from tests.lote_a_helpers import reserva
from tests.lote_b_helpers import nombrar
from tests.lote_c_helpers import BotC, bot_c
from tests.spec003_helpers import crear_escenario, local

pytestmark = pytest.mark.interfaz

INDICADOR = {
    EstadoReserva.CONFIRMADA: "🟢 Confirmada",
    EstadoReserva.EN_ATENCION: "🟡 En atención",
    EstadoReserva.FINALIZADA: "✅ Finalizada",
    EstadoReserva.CANCELADA: "🔴 Cancelada",
}
ESTADOS_ESCRITOS = re.compile(r"Confirmada|En atenci[oó]n|Finalizada|Cancelada")


@pytest.fixture
def esc(engine):
    e = crear_escenario(engine, puestos=4)
    e.sql("UPDATE servicio SET nombre = 'Lavado' WHERE id = :s", s=e.servicio)
    e.sql("UPDATE tipo_vehiculo SET nombre = 'Auto' WHERE id = :t", t=e.tipo)
    yield e
    e.limpiar()


@pytest.fixture
def ana(esc):
    return nombrar(esc, esc.nuevo_usuario("cliente"), "Ana")


def crudos(bot: BotC) -> list[str]:
    """Textos tal como se enviaron (str, sin la normalizacion de `TextoVisible`)."""
    return [str(c.args[0]) for c in bot.msg.reply_text.call_args_list]


def crudo(bot: BotC) -> str:
    return crudos(bot)[-1]


def utf16(texto: str) -> int:
    return len(texto.encode("utf-16-le")) // 2


def sin_indicador(texto: str) -> list[str]:
    """Apariciones de un estado que NO van precedidas de su indicador exacto ('🟢 ', '🟡 ', '✅ ', '🔴 ')."""
    previo = {"Confirmada": "🟢 ", "Finalizada": "✅ ", "Cancelada": "🔴 "}
    return [m.group(0) for m in ESTADOS_ESCRITOS.finditer(texto)
            if texto[max(0, m.start() - 2):m.start()] != previo.get(m.group(0), "🟡 ")]


def _sembrar(esc, ana) -> dict[EstadoReserva, object]:
    """Una reserva por estado, el mismo dia (manana), a horas distintas."""
    return {est: reserva(esc, ana, local(1, 9 + i), estado=est.value) for i, est in enumerate(EstadoReserva)}


def test_e2e_mis_reservas_historial_y_detalle_usan_el_indicador_exacto_de_cada_estado(esc, ana):
    rids = _sembrar(esc, ana)
    cli = bot_c(esc, ana)
    cli.toca(teclados.CB_MR_MENU)
    cli.toca(f"{teclados.CB_MR_HIST}a:0")  # historial: todas
    t = crudo(cli)
    for etiqueta in INDICADOR.values():
        assert t.count(f" - {etiqueta} - $") == 1, t
    assert sin_indicador(t) == []
    cli.toca(f"{teclados.CB_MR_PROX}0")  # proximas: solo las vigentes
    t = crudo(cli)
    assert " - 🟢 Confirmada - $" in t and " - 🟡 En atención - $" in t
    assert "Finalizada" not in t and "Cancelada" not in t
    for est, rid in rids.items():
        cli.toca(f"{teclados.CB_MR_DET}{rid}")
        assert f"Estado: {INDICADOR[est]}" in crudo(cli).splitlines(), crudo(cli)
        assert sin_indicador(crudo(cli)) == []
        assert utf16(crudo(cli)) <= 4096


def test_e2e_agenda_lista_y_detalle_usan_el_indicador_exacto_de_cada_estado(esc, ana):
    rids = _sembrar(esc, ana)
    adm = bot_c(esc, esc.nuevo_usuario("administrador"))
    adm.toca(f"{teclados.CB_AG_DIA}{local(1, 0).date().isoformat()}:0")
    lineas = [x for x in crudo(adm).splitlines() if " · " in x]
    assert lineas == ["09:00-10:00 · Lavado · Auto · Ana · 🟢 Confirmada",
                      "10:00-11:00 · Lavado · Auto · Ana · 🟡 En atención"]  # la agenda solo lista vigentes
    for est in (EstadoReserva.CONFIRMADA, EstadoReserva.EN_ATENCION, EstadoReserva.FINALIZADA):
        adm.toca(f"{teclados.CB_AG_VER}{rids[est]}")
        assert f"Estado: {INDICADOR[est]}" in crudo(adm).splitlines(), crudo(adm)
        assert sin_indicador(crudo(adm)) == []


def test_e2e_reportes_desglosan_por_estado_con_el_indicador_exacto(esc, ana):
    _sembrar(esc, ana)
    adm = bot_c(esc, esc.nuevo_usuario("administrador"))
    adm.toca(teclados.CB_RP_MENU)
    adm.toca(teclados.CB_RP_RANGO)
    adm.escribe("05/03/2030 05/03/2030")
    desglose = [x for x in crudo(adm).splitlines() if x.startswith("- ") and ESTADOS_ESCRITOS.search(x)]
    assert desglose == ["- 🟢 Confirmada: 1", "- 🟡 En atención: 1", "- ✅ Finalizada: 1", "- 🔴 Cancelada: 1"]
    assert utf16(crudo(adm)) <= 4096


@pytest.mark.parametrize(("rol", "esperado"), [
    ("cliente", [("🚗 Reservar turno", "rv:menu"), ("📋 Mis reservas", "mr:menu"),
                 ("💲 Ver servicios y tarifas", "tf:menu"), ("🔎 Ver disponibilidad", "dp:menu")]),
    ("empleado", [("📅 Agenda del día", "ag:hoy"), ("🧽 Atender reservas", "ag:hoy")]),
    ("administrador", [("📅 Agenda del día", "ag:hoy"), ("💲 Servicios y tarifas", "cat:menu"),
                       ("⚙️ Configuración", "cfg:menu"), ("🕒 Horarios y puestos", "hp:menu"),
                       ("👥 Empleados", "emp:menu"), ("📊 Reportes", "rp:menu")]),
])
def test_e2e_cancelar_sin_flujo_muestra_el_menu_principal_del_rol_en_su_orden(esc, rol, esperado):
    bot = bot_c(esc, esc.nuevo_usuario(rol))
    bot.toca(teclados.CB_CANCELAR)  # sin conversacion abierta: menu principal del rol
    assert crudo(bot) == mensajes.MENU_PRINCIPAL == "🏠 Menú principal. Elige una opción:"
    mk = bot.msg.reply_text.call_args.kwargs["reply_markup"]
    assert [(str(b.text), b.callback_data) for f in mk.inline_keyboard for b in f] == esperado


def test_e2e_lista_larga_con_nombres_de_emojis_no_rebasa_4096_unidades_utf16(esc):
    esc.sql("UPDATE servicio SET nombre = :n WHERE id = :s", n="🧽" * 120, s=esc.servicio)
    esc.sql("UPDATE tipo_vehiculo SET nombre = :n WHERE id = :t", n="🚗" * 120, t=esc.tipo)
    adm = bot_c(esc, esc.nuevo_usuario("administrador"))
    for i in range(16):  # 4 puestos x 4 horas: una pagina de agenda llena de emojis
        cli = nombrar(esc, esc.nuevo_usuario("cliente"), "👨‍👩‍👧‍👦" * 17)
        reserva(esc, cli, local(1, 9 + i // 4))
    adm.toca(f"{teclados.CB_AG_DIA}{local(1, 0).date().isoformat()}:0")
    for t in crudos(adm):
        assert utf16(t) <= 4096, utf16(t)
    adm.toca(f"{teclados.CB_AG_DIA}{local(1, 0).date().isoformat()}:1")
    for t in crudos(adm):
        assert utf16(t) <= 4096, utf16(t)
