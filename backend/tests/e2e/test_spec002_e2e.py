"""E2E SPEC-002 (Consulta de disponibilidad): "Ver disponibilidad" del cliente.

Handlers REALES `dp:*` (sin estado en memoria, DEC-093) + casos de uso reales `consultar_disponibilidad` y
`sugerir_fechas_con_cupo` + PostgreSQL real; "Reservar este servicio" abre el flujo real de SPEC-003. La consulta no
pide tipo de vehiculo (DEC-094, P02-06 confirmado). Arnes: `tests/lote_c_helpers.BotC` (todos los handlers de
`app.py`; sin UUID, callback_data <= 64, mensajes <= 4096 y sin mojibake en CADA mensaje).

Escenario: reloj falso lunes 2030-03-04 08:00 Bogota; horario 08:00-18:00 todos los dias; ventana 2 h - 30 dias;
1 puesto; "Lavado" 60 min.
"""
from __future__ import annotations

import re
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest

from src.interfaces.telegram import errores, mensajes, teclados
from src.modules.reservas.application import PrepararReservaCmd
from src.shared.errores import ErrorDominio
from tests.lote_a_helpers import reserva, servicio
from tests.lote_b_helpers import Inestable, con_fallas, nombrar
from tests.lote_c_helpers import BotC, bot_c
from tests.spec003_helpers import Escenario, crear_escenario, local

MENU, SPAG, F, D = teclados.CB_DP_MENU, teclados.CB_DP_SPAG, teclados.CB_DP_FECHAS, teclados.CB_DP_DIA
CANCELAR = teclados.CB_CANCELAR
ZONA = ZoneInfo("America/Bogota")
HORA_RE = re.compile(r"^\d{2}:\d{2}(  \d{2}:\d{2})*$")


# ------------------------------------------------------------------ fixtures y ayudas
@pytest.fixture
def esc(engine):
    e = crear_escenario(engine, puestos=1)
    e.sql("UPDATE servicio SET nombre = 'Lavado' WHERE id = :s", s=e.servicio)
    yield e
    e.limpiar()


@pytest.fixture
def ana(esc):
    return nombrar(esc, esc.nuevo_usuario("cliente"), "Ana")


@pytest.fixture
def cliente(esc, ana):
    return bot_c(esc, ana)


def dia(n: int) -> date:
    return local(n, 0).date()


def dcb(esc: Escenario, n: int, sid=None) -> str:
    return teclados.dp_dia_callback(str(sid or esc.servicio), dia(n))


def fcb(esc: Escenario, sid=None, pagina: int = 0) -> str:
    return teclados.dp_fechas_callback(str(sid or esc.servicio), pagina)


def horas(bot: BotC) -> list[str]:
    """Horas del mensaje (lineas de hasta 6 separadas por dos espacios)."""
    lineas = bot.texto.split("Horas libres para empezar:\n", 1)[1].split(f"\n{mensajes.DP_AVISO}")[0].splitlines()
    for x in lineas:
        assert HORA_RE.match(x) and len(x.split("  ")) <= mensajes.DP_HORAS_POR_LINEA, x
    return [h for x in lineas for h in x.split("  ")]


def consultar(bot: BotC, esc: Escenario, n: int, sid=None) -> None:
    """Ver disponibilidad -> servicio -> fecha (con los botones que ofrece cada pantalla)."""
    bot.toca(MENU)
    assert fcb(esc, sid) in bot.botones
    bot.toca(fcb(esc, sid))
    pagina = 0
    while dcb(esc, n, sid) not in bot.botones:
        pagina += 1
        assert fcb(esc, sid, pagina) in bot.botones, f"el dia {n} no se ofrece"
        bot.toca(fcb(esc, sid, pagina))
    bot.toca(dcb(esc, n, sid))


def fechas_ofrecidas(bot: BotC, esc: Escenario, sid=None) -> list[date]:
    bot.toca(fcb(esc, sid))
    out, pagina = [], 0
    while True:
        out += [date.fromisoformat(b.rsplit(":", 1)[1]) for b in bot.botones if b.startswith(D)]
        pagina += 1
        if fcb(esc, sid, pagina) not in bot.botones:
            return out
        bot.toca(fcb(esc, sid, pagina))


def horario_dia(esc: Escenario, n: int, *tramos: tuple[str, str]) -> None:
    d = dia(n).weekday()
    esc.sql("DELETE FROM horario_atencion WHERE lavadero_id = :l AND dia_semana = :d", l=esc.lav, d=d)
    for a, c in tramos:
        esc.sql("INSERT INTO horario_atencion (lavadero_id, dia_semana, apertura, cierre) VALUES (:l, :d, :a, :c)",
                l=esc.lav, d=d, a=a, c=c)


def llenar(esc: Escenario, n: int, desde: int = 8, hasta: int = 18) -> None:
    c = esc.nuevo_usuario("cliente")
    for h in range(desde, hasta):
        reserva(esc, c, local(n, h))


# ================================================================== flujo completo y AC-002-01
@pytest.mark.ac("AC-002-01")
@pytest.mark.ac("AC-002-15")
def test_e2e_ver_disponibilidad_servicio_fecha_y_horas_con_el_ejemplo_de_la_spec(esc, ana, cliente):
    horario_dia(esc, 2, ("08:00", "12:00"))
    reserva(esc, nombrar(esc, esc.nuevo_usuario("cliente"), "Beto"), local(2, 9))
    cliente.toca(CANCELAR)  # menu del cliente
    assert MENU in cliente.botones and "Ver disponibilidad" in cliente.etiquetas
    cliente.toca(MENU)
    assert cliente.texto.startswith(mensajes.DP_ELEGIR_SERVICIO) and "1. Lavado - 1 h" in cliente.texto
    cliente.toca(fcb(esc))
    assert cliente.texto.startswith("Servicio: Lavado\nDuración: 1 h")
    assert not any(b.startswith(teclados.CB_RV_TIPO) for b in cliente.botones)  # no pide tipo de vehiculo
    cliente.toca(dcb(esc, 2))
    assert cliente.texto.startswith("Lavado, mié 06/03/2030\nDuración: 1 h\nHoras libres para empezar:")
    assert horas(cliente) == ["08:00", "10:00", "10:30", "11:00"]
    assert cliente.texto.endswith(mensajes.DP_AVISO)
    assert cliente.etiquetas == ["Actualizar", "Otra fecha", "Reservar este servicio", "Cancelar"]
    assert cliente.botones[:3] == [dcb(esc, 2), fcb(esc), teclados.CB_RV_MENU]
    assert len(dcb(esc, 2).encode()) == 52 and len(fcb(esc).encode()) <= 45
    esc.sql("UPDATE lavadero SET puestos = 2 WHERE id = :l", l=esc.lav)
    cliente.toca(dcb(esc, 2))  # Actualizar
    assert horas(cliente) == ["08:00", "08:30", "09:00", "09:30", "10:00", "10:30", "11:00"]


@pytest.mark.ac("AC-002-01")
@pytest.mark.ac("AC-002-15")
def test_e2e_un_dia_completo_se_muestra_en_lineas_de_seis_horas(esc, cliente):
    consultar(cliente, esc, 2)
    h = horas(cliente)
    assert h[0] == "08:00" and h[-1] == "17:00" and len(h) == 19  # 17:30 terminaria a las 18:30
    assert len(cliente.texto.split("Horas libres para empezar:\n")[1].splitlines()[0].split("  ")) == 6


@pytest.mark.ac("AC-002-04")
@pytest.mark.parametrize(("dur", "esperado"), [
    (45, ["08:00", "08:30", "09:00", "10:30", "11:00"]),  # 2 franjas
    (30, ["08:00", "08:30", "09:00", "09:30", "10:30", "11:00", "11:30"]),  # 1 franja
    (31, ["08:00", "08:30", "09:00", "10:30", "11:00"]),  # 2 franjas
])
def test_e2e_la_duracion_ocupa_ceil_de_franjas_de_30_min(esc, cliente, dur, esperado):
    horario_dia(esc, 2, ("08:00", "12:00"))
    reserva(esc, esc.nuevo_usuario("cliente"), local(2, 10), dur=30)  # 10:00-10:30
    sid = servicio(esc, "Rapido", dur)  # sin tarifa: igual se consulta (DEC-094)
    consultar(cliente, esc, 2, sid)
    assert horas(cliente) == esperado


@pytest.mark.ac("AC-002-05")
def test_e2e_apertura_no_alineada_y_dos_tramos_sin_cruzar_el_descanso(esc, cliente):
    horario_dia(esc, 2, ("08:10", "12:00"), ("14:00", "18:00"))
    consultar(cliente, esc, 2)
    h = horas(cliente)
    assert h[0] == "08:30" and all(x.endswith((":00", ":30")) for x in h)
    assert "11:00" in h and "11:30" not in h and "12:00" not in h and "13:30" not in h and "14:00" in h
    assert h[-1] == "17:00"


# ================================================================== AC-002-06 ventana y dias con atencion
@pytest.mark.ac("AC-002-06")
def test_e2e_solo_se_ofrecen_los_dias_con_atencion_de_la_ventana_inclusiva(esc, cliente):
    jueves = dia(3).weekday()
    esc.sql("DELETE FROM horario_atencion WHERE lavadero_id = :l AND dia_semana = :d", l=esc.lav, d=jueves)
    cliente.toca(MENU)
    ofrecidas = fechas_ofrecidas(cliente, esc)
    esperadas = [dia(n) for n in range(0, 31) if dia(n).weekday() != jueves]
    assert ofrecidas == esperadas  # de hoy al dia 30, sin los jueves
    cliente.toca(dcb(esc, 0))
    assert horas(cliente)[0] == "10:00"  # ahora + 2 h, inclusivo
    cliente.toca(dcb(esc, 30))
    assert horas(cliente) == ["08:00"]  # ahora + 30 dias exactos, inclusivo


@pytest.mark.ac("AC-002-06")
@pytest.mark.parametrize(("n", "texto"), [(3, mensajes.DP_DIA_SIN_ATENCION), (32, mensajes.RV_FUERA_DE_VENTANA),
                                          (-1, mensajes.RV_FUERA_DE_VENTANA)])
def test_e2e_una_fecha_sin_atencion_o_fuera_de_la_ventana_por_un_boton_viejo_se_rechaza(esc, cliente, n, texto):
    esc.sql("DELETE FROM horario_atencion WHERE lavadero_id = :l AND dia_semana = :d", l=esc.lav, d=dia(3).weekday())
    cliente.toca(dcb(esc, n))
    assert cliente.textos[0] == texto
    assert cliente.texto.startswith("Servicio: Lavado") and dcb(esc, 0) in cliente.botones  # vuelve a las fechas


# ================================================================== AC-002-02 / AC-002-03 sin cupo
@pytest.mark.ac("AC-002-02")
def test_e2e_dia_sin_cupo_sugiere_las_5_fechas_mas_cercanas_como_botones_que_abren_esa_fecha(esc, cliente):
    llenar(esc, 3)
    llenar(esc, 2)  # tambien lleno: se salta
    consultar(cliente, esc, 3)
    assert cliente.texto == mensajes.dp_sin_cupo("Lavado", dia(3))
    sugeridas = [b for b in cliente.botones if b.startswith(D)]
    assert sugeridas == [dcb(esc, n) for n in (0, 1, 4, 5, 6)]  # 4 y 1 (a 1-2 dias), 5, 6 y 0; en orden
    assert cliente.etiquetas[:5] == ["lun 04/03", "mar 05/03", "vie 08/03", "sáb 09/03", "dom 10/03"]
    cliente.toca(dcb(esc, 4))
    assert horas(cliente)[0] == "08:00"


@pytest.mark.ac("AC-002-03")
def test_e2e_sin_ningun_dia_con_cupo_informa_los_n_dias_sin_botones_de_fecha(esc, cliente):
    esc.sql("UPDATE lavadero SET max_anticipacion_dias = 2 WHERE id = :l", l=esc.lav)
    llenar(esc, 0, desde=10)
    llenar(esc, 1)
    llenar(esc, 2)
    consultar(cliente, esc, 1)
    assert cliente.texto == ("No hay horas libres para Lavado el mar 05/03/2030.\n"
                             "No hay disponibilidad en los próximos 2 días.")
    assert [b for b in cliente.botones if b.startswith(D)] == [dcb(esc, 1)]  # solo Actualizar
    assert cliente.etiquetas == ["Actualizar", "Cancelar"]


# ================================================================== AC-002-07 / 08 / 11 que ocupa cupo
@pytest.mark.ac("AC-002-07")
def test_e2e_confirmada_y_en_atencion_ocupan_y_cancelada_y_finalizada_no(esc, cliente):
    c = esc.nuevo_usuario("cliente")
    for h, estado in ((8, "confirmada"), (10, "en atencion"), (12, "cancelada"), (14, "finalizada")):
        reserva(esc, c, local(2, h), estado=estado)
    consultar(cliente, esc, 2)
    h = horas(cliente)
    assert "08:00" not in h and "10:00" not in h and "12:00" in h and "14:00" in h


@pytest.mark.ac("AC-002-08")
@pytest.mark.ac("AC-002-12")
def test_e2e_actualizar_lee_los_puestos_vigentes_cada_vez(esc, cliente):
    reserva(esc, esc.nuevo_usuario("cliente"), local(2, 10))
    consultar(cliente, esc, 2)
    assert "10:00" not in horas(cliente)
    esc.sql("UPDATE lavadero SET puestos = 2 WHERE id = :l", l=esc.lav)
    cliente.toca(dcb(esc, 2))
    assert "10:00" in horas(cliente)
    esc.sql("UPDATE lavadero SET puestos = 1 WHERE id = :l", l=esc.lav)
    cliente.toca(dcb(esc, 2))
    assert "10:00" not in horas(cliente)


@pytest.mark.ac("AC-002-11")
def test_e2e_reservas_de_otro_lavadero_no_ocupan_cupo(esc, cliente):
    lav_b = esc.otro_lavadero(puestos=1)
    llenar_b = esc.nuevo_usuario("cliente", lav=lav_b)
    for h in range(8, 18):
        reserva(esc, llenar_b, local(2, h), lav=lav_b)
    consultar(cliente, esc, 2)
    assert len(horas(cliente)) == 19


# ================================================================== AC-002-12 cupo ocupado despues de mostrarlo
@pytest.mark.ac("AC-002-12")
def test_e2e_un_cupo_mostrado_y_ocupado_despues_se_rechaza_al_reservar_y_actualizar_ya_no_lo_ofrece(esc, ana, cliente):
    consultar(cliente, esc, 2)
    assert "11:00" in horas(cliente)
    cliente.toca(teclados.CB_RV_MENU)  # "Reservar este servicio": abre el flujo de SPEC-003
    assert any(b.startswith(teclados.CB_RV_TIPO) for b in cliente.botones)
    cliente.toca(f"{teclados.CB_RV_TIPO}{esc.tipo}")
    cliente.toca(f"{teclados.CB_RV_SERV}{esc.servicio}")
    cliente.toca(f"{teclados.CB_RV_FECHA}{dia(2).isoformat()}")
    cliente.toca(f"{teclados.CB_RV_HORA}1100")
    cliente.toca(teclados.CB_RV_OMITIR)
    ok = next(b for b in cliente.botones if b.startswith(teclados.CB_RV_OK))
    esc.confirmar(local(2, 11), ctx=esc.nuevo_usuario("cliente"))  # otro cliente lo toma
    total = esc.total_reservas()
    cliente.toca(ok)
    assert cliente.texto.startswith(mensajes.RV_SIN_CUPO) and esc.total_reservas() == total
    cliente.toca(dcb(esc, 2))  # boton Actualizar de la consulta anterior
    assert "11:00" not in horas(cliente)


@pytest.mark.ac("AC-002-15")
def test_e2e_reservar_este_servicio_abre_el_flujo_de_reserva_y_se_completa(esc, ana, cliente):
    consultar(cliente, esc, 2)
    cliente.toca(teclados.CB_RV_MENU)
    cliente.toca(f"{teclados.CB_RV_TIPO}{esc.tipo}")
    cliente.toca(f"{teclados.CB_RV_SERV}{esc.servicio}")
    cliente.toca(f"{teclados.CB_RV_FECHA}{dia(2).isoformat()}")
    cliente.toca(f"{teclados.CB_RV_HORA}0800")
    cliente.toca(teclados.CB_RV_OMITIR)
    cliente.toca(next(b for b in cliente.botones if b.startswith(teclados.CB_RV_OK)))
    assert cliente.texto.startswith("Reserva confirmada") and esc.total_reservas() == 1
    cliente.toca(dcb(esc, 2))
    assert "08:00" not in horas(cliente)


# ================================================================== AC-002-09 servicio inactivo, ajeno o sin tarifa
@pytest.mark.ac("AC-002-09")
def test_e2e_servicio_desactivado_informa_y_vuelve_a_la_lista(esc, cliente):
    cliente.toca(MENU)
    cliente.toca(fcb(esc))
    esc.sql("UPDATE servicio SET activo = false WHERE id = :s", s=esc.servicio)
    cliente.toca(dcb(esc, 2))
    assert cliente.textos[0] == mensajes.RV_SERVICIO_INACTIVO
    assert cliente.texto == mensajes.DP_SIN_SERVICIOS  # la lista vigente ya no lo trae
    cliente.toca(fcb(esc))
    assert cliente.textos[0] == mensajes.RV_SERVICIO_INACTIVO


@pytest.mark.ac("AC-002-09")
def test_e2e_servicio_de_otro_lavadero_o_inexistente_responde_no_encontrado(esc, cliente):
    lav_b = esc.otro_lavadero()
    sid_b = servicio(esc, "De B", 60, lav=lav_b)
    for sid in (sid_b, "00000000-0000-4000-8000-000000000001"):
        for cb in (fcb(esc, sid), dcb(esc, 2, sid)):
            cliente.toca(cb)
            assert cliente.textos[0] == errores.NO_ENCONTRADO, cb
            assert cliente.texto.startswith(mensajes.DP_ELEGIR_SERVICIO) and "De B" not in cliente.texto


@pytest.mark.ac("AC-002-09")
def test_e2e_la_consulta_no_exige_tipo_ni_tarifa(esc, cliente):
    sid = servicio(esc, "Sin tarifa", 60)  # ningun precio para ningun tipo
    esc.sql("UPDATE tipo_vehiculo SET activo = false WHERE lavadero_id = :l", l=esc.lav)
    consultar(cliente, esc, 2, sid)
    assert len(horas(cliente)) == 19


# ================================================================== AC-002-10 rol
@pytest.mark.ac("AC-002-10")
@pytest.mark.parametrize("rol", ["empleado", "administrador"])
def test_e2e_empleado_o_administrador_no_usan_la_consulta_ni_con_callbacks(esc, rol):
    bot = bot_c(esc, esc.nuevo_usuario(rol))
    bot.toca(CANCELAR)
    assert MENU not in bot.botones
    for cb in (MENU, f"{SPAG}0", fcb(esc), dcb(esc, 2)):
        bot.toca(cb)
        assert bot.textos == [errores.NO_AUTORIZADO], cb


@pytest.mark.ac("AC-002-10")
def test_e2e_sin_perfil_se_pide_el_enlace(esc):
    lav_b = esc.otro_lavadero()
    bot = BotC(esc, 4_000_000_001, lav=lav_b)  # telegram_id sin usuario
    bot.toca(MENU)
    assert bot.textos == [errores.SIN_PERFIL]


# ================================================================== AC-002-13 error del backend
@pytest.mark.ac("AC-002-13")
def test_e2e_error_del_backend_muestra_mensaje_claro_con_reintentar_y_reintentar_funciona(esc, ana):
    inestable = Inestable(esc.reservas.consultar_disponibilidad)
    cliente = bot_c(esc, ana, reservas=con_fallas(esc, consultar_disponibilidad=inestable))
    cliente.toca(MENU)
    cliente.toca(fcb(esc))
    inestable.roto = True
    cliente.toca(dcb(esc, 2))
    assert cliente.textos == [mensajes.DP_ERROR] and "TRAZA" not in cliente.texto
    assert cliente.etiquetas == ["Reintentar", "Cancelar"] and cliente.botones[0] == dcb(esc, 2)
    inestable.roto = False
    cliente.toca(cliente.botones[0])
    assert len(horas(cliente)) == 19


@pytest.mark.ac("AC-002-13")
def test_e2e_error_al_sugerir_fechas_tambien_ofrece_reintentar(esc, ana):
    inestable = Inestable(esc.reservas.sugerir_fechas_con_cupo)
    cliente = bot_c(esc, ana, reservas=con_fallas(esc, sugerir_fechas_con_cupo=inestable))
    llenar(esc, 2)
    inestable.roto = True
    cliente.toca(dcb(esc, 2))
    assert cliente.textos == [mensajes.DP_ERROR] and cliente.botones[0] == dcb(esc, 2)


# ================================================================== AC-002-15 Cancelar sube un nivel
@pytest.mark.ac("AC-002-15")
def test_e2e_cancelar_sube_de_horas_a_fechas_a_servicios_y_al_menu(esc, cliente):
    consultar(cliente, esc, 9)
    cliente.toca(CANCELAR)
    assert cliente.texto.startswith("Servicio: Lavado") and dcb(esc, 0) in cliente.botones
    cliente.toca(CANCELAR)
    assert cliente.texto.startswith(mensajes.DP_ELEGIR_SERVICIO)
    cliente.toca(CANCELAR)
    assert cliente.texto == mensajes.MENU_PRINCIPAL and MENU in cliente.botones


@pytest.mark.ac("AC-002-15")
def test_e2e_los_servicios_se_paginan_y_ningun_texto_lleva_uuid(esc, cliente):
    for i in range(9):
        servicio(esc, f"Servicio {i:02d}", 30)
    cliente.toca(MENU)
    assert len([b for b in cliente.botones if b.startswith(F)]) == 8 and f"{SPAG}1" in cliente.botones
    cliente.toca(f"{SPAG}1")
    assert len([b for b in cliente.botones if b.startswith(F)]) == 2 and "Página 2 de 2." in cliente.texto


# ================================================================== AC-002-14 coherencia con SPEC-003
@pytest.mark.ac("AC-002-14")
@pytest.mark.parametrize("n", [0, 2, 29])
def test_e2e_toda_hora_ofrecida_la_acepta_preparar_reserva_y_ninguna_otra(esc, ana, cliente, n):
    horario_dia(esc, n, ("08:10", "12:00"), ("14:00", "18:00"))
    c = esc.nuevo_usuario("cliente")
    reserva(esc, c, local(n, 11))
    reserva(esc, c, local(n, 15), dur=30)
    consultar(cliente, esc, n)
    ofrecidas = set(horas(cliente))
    for minuto in range(0, 24 * 60, 15):
        hh = f"{minuto // 60:02d}:{minuto % 60:02d}"
        inicio = datetime.combine(dia(n), time(minuto // 60, minuto % 60), tzinfo=ZONA)
        try:
            esc.reservas.preparar_reserva(PrepararReservaCmd(esc.servicio, esc.tipo, inicio, None), ana)
            aceptada = True
        except ErrorDominio:
            aceptada = False
        assert aceptada == (hh in ofrecidas), hh
    assert ofrecidas


@pytest.mark.ac("AC-002-03")
def test_e2e_si_la_ventana_solo_tiene_el_dia_consultado_y_esta_lleno_informa_sin_disponibilidad(esc, cliente):
    """Mutante D07 (sin el retorno temprano cuando no hay otras fechas candidatas): no debe fallar."""
    esc.sql("UPDATE lavadero SET max_anticipacion_dias = 1 WHERE id = :l", l=esc.lav)
    esc.sql("DELETE FROM horario_atencion WHERE lavadero_id = :l AND dia_semana = :d", l=esc.lav, d=dia(1).weekday())
    llenar(esc, 0, desde=10)
    consultar(cliente, esc, 0)
    assert cliente.texto == ("No hay horas libres para Lavado el lun 04/03/2030.\n"
                             "No hay disponibilidad en los próximos 1 día.")
