"""SPEC-003: dominio puro de reservas (franjas, ventana de anticipacion, snapshot, observaciones, token)."""
from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from src.modules.reservas.domain.errores import (
    FueraDeHorario,
    FueraDeVentana,
    InicioEnElPasado,
    InicioNoAlineado,
    ObservacionesInvalidas,
    SolicitudInvalida,
)
from src.modules.reservas.domain.estado import ESTADOS_ACTIVOS, EstadoReserva
from src.modules.reservas.domain.franjas import (
    Ocupacion,
    cabe_en_horario,
    esta_alineado,
    fin_de_reserva,
    franjas_ocupadas,
    hay_cupo,
    inicios_del_dia,
    inicios_libres,
    mas_cercanos,
    unir_tramos,
    validar_inicio,
    ventana_valida,
)
from src.modules.reservas.domain.modelo import construir_reserva, normalizar_observaciones, validar_token

ZONA = ZoneInfo("America/Bogota")
AHORA = datetime(2030, 3, 4, 13, 0, tzinfo=UTC)  # lunes 08:00 Bogota
HORARIO = {d: [(time(8), time(18))] for d in range(7)}


def loc(dias: int, h: int, m: int = 0) -> datetime:
    f = (AHORA.astimezone(ZONA) + timedelta(days=dias)).date()
    return datetime.combine(f, time(h, m), tzinfo=ZONA)


# ---------------------------------------------------------------- franjas (BR-16, BR-22)

@pytest.mark.ac("AC-003-08")
@pytest.mark.parametrize(("minutos", "franjas"), [(1, 1), (30, 1), (31, 2), (45, 2), (60, 2), (61, 3), (90, 3), (120, 4)])
def test_franjas_ocupadas_es_techo_de_duracion_sobre_30(minutos, franjas):
    assert franjas_ocupadas(minutos) == franjas


@pytest.mark.ac("AC-003-08")
def test_duracion_no_positiva_es_invalida():
    with pytest.raises(ValueError):
        franjas_ocupadas(0)


@pytest.mark.ac("AC-003-08")
def test_alineacion_a_30_minutos_en_hora_local():
    assert esta_alineado(loc(2, 10, 0), ZONA)
    assert esta_alineado(loc(2, 10, 30), ZONA)
    assert not esta_alineado(loc(2, 10, 15), ZONA)
    assert not esta_alineado(loc(2, 10, 0) + timedelta(seconds=1), ZONA)
    assert esta_alineado(datetime(2030, 3, 6, 15, 0, tzinfo=UTC), ZONA)  # 10:00 Bogota


@pytest.mark.ac("AC-003-08")
def test_termina_exactamente_al_cierre_es_valido_y_una_franja_despues_no():
    assert cabe_en_horario(loc(2, 17, 0), 2, HORARIO, ZONA)  # 17:00-18:00
    assert not cabe_en_horario(loc(2, 17, 30), 2, HORARIO, ZONA)  # termina 18:30
    assert cabe_en_horario(loc(2, 17, 30), 1, HORARIO, ZONA)
    assert not cabe_en_horario(loc(2, 7, 30), 1, HORARIO, ZONA)  # antes de abrir


@pytest.mark.ac("AC-003-08")
def test_reserva_no_cruza_un_descanso_entre_tramos_pero_si_tramos_contiguos():
    con_descanso = {0: [(time(8), time(12)), (time(14), time(18))]}
    assert not cabe_en_horario(loc(0, 11, 0), 4, con_descanso, ZONA)  # 11:00-13:00 cruza el descanso
    assert cabe_en_horario(loc(0, 14, 0), 2, con_descanso, ZONA)
    contiguos = {0: [(time(8), time(12)), (time(12), time(18))]}
    assert cabe_en_horario(loc(0, 11, 0), 4, contiguos, ZONA)
    assert unir_tramos([(time(12), time(18)), (time(8), time(12))]) == [(time(8), time(18))]


@pytest.mark.ac("AC-003-08")
def test_inicios_del_dia_solo_los_que_terminan_al_cierre_o_antes():
    inicios = inicios_del_dia(loc(2, 0).date(), 2, HORARIO, ZONA)
    assert inicios[0] == loc(2, 8, 0)
    assert inicios[-1] == loc(2, 17, 0)  # 17:30 + 60 min pasaria del cierre
    assert len(inicios) == 19
    una = inicios_del_dia(loc(2, 0).date(), 1, HORARIO, ZONA)
    assert una[-1] == loc(2, 17, 30)
    assert inicios_del_dia(loc(2, 0).date(), 1, {}, ZONA) == []  # dia cerrado


@pytest.mark.ac("AC-003-08")
def test_apertura_no_alineada_ofrece_el_siguiente_multiplo_de_30():
    inicios = inicios_del_dia(loc(2, 0).date(), 1, {d: [(time(8, 10), time(10))] for d in range(7)}, ZONA)
    assert [i.time() for i in inicios] == [time(8, 30), time(9, 0), time(9, 30)]


# ---------------------------------------------------------------- ventana de anticipacion (BR-14, DEC-033)

@pytest.mark.ac("AC-003-04")
def test_limite_inferior_exacto_2_horas_es_valido_y_un_minuto_menos_no():
    assert ventana_valida(AHORA + timedelta(hours=2), AHORA, ZONA, 2, 30)
    assert not ventana_valida(AHORA + timedelta(hours=2) - timedelta(minutes=1), AHORA, ZONA, 2, 30)
    assert not ventana_valida(AHORA + timedelta(hours=2) - timedelta(seconds=1), AHORA, ZONA, 2, 30)


@pytest.mark.ac("AC-003-04")
def test_limite_superior_exacto_30_dias_es_valido_y_un_minuto_mas_no():
    limite = AHORA + timedelta(days=30)
    assert ventana_valida(limite, AHORA, ZONA, 2, 30)
    assert not ventana_valida(limite + timedelta(minutes=1), AHORA, ZONA, 2, 30)


@pytest.mark.ac("AC-003-04")
def test_ventana_usa_la_configuracion_del_lavadero():
    assert ventana_valida(AHORA + timedelta(hours=5), AHORA, ZONA, 5, 3)
    assert not ventana_valida(AHORA + timedelta(hours=4, minutes=59), AHORA, ZONA, 5, 3)
    assert not ventana_valida(AHORA + timedelta(days=3, minutes=1), AHORA, ZONA, 5, 3)


@pytest.mark.ac("AC-003-04")
def test_maximo_en_dias_de_calendario_de_la_zona_del_lavadero():
    """Con horario de verano, 30 dias son 30 dias de pared (no 720 h): se evalua en la zona del lavadero."""
    ny = ZoneInfo("America/New_York")
    ahora = datetime(2030, 3, 1, 12, 0, tzinfo=ny)  # el 10 de marzo de 2030 cambia la hora
    limite_pared = datetime(2030, 3, 31, 12, 0, tzinfo=ny)
    assert ventana_valida(limite_pared, ahora, ny, 2, 30)
    assert not ventana_valida(limite_pared + timedelta(minutes=1), ahora, ny, 2, 30)


@pytest.mark.ac("AC-003-04")
def test_validar_inicio_acepta_los_dos_limites_y_rechaza_fuera():
    validar_inicio(loc(0, 10, 0), 2, AHORA, ZONA, HORARIO, 2, 30)  # exactamente +2 h
    validar_inicio(loc(30, 8, 0), 2, AHORA, ZONA, HORARIO, 2, 30)  # exactamente +30 d
    with pytest.raises(FueraDeVentana):
        validar_inicio(loc(0, 9, 30), 2, AHORA, ZONA, HORARIO, 2, 30)  # 1 franja menos de 2 h
    with pytest.raises(FueraDeVentana):
        validar_inicio(loc(30, 8, 30), 2, AHORA, ZONA, HORARIO, 2, 30)


@pytest.mark.ac("AC-003-08")
def test_validar_inicio_rechaza_pasado_no_alineado_y_cierre():
    with pytest.raises(InicioEnElPasado):
        validar_inicio(loc(-1, 10, 0), 2, AHORA, ZONA, HORARIO, 2, 30)
    with pytest.raises(InicioNoAlineado):
        validar_inicio(loc(2, 10, 15), 2, AHORA, ZONA, HORARIO, 2, 30)
    with pytest.raises(FueraDeHorario):
        validar_inicio(loc(2, 17, 30), 2, AHORA, ZONA, HORARIO, 2, 30)
    validar_inicio(loc(2, 17, 0), 2, AHORA, ZONA, HORARIO, 2, 30)


@pytest.mark.ac("AC-003-08")
def test_validar_inicio_exige_zona_horaria():
    with pytest.raises(SolicitudInvalida):
        validar_inicio(datetime(2030, 3, 6, 10, 0), 2, AHORA, ZONA, HORARIO, 2, 30)


# ---------------------------------------------------------------- capacidad por franja (BR-16)

@pytest.mark.ac("AC-003-06")
def test_cupo_exige_menos_activas_que_puestos_en_cada_franja():
    base = loc(2, 10, 0)
    una = [Ocupacion(base, base + timedelta(minutes=60))]
    assert not hay_cupo(base, 2, una, 1)
    assert hay_cupo(base, 2, una, 2)
    # la reserva de 10:30-11:00 solo pisa la segunda franja de la pedida (10:00-11:00)
    solapa = [Ocupacion(base + timedelta(minutes=30), base + timedelta(minutes=60))]
    assert not hay_cupo(base, 2, solapa, 1)
    assert hay_cupo(base, 1, solapa, 1)  # una franja de 10:00-10:30 queda libre
    assert hay_cupo(base + timedelta(minutes=60), 2, solapa, 1)  # contigua, sin solape


@pytest.mark.ac("AC-003-06")
def test_segunda_franja_llena_rechaza_servicio_de_dos_franjas():
    base = loc(2, 10, 0)
    ocupa_segunda = [Ocupacion(base + timedelta(minutes=30), base + timedelta(minutes=60))]
    assert not hay_cupo(base, 2, ocupa_segunda, 1)


@pytest.mark.ac("AC-003-06")
def test_inicios_libres_excluyen_los_que_pisan_franjas_llenas():
    f = loc(2, 0).date()
    ocupa = [Ocupacion(loc(2, 10, 0), loc(2, 11, 0))]
    libres = inicios_libres(f, 2, HORARIO, ZONA, ocupa, 1, AHORA, 2, 30)
    assert loc(2, 9, 0) in libres
    assert loc(2, 9, 30) not in libres  # 9:30-10:30 pisa 10:00
    assert loc(2, 10, 0) not in libres
    assert loc(2, 10, 30) not in libres
    assert loc(2, 11, 0) in libres
    assert inicios_libres(f, 2, HORARIO, ZONA, ocupa, 2, AHORA, 2, 30) == inicios_del_dia(f, 2, HORARIO, ZONA)


@pytest.mark.ac("AC-003-04")
def test_inicios_libres_respetan_la_ventana_de_anticipacion():
    hoy = AHORA.astimezone(ZONA).date()
    libres = inicios_libres(hoy, 1, HORARIO, ZONA, [], 1, AHORA, 2, 30)
    assert libres[0] == loc(0, 10, 0)  # ahora 08:00 + 2 h
    assert libres[-1] == loc(0, 17, 30)


@pytest.mark.ac("AC-003-03")
def test_alternativas_son_las_5_mas_cercanas_en_orden_cronologico():
    pedido = loc(2, 12, 0)
    libres = [loc(2, h, m) for h in range(8, 18) for m in (0, 30)]
    alt = mas_cercanos(pedido, libres)
    assert len(alt) == 5
    assert pedido not in alt
    assert list(alt) == sorted(alt)
    assert alt == (loc(2, 10, 30), loc(2, 11, 0), loc(2, 11, 30), loc(2, 12, 30), loc(2, 13, 0))  # 90 min empata
    assert mas_cercanos(pedido, [loc(2, 9, 0)]) == (loc(2, 9, 0),)
    assert mas_cercanos(pedido, []) == ()


@pytest.mark.ac("AC-003-03")
def test_alternativas_empate_prefiere_la_mas_temprana():
    pedido = loc(2, 12, 0)
    alt = mas_cercanos(pedido, [loc(2, 11, 30), loc(2, 12, 30)], maximo=1)
    assert alt == (loc(2, 11, 30),)


# ---------------------------------------------------------------- snapshot, observaciones, token

@pytest.mark.ac("AC-003-11")
def test_reserva_guarda_duracion_y_precio_vigentes_y_fin_por_franjas():
    n = construir_reserva(uuid4(), uuid4(), uuid4(), uuid4(), loc(2, 10, 0), 45, Decimal("30000"), None, "a" * 32)
    assert n.duracion_minutos == 45  # duracion exacta del servicio, no de las franjas
    assert n.franjas == 2
    assert n.fin == loc(2, 10, 0) + timedelta(minutes=60)  # DEC-041: inicio + franjas x 30
    assert n.precio == Decimal("30000")
    assert fin_de_reserva(loc(2, 10, 0), 3) == loc(2, 11, 30).astimezone(UTC)


@pytest.mark.ac("AC-003-01")
def test_reserva_nace_confirmada_y_el_enum_es_unico():
    n = construir_reserva(uuid4(), uuid4(), uuid4(), uuid4(), loc(2, 10, 0), 30, Decimal("1"), None, "a" * 32)
    assert n.estado is EstadoReserva.CONFIRMADA
    assert EstadoReserva.EN_ATENCION.value == "en atencion"
    assert set(ESTADOS_ACTIVOS) == {EstadoReserva.CONFIRMADA, EstadoReserva.EN_ATENCION}


@pytest.mark.ac("AC-003-12")
def test_observaciones_300_caracteres_se_aceptan_y_301_se_rechazan():
    assert normalizar_observaciones("x" * 300) == "x" * 300
    with pytest.raises(ObservacionesInvalidas):
        normalizar_observaciones("x" * 301)
    assert normalizar_observaciones("  ") is None
    assert normalizar_observaciones(None) is None
    assert normalizar_observaciones("  hola ") == "hola"


@pytest.mark.ac("AC-003-02")
def test_token_debe_ser_uuid_hex_de_32_caracteres():
    t = uuid4().hex
    assert validar_token(t) == t
    assert validar_token(t.upper()) == t
    for malo in (None, "", "abc", t + "0", str(uuid4()), "g" * 32):
        with pytest.raises(SolicitudInvalida):
            validar_token(malo)
