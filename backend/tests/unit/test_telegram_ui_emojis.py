"""Pruebas de interfaz de la rama feat/ui-emojis (fuera de SPEC: sin marca AC, marca `interfaz`).

Fijan el diseno con comparacion EXACTA (emoji, selector de variacion, tilde y espacio incluidos): indicadores de
estado, menus principales por rol (orden, etiquetas y callback_data), emoji de rol en /start y /demo_rol, tildes de
los menus y emoji de cada aviso al cliente con su limite de 4096 unidades UTF-16 (BR-21). Ademas prueban la
normalizacion `tests.helpers_telegram.TextoVisible` que usan las e2e, para que no oculte diferencias reales.
"""
from __future__ import annotations

import asyncio
from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from telegram.ext import ConversationHandler

from src.interfaces.telegram import emojis, mensajes, teclados
from src.interfaces.telegram.avisos import texto_aviso
from src.interfaces.telegram.handlers.demo import crear_handler_demo
from src.modules.identidad_acceso.application import EstadoInicio, ResultadoInicio
from src.modules.identidad_acceso.application.demo import CambioRolDemoDto
from src.modules.notificaciones.application import TipoAviso
from src.modules.reservas.application import EstadoReserva
from src.shared.contexto import Rol
from tests.helpers_telegram import TextoVisible, normalizar_texto, visibles
from tests.unit.test_telegram_avisos import aviso, enviar
from tests.unit.test_telegram_identidad import LAV, Fake, handlers, mk

pytestmark = pytest.mark.interfaz

BOG = ZoneInfo("America/Bogota")
INICIO = datetime(2030, 3, 5, 10, 0, tzinfo=BOG)
FIN = datetime(2030, 3, 5, 11, 0, tzinfo=BOG)


def utf16(texto: str) -> int:
    """Largo como lo cuenta Telegram (unidades UTF-16: un emoji fuera del BMP vale 2)."""
    return len(texto.encode("utf-16-le")) // 2


def run(coro: Any) -> Any:
    return asyncio.run(coro)


# ================================================================== indicadores de estado
INDICADORES = {
    EstadoReserva.CONFIRMADA: "🟢 Confirmada",
    EstadoReserva.EN_ATENCION: "🟡 En atención",
    EstadoReserva.FINALIZADA: "✅ Finalizada",
    EstadoReserva.CANCELADA: "🔴 Cancelada",
}


def test_cada_estado_tiene_su_indicador_exacto_y_no_hay_estados_sin_indicador():
    assert set(INDICADORES) == set(EstadoReserva)
    for estado, etiqueta in INDICADORES.items():
        assert mensajes.mr_estado(estado.value) == etiqueta
    assert len(set(INDICADORES.values())) == 4  # ninguno repetido


@pytest.mark.parametrize("estado", list(EstadoReserva))
def test_el_mismo_indicador_en_lista_detalle_y_agenda(estado):
    etiqueta = INDICADORES[estado]
    assert mensajes.mr_linea(1, INICIO, "Lavado", "Auto", estado.value, Decimal("15000")) == (
        f"1. 05/03/2030 10:00 - Lavado (Auto) - {etiqueta} - $15.000")
    detalle = mensajes.mr_detalle("Lavado", "Auto", INICIO, FIN, 60, Decimal("15000"), estado.value, None)
    assert f"Estado: {etiqueta}" in detalle.splitlines()
    assert mensajes.ag_linea(INICIO, FIN, "Lavado", "Auto", "Ana", estado.value) == (
        f"10:00-11:00 · Lavado · Auto · Ana · {etiqueta}")
    ag_det = mensajes.ag_detalle("Ana", "Auto", "Lavado", INICIO, FIN, 60, Decimal("15000"), estado.value, "x")
    assert f"Estado: {etiqueta}" in ag_det.splitlines()


def test_un_estado_desconocido_se_muestra_con_circulo_blanco_y_no_con_otro_indicador():
    assert mensajes.mr_estado("otro") == "⚪ Desconocido"


# ================================================================== menus principales
MENUS = {
    Rol.CLIENTE: [
        [("🚗 Reservar turno", "rv:menu"), ("📋 Mis reservas", "mr:menu")],
        [("💲 Ver servicios y tarifas", "tf:menu")],
        [("🔎 Ver disponibilidad", "dp:menu")],
    ],
    Rol.EMPLEADO: [
        [("📅 Agenda del día", "ag:hoy"), ("🧽 Atender reservas", "ag:hoy")],
    ],
    Rol.ADMINISTRADOR: [
        [("📅 Agenda del día", "ag:hoy"), ("💲 Servicios y tarifas", "cat:menu")],
        [("⚙️ Configuración", "cfg:menu"), ("🕒 Horarios y puestos", "hp:menu")],
        [("👥 Empleados", "emp:menu"), ("📊 Reportes", "rp:menu")],
    ],
}


def _menu(rol: Rol) -> list[list[tuple[str, str]]]:
    return [[(b.text, b.callback_data) for b in fila] for fila in teclados.menu_por_rol(rol).inline_keyboard]


@pytest.mark.parametrize("rol", list(Rol))
def test_menu_principal_conserva_orden_etiquetas_y_callback_data(rol):
    assert _menu(rol) == MENUS[rol]
    # el orden plano es el de mensajes.MENU (el de antes de los emojis) y ninguna opcion es "proximamente"
    planos = [t for fila in MENUS[rol] for t, _ in fila]
    assert [normalizar_texto(t) for t in planos] == [normalizar_texto(t) for _, t in mensajes.MENU[rol]]
    assert not any("próximamente" in t or "proximamente" in t for t in planos)


@pytest.mark.parametrize(("rol", "con_tilde"), [
    (Rol.EMPLEADO, ["Agenda del día"]),
    (Rol.ADMINISTRADOR, ["Agenda del día", "Configuración"]),
])
def test_los_menus_principales_se_escriben_con_tilde(rol, con_tilde):
    textos = [t for _, t in mensajes.MENU[rol]]
    for t in con_tilde:
        assert t in textos
        assert t.replace("í", "i").replace("ó", "o") not in textos
    assert mensajes.MENU_PRINCIPAL == "🏠 Menú principal. Elige una opción:"


def test_los_botones_comunes_llevan_su_emoji():
    assert (teclados.CANCELAR, teclados.ANTERIOR, teclados.SIGUIENTE, teclados.VOLVER, teclados.REINTENTAR,
            teclados.ACTUALIZAR) == ("❌ Cancelar", "◀️ Anterior", "Siguiente ▶️", "◀️ Volver", "🔁 Reintentar",
                                     "🔄 Actualizar")


# ================================================================== emoji de rol en /start y /demo_rol
ROLES = {Rol.CLIENTE: "🚗 cliente", Rol.EMPLEADO: "🧽 empleado", Rol.ADMINISTRADOR: "👑 administrador"}


def test_cada_rol_tiene_su_emoji():
    assert (emojis.ROL_CLIENTE, emojis.ROL_EMPLEADO, emojis.ROL_ADMINISTRADOR) == ("🚗", "🧽", "👑")
    for rol, texto in ROLES.items():
        assert mensajes.rol_texto(rol) == texto


@pytest.mark.parametrize("rol", list(Rol))
def test_start_saluda_con_el_emoji_del_rol_y_muestra_su_menu(rol):
    f = Fake()
    f.inicio = ResultadoInicio(EstadoInicio.RECONOCIDO, LAV, uuid4(), "Ana", rol)
    u, c, m, _ = mk(args=[str(LAV)])
    assert run(handlers(f)["start"](u, c)) == ConversationHandler.END
    (llamada,) = m.reply_text.call_args_list
    assert llamada.args[0] == f"👋 Hola, Ana. Tu rol en este lavadero es {ROLES[rol]}. Elige una opción:"
    kb = llamada.kwargs["reply_markup"]
    assert [[(b.text, b.callback_data) for b in fila] for fila in kb.inline_keyboard] == MENUS[rol]


def test_registro_nuevo_saluda_con_el_emoji_del_rol_cliente():
    assert mensajes.bienvenida("Ana", Rol.CLIENTE, nuevo=True) == (
        "✅ Listo, Ana. Quedaste registrado. Tu rol en este lavadero es 🚗 cliente. Elige una opción:")
    assert mensajes.bienvenida(None, Rol.ADMINISTRADOR) == (
        "👋 Hola. Tu rol en este lavadero es 👑 administrador. Elige una opción:")


class _CambioFalso:
    def __init__(self, anterior: Rol, nuevo: Rol) -> None:
        self.anterior, self.nuevo = anterior, nuevo

    def __call__(self, telegram_id: int, rol: str) -> CambioRolDemoDto:
        return CambioRolDemoDto(uuid4(), uuid4(), self.anterior, self.nuevo)


@pytest.mark.parametrize("anterior", list(Rol))
@pytest.mark.parametrize("nuevo", list(Rol))
def test_demo_rol_nombra_ambos_roles_con_su_emoji(anterior, nuevo):
    respuestas: list[str] = []

    async def reply_text(texto: str, **_: Any) -> None:
        respuestas.append(texto)

    update = SimpleNamespace(effective_user=SimpleNamespace(id=1), message=SimpleNamespace(reply_text=reply_text))
    run(crear_handler_demo(_CambioFalso(anterior, nuevo)).callback(update, SimpleNamespace(args=[nuevo.value])))
    assert respuestas == [f"✅ Listo. Tu rol pasó de {ROLES[anterior]} a {ROLES[nuevo]}."]


# ================================================================== avisos al cliente (SPEC-005)
PRIMERA_LINEA = {
    TipoAviso.CONFIRMACION: "✅ Tu reserva quedó confirmada.",
    TipoAviso.RECORDATORIO_1: "⏰ Recordatorio de tu reserva.",
    TipoAviso.RECORDATORIO_2: "⏰ Recordatorio de tu reserva.",
    TipoAviso.CAMBIO: "🔄 Tu reserva cambió de fecha.",
    TipoAviso.CANCELACION: "❌ Tu reserva fue cancelada.",
}


@pytest.mark.parametrize("tipo", list(TipoAviso))
def test_cada_aviso_lleva_su_emoji_y_sus_campos_con_emoji(tipo):
    resultado, bot = enviar(aviso(tipo))
    ((_, texto),) = bot.enviados
    lineas = texto.splitlines()
    fecha = "Nueva fecha" if tipo is TipoAviso.CAMBIO else "Fecha"
    esperado = [PRIMERA_LINEA[tipo], "🏪 Lavadero: Lavadero Centro", "🧽 Servicio: Lavado completo",
                "🚗 Vehículo: Auto", f"📆 {fecha}: 24/11/2026 10:00"]
    if tipo is TipoAviso.CONFIRMACION:
        esperado.append("💲 Precio: $15.000")
    assert lineas == esperado


@pytest.mark.parametrize("tipo", list(TipoAviso))
@pytest.mark.parametrize("relleno", ["A", "🚗", "👨‍👩‍👧‍👦"])
def test_ningun_aviso_rebasa_4096_unidades_utf16_aun_con_nombres_enormes_de_emojis(tipo, relleno):
    enorme = relleno * 5000  # 5 000 a 55 000 unidades UTF-16 por campo
    a = aviso(tipo, lavadero_nombre=enorme, servicio_nombre=enorme, tipo_vehiculo_nombre=enorme,
              precio=Decimal("999999999.99"))
    texto = texto_aviso(a)
    assert utf16(texto) <= 4096, utf16(texto)
    assert texto.startswith(PRIMERA_LINEA[tipo] + "\n")


# ================================================================== la normalizacion de las e2e no oculta errores
def test_normalizar_quita_emoji_selector_acentos_y_el_espacio_que_deja_el_emoji():
    assert normalizar_texto("🟢 Confirmada") == "Confirmada"
    assert normalizar_texto("Estado: 🟡 En atención") == "Estado: En atencion"
    assert normalizar_texto("◀️ Anterior") == normalizar_texto("◀ Anterior") == "Anterior"
    assert normalizar_texto("Siguiente ▶️") == "Siguiente"
    assert normalizar_texto("📋 Revisa tu reserva:\n🚗 Vehículo: Auto") == "Revisa tu reserva:\nVehiculo: Auto"
    assert normalizar_texto("10:00 · Lavado") == "10:00 · Lavado"  # puntos y signos no se tocan


def test_texto_visible_ignora_el_adorno_solo_si_el_esperado_no_trae_emoji():
    t = TextoVisible("🟢 Confirmada")
    assert t == "Confirmada" and "Confirmada" == t and t == "🟢 Confirmada"
    assert t != "🔴 Confirmada"  # esperado con emoji: comparacion exacta
    assert t != "Cancelada" and "Cancelada" not in t and not t.startswith("Cancel")
    assert TextoVisible("❌ Cancelar") == "Cancelar"
    assert visibles(["🔁 Reintentar", "❌ Cancelar"]) == ["Reintentar", "Cancelar"]
    assert visibles(["🔁 Reintentar", "❌ Cancelar"]) != ["Cancelar", "Reintentar"]  # el orden sigue contando
    assert "Cancelar" in visibles(["❌ Cancelar"]) and "Volver" not in visibles(["❌ Cancelar"])
    assert TextoVisible("⚠️ Ese servicio ya no está disponible.") == "Ese servicio ya no esta disponible."
    assert TextoVisible("⚠️ Ese servicio ya no está disponible.") != "Ese servicio ya esta disponible."
