"""E2E SPEC-012 (Duracion y capacidad): handlers REALES de Horarios y puestos (`hp:*`), Servicios (`srv:*`) y
Configuracion (`cfg:*`) con Update falso + casos de uso reales + PostgreSQL real. Cada prueba verifica el estado
persistido, no solo el mensaje. Arnes y comprobaciones transversales (sin UUID, callback_data <= 64 bytes, mensajes
<= 4096, sin mojibake): `tests/lote_a_helpers.py`. Reloj falso: lunes 2030-03-04 08:00 Bogota.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.handlers import comun
from src.interfaces.telegram.handlers.admin import CONF_HORARIO, DIA, TRAMOS
from src.interfaces.telegram.handlers.admin import FLUJO as CFG_FLUJO
from src.interfaces.telegram.handlers.admin import MENU as CFG_MENU
from src.interfaces.telegram.handlers.horarios_puestos import FLUJO as HP_FLUJO
from src.interfaces.telegram.handlers.horarios_puestos import P_CONF, P_VALOR
from src.interfaces.telegram.handlers.servicios import DETALLE, E_CAMPO, E_CONF, E_VALOR, LISTA
from src.interfaces.telegram.handlers.servicios import FLUJO as SRV_FLUJO
from src.interfaces.telegram.handlers.servicios import MENU as SRV_MENU
from src.modules.catalogo.application import EditarServicioCmd
from src.modules.catalogo.domain.errores import ErrorGuardado as ErrorGuardadoCatalogo
from src.modules.configuracion.application import ConfigurarPuestosCmd, ErrorGuardado
from src.modules.reservas.application import SinCupo
from src.shared.contexto import Rol
from src.shared.errores import NoAutorizado
from tests.lote_a_helpers import (
    END,
    Bot,
    bot_de,
    duracion_en_bd,
    foto_reservas,
    puestos_en_bd,
    reserva,
    servicio,
    tg_de,
)
from tests.spec003_helpers import Escenario, crear_escenario, local


@pytest.fixture
def esc(engine):
    e = crear_escenario(engine, puestos=3)
    yield e
    e.limpiar()


@pytest.fixture
def admin(esc):
    return esc.nuevo_usuario("administrador")


# ------------------------------------------------------------------ ayudas
class Espia:
    """Envuelve ConsultarSobrecupo para saber si la interfaz lo consulta y con que valor."""

    def __init__(self, real) -> None:
        self.real, self.llamadas = real, []

    def __call__(self, ctx, puestos):
        self.llamadas.append(puestos)
        return self.real(ctx, puestos)


def cambiar_puestos(bot: Bot, valor: str) -> None:
    assert bot.toca(teclados.CB_HP_MENU) == END
    assert bot.toca(teclados.CB_HP_PUESTOS) == P_VALOR
    assert bot.escribe(valor) == P_CONF


def guardar_puestos(bot: Bot, valor: str) -> str:
    cambiar_puestos(bot, valor)
    assert bot.toca(teclados.CB_HP_OK) == END
    return bot.texto


def sembrar_franja(esc: Escenario, inicio, n: int, estado: str = "confirmada", dur: int = 30, lav=None) -> None:
    for _ in range(n):
        reserva(esc, esc.cliente if lav is None else esc.nuevo_usuario("cliente", lav), inicio, estado=estado,
                dur=dur, lav=lav)


def editar_duracion_ui(bot: Bot, sid, valor: str) -> int | None:
    """hp:menu -> Duracion de servicios (atajo) -> servicio -> Editar -> Duracion -> valor."""
    assert bot.toca(teclados.CB_HP_MENU) == END
    assert teclados.CB_SRV_LISTA in bot.botones
    assert bot.toca(teclados.CB_SRV_LISTA) == LISTA
    assert bot.toca(f"{teclados.CB_SRV_VER}{sid}") == DETALLE
    assert bot.toca(f"{teclados.CB_SRV_EDITAR}{sid}") == E_CAMPO
    assert bot.toca(f"{teclados.CB_SRV_CAMPO}d") == E_VALOR
    return bot.escribe(valor)


def horario_en_bd(esc: Escenario) -> list[tuple]:
    with esc.engine.connect() as cx:
        return [tuple(r) for r in cx.execute(text(
            "SELECT dia_semana, apertura::text, cierre::text FROM horario_atencion WHERE lavadero_id = :l "
            "ORDER BY dia_semana, apertura"), {"l": esc.lav}).all()]


DIAS = mensajes.DIAS_SEMANA


# ================================================================== AC-012-01 duracion de un servicio
@pytest.mark.ac("AC-012-01")
@pytest.mark.parametrize(("minutos", "franjas"), [(45, 2), (60, 2), (61, 3), (30, 1), (1, 1), (120, 4)])
def test_e2e_duracion_valida_se_guarda_y_la_reserva_ocupa_ceil_franjas(esc, admin, minutos, franjas):
    sid = servicio(esc, "Encerado", 60)
    esc.tarifa(sid, esc.tipo)
    bot = bot_de(esc, admin)
    assert editar_duracion_ui(bot, sid, str(minutos)) == E_CONF
    assert f"{minutos} min" in bot.texto  # el resumen muestra el valor nuevo
    assert duracion_en_bd(esc, sid) == 60  # nada se guarda hasta confirmar
    assert bot.toca(teclados.CB_SRV_OK_EDITAR) == SRV_MENU
    assert duracion_en_bd(esc, sid) == minutos
    par = esc.catalogo.lectura.par(esc.lav, sid, esc.tipo)
    assert par.servicio.duracion_min == minutos
    # El calculo de franjas usa ceil(duracion/30): una reserva REAL nueva ocupa esas franjas.
    r = esc.confirmar(local(1, 9), servicio=sid).reserva
    fila = next(f for f in foto_reservas(esc) if f[0] == r.id)
    assert (fila[6], fila[7]) == (franjas, minutos)  # franjas, duracion_minutos
    assert fila[5] - fila[4] == timedelta(minutes=30 * franjas)  # DEC-041: fin = inicio + franjas x 30 min


@pytest.mark.ac("AC-012-01")
def test_e2e_duracion_maxima_1440_es_valida_y_1441_se_rechaza(esc, admin):
    sid = servicio(esc, "Largo", 60)
    bot = bot_de(esc, admin)
    assert editar_duracion_ui(bot, sid, "1440") == E_CONF
    assert bot.toca(teclados.CB_SRV_OK_EDITAR) == SRV_MENU
    assert duracion_en_bd(esc, sid) == 1440
    assert editar_duracion_ui(bot, sid, "1441") == E_VALOR
    assert duracion_en_bd(esc, sid) == 1440


@pytest.mark.ac("AC-012-01")
def test_e2e_horarios_y_puestos_ofrece_el_atajo_a_la_duracion_y_el_menu_es_el_de_la_spec(esc, admin):
    bot = bot_de(esc, admin)
    assert bot.toca(teclados.CB_HP_MENU) == END
    assert bot.texto == mensajes.hp_menu(3)
    assert bot.etiquetas == ["Puestos", "Horario de atención", "Duración de servicios", "Cancelar"]
    assert bot.botones == [teclados.CB_HP_PUESTOS, teclados.CB_CFG_HORARIO, teclados.CB_SRV_LISTA,
                           teclados.CB_CANCELAR]


# ================================================================== AC-012-02 duracion invalida
@pytest.mark.ac("AC-012-02")
@pytest.mark.parametrize("valor", ["0", "-5", "45.5", "45,5", "", "   ", "abc", "1441", "1e2", "٤٥", "99999999999"])
def test_e2e_duracion_invalida_se_rechaza_conserva_el_valor_y_vuelve_a_pedirlo(esc, admin, valor):
    sid = servicio(esc, "Lavado", 45)
    bot = bot_de(esc, admin)
    assert editar_duracion_ui(bot, sid, valor) == E_VALOR  # sigue pidiendo el valor
    assert mensajes.SRV_PEDIR_DURACION in bot.texto  # se vuelve a pedir
    assert not bot.hay_handler(data=teclados.CB_SRV_OK_EDITAR)  # no hay confirmacion posible
    assert duracion_en_bd(esc, sid) == 45
    # un valor correcto despues si se acepta (el flujo no quedo roto)
    assert bot.escribe("50") == E_CONF
    assert bot.toca(teclados.CB_SRV_OK_EDITAR) == SRV_MENU
    assert duracion_en_bd(esc, sid) == 50


# ================================================================== AC-012-03 reducir con reservas
@pytest.mark.ac("AC-012-03")
def test_e2e_reducir_puestos_advierte_antes_y_despues_sin_tocar_las_reservas(esc, admin):
    sembrar_franja(esc, local(1, 10), 3, dur=60)  # 10:00 y 10:30 con 3 activas
    sembrar_franja(esc, local(1, 12), 1)  # 12:00 con 1 activa
    antes = foto_reservas(esc)
    assert len(antes) == 4
    bot = bot_de(esc, admin)
    cambiar_puestos(bot, "2")
    # advertencia ANTES de guardar: hora y numero de reservas de cada franja en sobrecupo
    assert "quedarían en sobrecupo" in bot.texto
    assert "- 05/03/2030 10:00: 3 reservas" in bot.texto
    assert "- 05/03/2030 10:30: 3 reservas" in bot.texto
    assert "12:00" not in bot.texto
    assert "no se cancelan ni se modifican" in bot.texto
    assert puestos_en_bd(esc) == 3  # nada guardado aun
    assert bot.toca(teclados.CB_HP_OK) == END
    # advertencia DESPUES de guardar
    assert puestos_en_bd(esc) == 2
    assert "Los puestos pasaron de 3 a 2" in bot.texto
    assert "quedaron en sobrecupo" in bot.texto
    assert "- 05/03/2030 10:00: 3 reservas" in bot.texto
    # las reservas siguen intactas y confirmadas
    assert foto_reservas(esc) == antes
    assert {f[9] for f in foto_reservas(esc)} == {"confirmada"}


@pytest.mark.ac("AC-012-03")
def test_e2e_reducir_con_exactamente_los_nuevos_puestos_no_advierte(esc, admin):
    sembrar_franja(esc, local(1, 10), 3)
    bot = bot_de(esc, admin)
    cambiar_puestos(bot, "3")  # mismo valor: sin advertencia
    assert "sobrecupo" not in bot.texto
    bot.toca(teclados.CB_CANCELAR)
    cambiar_puestos(bot, "4")  # aumentar: sin advertencia
    assert "sobrecupo" not in bot.texto


@pytest.mark.ac("AC-012-03")
def test_e2e_aviso_lista_como_maximo_10_franjas_y_resume_el_resto(esc, admin):
    esc.sql("UPDATE lavadero SET puestos = 2 WHERE id = :l", l=esc.lav)
    base = local(1, 8)
    for i in range(13):  # 13 franjas de 30 min con 2 activas cada una
        sembrar_franja(esc, base + timedelta(minutes=30 * i), 2)
    antes = foto_reservas(esc)
    bot = bot_de(esc, admin)
    cambiar_puestos(bot, "1")
    lineas = [x for x in bot.texto.splitlines() if x.startswith("- ")]
    assert len(lineas) == 10
    assert lineas[0] == "- 05/03/2030 08:00: 2 reservas"
    assert "... y 3 más." in bot.texto
    assert len(bot.texto) <= 4096
    bot.toca(teclados.CB_HP_OK)
    assert len([x for x in bot.texto.splitlines() if x.startswith("- ")]) == 10
    assert "... y 3 más." in bot.texto
    assert puestos_en_bd(esc) == 1
    assert foto_reservas(esc) == antes


# ================================================================== AC-012-04 puestos invalidos
@pytest.mark.ac("AC-012-04")
@pytest.mark.parametrize("valor", ["0", "-1", "2.5", "2,5", "", "   ", "abc", "51", "1e1", "100", "+3", "٣"])
def test_e2e_puestos_invalidos_se_rechazan_conservan_el_valor_y_piden_un_entero(esc, admin, valor):
    bot = bot_de(esc, admin)
    assert bot.toca(teclados.CB_HP_MENU) == END
    assert bot.toca(teclados.CB_HP_PUESTOS) == P_VALOR
    assert bot.escribe(valor) == P_VALOR  # se vuelve a pedir ESTE paso
    assert "entero" in bot.texto.lower()
    assert "1 a 50" in bot.texto
    assert puestos_en_bd(esc) == 3
    assert not bot.hay_handler(data=teclados.CB_HP_OK)  # no existe confirmacion para un valor invalido
    assert "nuevo" not in bot.data.get(HP_FLUJO, {})
    assert bot.escribe("7") == P_CONF  # y un valor correcto despues se acepta
    assert bot.toca(teclados.CB_HP_OK) == END
    assert puestos_en_bd(esc) == 7


@pytest.mark.ac("AC-012-04")
@pytest.mark.parametrize(("valor", "esperado"), [("1", 1), ("50", 50), (" 12 ", 12), ("007", 7)])
def test_e2e_puestos_en_los_limites_1_y_50_se_guardan(esc, admin, valor, esperado):
    bot = bot_de(esc, admin)
    guardar_puestos(bot, valor)
    assert puestos_en_bd(esc) == esperado


@pytest.mark.ac("AC-012-04")
def test_e2e_puestos_valida_antes_de_consultar_el_sobrecupo(esc, admin):
    espia = Espia(esc.reservas.consultar_sobrecupo)
    bot = bot_de(esc, admin, reservas=replace(esc.reservas, consultar_sobrecupo=espia))
    bot.toca(teclados.CB_HP_MENU)
    bot.toca(teclados.CB_HP_PUESTOS)
    for malo in ("0", "51", "x", "2.5"):
        assert bot.escribe(malo) == P_VALOR
    assert espia.llamadas == []  # la validacion inmediata evita llegar al backend de reservas


# ================================================================== AC-012-05 igual o mayor, reflejo inmediato
@pytest.mark.ac("AC-012-05")
def test_e2e_aumentar_guarda_sin_advertencia_y_reservar_refleja_el_nuevo_valor_de_inmediato(esc, admin):
    esc.sql("UPDATE lavadero SET puestos = 2 WHERE id = :l", l=esc.lav)
    espia = Espia(esc.reservas.consultar_sobrecupo)
    bot = bot_de(esc, admin, reservas=replace(esc.reservas, consultar_sobrecupo=espia))
    inicio = local(1, 10)
    clientes = [esc.nuevo_usuario("cliente") for _ in range(6)]
    for c in clientes[:2]:
        esc.confirmar(inicio, ctx=c)
    with pytest.raises(SinCupo):
        esc.confirmar(inicio, ctx=clientes[2])  # con 2 puestos la 3a no cabe
    res = guardar_puestos(bot, "5")
    assert "sobrecupo" not in res
    assert "pasaron de 2 a 5" in res
    assert puestos_en_bd(esc) == 5
    assert esc.configuracion.lectura.consultar(esc.lav).puestos == 5  # ConsultarConfiguracion.puestos
    assert espia.llamadas == []  # aumentar no consulta sobrecupo
    for c in clientes[2:5]:  # SPEC-003 ya ve 5 puestos
        esc.confirmar(inicio, ctx=c)
    with pytest.raises(SinCupo):
        esc.confirmar(inicio, ctx=clientes[5])
    assert esc.total_reservas() == 5


@pytest.mark.ac("AC-012-05")
def test_e2e_mismo_valor_dice_sin_cambios_y_no_escribe(esc, admin):
    espia = Espia(esc.reservas.consultar_sobrecupo)
    bot = bot_de(esc, admin, reservas=replace(esc.reservas, consultar_sobrecupo=espia))
    cambiar_puestos(bot, "3")
    assert "Es el mismo valor: no habrá cambios." in bot.texto
    assert bot.toca(teclados.CB_HP_OK) == END
    assert bot.texto == mensajes.hp_guardado(3, 3, False, "")
    assert "Sin cambios" in bot.texto
    assert puestos_en_bd(esc) == 3
    assert espia.llamadas == []


# ================================================================== AC-012-06 semantica del sobrecupo
@pytest.mark.ac("AC-012-06")
def test_e2e_sobrecupo_cuenta_solo_activas_futuras_y_estrictamente_mayores_que_los_puestos(esc, admin):
    esc.sql("UPDATE lavadero SET puestos = 4 WHERE id = :l", l=esc.lav)
    sembrar_franja(esc, local(1, 9), 3)  # A: 3 activas -> sobrecupo con 2
    sembrar_franja(esc, local(1, 10), 2)  # B: 2 activas = puestos nuevos -> NO es sobrecupo
    sembrar_franja(esc, local(1, 11), 2)  # C: 2 activas ...
    sembrar_franja(esc, local(1, 11), 1, estado="cancelada")  # ... mas una cancelada
    sembrar_franja(esc, local(1, 11), 1, estado="finalizada")  # ... y una finalizada: siguen siendo 2
    sembrar_franja(esc, local(0, 6), 3)  # D: hoy 06:00, ya paso (reloj 08:00) -> no cuenta
    sembrar_franja(esc, local(1, 12), 2)  # E: 2 confirmadas ...
    sembrar_franja(esc, local(1, 12), 1, estado="en atencion")  # ... + 1 en atencion = 3 activas
    antes = foto_reservas(esc)
    bot = bot_de(esc, admin)
    cambiar_puestos(bot, "2")
    assert "- 05/03/2030 09:00: 3 reservas" in bot.texto
    assert "- 05/03/2030 12:00: 3 reservas" in bot.texto
    for no in ("10:00", "11:00", "04/03/2030 06:00"):
        assert no not in bot.texto
    assert len([x for x in bot.texto.splitlines() if x.startswith("- ")]) == 2
    # con 3 puestos nuevos la franja de 3 activas tampoco es sobrecupo (activas > puestos nuevos)
    bot.toca(teclados.CB_CANCELAR)
    cambiar_puestos(bot, "3")
    assert "sobrecupo" not in bot.texto
    bot.toca(teclados.CB_HP_OK)
    assert puestos_en_bd(esc) == 3
    assert foto_reservas(esc) == antes


@pytest.mark.ac("AC-012-06")
def test_e2e_sobrecupo_franja_en_curso_no_cuenta_la_que_empieza_ahora_si(esc, admin):
    # 3 reservas de 07:30 a 08:30 con el reloj a las 08:00: la franja 07:30 ya inicio (no cuenta, P12-05) y la
    # franja 08:00 inicia exactamente ahora (cuenta).
    sembrar_franja(esc, local(0, 7, 30), 3, dur=60)
    bot = bot_de(esc, admin)
    cambiar_puestos(bot, "2")
    assert "- 04/03/2030 08:00: 3 reservas" in bot.texto
    assert "07:30" not in bot.texto
    assert len([x for x in bot.texto.splitlines() if x.startswith("- ")]) == 1


@pytest.mark.ac("AC-012-06")
def test_e2e_la_hora_del_aviso_sale_en_la_zona_del_lavadero(esc, admin):
    esc.sql("UPDATE lavadero SET zona_horaria = 'America/Mexico_City' WHERE id = :l", l=esc.lav)  # UTC-6 en 2030
    for _ in range(2):
        reserva(esc, esc.cliente, datetime(2030, 3, 6, 16, 0, tzinfo=UTC), dur=30)  # 10:00 en Ciudad de Mexico
    bot = bot_de(esc, admin)
    cambiar_puestos(bot, "1")
    assert "- 06/03/2030 10:00: 2 reservas" in bot.texto
    assert "16:00" not in bot.texto and "11:00" not in bot.texto


@pytest.mark.ac("AC-012-06")
def test_e2e_sin_reservas_o_solo_canceladas_y_finalizadas_no_hay_advertencia(esc, admin):
    sembrar_franja(esc, local(1, 9), 4, estado="cancelada")
    sembrar_franja(esc, local(1, 9), 4, estado="finalizada")
    bot = bot_de(esc, admin)
    cambiar_puestos(bot, "1")
    assert "sobrecupo" not in bot.texto
    assert bot.toca(teclados.CB_HP_OK) == END
    assert puestos_en_bd(esc) == 1
    assert "sobrecupo" not in bot.texto
    assert bot.texto == mensajes.hp_guardado(1, 3, True, "")


# ================================================================== AC-012-07 permisos por rol
@pytest.mark.ac("AC-012-07")
@pytest.mark.parametrize("rol", ["empleado", "cliente"])
def test_e2e_empleado_y_cliente_no_abren_ni_cambian_puestos_con_callbacks_conocidos(esc, rol):
    ctx = esc.nuevo_usuario(rol)
    bot = bot_de(esc, ctx)
    assert bot.toca(teclados.CB_HP_MENU) == END
    assert bot.texto == errores.NO_AUTORIZADO
    assert bot.botones == []
    assert bot.toca(teclados.CB_HP_PUESTOS) == END
    assert bot.texto == errores.NO_AUTORIZADO
    assert bot.estado_de(bot.hp) is None  # no quedo ningun paso abierto
    assert puestos_en_bd(esc) == 3


@pytest.mark.ac("AC-012-07")
@pytest.mark.parametrize("rol", ["empleado", "cliente"])
def test_e2e_confirmacion_de_puestos_forjada_por_empleado_o_cliente_se_deniega(esc, rol):
    sembrar_franja(esc, local(1, 9), 1)
    antes = foto_reservas(esc)
    bot = bot_de(esc, esc.nuevo_usuario(rol))
    # estado forjado: como si ya hubiera llegado a la confirmacion
    bot.forzar(bot.hp, P_CONF)
    bot.data[HP_FLUJO] = {"actual": 3, "nuevo": 1}
    assert bot.toca(teclados.CB_HP_OK) == END
    assert bot.texto == errores.NO_AUTORIZADO
    assert puestos_en_bd(esc) == 3
    # y escribir el valor en el paso anterior tambien lo deniega el backend
    bot.forzar(bot.hp, P_VALOR)
    bot.data[HP_FLUJO] = {"actual": 3}
    assert bot.escribe("1") == END
    assert bot.texto == errores.NO_AUTORIZADO
    assert puestos_en_bd(esc) == 3
    assert foto_reservas(esc) == antes


@pytest.mark.ac("AC-012-07")
def test_e2e_backend_deniega_puestos_y_sobrecupo_a_cliente_y_empleado(esc):
    for rol in ("cliente", "empleado"):
        ctx = esc.nuevo_usuario(rol)
        with pytest.raises(NoAutorizado):
            esc.configuracion.configurar_puestos(ConfigurarPuestosCmd(1), ctx)
        with pytest.raises(NoAutorizado):
            esc.reservas.consultar_sobrecupo(ctx, 1)
    assert puestos_en_bd(esc) == 3


@pytest.mark.ac("AC-012-07")
@pytest.mark.parametrize("rol", ["empleado", "cliente"])
def test_e2e_empleado_y_cliente_no_editan_la_duracion_de_un_servicio(esc, rol):
    sid = servicio(esc, "Lavado", 45)
    bot = bot_de(esc, esc.nuevo_usuario(rol))
    assert bot.toca(f"{teclados.CB_SRV_EDITAR}{sid}") == END
    assert bot.texto == errores.NO_AUTORIZADO
    # confirmacion forjada con el estado de edicion ya armado
    bot.forzar(bot.srv, E_CONF)
    bot.data[SRV_FLUJO] = {"servicio": {"id": str(sid), "nombre": "Lavado", "duracion": 45, "descripcion": None,
                                        "activo": True}, "campo": "d", "nuevo": 5}
    assert bot.toca(teclados.CB_SRV_OK_EDITAR) == END
    assert bot.texto == errores.NO_AUTORIZADO
    assert duracion_en_bd(esc, sid) == 45
    with pytest.raises(NoAutorizado):
        esc.catalogo.editar_servicio(EditarServicioCmd(sid, "Lavado", 5, None), esc.nuevo_usuario(rol))
    assert duracion_en_bd(esc, sid) == 45


@pytest.mark.ac("AC-012-07")
def test_e2e_horarios_y_puestos_solo_aparece_en_el_menu_del_administrador(esc, admin):
    for rol, esperado in (("administrador", True), ("empleado", False), ("cliente", False)):
        ctx = admin if rol == "administrador" else esc.nuevo_usuario(rol)
        bot = bot_de(esc, ctx, data={})  # sin sesion: Cancelar global dibuja el menu principal del rol real
        bot.toca(teclados.CB_CANCELAR)
        assert bot.texto == mensajes.MENU_PRINCIPAL
        assert (teclados.CB_HP_MENU in bot.botones) is esperado, rol
        assert ("Horarios y puestos" in bot.etiquetas) is esperado, rol
    for rol in (Rol.CLIENTE, Rol.EMPLEADO):  # y la fuente del menu tampoco lo trae
        assert teclados.CB_HP_MENU not in [b.callback_data for f in teclados.menu_por_rol(rol).inline_keyboard
                                           for b in f]
    assert teclados.CB_HP_MENU in [b.callback_data for f in teclados.menu_por_rol(Rol.ADMINISTRADOR).inline_keyboard
                                   for b in f]


# ================================================================== AC-012-08 aislamiento por lavadero
@pytest.mark.ac("AC-012-08")
def test_e2e_cambiar_puestos_en_a_no_cambia_b_y_el_sobrecupo_cuenta_solo_reservas_de_a(esc, admin):
    lav_b = esc.otro_lavadero(puestos=2)
    # A: 2 reservas a las 10:00; B: 4 reservas a la MISMA hora (si se mezclaran, A veria 6)
    sembrar_franja(esc, local(1, 10), 2)
    sembrar_franja(esc, local(1, 10), 4, lav=lav_b)
    antes_b = foto_reservas(esc, lav_b)
    bot = bot_de(esc, admin)
    cambiar_puestos(bot, "1")
    assert "- 05/03/2030 10:00: 2 reservas" in bot.texto
    assert "6 reservas" not in bot.texto
    bot.toca(teclados.CB_HP_OK)
    assert puestos_en_bd(esc) == 1
    assert puestos_en_bd(esc, lav_b) == 2
    assert foto_reservas(esc, lav_b) == antes_b


@pytest.mark.ac("AC-012-08")
def test_e2e_sobrecupo_de_a_sin_reservas_propias_no_advierte_aunque_b_este_lleno(esc, admin):
    lav_b = esc.otro_lavadero(puestos=2)
    sembrar_franja(esc, local(1, 10), 5, lav=lav_b)
    bot = bot_de(esc, admin)
    cambiar_puestos(bot, "1")
    assert "sobrecupo" not in bot.texto
    assert foto_reservas(esc) == []


@pytest.mark.ac("AC-012-08")
def test_e2e_editar_la_duracion_de_un_servicio_de_b_responde_no_encontrado(esc, admin):
    lav_b = esc.otro_lavadero()
    sid_b = servicio(esc, "De B", 45, lav=lav_b)
    bot = bot_de(esc, admin)
    for cb in (f"{teclados.CB_SRV_EDITAR}{sid_b}", f"{teclados.CB_SRV_VER}{sid_b}"):
        assert bot.toca(cb) == END
        assert bot.texto == errores.NO_ENCONTRADO
    # confirmacion forjada sobre el servicio de B
    bot.forzar(bot.srv, E_CONF)
    bot.data[SRV_FLUJO] = {"servicio": {"id": str(sid_b), "nombre": "De B", "duracion": 45, "descripcion": None,
                                        "activo": True}, "campo": "d", "nuevo": 5}
    assert bot.toca(teclados.CB_SRV_OK_EDITAR) == END
    assert bot.texto == errores.NO_ENCONTRADO
    assert duracion_en_bd(esc, sid_b) == 45


@pytest.mark.ac("AC-012-08")
def test_e2e_administrador_con_sesion_forjada_hacia_otro_lavadero_no_cambia_sus_puestos(esc, admin):
    lav_b = esc.otro_lavadero(puestos=2)
    bot = bot_de(esc, admin, data={comun.LAVADERO_ACTIVO: str(lav_b)})
    assert bot.toca(teclados.CB_HP_MENU) == END
    assert bot.texto == errores.SIN_PERFIL
    bot.forzar(bot.hp, P_CONF)
    bot.data[HP_FLUJO] = {"actual": 2, "nuevo": 1}
    assert bot.toca(teclados.CB_HP_OK) == END
    assert bot.texto == errores.SIN_PERFIL
    assert puestos_en_bd(esc, lav_b) == 2
    assert puestos_en_bd(esc) == 3


@pytest.mark.ac("AC-012-08")
def test_e2e_administrador_de_b_no_cambia_los_puestos_de_a(esc, admin):
    lav_b = esc.otro_lavadero(puestos=2)
    admin_b = esc.nuevo_usuario("administrador", lav_b)
    bot = bot_de(esc, admin_b)
    guardar_puestos(bot, "9")
    assert puestos_en_bd(esc, lav_b) == 9
    assert puestos_en_bd(esc) == 3


# ================================================================== AC-012-09 error al guardar
@pytest.mark.ac("AC-012-09")
def test_e2e_error_al_guardar_puestos_informa_conserva_el_valor_y_el_reintento_no_repide_el_dato(esc, admin):
    real = esc.configuracion.configurar_puestos
    llamadas = []

    def inestable(cmd, ctx):
        llamadas.append(cmd.puestos)
        if len(llamadas) == 1:
            raise ErrorGuardado("fallo tecnico")
        return real(cmd, ctx)

    bot = bot_de(esc, admin, configuracion=replace(esc.configuracion, configurar_puestos=inestable))
    cambiar_puestos(bot, "6")
    assert bot.toca(teclados.CB_HP_OK) == P_CONF  # sigue en la confirmacion
    assert bot.texto == mensajes.HP_ERROR_GUARDADO
    assert teclados.CB_HP_OK in bot.botones  # opcion de reintentar
    assert "fallo tecnico" not in bot.texto
    assert puestos_en_bd(esc) == 3  # valor anterior conservado
    assert bot.toca(teclados.CB_HP_OK) == END  # el reintento no pide de nuevo el numero
    assert llamadas == [6, 6]
    assert puestos_en_bd(esc) == 6


@pytest.mark.ac("AC-012-09")
def test_e2e_error_no_previsto_al_guardar_puestos_no_muestra_trazas_y_permite_reintentar(esc, admin):
    real = esc.configuracion.configurar_puestos
    llamadas = []

    def roto(cmd, ctx):
        llamadas.append(1)
        if len(llamadas) == 1:
            raise RuntimeError("boom con traza interna")
        return real(cmd, ctx)

    bot = bot_de(esc, admin, configuracion=replace(esc.configuracion, configurar_puestos=roto))
    cambiar_puestos(bot, "4")
    assert bot.toca(teclados.CB_HP_OK) == P_CONF
    assert bot.texto == mensajes.HP_ERROR_GUARDADO
    assert "boom" not in bot.texto and "Traceback" not in bot.texto
    assert puestos_en_bd(esc) == 3
    assert bot.toca(teclados.CB_HP_OK) == END
    assert puestos_en_bd(esc) == 4


@pytest.mark.ac("AC-012-09")
def test_e2e_error_al_guardar_la_duracion_informa_conserva_y_permite_reintentar(esc, admin):
    sid = servicio(esc, "Lavado", 45)
    real = esc.catalogo.editar_servicio
    llamadas = []

    def inestable(cmd, ctx):
        llamadas.append(cmd.duracion_min)
        if len(llamadas) == 1:
            raise ErrorGuardadoCatalogo("fallo tecnico")
        return real(cmd, ctx)

    bot = bot_de(esc, admin, catalogo=replace(esc.catalogo, editar_servicio=inestable))
    assert editar_duracion_ui(bot, sid, "90") == E_CONF
    assert bot.toca(teclados.CB_SRV_OK_EDITAR) == E_CONF
    assert bot.texto == mensajes.SRV_ERROR_GUARDADO
    assert teclados.CB_SRV_OK_EDITAR in bot.botones
    assert duracion_en_bd(esc, sid) == 45
    assert bot.toca(teclados.CB_SRV_OK_EDITAR) == SRV_MENU
    assert duracion_en_bd(esc, sid) == 90
    assert llamadas == [90, 90]


@pytest.mark.ac("AC-012-09")
def test_e2e_error_al_revisar_el_sobrecupo_tras_guardar_informa_el_guardado(esc, admin):
    sembrar_franja(esc, local(1, 9), 3)
    real = esc.reservas.consultar_sobrecupo
    llamadas = []

    def segunda_falla(ctx, puestos):
        llamadas.append(puestos)
        if len(llamadas) == 2:
            raise RuntimeError("fallo la segunda consulta")
        return real(ctx, puestos)

    bot = bot_de(esc, admin, reservas=replace(esc.reservas, consultar_sobrecupo=segunda_falla))
    cambiar_puestos(bot, "1")
    assert "sobrecupo" in bot.texto  # la primera consulta si funciono
    assert bot.toca(teclados.CB_HP_OK) == END
    assert puestos_en_bd(esc) == 1  # el guardado no se pierde
    assert "pasaron de 3 a 1" in bot.texto
    assert "No pudimos revisar las franjas en sobrecupo" in bot.texto
    assert "fallo la segunda" not in bot.texto


# ================================================================== AC-012-10 reservas existentes no cambian
@pytest.mark.ac("AC-012-10")
def test_e2e_cambiar_duracion_y_puestos_no_altera_las_reservas_ya_creadas(esc, admin):
    sid = esc.servicio  # 60 min, tarifa 50 000
    r = esc.confirmar(local(1, 10)).reserva
    antes = foto_reservas(esc)
    (fila,) = antes
    assert (fila[6], fila[7], fila[8]) == (2, 60, 50000)
    bot = bot_de(esc, admin)
    assert editar_duracion_ui(bot, sid, "30") == E_CONF
    bot.toca(teclados.CB_SRV_OK_EDITAR)
    assert duracion_en_bd(esc, sid) == 30
    guardar_puestos(bot, "1")
    assert puestos_en_bd(esc) == 1
    assert foto_reservas(esc) == antes  # duracion_minutos, fin, precio y estado intactos
    # lo nuevo aplica solo a nuevas reservas: 30 min = 1 franja
    cli2 = esc.nuevo_usuario("cliente")
    r2 = esc.confirmar(local(1, 14), ctx=cli2).reserva
    nueva = next(f for f in foto_reservas(esc) if f[0] == r2.id)
    assert (nueva[6], nueva[7]) == (1, 30)
    assert nueva[5] - nueva[4] == timedelta(minutes=30)
    assert next(f for f in foto_reservas(esc) if f[0] == r.id) == fila


# ================================================================== AC-012-11 Cancelar
@pytest.mark.ac("AC-012-11")
def test_e2e_cancelar_en_el_paso_de_puestos_no_guarda_y_vuelve_al_menu_horarios_y_puestos(esc, admin):
    bot = bot_de(esc, admin)
    bot.toca(teclados.CB_HP_MENU)
    assert bot.toca(teclados.CB_HP_PUESTOS) == P_VALOR
    assert bot.toca(teclados.CB_CANCELAR) == END
    assert bot.textos == [mensajes.CANCELADO_SIN_CAMBIOS, mensajes.hp_menu(3)]
    assert bot.botones[0] == teclados.CB_HP_PUESTOS
    assert puestos_en_bd(esc) == 3
    assert not bot.data.get(HP_FLUJO)
    assert not bot.hay_handler(texto="4")  # un texto posterior ya no sigue el paso cancelado


@pytest.mark.ac("AC-012-11")
@pytest.mark.parametrize("como", ["boton", "comando"])
def test_e2e_cancelar_en_la_confirmacion_de_puestos_no_guarda(esc, admin, como):
    bot = bot_de(esc, admin)
    cambiar_puestos(bot, "8")
    assert bot.botones == [teclados.CB_HP_OK, teclados.CB_CANCELAR]
    assert (bot.toca(teclados.CB_CANCELAR) if como == "boton" else bot.escribe("/cancelar")) == END
    assert bot.textos[0] == mensajes.CANCELADO_SIN_CAMBIOS
    assert bot.texto == mensajes.hp_menu(3)
    assert puestos_en_bd(esc) == 3
    assert not bot.hay_handler(data=teclados.CB_HP_OK)  # el boton Guardar viejo ya no tiene paso
    assert not bot.data.get(HP_FLUJO)


@pytest.mark.ac("AC-012-11")
def test_e2e_cancelar_en_el_menu_horarios_y_puestos_sube_al_menu_principal(esc, admin):
    bot = bot_de(esc, admin)
    bot.toca(teclados.CB_HP_MENU)
    bot.toca(teclados.CB_CANCELAR)
    assert bot.texto == mensajes.MENU_PRINCIPAL
    assert teclados.CB_HP_MENU in bot.botones
    assert puestos_en_bd(esc) == 3


@pytest.mark.ac("AC-012-11")
def test_e2e_cancelar_sin_estado_en_memoria_muestra_el_menu_principal_del_rol(esc, admin):
    bot = bot_de(esc, admin, data={})  # bot reiniciado: user_data vacio
    bot.toca(teclados.CB_CANCELAR)
    assert bot.texto == mensajes.MENU_PRINCIPAL
    assert teclados.CB_HP_MENU in bot.botones


@pytest.mark.ac("AC-012-11")
@pytest.mark.parametrize("paso", ["valor", "confirmar"])
def test_e2e_cancelar_la_duracion_no_guarda_y_vuelve_al_detalle_del_servicio(esc, admin, paso):
    sid = servicio(esc, "Lavado", 45)
    bot = bot_de(esc, admin)
    assert editar_duracion_ui(bot, sid, "x" if paso == "valor" else "90") == (E_VALOR if paso == "valor" else E_CONF)
    bot.toca(teclados.CB_CANCELAR)
    assert bot.textos[0] == mensajes.SRV_CANCELADO  # "Listo, no se hizo ningun cambio."
    assert bot.textos[0] == mensajes.CANCELADO_SIN_CAMBIOS
    assert bot.texto.startswith("Servicio: Lavado")  # pantalla de origen
    assert duracion_en_bd(esc, sid) == 45
    assert not bot.hay_handler(data=teclados.CB_SRV_OK_EDITAR)  # el Guardar viejo ya no tiene paso


@pytest.mark.ac("AC-012-11")
@pytest.mark.parametrize("paso", ["dia", "tramos", "confirmar"])
def test_e2e_cancelar_el_horario_no_guarda_y_vuelve_a_horarios_y_puestos(esc, admin, paso):
    antes = horario_en_bd(esc)
    bot = bot_de(esc, admin)
    bot.toca(teclados.CB_HP_MENU)
    assert bot.toca(teclados.CB_CFG_HORARIO) == DIA
    if paso != "dia":
        assert bot.toca(f"{teclados.CB_CFG_DIA}1") == TRAMOS
    if paso == "confirmar":
        assert bot.escribe("09:00-12:00") == CONF_HORARIO
    bot.toca(teclados.CB_CANCELAR)
    assert bot.textos[0] == "Listo, no se hizo ningún cambio."  # literal exacto de AC-012-11 (BUG-012-01 corregido)
    assert bot.texto == mensajes.hp_menu(3)  # vuelve a la pantalla de origen
    assert horario_en_bd(esc) == antes
    assert not bot.data.get(CFG_FLUJO)


@pytest.mark.ac("AC-012-11")
def test_e2e_cancelar_horario_desde_configuracion_vuelve_a_configuracion(esc, admin):
    bot = bot_de(esc, admin)
    assert bot.toca(teclados.CB_CFG_MENU) == CFG_MENU
    assert bot.toca(teclados.CB_CFG_HORARIO) == DIA
    bot.toca(teclados.CB_CANCELAR)
    assert bot.texto == mensajes.CFG_MENU  # el origen era Configuracion, no Horarios y puestos


@pytest.mark.ac("AC-012-11")
def test_e2e_recorrido_completo_sin_uuid_y_con_callbacks_de_hasta_64_bytes(esc, admin):
    sid = servicio(esc, "Lavado", 45)
    sembrar_franja(esc, local(1, 8), 12, dur=30)  # varias franjas para un aviso largo
    bot = bot_de(esc, admin)
    cambiar_puestos(bot, "1")
    bot.toca(teclados.CB_HP_OK)
    editar_duracion_ui(bot, sid, "60")
    bot.toca(teclados.CB_SRV_OK_EDITAR)
    bot.toca(teclados.CB_HP_MENU)
    bot.toca(teclados.CB_CFG_HORARIO)
    bot.toca(f"{teclados.CB_CFG_DIA}0")
    bot.toca(teclados.CB_CANCELAR)
    assert bot.enviados >= 12
    assert {teclados.CB_HP_PUESTOS, teclados.CB_HP_OK, teclados.CB_CFG_HORARIO, teclados.CB_SRV_LISTA,
            teclados.CB_CANCELAR, f"{teclados.CB_CFG_DIA}0"} <= bot.vistos
    assert all(len(c.encode()) <= 64 for c in bot.vistos)  # el arnes tambien lo exige en cada mensaje


# ================================================================== AC-012-12 horario (flujo de SPEC-009) + fixes
@pytest.mark.ac("AC-012-12")
def test_e2e_horario_desde_horarios_y_puestos_guarda_con_el_flujo_de_spec009_y_resume_los_7_dias(esc, admin):
    antes = horario_en_bd(esc)
    bot = bot_de(esc, admin)
    bot.toca(teclados.CB_HP_MENU)
    assert bot.toca(teclados.CB_CFG_HORARIO) == DIA
    assert bot.texto.startswith("Horario actual:")
    assert bot.botones == [f"{teclados.CB_CFG_DIA}{i}" for i in range(7)] + [teclados.CB_CANCELAR]
    assert bot.toca(f"{teclados.CB_CFG_DIA}2") == TRAMOS
    # "Dia: ahora X": SOLO los tramos del dia elegido, en una linea (no la semana desde ese dia)
    assert bot.texto.startswith("Miercoles: ahora 08:00-18:00.")
    assert "Jueves" not in bot.texto and bot.texto.count("Miercoles") == 1
    assert bot.escribe("09:00-12:00, 14:00-17:00") == CONF_HORARIO
    assert "solo cambia Miercoles" in bot.texto
    assert horario_en_bd(esc) == antes  # vista previa: nada guardado
    assert bot.toca(teclados.CB_CFG_GUARDAR) == CFG_MENU
    # resumen final: los 7 dias de lunes a domingo, cada uno una vez y en orden
    lineas = bot.texto.splitlines()
    assert lineas[0] == mensajes.CFG_GUARDADO_HORARIO
    dias = [x.split(":")[0] for x in lineas[1:]]
    assert dias == DIAS
    assert lineas[3] == "Miercoles: 09:00-12:00, 14:00-17:00"
    assert all(x.endswith("08:00-18:00") for i, x in enumerate(lineas[1:]) if i != 2)
    assert teclados.CB_CFG_VER in bot.botones  # tras guardar se muestra el menu de Configuracion (P12-10)
    # BD: solo cambio el miercoles (dia 2), con dos tramos
    despues = horario_en_bd(esc)
    assert [f for f in despues if f[0] != 2] == [f for f in antes if f[0] != 2]
    assert [f[1:] for f in despues if f[0] == 2] == [("09:00:00", "12:00:00"), ("14:00:00", "17:00:00")]


@pytest.mark.ac("AC-012-12")
def test_e2e_dia_cerrado_desde_horarios_y_puestos_guarda_el_dia_sin_tramos(esc, admin):
    bot = bot_de(esc, admin)
    bot.toca(teclados.CB_HP_MENU)
    bot.toca(teclados.CB_CFG_HORARIO)
    bot.toca(f"{teclados.CB_CFG_DIA}6")
    assert bot.toca(teclados.CB_CFG_CERRADO) == CONF_HORARIO
    bot.toca(teclados.CB_CFG_GUARDAR)
    assert bot.texto.splitlines()[-1] == "Domingo: Cerrado"
    assert [f for f in horario_en_bd(esc) if f[0] == 6] == []
    assert len([f for f in horario_en_bd(esc) if f[0] != 6]) == 6


@pytest.mark.ac("AC-012-12")
def test_e2e_cambiar_de_dia_mientras_se_esperan_los_tramos_cambia_al_dia_tocado(esc, admin):
    antes = horario_en_bd(esc)
    bot = bot_de(esc, admin)
    bot.toca(teclados.CB_HP_MENU)
    bot.toca(teclados.CB_CFG_HORARIO)
    assert bot.toca(f"{teclados.CB_CFG_DIA}2") == TRAMOS
    # boton del menu de dias anterior: ahora si tiene handler en TRAMOS
    assert bot.toca(f"{teclados.CB_CFG_DIA}4") == TRAMOS
    assert bot.texto.startswith("Viernes: ahora 08:00-18:00.")
    assert bot.data[CFG_FLUJO]["dia"] == 4
    assert bot.escribe("10:00-12:00") == CONF_HORARIO
    assert "solo cambia Viernes" in bot.texto
    bot.toca(teclados.CB_CFG_GUARDAR)
    despues = horario_en_bd(esc)
    assert [f for f in despues if f[0] != 4] == [f for f in antes if f[0] != 4]  # el miercoles NO cambio
    assert [f[1:] for f in despues if f[0] == 4] == [("10:00:00", "12:00:00")]


@pytest.mark.ac("AC-012-12")
def test_e2e_cambiar_de_dia_en_la_confirmacion_descarta_los_tramos_y_el_guardar_viejo_no_guarda(esc, admin):
    antes = horario_en_bd(esc)
    bot = bot_de(esc, admin)
    bot.toca(teclados.CB_HP_MENU)
    bot.toca(teclados.CB_CFG_HORARIO)
    bot.toca(f"{teclados.CB_CFG_DIA}2")
    assert bot.escribe("09:00-10:00") == CONF_HORARIO
    assert "tramos" in bot.data[CFG_FLUJO]
    assert bot.toca(f"{teclados.CB_CFG_DIA}4") == TRAMOS  # otro dia desde la confirmacion
    assert bot.data[CFG_FLUJO]["dia"] == 4 and "tramos" not in bot.data[CFG_FLUJO]
    # el boton Guardar de la vista previa anterior ya no es de este paso: aviso, sin guardar
    bot.toca(teclados.CB_CFG_GUARDAR)
    assert bot.estado_de(bot.admin) == TRAMOS  # el paso sigue vigente
    assert bot.aviso.args[0] == mensajes.CFG_BOTON_OBSOLETO
    assert bot.aviso.kwargs["show_alert"] is True
    assert horario_en_bd(esc) == antes


BOTONES_AJENOS = [teclados.CB_CFG_GUARDAR, teclados.CB_CFG_IGUAL, f"{teclados.CB_CFG_REGLA}min",
                  teclados.CB_CFG_DATOS, teclados.CB_CFG_REGLAS, teclados.CB_CFG_VER, teclados.CB_CFG_HORARIO]
# En la confirmacion del horario "Guardar" SI es valido; el resto de combinaciones es obsoleto.
COMBINACIONES = [(p, b) for p in ("dia", "tramos", "confirmar") for b in BOTONES_AJENOS
                 if not (p == "confirmar" and b == teclados.CB_CFG_GUARDAR)]


@pytest.mark.ac("AC-012-12")
@pytest.mark.parametrize(("paso", "boton"), COMBINACIONES)
def test_e2e_boton_cfg_fuera_de_su_paso_avisa_y_el_paso_sigue_vigente(esc, admin, paso, boton):
    antes = horario_en_bd(esc)
    bot = bot_de(esc, admin)
    bot.toca(teclados.CB_HP_MENU)
    bot.toca(teclados.CB_CFG_HORARIO)
    if paso in ("tramos", "confirmar"):
        bot.toca(f"{teclados.CB_CFG_DIA}1")
    if paso == "confirmar":
        bot.escribe("09:00-12:00")
    estado = bot.estado_de(bot.admin)
    assert estado == {"dia": DIA, "tramos": TRAMOS, "confirmar": CONF_HORARIO}[paso]
    bot.toca(boton)
    assert bot.estado_de(bot.admin) == estado  # el paso no cambia
    assert bot.aviso.args[0] == mensajes.CFG_BOTON_OBSOLETO
    assert bot.aviso.kwargs["show_alert"] is True
    assert not bot.respondio  # solo un aviso, ningun mensaje nuevo
    assert horario_en_bd(esc) == antes
    if paso == "confirmar":  # y el guardado pendiente sigue disponible
        assert bot.toca(teclados.CB_CFG_GUARDAR) == CFG_MENU
        assert [f[1:] for f in horario_en_bd(esc) if f[0] == 1] == [("09:00:00", "12:00:00")]


@pytest.mark.ac("AC-012-12")
def test_e2e_en_tramos_dia_cerrado_sigue_siendo_valido_y_cfg_menu_sale_a_configuracion(esc, admin):
    bot = bot_de(esc, admin)
    bot.toca(teclados.CB_HP_MENU)
    bot.toca(teclados.CB_CFG_HORARIO)
    bot.toca(f"{teclados.CB_CFG_DIA}1")
    assert bot.toca(teclados.CB_CFG_CERRADO) == CONF_HORARIO  # no es "obsoleto"
    assert bot.aviso is None or bot.aviso.args[0] != mensajes.CFG_BOTON_OBSOLETO
    assert bot.toca(teclados.CB_CFG_MENU) == CFG_MENU  # el menu de configuracion es una salida explicita
    assert bot.texto == mensajes.CFG_MENU


@pytest.mark.ac("AC-012-12")
def test_e2e_tramos_invalidos_siguen_pidiendo_los_tramos_y_no_guardan(esc, admin):
    antes = horario_en_bd(esc)
    bot = bot_de(esc, admin)
    bot.toca(teclados.CB_HP_MENU)
    bot.toca(teclados.CB_CFG_HORARIO)
    bot.toca(f"{teclados.CB_CFG_DIA}0")
    for malo in ("abc", "08:00-12:00 14:00", "", "8-12"):  # formato ilegible: se vuelve a pedir
        assert bot.escribe(malo) == TRAMOS
        assert mensajes.CFG_TRAMOS_FORMATO in bot.texto
    assert horario_en_bd(esc) == antes
    # formato correcto pero tramo imposible (cierre antes de abrir): la vista previa llega y el backend lo rechaza
    assert bot.escribe("10:00-09:00") == CONF_HORARIO
    assert bot.toca(teclados.CB_CFG_GUARDAR) == TRAMOS
    assert bot.texto.startswith("Horario no valido")
    assert horario_en_bd(esc) == antes
    # fuera del horario del flujo: solo el administrador (misma regla de SPEC-009)
    cliente = bot_de(esc, esc.cliente)
    assert cliente.toca(teclados.CB_CFG_HORARIO) == END
    assert cliente.texto == errores.NO_AUTORIZADO
    assert tg_de(esc, esc.cliente) != tg_de(esc, admin)


# ================================================================== BUG-012-02 (corregido; ver docs/evidencia/bugs.md)
@pytest.mark.ac("BUG-012-02")
def test_e2e_bug_012_02_entrar_a_puestos_con_la_edicion_de_duracion_a_medias_desvia_el_texto(esc, admin):
    """Al abrir "Puestos" se descarta la edicion de la duracion que quedo a medias (y se cierra su conversacion):
    el numero escrito lo recibe Puestos y la duracion del servicio no cambia."""
    sid = servicio(esc, "Lavado", 45)
    bot = bot_de(esc, admin)
    assert editar_duracion_ui(bot, sid, "x") == E_VALOR  # edicion de duracion abandonada a medias
    bot.toca(teclados.CB_HP_MENU)
    assert bot.toca(teclados.CB_HP_PUESTOS) == P_VALOR  # el administrador ahora quiere cambiar los puestos
    assert bot.estado_de(bot.srv) is None  # la conversacion de Servicios ya no esta a la espera del texto
    assert bot.escribe("5") == P_CONF
    assert bot.texto.startswith("Vas a cambiar los puestos") and "Antes: 3" in bot.texto and "Ahora: 5" in bot.texto
    assert bot.botones == [teclados.CB_HP_OK, teclados.CB_CANCELAR]
    assert bot.estado_de(bot.srv) is None and bot.estado_de(bot.hp) == P_CONF
    assert puestos_en_bd(esc) == 3 and duracion_en_bd(esc, sid) == 45  # nada se guarda sin confirmar
    assert not bot.hay_handler(data=teclados.CB_SRV_OK_EDITAR)  # el Guardar de la duracion ya no tiene paso
    bot.toca(teclados.CB_HP_OK)
    assert puestos_en_bd(esc) == 5 and duracion_en_bd(esc, sid) == 45
