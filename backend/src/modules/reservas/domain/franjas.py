"""Calculo puro de franjas (BR-16, BR-22, DEC-038). Reutilizable por SPEC-002. Sin I/O ni reloj propio:
la hora actual entra como argumento (el caso de uso la obtiene del puerto Clock)."""
from __future__ import annotations

import math
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from src.modules.reservas.domain.errores import (
    FueraDeHorario,
    FueraDeVentana,
    InicioEnElPasado,
    InicioNoAlineado,
    SolicitudInvalida,
)

FRANJA_MIN = 30
FRANJA = timedelta(minutes=FRANJA_MIN)
MAX_ALTERNATIVAS = 5

# dia_semana (0 = lunes ... 6 = domingo) -> tramos (apertura, cierre) del dia
Horario = Mapping[int, Sequence[tuple[time, time]]]


@dataclass(frozen=True, slots=True)
class Ocupacion:
    """Intervalo [inicio, fin) de una reserva activa."""

    inicio: datetime
    fin: datetime


@dataclass(frozen=True, slots=True)
class FranjaSobrecupo:
    """Franja de 30 min (inicio en UTC) con mas reservas activas que los puestos evaluados."""

    inicio: datetime
    activas: int


def franjas_en_sobrecupo(
    ocupaciones: Sequence[Ocupacion], puestos: int, ahora: datetime
) -> list[FranjaSobrecupo]:
    """BR-23, AC-012-06: franjas FUTURAS (inicio >= ahora) con activas > puestos; igual NO es sobrecupo.
    `ocupaciones` son solo reservas activas; cada una aporta una unidad a cada franja de 30 min que cubre
    (las reservas nacen alineadas a la rejilla de 30 min, BR-16). Orden cronologico."""
    conteo: Counter[datetime] = Counter()
    for o in ocupaciones:
        cursor, fin = o.inicio.astimezone(UTC), o.fin.astimezone(UTC)
        while cursor < fin:
            if cursor >= ahora:
                conteo[cursor] += 1
            cursor += FRANJA
    return [FranjaSobrecupo(i, n) for i, n in sorted(conteo.items()) if n > puestos]


def franjas_ocupadas(duracion_min: int) -> int:
    """`ceil(duracion/30)` (BR-16)."""
    if duracion_min <= 0:
        raise ValueError("La duracion debe ser positiva")
    return math.ceil(duracion_min / FRANJA_MIN)


def fin_de_reserva(inicio: datetime, franjas: int) -> datetime:
    """`fin = inicio + franjas x 30 min` (DEC-041), en aritmetica exacta (UTC)."""
    return inicio.astimezone(UTC) + franjas * FRANJA


def _exigir_zona(inicio: datetime) -> None:
    if inicio.tzinfo is None or inicio.utcoffset() is None:
        raise SolicitudInvalida("La fecha y hora deben incluir zona horaria")


def esta_alineado(inicio: datetime, zona: ZoneInfo) -> bool:
    """El inicio cae justo en una franja de 30 min de la hora del lavadero (BR-16)."""
    local = inicio.astimezone(zona)
    return local.minute % FRANJA_MIN == 0 and local.second == 0 and local.microsecond == 0


def unir_tramos(tramos: Sequence[tuple[time, time]]) -> list[tuple[time, time]]:
    """Ordena y funde tramos contiguos o solapados (cierre == apertura siguiente forman un solo tramo)."""
    unidos: list[tuple[time, time]] = []
    for apertura, cierre in sorted(tramos):
        if unidos and apertura <= unidos[-1][1]:
            unidos[-1] = (unidos[-1][0], max(unidos[-1][1], cierre))
        else:
            unidos.append((apertura, cierre))
    return unidos


def cabe_en_horario(inicio: datetime, franjas: int, horario: Horario, zona: ZoneInfo) -> bool:
    """BR-22: las `franjas` franjas consecutivas terminan a la hora de cierre o antes, dentro de un tramo."""
    ini = inicio.astimezone(zona)
    fin = fin_de_reserva(inicio, franjas).astimezone(zona)
    if fin.date() != ini.date():
        return False
    return any(a <= ini.time() and fin.time() <= c for a, c in unir_tramos(horario.get(ini.weekday(), ())))


def ventana_valida(inicio: datetime, ahora: datetime, zona: ZoneInfo, min_horas: int, max_dias: int) -> bool:
    """BR-14, DEC-033: `inicio >= ahora + minimo` e `inicio <= ahora + maximo`, ambos inclusivos. El minimo
    son horas exactas; el maximo son dias de calendario en la zona del lavadero."""
    minimo = ahora.astimezone(UTC) + timedelta(hours=min_horas)
    maximo = ahora.astimezone(zona) + timedelta(days=max_dias)
    return minimo <= inicio <= maximo


def cambio_en_plazo(inicio: datetime, ahora: datetime, limite_horas: int) -> bool:
    """BR-14, DEC-056: modificar o cancelar se permite si `inicio - ahora >= limite` (inclusivo)."""
    return inicio - ahora >= timedelta(hours=limite_horas)


def validar_inicio(
    inicio: datetime,
    franjas: int,
    ahora: datetime,
    zona: ZoneInfo,
    horario: Horario,
    min_horas: int,
    max_dias: int,
) -> None:
    """Valida el inicio pedido. Errores (en este orden): SolicitudInvalida, InicioEnElPasado, FueraDeVentana,
    InicioNoAlineado, FueraDeHorario."""
    _exigir_zona(inicio)
    if inicio < ahora:
        raise InicioEnElPasado("La franja elegida ya paso")
    if not ventana_valida(inicio, ahora, zona, min_horas, max_dias):
        raise FueraDeVentana(
            f"La reserva debe hacerse con al menos {min_horas} h y como maximo {max_dias} dias "
            "de anticipacion"
        )
    if not esta_alineado(inicio, zona):
        raise InicioNoAlineado("El inicio debe coincidir con una franja de 30 minutos (hh:00 o hh:30)")
    if not cabe_en_horario(inicio, franjas, horario, zona):
        raise FueraDeHorario("La reserva debe terminar a la hora de cierre o antes")


def validar_inicio_futuro(
    inicio: datetime, franjas: int, ahora: datetime, zona: ZoneInfo, horario: Horario
) -> None:
    """Nueva fecha elegida por el administrador (BR-18, DEC-019, DEC-075, P08-03): `inicio > ahora` estricto,
    SIN ventana minima ni maxima, alineada a 30 min y dentro del horario. Errores (en este orden):
    SolicitudInvalida, InicioEnElPasado (tambien si es igual a ahora), InicioNoAlineado, FueraDeHorario."""
    _exigir_zona(inicio)
    if inicio <= ahora:
        raise InicioEnElPasado("La nueva fecha debe ser posterior a este momento")
    if not esta_alineado(inicio, zona):
        raise InicioNoAlineado("El inicio debe coincidir con una franja de 30 minutos (hh:00 o hh:30)")
    if not cabe_en_horario(inicio, franjas, horario, zona):
        raise FueraDeHorario("La reserva debe terminar a la hora de cierre o antes")


def inicios_del_dia(fecha: date, franjas: int, horario: Horario, zona: ZoneInfo) -> list[datetime]:
    """Inicios alineados a 30 min cuyas `franjas` franjas caen dentro del horario del dia (BR-22)."""
    resultado: list[datetime] = []
    duracion = franjas * FRANJA_MIN
    for apertura, cierre in unir_tramos(horario.get(fecha.weekday(), ())):
        cursor = -(-(apertura.hour * 60 + apertura.minute) // FRANJA_MIN) * FRANJA_MIN  # alinea hacia arriba
        limite = cierre.hour * 60 + cierre.minute
        while cursor + duracion <= limite:
            resultado.append(datetime.combine(fecha, time(cursor // 60, cursor % 60), tzinfo=zona))
            cursor += FRANJA_MIN
    return resultado


def _ocupadas_en(franja_inicio: datetime, ocupaciones: Sequence[Ocupacion]) -> int:
    franja_fin = franja_inicio + FRANJA
    return sum(1 for o in ocupaciones if o.inicio < franja_fin and o.fin > franja_inicio)


def hay_cupo(inicio: datetime, franjas: int, ocupaciones: Sequence[Ocupacion], puestos: int) -> bool:
    """BR-16: valida solo si en CADA franja ocupada las reservas activas son menos que los puestos."""
    base = inicio.astimezone(UTC)
    return all(_ocupadas_en(base + i * FRANJA, ocupaciones) < puestos for i in range(franjas))


def inicios_libres(
    fecha: date,
    franjas: int,
    horario: Horario,
    zona: ZoneInfo,
    ocupaciones: Sequence[Ocupacion],
    puestos: int,
    ahora: datetime,
    min_horas: int,
    max_dias: int,
) -> list[datetime]:
    """Inicios del dia ofrecibles: dentro del horario, de la ventana de anticipacion y con cupo."""
    return [
        i
        for i in inicios_del_dia(fecha, franjas, horario, zona)
        if ventana_valida(i, ahora, zona, min_horas, max_dias) and hay_cupo(i, franjas, ocupaciones, puestos)
    ]


def inicios_libres_futuros(
    fecha: date,
    franjas: int,
    horario: Horario,
    zona: ZoneInfo,
    ocupaciones: Sequence[Ocupacion],
    puestos: int,
    ahora: datetime,
) -> list[datetime]:
    """Como `inicios_libres` con la regla del administrador (DEC-019): solo `inicio > ahora`, sin ventana."""
    return [
        i
        for i in inicios_del_dia(fecha, franjas, horario, zona)
        if i > ahora and hay_cupo(i, franjas, ocupaciones, puestos)
    ]


def mas_cercanos(
    pedido: datetime, libres: Sequence[datetime], maximo: int = MAX_ALTERNATIVAS
) -> tuple[datetime, ...]:
    """Hasta `maximo` inicios libres mas cercanos al pedido (empata el mas temprano), en orden cronologico."""
    candidatos = sorted((x for x in libres if x != pedido), key=lambda x: (abs(x - pedido), x))[:maximo]
    return tuple(sorted(candidatos))


def fechas_con_atencion(
    ahora: datetime, zona: ZoneInfo, horario: Horario, min_horas: int, max_dias: int
) -> list[date]:
    """DEC-095, AC-002-06: dias locales con atencion que tienen algun tramo dentro de la ventana de reservar
    `[ahora + minimo, ahora + maximo]` (mismos limites que `ventana_valida`). En orden cronologico."""
    minimo = ahora.astimezone(UTC) + timedelta(hours=min_horas)
    maximo = ahora.astimezone(zona) + timedelta(days=max_dias)
    dia, ultimo = minimo.astimezone(zona).date(), maximo.date()
    fechas: list[date] = []
    while dia <= ultimo:
        tramos = unir_tramos(horario.get(dia.weekday(), ()))
        if any(
            datetime.combine(dia, c, tzinfo=zona) > minimo and datetime.combine(dia, a, tzinfo=zona) <= maximo
            for a, c in tramos
        ):
            fechas.append(dia)
        dia += timedelta(days=1)
    return fechas


def fechas_mas_cercanas(
    referencia: date, fechas: Sequence[date], maximo: int = MAX_ALTERNATIVAS
) -> tuple[date, ...]:
    """Hasta `maximo` fechas distintas de la referencia, las mas cercanas (empate: la mas temprana), en orden
    cronologico (AC-002-02)."""
    candidatas = sorted((f for f in fechas if f != referencia), key=lambda f: (abs((f - referencia).days), f))
    return tuple(sorted(candidatas[:maximo]))
