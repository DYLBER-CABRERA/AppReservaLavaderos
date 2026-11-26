"""E2E SPEC-014 (Reportes del administrador).

Handlers REALES `rp:*` (conversacion `rp` con el paso de texto "Rango de fechas") + `ConsultasApi` real
(`GenerarReporte`, `PeriodoRapido`) + PostgreSQL real. Las cancelaciones "por el cliente" y "por el negocio" se hacen
con los handlers reales de Mis reservas y de la agenda, de modo que el responsable en `historial_estado` es real.
Arnes: `tests/lote_c_helpers.BotC` (todos los handlers de `app.py`; sin UUID, callback_data <= 64, mensajes <= 4096 y
sin mojibake en CADA mensaje).

Escenario: reloj falso lunes 2030-03-04 08:00 Bogota; horario 08:00-18:00 todos los dias; 1 puesto; "Lavado" 60 min.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime

import pytest

from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.handlers import navegacion
from src.modules.consultas.application import ErrorReporte
from tests.lote_a_helpers import reserva, servicio
from tests.lote_b_helpers import Inestable, nombrar
from tests.lote_c_helpers import BotC, bot_c, consultas_de
from tests.spec003_helpers import Escenario, crear_escenario, local

MENU, P, RANGO, VER = teclados.CB_RP_MENU, teclados.CB_RP_PERIODO, teclados.CB_RP_RANGO, teclados.CB_RP_VER
CANCELAR = teclados.CB_CANCELAR


# ------------------------------------------------------------------ fixtures y ayudas
@pytest.fixture
def esc(engine):
    e = crear_escenario(engine, puestos=1)
    e.sql("UPDATE servicio SET nombre = 'Lavado' WHERE id = :s", s=e.servicio)
    yield e
    e.limpiar()


@pytest.fixture
def adm(esc):
    return nombrar(esc, esc.nuevo_usuario("administrador"), "Admin")


@pytest.fixture
def admin(esc, adm):
    return bot_c(esc, adm)


@pytest.fixture
def ana(esc):
    return nombrar(esc, esc.nuevo_usuario("cliente"), "Ana")


class Espia:
    def __init__(self, real) -> None:
        self.real, self.llamadas = real, 0

    def __call__(self, *a, **k):
        self.llamadas += 1
        return self.real(*a, **k)


def admin_con_espia(esc: Escenario, adm) -> tuple[BotC, Espia]:
    cons = consultas_de(esc)
    espia = Espia(cons.generar_reporte)
    return bot_c(esc, adm, consultas=replace(cons, generar_reporte=espia)), espia


def rango(bot: BotC, texto: str) -> None:
    bot.toca(MENU)
    bot.toca(RANGO)
    assert bot.texto == mensajes.RP_PEDIR_RANGO
    bot.escribe(texto)


def ver(d1: date, d2: date, pagina: int = 0) -> str:
    return teclados.rp_ver_callback(d1, d2, pagina)


def linea(texto: str, prefijo: str) -> str:
    return next(x for x in texto.splitlines() if x.startswith(prefijo))


def dia(n: int) -> date:
    return local(n, 0).date()


# ================================================================== AC-014-12 solo administrador
@pytest.mark.ac("AC-014-12")
def test_e2e_reportes_solo_aparece_en_el_menu_del_administrador(esc, adm, ana):
    for ctx, debe in ((adm, True), (ana, False), (esc.nuevo_usuario("empleado"), False)):
        bot = bot_c(esc, ctx)
        bot.toca(CANCELAR)  # sin estado: menu principal del rol
        assert bot.texto == mensajes.MENU_PRINCIPAL
        assert (MENU in bot.botones) == debe
        assert not any("Reportes" in e and "proximamente" in e for e in bot.etiquetas)


@pytest.mark.ac("AC-014-12")
@pytest.mark.parametrize("rol", ["cliente", "empleado"])
def test_e2e_cliente_o_empleado_con_callbacks_rp_conocidos_son_denegados_por_el_backend(esc, rol):
    bot = bot_c(esc, esc.nuevo_usuario(rol))
    for cb in (MENU, f"{P}hoy", f"{P}30d", RANGO, ver(dia(-7), dia(0))):
        bot.toca(cb)
        assert bot.textos == [errores.NO_AUTORIZADO], cb
    assert not bot.hay_handler(texto="01/03/2030 04/03/2030")  # el paso de texto nunca se abrio


# ================================================================== AC-014-15 periodos rapidos
@pytest.mark.ac("AC-014-15")
@pytest.mark.ac("AC-014-03")
@pytest.mark.parametrize(("opcion", "titulo", "total"), [
    ("hoy", "Reporte del lun 04/03/2030", 1),
    ("7d", "Reporte del mar 26/02/2030 al lun 04/03/2030", 3),
    ("30d", "Reporte del dom 03/02/2030 al lun 04/03/2030", 6),
    ("mes", "Reporte del vie 01/03/2030 al lun 04/03/2030", 2),
])
def test_e2e_los_botones_de_periodo_usan_la_fecha_local_del_lavadero(esc, admin, ana, opcion, titulo, total):
    for n in (-27, -25, -4, -2, 0, 1):  # 05/02, 07/02, 28/02, 02/03, hoy (04/03) y manana (fuera de todos)
        reserva(esc, ana, local(n, 10))
    reserva(esc, ana, local(-30, 10))  # 02/02: fuera de los 30 dias
    reserva(esc, ana, local(-7, 10))  # 25/02: fuera de los 7 dias
    admin.toca(MENU)
    assert admin.texto == mensajes.RP_MENU
    assert admin.etiquetas == ["Hoy", "Últimos 7 días", "Últimos 30 días", "Este mes", "Rango de fechas", "Cancelar"]
    admin.toca(f"{P}{opcion}")
    t = admin.texto
    assert t.startswith(titulo)
    assert linea(t, "Total:") == f"Total: {total}"
    # las cuatro secciones (AC-014-03)
    for seccion in ("1. Reservas por periodo", "2. Servicios más solicitados", "3. Ocupación", "4. Cancelaciones"):
        assert seccion in t


@pytest.mark.ac("AC-014-15")
def test_e2e_hoy_a_las_22_00_de_bogota_sigue_siendo_el_dia_local_aunque_en_utc_sea_manana(esc, admin):
    esc.reloj.fijar(datetime(2030, 3, 5, 3, 0, tzinfo=UTC))  # 22:00 del lunes 04/03 en Bogota
    admin.toca(MENU)
    admin.toca(f"{P}hoy")
    assert admin.texto.startswith("Reporte del lun 04/03/2030\n")
    assert ver(date(2030, 3, 4), date(2030, 3, 4)) in admin.botones  # Actualizar


# ================================================================== AC-014-04 / AC-014-02 rango por texto
@pytest.mark.ac("AC-014-04")
@pytest.mark.ac("AC-014-02")
@pytest.mark.parametrize(("texto", "motivo"), [
    ("01/03/2030 a 04/03/2030", "Escribe el periodo con el formato dd/mm/aaaa dd/mm/aaaa"),
    ("01-03-2030 04-03-2030", "Escribe el periodo con el formato dd/mm/aaaa dd/mm/aaaa"),
    ("marzo", "Escribe el periodo con el formato dd/mm/aaaa dd/mm/aaaa"),
    ("01/03/2030", "Escribe el periodo con el formato dd/mm/aaaa dd/mm/aaaa"),
    ("31/02/2030 04/03/2030", "Una de las fechas no existe"),
    ("01/03/2030 30/02/2030", "Una de las fechas no existe"),
    ("05/03/2030 01/03/2030", "La fecha final es anterior a la inicial"),
    ("01/01/2029 02/01/2030", "El periodo no puede superar 366 dias"),
])
def test_e2e_rango_invalido_repregunta_con_el_motivo_y_no_genera_nada(esc, adm, texto, motivo):
    admin, espia = admin_con_espia(esc, adm)
    rango(admin, texto)
    assert admin.texto == mensajes.rp_periodo_invalido(motivo)
    assert admin.botones == [CANCELAR] and espia.llamadas == 0
    admin.escribe("01/03/2030 04/03/2030")  # sigue en el paso: el siguiente texto valido genera el reporte
    assert admin.texto.startswith("Reporte del vie 01/03/2030 al lun 04/03/2030") and espia.llamadas == 1


@pytest.mark.ac("AC-014-04")
@pytest.mark.parametrize(("texto", "titulo"), [
    ("04/03/2030 04/03/2030", "Reporte del lun 04/03/2030\n"),  # un solo dia
    (" 1/3/2030   4/3/2030 ", "Reporte del vie 01/03/2030 al lun 04/03/2030\n"),
    ("01/01/2029 01/01/2030", "Reporte del lun 01/01/2029 al mar 01/01/2030\n"),  # exactamente 366 dias
])
def test_e2e_rango_valido_por_texto_genera_el_reporte(esc, admin, texto, titulo):
    rango(admin, texto)
    assert admin.texto.startswith(titulo)


# ================================================================== AC-014-01 paginacion
@pytest.mark.ac("AC-014-01")
def test_e2e_un_periodo_de_366_dias_se_pagina_con_anterior_y_siguiente_sin_superar_los_limites(esc, admin, ana):
    for n in range(-270, 60, 7):
        reserva(esc, ana, local(n, 10))
    desde, hasta = date(2029, 6, 1), date(2030, 6, 1)  # 366 dias
    rango(admin, "01/06/2029 01/06/2030")
    total = int(linea(admin.texto, "Total:").removeprefix("Total: "))
    assert total == len(range(-270, 60, 7)) and "Página 1 de " in admin.texto
    n_paginas = int(admin.texto.rsplit("Página 1 de ", 1)[1].rstrip("."))
    assert n_paginas >= 3
    dias: dict[str, int] = {}
    largos = []
    for pagina in range(1, n_paginas):
        assert ver(desde, hasta, pagina) in admin.botones  # "Siguiente"
        admin.toca(ver(desde, hasta, pagina))
        t = admin.texto
        largos.append(len(t))
        assert t.startswith(f"Reservas por día ({total} en total):") and f"Página {pagina + 1} de {n_paginas}." in t
        cuerpo = t.split("\n", 1)[1].rsplit("\nPágina", 1)[0]
        assert len(cuerpo) <= mensajes.RP_LIMITE_PAGINA and len(t) <= 4096
        assert ver(desde, hasta, pagina - 1) in admin.botones  # "Anterior"
        for x in cuerpo.splitlines():
            fecha, n = x.rsplit(": ", 1)
            dias[fecha] = int(n)
    assert ver(desde, hasta, n_paginas) not in admin.botones  # la ultima no tiene Siguiente
    assert len(dias) == 366 and sum(dias.values()) == total
    assert max(largos) <= 4096


@pytest.mark.ac("AC-014-01")
@pytest.mark.ac("AC-014-17")
def test_e2e_una_pagina_fuera_de_rango_se_acota_y_los_callbacks_miden_menos_de_64_bytes(esc, admin, ana):
    reserva(esc, ana, local(0, 10))
    admin.toca(ver(dia(0), dia(0), 999999))
    assert admin.texto.startswith("Reservas por día (1 en total):")
    assert all(len(b.encode()) <= 30 for b in admin.botones if b.startswith(VER))


# ================================================================== AC-014-05 / 06 / 11 conteos y bordes
@pytest.mark.ac("AC-014-05")
@pytest.mark.ac("AC-014-06")
def test_e2e_bordes_del_periodo_en_la_zona_del_lavadero_y_desglose_que_suma_el_total(esc, admin, ana):
    reserva(esc, ana, local(1, 0))  # 00:00 del primer dia: entra
    reserva(esc, ana, local(3, 23, 30), estado="cancelada")  # 23:30 del ultimo dia: entra
    reserva(esc, ana, local(2, 10), estado="en atencion")
    reserva(esc, ana, local(2, 11), estado="finalizada")
    reserva(esc, ana, local(4, 0))  # 00:00 del dia siguiente: no entra
    reserva(esc, ana, local(0, 23, 59))  # 23:59 del dia anterior: no entra
    rango(admin, "05/03/2030 07/03/2030")
    t = admin.texto
    assert linea(t, "Total:") == "Total: 4"
    desglose = {e: int(linea(t, f"- {e}:").rsplit(" ", 1)[1]) for e in ("Confirmada", "En atención", "Finalizada", "Cancelada")}
    assert desglose == {"Confirmada": 1, "En atención": 1, "Finalizada": 1, "Cancelada": 1}
    assert sum(desglose.values()) == 4
    admin.toca(ver(dia(1), dia(3), 1))
    assert admin.texto.splitlines()[1:4] == ["mar 05/03/2030: 1", "mié 06/03/2030: 2", "jue 07/03/2030: 1"]


@pytest.mark.ac("AC-014-11")
def test_e2e_periodo_sin_reservas_muestra_ceros_y_una_sola_pagina(esc, admin):
    rango(admin, "01/01/2030 31/01/2030")
    t = admin.texto
    assert mensajes.RP_SIN_RESERVAS in t and linea(t, "Total:") == "Total: 0"
    assert "Sin reservas." in t and "0,0 % (0 de " in t and "Total: 0 (0,0 % de las reservas)" in t
    assert "Página" not in t and not [b for b in admin.botones if b.startswith(VER) and not b.endswith(":0")]


# ================================================================== AC-014-07 servicios mas solicitados
@pytest.mark.ac("AC-014-07")
def test_e2e_top_5_por_reservas_no_canceladas_empate_por_nombre_e_incluye_inactivos(esc, admin, ana):
    s = {n: servicio(esc, n, 30) for n in ("Aspirado", "Cera", "Motor", "Pulido")}
    s["Brillo"] = servicio(esc, "Brillo", 30, activo=False)
    s["Lavado"] = esc.servicio
    cuentas = {"Lavado": 3, "Aspirado": 2, "Brillo": 2, "Cera": 1, "Motor": 1, "Pulido": 1}
    h = 8
    for nombre, k in cuentas.items():
        for _ in range(k):
            reserva(esc, ana, local(2, h), srv=s[nombre], dur=30)
            h += 0 if h >= 17 else 1
    for _ in range(3):  # canceladas: no cuentan (Pulido no sube)
        reserva(esc, ana, local(2, 9), srv=s["Pulido"], estado="cancelada", dur=30)
    rango(admin, "06/03/2030 06/03/2030")
    t = admin.texto.split("2. Servicios más solicitados\n", 1)[1].split("\n\n", 1)[0]
    assert t.splitlines() == ["1. Lavado: 3 reservas", "2. Aspirado: 2 reservas", "3. Brillo: 2 reservas",
                              "4. Cera: 1 reserva", "5. Motor: 1 reserva"]


# ================================================================== AC-014-08 / 09 ocupacion
@pytest.mark.ac("AC-014-08")
@pytest.mark.ac("AC-014-09")
@pytest.mark.ac("AC-014-14")
def test_e2e_ocupacion_50_con_1_puesto_25_con_2_y_las_canceladas_no_ocupan(esc, admin, ana):
    miercoles = dia(2).weekday()
    esc.sql("UPDATE horario_atencion SET cierre = '10:00' WHERE lavadero_id = :l AND dia_semana = :d",
            l=esc.lav, d=miercoles)
    reserva(esc, ana, local(2, 8))  # 60 min = 2 franjas de 4
    reserva(esc, ana, local(2, 9), estado="cancelada")  # no ocupa
    rango(admin, "06/03/2030 06/03/2030")
    assert linea(admin.texto, "50,0 %") == "50,0 % (2 de 4 franjas de 30 min)"
    esc.sql("UPDATE lavadero SET puestos = 2 WHERE id = :l", l=esc.lav)
    admin.toca(ver(dia(2), dia(2)))  # Actualizar relee la base con los puestos vigentes
    assert "25,0 % (2 de 8 franjas de 30 min)" in admin.texto


@pytest.mark.ac("AC-014-09")
def test_e2e_periodo_sin_horario_de_atencion_lo_indica_sin_error(esc, admin, ana):
    esc.sql("DELETE FROM horario_atencion WHERE lavadero_id = :l", l=esc.lav)
    reserva(esc, ana, local(2, 8))
    rango(admin, "06/03/2030 06/03/2030")
    assert "3. Ocupación\nSin horario de atención en el periodo." in admin.texto


# ================================================================== AC-014-10 / 14 cancelaciones
@pytest.mark.ac("AC-014-10")
@pytest.mark.ac("AC-014-14")
def test_e2e_cancelaciones_por_cliente_y_por_negocio_con_los_flujos_reales_y_actualizar_las_incluye(esc, admin, ana):
    r_cli = reserva(esc, ana, local(2, 10))
    r_neg = reserva(esc, ana, local(2, 12))
    reserva(esc, ana, local(2, 14))
    reserva(esc, ana, local(2, 16))
    rango(admin, "06/03/2030 06/03/2030")
    assert "Total: 0 (0,0 % de las reservas)" in admin.texto
    actualizar = ver(dia(2), dia(2))
    cliente = bot_c(esc, ana)
    cliente.toca(f"{teclados.CB_MR_CX}{r_cli}")
    cliente.toca(f"{teclados.CB_MR_COK}{r_cli}")
    otro_admin = bot_c(esc, esc.nuevo_usuario("administrador"))
    otro_admin.toca(f"{teclados.CB_AG_DIA}{dia(2).isoformat()}:0")
    otro_admin.toca(f"{teclados.CB_AG_CX}{r_neg}")
    otro_admin.toca(f"{teclados.CB_AG_COK}{r_neg}")
    admin.toca(actualizar)  # lectura en vivo
    t = admin.texto
    assert "4. Cancelaciones\nTotal: 2 (50,0 % de las reservas)\n- Por el cliente: 1\n- Por el negocio: 1" in t
    assert linea(t, "- Cancelada:") == "- Cancelada: 2" and linea(t, "Total:") == "Total: 4"


# ================================================================== AC-014-13 otro lavadero
@pytest.mark.ac("AC-014-13")
def test_e2e_las_reservas_servicios_y_cancelaciones_de_otro_lavadero_no_cuentan(esc, admin, ana):
    lav_b = esc.otro_lavadero()
    cli_b = esc.nuevo_usuario("cliente", lav=lav_b)
    srv_b = servicio(esc, "ServicioDeB", 60, lav=lav_b)
    for h in range(8, 16):
        reserva(esc, cli_b, local(2, h), lav=lav_b, srv=srv_b, tip=esc.nuevo_tipo(lav=lav_b),
                estado="cancelada" if h % 2 else "confirmada")
    reserva(esc, ana, local(2, 10))
    rango(admin, "06/03/2030 06/03/2030")
    t = admin.texto
    assert linea(t, "Total:") == "Total: 1" and "ServicioDeB" not in t and "1. Lavado: 1 reserva" in t
    assert "Total: 0 (0,0 % de las reservas)" in t and "(2 de 20 franjas de 30 min)" in t
    b = bot_c(esc, esc.nuevo_usuario("administrador", lav=lav_b))
    b.toca(ver(dia(2), dia(2)))
    assert linea(b.texto, "Total:") == "Total: 8" and "Lavado" not in b.texto.split("2. Servicios")[1].split("3.")[0]


# ================================================================== AC-014-16 fallo tecnico
@pytest.mark.ac("AC-014-16")
@pytest.mark.parametrize("fallo", ["inesperado", "error_reporte"])
def test_e2e_fallo_tecnico_ofrece_reintentar_sin_datos_parciales(esc, adm, ana, fallo):
    reserva(esc, ana, local(0, 10))
    cons = consultas_de(esc)
    inestable = Inestable(cons.generar_reporte)
    if fallo == "error_reporte":
        def roto(*_a, **_k):
            if inestable.roto:
                raise ErrorReporte("No se pudo leer")
            return cons.generar_reporte(*_a, **_k)
        gen = roto
    else:
        gen = inestable
    admin = bot_c(esc, adm, consultas=replace(cons, generar_reporte=gen))
    inestable.roto = True
    admin.toca(MENU)
    admin.toca(f"{P}hoy")
    assert admin.textos == [mensajes.RP_ERROR]
    assert admin.etiquetas == ["Reintentar", "Cancelar"] and admin.botones[0] == ver(dia(0), dia(0))
    assert "TRAZA" not in admin.texto and "Total" not in admin.texto
    inestable.roto = False
    admin.toca(admin.botones[0])  # Reintentar
    assert admin.texto.startswith("Reporte del lun 04/03/2030") and linea(admin.texto, "Total:") == "Total: 1"


# ================================================================== AC-014-17 navegacion y Cancelar
@pytest.mark.ac("AC-014-17")
def test_e2e_cancelar_sube_de_reporte_a_periodo_y_a_menu_y_otro_periodo_vuelve_a_elegir(esc, admin):
    admin.toca(MENU)
    admin.toca(f"{P}7d")
    assert "Otro periodo" in admin.etiquetas and "Actualizar" in admin.etiquetas
    admin.toca(MENU)  # "Otro periodo"
    assert admin.texto == mensajes.RP_MENU
    admin.toca(f"{P}mes")
    admin.toca(CANCELAR)
    assert admin.texto == mensajes.RP_MENU
    admin.toca(CANCELAR)
    assert admin.texto == mensajes.MENU_PRINCIPAL and MENU in admin.botones


@pytest.mark.ac("AC-014-17")
def test_e2e_cancelar_el_rango_no_genera_nada_y_un_texto_posterior_no_se_procesa(esc, adm):
    admin, espia = admin_con_espia(esc, adm)
    admin.toca(MENU)
    admin.toca(RANGO)
    admin.toca(CANCELAR)
    assert admin.textos == [mensajes.RP_CANCELADO, mensajes.RP_MENU]
    assert "rp_flujo" not in admin.data and admin.data.get(navegacion.NAV, {}).get("actual") == MENU
    assert not admin.hay_handler(texto="01/03/2030 04/03/2030") and espia.llamadas == 0


@pytest.mark.ac("AC-014-17")
def test_e2e_abrir_otra_pantalla_descarta_el_paso_de_texto_del_rango(esc, adm):
    admin, espia = admin_con_espia(esc, adm)
    admin.toca(MENU)
    admin.toca(RANGO)
    admin.toca(teclados.CB_AG_HOY)  # el administrador abre la agenda sin terminar el rango
    assert admin.texto.startswith("Agenda del")
    assert not admin.hay_handler(texto="01/03/2030 04/03/2030")
    assert espia.llamadas == 0 and "rp_flujo" not in admin.data


# ================================================================== BUG-014-01 (hallado por la verificacion por mutacion)
@pytest.mark.ac("AC-014-10")
@pytest.mark.ac("BUG-014-01")
def test_e2e_bug_014_01_la_cancelacion_de_un_cliente_que_luego_pasa_a_empleado_cuenta_como_del_negocio(esc, admin, ana):
    """Afirma el comportamiento ACTUAL (defecto): el desglose usa el rol VIGENTE de la membresia responsable, y
    SPEC-013 convierte al cliente en empleado en la MISMA membresia (AC-013-01). Al corregirlo, esta prueba debe
    esperar "Por el cliente: 1 / Por el negocio: 0". Tambien mata el mutante R03 (`is not CLIENTE` -> `is ADMINISTRADOR`)."""
    rid = reserva(esc, ana, local(2, 10))
    cliente = bot_c(esc, ana)
    cliente.toca(f"{teclados.CB_MR_CX}{rid}")
    cliente.toca(f"{teclados.CB_MR_COK}{rid}")  # la cancela ella, como cliente
    rango(admin, "06/03/2030 06/03/2030")
    assert "- Por el cliente: 1\n- Por el negocio: 0" in admin.texto
    tid = esc.escalar("SELECT telegram_id FROM usuario WHERE id = :u", u=ana.usuario_id)
    admin.toca(teclados.CB_EMP_MENU)
    admin.toca(teclados.CB_EMP_VINCULAR)
    admin.escribe(str(tid))
    admin.toca(teclados.CB_EMP_SIN_NOMBRE)
    admin.toca(teclados.CB_EMP_OK_VIN)  # SPEC-013: pasa a empleado en la misma membresia
    assert esc.escalar("SELECT rol FROM membresia WHERE usuario_id = :u", u=ana.usuario_id) == "empleado"
    admin.toca(ver(dia(2), dia(2)))  # Actualizar
    assert "- Por el cliente: 0\n- Por el negocio: 1" in admin.texto  # DEFECTO: deberia seguir siendo del cliente
