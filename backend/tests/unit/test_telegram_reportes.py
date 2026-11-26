"""Reportes del administrador (SPEC-014) con Update simulado y casos de uso falsos."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.handlers.navegacion import crear_handlers_navegacion
from src.interfaces.telegram.handlers.reportes import FLUJO, crear_handlers_reportes
from src.modules.consultas.application import (
    CancelacionesDto,
    ConsultasApi,
    ConteoDiaDto,
    ConteoEstadoDto,
    ErrorReporte,
    OcupacionDto,
    OpcionPeriodo,
    PeriodoDto,
    ReporteDto,
    ServicioSolicitadoDto,
    validar_periodo,
)
from src.modules.consultas.domain.reportes import periodo_rapido
from src.modules.identidad_acceso.application import EstadoInicio, IdentidadApi, ResultadoInicio
from src.modules.reservas.application import EstadoReserva
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado
from tests.helpers_telegram import Bot as BotBase

LAV = uuid4()
BOG = ZoneInfo("America/Bogota")
HOY = date(2026, 11, 25)  # miercoles


class Fake:
    """`por_dia`: conteos por dia y estado que "estan en la base"; se leen en vivo en cada consulta."""

    def __init__(self) -> None:
        self.rol = Rol.ADMINISTRADOR
        self.datos: dict[date, dict[str, int]] = {}
        self.servicios: list[tuple[str, int]] = []
        self.franjas_ocupadas = 0
        self.franjas_disponibles = 40
        self.canceladas = (0, 0, 0)  # cliente, negocio, sin responsable
        self.err: dict[str, Exception] = {}
        self.llamadas: list[tuple] = []

    def veces(self, nombre: str) -> int:
        return sum(1 for ll in self.llamadas if ll[0] == nombre)

    def reporte(self, desde: date, hasta: date) -> ReporteDto:
        dias = [desde + timedelta(days=i) for i in range((hasta - desde).days + 1)]
        estados = {e.value: 0 for e in EstadoReserva}
        por_dia = []
        for d in dias:
            del_dia = self.datos.get(d, {})
            for e, n in del_dia.items():
                estados[e] += n
            por_dia.append(ConteoDiaDto(d, sum(del_dia.values())))
        total = sum(estados.values())
        canc = estados[EstadoReserva.CANCELADA.value]
        disp = self.franjas_disponibles
        pct = None if disp == 0 else (Decimal(self.franjas_ocupadas) * 100 / disp).quantize(Decimal("0.1"))
        return ReporteDto(
            PeriodoDto(desde, hasta), "America/Bogota", datetime(2026, 11, 25, 10, 0, tzinfo=BOG), total,
            tuple(ConteoEstadoDto(e, n) for e, n in estados.items()), tuple(por_dia),
            tuple(ServicioSolicitadoDto(n, c) for n, c in self.servicios),
            OcupacionDto(self.franjas_ocupadas, disp, pct),
            CancelacionesDto(
                canc, (Decimal(canc) * 100 / total).quantize(Decimal("0.1")) if total else Decimal("0.0"),
                *self.canceladas,
            ),
        )

    def apis(self):  # type: ignore[no-untyped-def]
        def resolver(tid, lav):
            return Contexto(uuid4(), lav, self.rol)

        def iniciar(cmd):
            return ResultadoInicio(EstadoInicio.RECONOCIDO, LAV, uuid4(), "Ana", self.rol)

        def exigir(ctx, *roles):
            self.llamadas.append(("exigir", roles))
            if ctx.rol not in roles:
                raise NoAutorizado("no")

        def rapido(ctx, opcion):
            self.llamadas.append(("rapido", opcion))
            exigir(ctx, Rol.ADMINISTRADOR)
            return PeriodoDto(*periodo_rapido(opcion, HOY))

        def generar(ctx, desde, hasta):
            self.llamadas.append(("generar", ctx, desde, hasta))
            exigir(ctx, Rol.ADMINISTRADOR)
            validar_periodo(desde, hasta)
            if "generar" in self.err:
                raise self.err.pop("generar")
            return self.reporte(desde, hasta)

        ident = IdentidadApi(iniciar, None, resolver, lambda t: t, SimpleNamespace(exigir=exigir))  # type: ignore[arg-type]
        return ident, ConsultasApi(generar, rapido)  # type: ignore[arg-type]


class Bot(BotBase):
    def __init__(self, fake: Fake) -> None:
        ident, consultas = fake.apis()
        super().__init__(
            [*crear_handlers_reportes(ident, consultas), *crear_handlers_navegacion(ident)],
            data={"lavadero_activo": str(LAV)},
        )
        self.fake = fake

    def alerta(self) -> str | None:
        args = self.query.answer.call_args
        return args.args[0] if args and args.args else None

    def periodos(self) -> list[tuple[date, date]]:
        return [(ll[2], ll[3]) for ll in self.fake.llamadas if ll[0] == "generar"]


def ver(desde: date, hasta: date, pagina: int = 0) -> str:
    return teclados.rp_ver_callback(desde, hasta, pagina)


def con_datos() -> Fake:
    f = Fake()
    f.datos = {
        HOY: {"confirmada": 1, "en atencion": 1},
        HOY - timedelta(days=2): {"finalizada": 3, "cancelada": 2},
    }
    f.servicios = [("Lavado completo", 4), ("Polichado", 1)]
    f.franjas_ocupadas, f.franjas_disponibles = 20, 40
    f.canceladas = (1, 1, 0)
    return f


# ---------------------------------------------------------------- menu y permisos (AC-014-12)
@pytest.mark.ac("AC-014-12")
def test_reportes_solo_aparece_en_el_menu_del_administrador_y_abre_los_periodos() -> None:
    adm = {b.text: b.callback_data for f in teclados.menu_por_rol(Rol.ADMINISTRADOR).inline_keyboard for b in f}
    assert adm["📊 Reportes"] == "rp:menu" and not [t for t in adm if "proximamente" in t.lower()]
    for rol in (Rol.EMPLEADO, Rol.CLIENTE):
        cbs = [b.callback_data for f in teclados.menu_por_rol(rol).inline_keyboard for b in f]
        assert "rp:menu" not in cbs
    bot = Bot(Fake())
    bot.toca("rp:menu")
    assert bot.texto == mensajes.RP_MENU
    assert bot.etiquetas == ["📆 Hoy", "📆 Últimos 7 días", "📆 Últimos 30 días", "📅 Este mes", "✏️ Rango de fechas", "❌ Cancelar"]
    bot.verificar_pantallas()


@pytest.mark.ac("AC-014-12")
@pytest.mark.parametrize("rol", [Rol.EMPLEADO, Rol.CLIENTE])
def test_empleado_o_cliente_con_callbacks_conocidos_son_denegados(rol: Rol) -> None:
    f = Fake()
    f.rol = rol
    bot = Bot(f)
    for cb in ("rp:menu", "rp:p:hoy", "rp:rango", ver(HOY, HOY)):
        bot.toca(cb)
        assert bot.texto == errores.NO_AUTORIZADO, cb
        assert bot.botones == []  # sin Reintentar: no es un fallo tecnico
    assert FLUJO not in bot.data
    assert all(ll[0] in ("exigir", "rapido", "generar") for ll in f.llamadas)


# ---------------------------------------------------------------- periodos rapidos (AC-014-15)
@pytest.mark.ac("AC-014-15")
@pytest.mark.parametrize(
    ("opcion", "desde"),
    [("hoy", HOY), ("7d", HOY - timedelta(days=6)), ("30d", HOY - timedelta(days=29)), ("mes", date(2026, 11, 1))],
)
def test_los_botones_de_periodo_usan_el_periodo_del_backend(opcion: str, desde: date) -> None:
    f = Fake()
    bot = Bot(f)
    bot.toca(f"rp:p:{opcion}")
    assert [ll[1] for ll in f.llamadas if ll[0] == "rapido"] == [OpcionPeriodo(opcion)]
    assert bot.periodos() == [(desde, HOY)]


def test_una_opcion_desconocida_con_formato_valido_responde_con_aviso() -> None:
    f = Fake()
    bot = Bot(f)
    bot.toca("rp:p:ayer")
    assert bot.alerta() == mensajes.RP_NO_VIGENTE and not f.llamadas


# ---------------------------------------------------------------- contenido del resumen (AC-014-03 .. 11)
@pytest.mark.ac("AC-014-03")
@pytest.mark.ac("AC-014-06")
@pytest.mark.ac("AC-014-07")
@pytest.mark.ac("AC-014-08")
@pytest.mark.ac("AC-014-10")
def test_el_resumen_trae_las_cuatro_secciones() -> None:
    bot = Bot(con_datos())
    bot.toca("rp:p:7d")
    t = bot.texto
    assert t.startswith("📊 Reporte del jue 19/11/2026 al mié 25/11/2026")
    for parte in (
        "1. Reservas por periodo", "Total: 7", "- 🟢 Confirmada: 1", "- 🟡 En atención: 1", "- ✅ Finalizada: 3",
        "- 🔴 Cancelada: 2", "2. Servicios más solicitados", "1. Lavado completo: 4 reservas",
        "2. Polichado: 1 reserva", "3. Ocupación", "50,0 % (20 de 40 franjas de 30 min)", "4. Cancelaciones",
        "Total: 2 (28,6 % de las reservas)", "- Por el cliente: 1", "- Por el negocio: 1",
    ):
        assert parte in t, parte
    assert "Sin responsable" not in t
    assert "Página 1 de 2." in t
    bot.verificar_pantallas()
    bot.toca(ver(HOY - timedelta(days=6), HOY, 1))  # detalle por dia
    lineas = [x for x in bot.texto.splitlines() if x[:3] in ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")]
    assert len(lineas) == 7 and "lun 23/11/2026: 5" in lineas and "mié 25/11/2026: 2" in lineas
    assert sum(int(x.rsplit(": ", 1)[1]) for x in lineas) == 7  # la suma por dia es el total (AC-014-06)


@pytest.mark.ac("AC-014-09")
def test_sin_horario_la_ocupacion_lo_indica_sin_error() -> None:
    f = con_datos()
    f.franjas_disponibles = 0
    bot = Bot(f)
    bot.toca("rp:p:hoy")
    assert "Sin horario de atención en el periodo." in bot.texto and "%  (" not in bot.texto


@pytest.mark.ac("AC-014-11")
def test_periodo_sin_reservas_muestra_ceros_y_una_sola_pagina() -> None:
    bot = Bot(Fake())
    bot.toca("rp:p:30d")
    t = bot.texto
    assert mensajes.RP_SIN_RESERVAS in t and "Total: 0" in t and "Sin reservas." in t
    assert "0,0 % (0 de 40 franjas de 30 min)" in t and "Total: 0 (0,0 % de las reservas)" in t
    assert "Página" not in t and not [b for b in bot.botones if b.endswith(":1")]


@pytest.mark.ac("AC-014-10")
def test_las_cancelaciones_sin_responsable_se_informan() -> None:
    f = con_datos()
    f.canceladas = (1, 0, 1)
    bot = Bot(f)
    bot.toca("rp:p:7d")
    assert "- Sin responsable registrado: 1" in bot.texto


# ---------------------------------------------------------------- paginacion (AC-014-01, AC-014-17)
@pytest.mark.ac("AC-014-01")
@pytest.mark.ac("AC-014-17")
def test_un_periodo_de_366_dias_se_pagina_sin_superar_4096() -> None:
    f = Fake()
    desde = date(2025, 11, 25)
    hasta = desde + timedelta(days=365)
    f.datos = {desde + timedelta(days=i): {"finalizada": i % 7 + 1} for i in range(366)}
    bot = Bot(f)
    bot.toca(ver(desde, hasta))
    total = int(bot.texto.split("Total: ")[1].split("\n")[0])
    ultima = int(bot.texto.rsplit("de ", 1)[1].rstrip("."))
    assert ultima >= 3
    suma = 0
    for pagina in range(ultima):
        bot.toca(ver(desde, hasta, pagina))
        bot.verificar_pantallas()
        assert f"Página {pagina + 1} de {ultima}." in bot.texto
        if pagina > 0:
            assert ver(desde, hasta, pagina - 1) in bot.botones  # Anterior
            suma += sum(int(x.rsplit(": ", 1)[1]) for x in bot.texto.splitlines()[1:-1])
        if pagina + 1 < ultima:
            assert ver(desde, hasta, pagina + 1) in bot.botones  # Siguiente
    assert suma == total
    assert len(ver(desde, hasta, 999999).encode()) <= 64


@pytest.mark.ac("AC-014-01")
def test_una_pagina_fuera_de_rango_se_acota() -> None:
    bot = Bot(con_datos())
    bot.toca(ver(HOY - timedelta(days=6), HOY, 50))
    assert "Página 2 de 2." in bot.texto and ver(HOY - timedelta(days=6), HOY, 1) in bot.botones


# ---------------------------------------------------------------- Actualizar (AC-014-14)
@pytest.mark.ac("AC-014-14")
def test_actualizar_relee_y_muestra_una_cancelacion_nueva() -> None:
    f = con_datos()
    bot = Bot(f)
    bot.toca("rp:p:hoy")
    assert "Total: 2" in bot.texto and "- 🔴 Cancelada: 0" in bot.texto
    actualizar = bot.botones[bot.etiquetas.index("🔄 Actualizar")]
    assert actualizar == ver(HOY, HOY, 0)
    f.datos[HOY] = {"confirmada": 0, "en atencion": 1, "cancelada": 1}
    bot.toca(actualizar)
    assert "- 🔴 Cancelada: 1" in bot.texto and f.veces("generar") == 2


# ---------------------------------------------------------------- rango de fechas por texto (AC-014-02, 04)
@pytest.mark.ac("AC-014-04")
def test_rango_valido_por_texto_genera_el_reporte_y_un_solo_dia_es_valido() -> None:
    f = Fake()
    bot = Bot(f)
    bot.toca("rp:rango")
    assert bot.texto == mensajes.RP_PEDIR_RANGO and bot.botones == [teclados.CB_CANCELAR]
    bot.escribe("25/11/2026 25/11/2026")
    assert bot.periodos() == [(HOY, HOY)] and bot.texto.startswith("📊 Reporte del mié 25/11/2026\n")
    assert FLUJO not in bot.data


@pytest.mark.ac("AC-014-02")
@pytest.mark.ac("AC-014-04")
@pytest.mark.parametrize(
    ("texto", "motivo"),
    [
        ("30/11/2026 01/11/2026", "La fecha final es anterior a la inicial"),
        ("31/02/2026 01/03/2026", "Una de las fechas no existe"),
        ("noviembre", "formato"),
        ("01/01/2025 03/01/2026", "366"),
    ],
)
def test_periodo_invalido_explica_el_motivo_repregunta_y_no_genera_nada(texto: str, motivo: str) -> None:
    f = Fake()
    bot = Bot(f)
    bot.toca("rp:rango")
    bot.escribe(texto)
    assert bot.texto.startswith("⚠️ Periodo no válido:") and motivo in bot.texto
    assert "dd/mm/aaaa dd/mm/aaaa" in bot.texto and bot.botones == [teclados.CB_CANCELAR]
    assert f.veces("generar") == 0 and FLUJO in bot.data
    bot.escribe("01/11/2026 25/11/2026")  # sigue en el mismo paso
    assert bot.periodos() == [(date(2026, 11, 1), HOY)]


@pytest.mark.ac("AC-014-02")
def test_un_boton_forjado_con_periodo_invalido_no_genera_nada() -> None:
    f = Fake()
    bot = Bot(f)
    bot.toca(ver(HOY, HOY - timedelta(days=3)))
    assert bot.texto.startswith("⚠️ Periodo no válido:") and bot.botones[0] == "rp:p:hoy"
    bot.toca("rp:r:20260231:20260301:0")  # fecha inexistente
    assert bot.alerta() == mensajes.RP_NO_VIGENTE


# ---------------------------------------------------------------- errores (AC-014-16)
@pytest.mark.ac("AC-014-16")
@pytest.mark.parametrize("exc", [ErrorReporte("bd"), RuntimeError("caida")])
def test_fallo_tecnico_ofrece_reintentar_sin_datos_parciales(exc: Exception) -> None:
    f = con_datos()
    f.err["generar"] = exc
    bot = Bot(f)
    bot.toca("rp:p:7d")
    assert bot.texto == mensajes.RP_ERROR and len(bot.textos) == 1
    assert bot.etiquetas == ["🔁 Reintentar", "❌ Cancelar"] and bot.botones[0] == ver(HOY - timedelta(days=6), HOY)
    bot.toca(bot.botones[0])
    assert "Total: 7" in bot.texto


# ---------------------------------------------------------------- Cancelar sube un nivel (AC-014-17)
@pytest.mark.ac("AC-014-17")
def test_cancelar_sube_de_reporte_a_periodo_y_a_menu_principal() -> None:
    bot = Bot(con_datos())
    bot.toca("rp:menu")
    bot.toca("rp:p:7d")
    bot.toca(ver(HOY - timedelta(days=6), HOY, 1))
    bot.toca(teclados.CB_CANCELAR)
    assert bot.texto == mensajes.RP_MENU
    bot.toca(teclados.CB_CANCELAR)
    assert bot.texto == mensajes.MENU_PRINCIPAL and "rp:menu" in bot.botones


@pytest.mark.ac("AC-014-17")
def test_cancelar_el_rango_no_genera_nada_y_un_texto_posterior_no_se_procesa() -> None:
    f = Fake()
    bot = Bot(f)
    bot.toca("rp:menu")
    bot.toca("rp:rango")
    bot.toca(teclados.CB_CANCELAR)
    assert bot.textos == [mensajes.RP_CANCELADO, mensajes.RP_MENU]
    assert FLUJO not in bot.data and all(v is None for v in bot.estados.values())
    assert f.veces("generar") == 0
    with pytest.raises(AssertionError, match="sin handler"):  # ninguna conversacion espera texto
        bot.escribe("01/11/2026 25/11/2026")
    assert f.veces("generar") == 0


@pytest.mark.ac("AC-014-13")
def test_el_reporte_se_pide_con_el_lavadero_del_contexto() -> None:
    f = Fake()
    bot = Bot(f)
    bot.toca("rp:p:hoy")
    ctx = next(ll[1] for ll in f.llamadas if ll[0] == "generar")
    assert ctx.lavadero_id == LAV
