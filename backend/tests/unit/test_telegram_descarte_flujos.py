"""Descarte central de flujos de texto (BUG-012-02): abrir otra pantalla o flujo descarta los pasos pendientes de
las demas conversaciones (datos de `user_data` y estado de la `ConversationHandler`), sin tocar el flujo propio."""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from telegram.ext import CallbackQueryHandler, CommandHandler, ConversationHandler

from src.interfaces.telegram.handlers import navegacion
from src.interfaces.telegram.handlers.admin import crear_handlers_admin
from src.interfaces.telegram.handlers.agenda import crear_handlers_agenda
from src.interfaces.telegram.handlers.disponibilidad import crear_handlers_disponibilidad
from src.interfaces.telegram.handlers.empleados import crear_handlers_empleados
from src.interfaces.telegram.handlers.horarios_puestos import crear_handlers_horarios_puestos
from src.interfaces.telegram.handlers.mis_reservas import crear_handlers_mis_reservas
from src.interfaces.telegram.handlers.reportes import crear_handlers_reportes
from src.interfaces.telegram.handlers.reservas import crear_handlers_reservas
from src.interfaces.telegram.handlers.servicios import crear_handlers_servicios
from src.interfaces.telegram.handlers.tipos_tarifas import crear_handlers_tipos_tarifas

CLAVE = (7, 7)
FLUJOS = navegacion.CONVERSACIONES  # nombre de conversacion -> clave de user_data
PASO = 3  # un estado cualquiera de texto pendiente


def _conv(nombre: str) -> ConversationHandler:
    async def paso(update: Any, context: Any) -> int:
        return PASO

    return ConversationHandler(
        entry_points=[CommandHandler("x", paso)], states={PASO: [CommandHandler("y", paso)]}, fallbacks=[],
        name=nombre,
    )


def _escenario() -> tuple[Any, Any, dict[str, ConversationHandler]]:
    convs = {nombre: _conv(nombre) for nombre in FLUJOS}
    for c in convs.values():
        c._conversations[CLAVE] = PASO
    update = SimpleNamespace(effective_user=SimpleNamespace(id=7), effective_chat=SimpleNamespace(id=7))
    user_data = {clave: {"paso": "texto pendiente"} for clave in FLUJOS.values()}
    user_data["lavadero_activo"] = "L"
    context = SimpleNamespace(
        user_data=user_data, application=SimpleNamespace(handlers={0: list(convs.values())}),
    )
    return update, context, convs


def test_los_ocho_flujos_con_estado_estan_registrados() -> None:
    assert FLUJOS == {
        "cfg": "cfg_flujo", "emp": "emp_flujo", "srv": "srv_flujo", "cat": "cat_flujo", "hp": "hp_flujo",
        "rv": "rv_flujo", "ag": "ag_flujo", "rp": "rp_flujo",  # SPEC-014: rango de fechas de los reportes
    }


@pytest.mark.ac("AC-012-11")
@pytest.mark.parametrize("abierto", list(FLUJOS))
def test_abrir_un_flujo_descarta_los_otros_y_conserva_el_propio(abierto: str) -> None:
    update, context, convs = _escenario()
    navegacion.abrir_pantalla(update, context, abierto)
    for nombre, clave in FLUJOS.items():
        if nombre == abierto:  # los pasos intermedios del propio flujo no se descartan
            assert context.user_data[clave] == {"paso": "texto pendiente"}
            assert convs[nombre]._conversations.get(CLAVE) == PASO
        else:
            assert clave not in context.user_data, nombre
            assert CLAVE not in convs[nombre]._conversations, nombre
    assert context.user_data["lavadero_activo"] == "L"  # el resto de la sesion no se toca


@pytest.mark.ac("AC-012-11")
@pytest.mark.parametrize("pendiente", list(FLUJOS))
def test_abrir_una_pantalla_sin_flujo_descarta_cada_flujo_pendiente(pendiente: str) -> None:
    update, context, convs = _escenario()  # p. ej. Ver servicios y tarifas / Mis reservas / /start
    navegacion.abrir_pantalla(update, context)
    assert FLUJOS[pendiente] not in context.user_data
    assert CLAVE not in convs[pendiente]._conversations


def test_sin_aplicacion_solo_se_descartan_los_datos() -> None:
    update, context, _ = _escenario()
    del context.application
    navegacion.abrir_pantalla(update, context, "hp")
    assert "srv_flujo" not in context.user_data and context.user_data["hp_flujo"]


def test_no_cierra_conversaciones_ajenas_a_los_flujos_ni_de_otro_usuario() -> None:
    update, context, convs = _escenario()
    registro = _conv("registro")  # p. ej. /start: no es un flujo del catalogo
    registro._conversations[CLAVE] = PASO
    otro = (8, 8)
    convs["srv"]._conversations[otro] = PASO
    context.application.handlers[0].append(registro)
    navegacion.abrir_pantalla(update, context, "hp")
    assert registro._conversations[CLAVE] == PASO and convs["srv"]._conversations[otro] == PASO


def test_entrada_descarta_antes_de_atender_el_boton() -> None:
    import asyncio

    update, context, convs = _escenario()
    vistos: list[bool] = []

    async def abrir(update: Any, context: Any) -> int:
        vistos.append("srv_flujo" in context.user_data)  # ya descartado cuando corre el handler
        context.user_data["hp_flujo"] = {"actual": 3}  # y el flujo nuevo fija su propio estado
        return 9

    assert asyncio.run(navegacion.entrada("hp", abrir)(update, context)) == 9
    assert vistos == [False] and context.user_data["hp_flujo"] == {"actual": 3}
    assert CLAVE not in convs["srv"]._conversations


# Cableado: cada conversacion lleva su nombre y TODOS sus botones pasan por el descarte central.
def _crear() -> dict[str, ConversationHandler]:
    m = MagicMock()
    return {
        "cfg": crear_handlers_admin(m, m)[0],
        "emp": crear_handlers_empleados(m)[0],
        "srv": crear_handlers_servicios(m, m)[0],
        "cat": crear_handlers_tipos_tarifas(m, m)[0],
        "hp": crear_handlers_horarios_puestos(m, m, m)[0],
        "rv": crear_handlers_reservas(m, m, m, m, None)[0],
        "ag": crear_handlers_agenda(m, m)[0],  # SPEC-007
        "rp": crear_handlers_reportes(m, m)[0],  # SPEC-014
    }


@pytest.mark.parametrize("nombre", list(FLUJOS))
def test_cada_conversacion_esta_cableada_al_descarte_central(nombre: str) -> None:
    conv = _crear()[nombre]
    assert conv.name == nombre
    entradas = [h for h in conv.entry_points if isinstance(h, CallbackQueryHandler)]
    assert entradas
    for grupo in (conv.entry_points, *conv.states.values(), conv.fallbacks):
        for h in grupo:
            if isinstance(h, CallbackQueryHandler):
                assert getattr(h.callback, "propio", None) == nombre, h.pattern


# SPEC-004 (modificar y cancelar) no tiene paso de texto, pero todos sus botones tambien pasan por el descarte
# central: abrir "Modificar fecha" o "Cancelar esta reserva" no deja vivo un paso de texto de otra conversacion.
@pytest.mark.ac("AC-012-11")
def test_todos_los_botones_de_mis_reservas_pasan_por_el_descarte_central() -> None:
    m = MagicMock()
    handlers = crear_handlers_mis_reservas(m, m, m, None)
    assert len(handlers) >= 12
    for h in handlers:
        assert isinstance(h, CallbackQueryHandler)
        assert hasattr(h.callback, "propio"), h.pattern  # envuelto por navegacion.entrada


@pytest.mark.ac("AC-012-11")
@pytest.mark.parametrize("boton", ["mr:mod:", "mr:cx:", "mr:cok:", "mr:mok:", "mr:menu"])
@pytest.mark.parametrize("pendiente", list(FLUJOS))
def test_abrir_modificar_o_cancelar_descarta_cada_flujo_de_texto_pendiente(boton: str, pendiente: str) -> None:
    import asyncio
    import re
    from uuid import uuid4

    m = MagicMock()
    update, context, convs = _escenario()
    handlers = crear_handlers_mis_reservas(m, m, m, None)
    dato = f"{boton}{uuid4()}" if boton != "mr:menu" else boton
    if boton == "mr:mok:":
        dato += ":202611241100"
    h = next(x for x in handlers if re.match(x.pattern, dato))
    update.callback_query = SimpleNamespace(data=dato, answer=AsyncMock())
    update.effective_message = SimpleNamespace(reply_text=AsyncMock())
    try:
        asyncio.run(h.callback(update, context))
    except Exception:  # los casos de uso son MagicMock: solo interesa el descarte, que ocurre antes
        pass
    assert FLUJOS[pendiente] not in context.user_data
    assert CLAVE not in convs[pendiente]._conversations


@pytest.mark.ac("AC-007-17")
@pytest.mark.parametrize("boton", ["ag:hoy", "ag:d:2026-11-24:0", "ag:ver:", "ag:ini:", "ag:fin:"])
@pytest.mark.parametrize("pendiente", [n for n in FLUJOS if n != "ag"])
def test_abrir_la_agenda_descarta_los_flujos_de_texto_de_otras_conversaciones(
    boton: str, pendiente: str
) -> None:
    import asyncio
    import re
    from uuid import uuid4

    m = MagicMock()
    update, context, convs = _escenario()
    conv = crear_handlers_agenda(m, m)[0]
    dato = f"{boton}{uuid4()}" if boton.endswith(":") and boton != "ag:d:" else boton
    h = next(x for x in conv.entry_points if re.match(x.pattern, dato))
    update.callback_query = SimpleNamespace(data=dato, answer=AsyncMock())
    update.effective_message = SimpleNamespace(reply_text=AsyncMock())
    try:
        asyncio.run(h.callback(update, context))
    except Exception:  # casos de uso MagicMock
        pass
    assert FLUJOS[pendiente] not in context.user_data
    assert CLAVE not in convs[pendiente]._conversations


@pytest.mark.ac("AC-008-14")
@pytest.mark.parametrize(
    "boton",
    ["ag:mod:", "ag:cx:", "ag:cok:", "ag:mok:", "ag:md:2026-11-24", "ag:mdp:1", "ag:h:1030", "ag:hp:0", "ag:a:0"],
)
@pytest.mark.parametrize("pendiente", [n for n in FLUJOS if n != "ag"])
def test_los_botones_de_gestion_del_administrador_descartan_los_flujos_de_texto(boton: str, pendiente: str) -> None:
    """SPEC-008: modificar y cancelar desde la agenda pasan por el descarte central de la conversacion `ag`."""
    import asyncio
    import re
    from uuid import uuid4

    m = MagicMock()
    update, context, convs = _escenario()
    conv = crear_handlers_agenda(m, m, m, None)[0]
    dato = f"{boton}{uuid4()}" if boton.endswith(":") else boton
    if boton == "ag:mok:":
        dato += ":202611241030"
    h = next(x for x in conv.entry_points if re.match(x.pattern, dato))
    assert getattr(h.callback, "propio", None) == "ag"
    update.callback_query = SimpleNamespace(data=dato, answer=AsyncMock())
    update.effective_message = SimpleNamespace(reply_text=AsyncMock())
    try:
        asyncio.run(h.callback(update, context))
    except Exception:  # casos de uso MagicMock
        pass
    assert FLUJOS[pendiente] not in context.user_data
    assert CLAVE not in convs[pendiente]._conversations


@pytest.mark.ac("AC-007-17")
def test_abrir_otra_fecha_conserva_su_propio_flujo_y_descarta_los_demas() -> None:
    import asyncio
    from unittest.mock import AsyncMock as AM

    from src.shared.contexto import Contexto, Rol

    update, context, convs = _escenario()
    m = MagicMock()
    m.resolver_contexto = lambda tid, lav: Contexto(7, lav, Rol.EMPLEADO)  # type: ignore[assignment]
    update.callback_query = SimpleNamespace(data="ag:otra", answer=AM())
    update.effective_message = SimpleNamespace(reply_text=AM())
    update.effective_user = SimpleNamespace(id=7)
    context.user_data["lavadero_activo"] = "00000000-0000-0000-0000-000000000001"
    conv = crear_handlers_agenda(m, m)[0]
    h = next(x for x in conv.entry_points if x.pattern.match("ag:otra"))
    asyncio.run(h.callback(update, context))
    assert context.user_data["ag_flujo"] == {"paso": "fecha"}  # el flujo recien abierto conserva su estado
    for nombre, clave in FLUJOS.items():
        if nombre != "ag":
            assert clave not in context.user_data, nombre
            assert CLAVE not in convs[nombre]._conversations


# SPEC-014: "Rango de fechas" es un paso de texto propio (`rp`); sus botones pasan por el descarte central.
@pytest.mark.ac("AC-014-17")
@pytest.mark.parametrize("boton", ["rp:menu", "rp:p:hoy", "rp:rango", "rp:r:20261101:20261125:0"])
@pytest.mark.parametrize("pendiente", [n for n in FLUJOS if n != "rp"])
def test_abrir_reportes_descarta_los_flujos_de_texto_de_otras_conversaciones(boton: str, pendiente: str) -> None:
    import asyncio
    import re

    m = MagicMock()
    update, context, convs = _escenario()
    conv = crear_handlers_reportes(m, m)[0]
    h = next(x for x in conv.entry_points if re.match(x.pattern, boton))
    update.callback_query = SimpleNamespace(data=boton, answer=AsyncMock())
    update.effective_message = SimpleNamespace(reply_text=AsyncMock())
    try:
        asyncio.run(h.callback(update, context))
    except Exception:  # casos de uso MagicMock
        pass
    assert FLUJOS[pendiente] not in context.user_data
    assert CLAVE not in convs[pendiente]._conversations


@pytest.mark.ac("AC-014-17")
def test_abrir_rango_de_fechas_conserva_su_propio_flujo_y_descarta_los_demas() -> None:
    import asyncio

    from src.shared.contexto import Contexto, Rol

    update, context, convs = _escenario()
    m = MagicMock()
    m.resolver_contexto = lambda tid, lav: Contexto(7, lav, Rol.ADMINISTRADOR)  # type: ignore[assignment]
    update.callback_query = SimpleNamespace(data="rp:rango", answer=AsyncMock())
    update.effective_message = SimpleNamespace(reply_text=AsyncMock())
    context.user_data["lavadero_activo"] = "00000000-0000-0000-0000-000000000001"
    conv = crear_handlers_reportes(m, m)[0]
    h = next(x for x in conv.entry_points if x.pattern.match("rp:rango"))
    asyncio.run(h.callback(update, context))
    assert context.user_data["rp_flujo"] == {"paso": "rango"}
    for nombre, clave in FLUJOS.items():
        if nombre != "rp":
            assert clave not in context.user_data, nombre
            assert CLAVE not in convs[nombre]._conversations


# SPEC-002: "Ver disponibilidad" no tiene paso de texto, pero todos sus botones pasan por el descarte central.
@pytest.mark.ac("AC-002-15")
def test_todos_los_botones_de_disponibilidad_pasan_por_el_descarte_central() -> None:
    m = MagicMock()
    handlers = crear_handlers_disponibilidad(m, m, m, m, None)
    assert len(handlers) == 4
    for h in handlers:
        assert isinstance(h, CallbackQueryHandler)
        assert getattr(h.callback, "propio", "x") is None, h.pattern  # envuelto por navegacion.entrada


@pytest.mark.ac("AC-002-15")
@pytest.mark.parametrize("boton", ["dp:menu", "dp:sp:1", "dp:f:", "dp:d:"])
@pytest.mark.parametrize("pendiente", list(FLUJOS))
def test_abrir_ver_disponibilidad_descarta_cada_flujo_de_texto_pendiente(boton: str, pendiente: str) -> None:
    import asyncio
    import re
    from uuid import uuid4

    m = MagicMock()
    update, context, convs = _escenario()
    handlers = crear_handlers_disponibilidad(m, m, m, m, None)
    dato = {"dp:f:": f"dp:f:{uuid4()}:0", "dp:d:": f"dp:d:{uuid4()}:2026-11-24"}.get(boton, boton)
    h = next(x for x in handlers if re.match(x.pattern, dato))
    update.callback_query = SimpleNamespace(data=dato, answer=AsyncMock())
    update.effective_message = SimpleNamespace(reply_text=AsyncMock())
    try:
        asyncio.run(h.callback(update, context))
    except Exception:  # casos de uso MagicMock: solo interesa el descarte, que ocurre antes
        pass
    assert FLUJOS[pendiente] not in context.user_data
    assert CLAVE not in convs[pendiente]._conversations
