"""Agenda y atencion del servicio (SPEC-007) con Update simulado y casos de uso falsos."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from math import ceil
from types import SimpleNamespace
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.handlers import navegacion
from src.interfaces.telegram.handlers.agenda import crear_handlers_agenda, parsear_fecha
from src.interfaces.telegram.handlers.navegacion import crear_handlers_navegacion
from src.modules.identidad_acceso.application import EstadoInicio, IdentidadApi, ResultadoInicio
from src.modules.reservas.application import (
    AgendaDto,
    DetalleAgendaDto,
    ErrorGuardado,
    EstadoReserva,
    ItemAgendaDto,
    ReservaDto,
    ReservaNoActiva,
    ReservasApi,
    ResultadoCambioEstadoDto,
    SolicitudInvalida,
    TransicionInvalida,
)
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado, NoEncontrado
from src.shared.paginacion import Pagina
from tests.helpers_telegram import Bot as BotBase

LAV = uuid4()
ZONA = "America/Bogota"
BOG = ZoneInfo(ZONA)
HOY = date(2026, 11, 23)
CONF, ATEN = EstadoReserva.CONFIRMADA.value, EstadoReserva.EN_ATENCION.value
FIN, CANC = EstadoReserva.FINALIZADA.value, EstadoReserva.CANCELADA.value


class Fila:
    def __init__(self, i: int, dia: date, estado: str = CONF, lav=LAV) -> None:  # type: ignore[no-untyped-def]
        self.id = uuid4()
        self.dia, self.estado, self.lav = dia, estado, lav
        self.inicio = datetime(dia.year, dia.month, dia.day, 8, 0, tzinfo=BOG) + timedelta(minutes=30 * i)
        self.cliente = f"Cliente {i:02d}"
        self.servicio = f"Lavado {i:02d}"


class Fake:
    def __init__(self, hoy: date = HOY) -> None:
        self.hoy = hoy
        self.rol = Rol.EMPLEADO
        self.filas: list[Fila] = []
        self.err: dict[str, Exception] = {}
        self.llamadas: list[tuple] = []
        self.historial: list[tuple] = []

    def agregar(self, n: int, dia: date | None = None, **kw) -> None:  # type: ignore[no-untyped-def]
        self.filas += [Fila(i, dia or self.hoy, **kw) for i in range(n)]

    def veces(self, nombre: str) -> int:
        return sum(1 for ll in self.llamadas if ll[0] == nombre)

    def _falla(self, clave: str) -> None:
        if clave in self.err:
            raise self.err[clave]

    def _dto(self, f: Fila) -> ReservaDto:
        return ReservaDto(
            f.id, LAV, uuid4(), f.servicio, uuid4(), "Auto", f.inicio, f.inicio + timedelta(minutes=60), ZONA,
            Decimal("15000"), 45, f.estado, "Sin cera",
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

        def agenda(ctx, fecha=None, pagina=0, tamano=8):
            self.llamadas.append(("agenda", ctx, fecha, pagina, tamano))
            self._falla("agenda")
            if ctx.rol not in (Rol.EMPLEADO, Rol.ADMINISTRADOR):
                raise NoAutorizado("no")
            dia = fecha or self.hoy
            filas = sorted(
                (f for f in self.filas if f.dia == dia and f.estado in (CONF, ATEN) and f.lav == ctx.lavadero_id),
                key=lambda f: f.inicio,
            )
            total_pag = max(1, ceil(len(filas) / tamano))
            pagina = min(max(pagina, 0), total_pag - 1)
            items = tuple(
                ItemAgendaDto(f.id, f.inicio, f.inicio + timedelta(minutes=60), f.servicio, "Auto", f.cliente, f.estado)
                for f in filas[pagina * tamano:(pagina + 1) * tamano]
            )
            return AgendaDto(dia, ZONA, Pagina(items, pagina, total_pag, len(filas)))

        def buscar(rid):
            return next((f for f in self.filas if f.id == rid and f.lav == LAV), None)

        def ver(ctx, rid):
            self.llamadas.append(("ver", rid))
            self._falla("ver")
            if ctx.rol not in (Rol.EMPLEADO, Rol.ADMINISTRADOR):
                raise NoAutorizado("no")
            f = buscar(rid)
            if f is None:
                raise NoEncontrado("x")
            if f.estado == CANC:
                raise ReservaNoActiva("cancelada")
            emp = ctx.rol is Rol.EMPLEADO
            return DetalleAgendaDto(self._dto(f), f.cliente, emp and f.estado == CONF, emp and f.estado == ATEN)

        def cambiar(ctx, rid, nuevo):
            self.llamadas.append(("cambiar", rid, nuevo))
            self._falla("cambiar")
            if ctx.rol is not Rol.EMPLEADO:
                raise NoAutorizado("no")
            f = buscar(rid)
            if f is None:
                raise NoEncontrado("x")
            if f.estado == nuevo.value:
                return ResultadoCambioEstadoDto(self._dto(f), True)
            permitido = (f.estado, nuevo) in ((CONF, EstadoReserva.EN_ATENCION), (ATEN, EstadoReserva.FINALIZADA))
            if not permitido:
                raise TransicionInvalida("no", f.estado, nuevo.value)
            self.historial.append((f.estado, nuevo.value))
            f.estado = nuevo.value
            return ResultadoCambioEstadoDto(self._dto(f), False)

        ident = IdentidadApi(iniciar, None, resolver, lambda t: t, SimpleNamespace(exigir=exigir))  # type: ignore[arg-type]
        res = ReservasApi(  # type: ignore[arg-type]
            *([None] * 10), consultar_agenda=agenda, obtener_reserva_de_agenda=ver, cambiar_estado_reserva=cambiar,
        )
        return ident, res


class Bot(BotBase):
    def __init__(self, fake: Fake) -> None:
        ident, res = fake.apis()
        super().__init__(
            [*crear_handlers_agenda(ident, res), *crear_handlers_navegacion(ident)],
            data={"lavadero_activo": str(LAV)},
        )
        self.fake = fake

    def alerta(self) -> str | None:
        args = self.query.answer.call_args
        return args.args[0] if args and args.args else None


# ---------------------------------------------------------------- menu (reemplaza "proximamente")
@pytest.mark.ac("AC-007-17")
@pytest.mark.parametrize("rol", [Rol.EMPLEADO, Rol.ADMINISTRADOR])
def test_el_menu_abre_la_agenda_real_y_reportes_abre_su_pantalla(rol: Rol) -> None:
    kb = teclados.menu_por_rol(rol).inline_keyboard
    botones = {b.text: b.callback_data for f in kb for b in f}
    assert botones["📅 Agenda del día"] == "ag:hoy"
    if rol is Rol.EMPLEADO:
        assert botones["🧽 Atender reservas"] == "ag:hoy"
    else:
        assert botones["📊 Reportes"] == teclados.CB_RP_MENU  # SPEC-014 ya construido
    assert not [t for t in botones if "Agenda" in t and "proximamente" in t.lower()]


# ---------------------------------------------------------------- agenda (AC-007-01, AC-007-07, AC-007-09)
@pytest.mark.ac("AC-007-01")
def test_agenda_de_hoy_lista_pagina_de_a_8_con_navegacion() -> None:
    f = Fake()
    f.agregar(10)
    bot = Bot(f)
    bot.toca("ag:hoy")
    cmd = [ll for ll in f.llamadas if ll[0] == "agenda"][-1]
    assert (cmd[2], cmd[3], cmd[4]) == (None, 0, 8)  # fecha=None: hoy en la zona del lavadero (backend)
    assert "Agenda del lun 23/11/2026 (10 en total):" in bot.texto and "Página 1 de 2." in bot.texto
    assert "08:00-09:00 · Lavado 00 · Auto · Cliente 00 · 🟢 Confirmada" in bot.texto
    assert bot.texto.count("·") == 8 * 4  # 8 reservas por pagina
    ver = [c for c in bot.botones if c.startswith("ag:ver:")]
    assert len(ver) == 8
    assert "ag:d:2026-11-23:1" in bot.botones  # Siguiente
    assert {"ag:d:2026-11-22:0", "ag:d:2026-11-24:0", "ag:otra"} <= set(bot.botones)
    assert [e for e in bot.etiquetas if e in ("◀️ Ayer", "Mañana ▶️", "🔁 Otra fecha", "🔄 Actualizar")]
    bot.verificar_pantallas()
    bot.toca("ag:d:2026-11-23:1")
    assert "Página 2 de 2." in bot.texto and len([c for c in bot.botones if c.startswith("ag:ver:")]) == 2
    assert "ag:d:2026-11-23:0" in bot.botones  # Anterior
    bot.toca("ag:d:2026-11-23:1")  # Actualizar repite la consulta
    assert f.veces("agenda") == 3


@pytest.mark.ac("AC-007-01")
def test_pagina_de_la_agenda_cabe_en_4096_caracteres_con_nombres_largos() -> None:
    f = Fake()
    f.agregar(8)
    for fila in f.filas:
        fila.cliente = "C" * 300
        fila.servicio = "S" * 300
    bot = Bot(f)
    bot.toca("ag:hoy")
    assert len(bot.texto) <= 4096
    bot.verificar_pantallas()


@pytest.mark.ac("AC-007-07")
def test_dia_sin_reservas_dice_no_hay_actividad_y_ofrece_los_botones_de_fecha() -> None:
    f = Fake()
    bot = Bot(f)
    bot.toca("ag:hoy")
    assert mensajes.AG_VACIA == "📭 No hay actividad para ese día." and mensajes.AG_VACIA in bot.texto
    assert "ag:d:2026-11-22:0" in bot.botones and "ag:d:2026-11-24:0" in bot.botones and "ag:otra" in bot.botones
    assert not [c for c in bot.botones if c.startswith("ag:ver:")]


@pytest.mark.ac("AC-007-09")
def test_ayer_y_manana_muestran_la_agenda_de_esa_fecha() -> None:
    f = Fake()
    f.agregar(2, dia=date(2026, 11, 24))
    bot = Bot(f)
    bot.toca("ag:hoy")
    bot.toca("ag:d:2026-11-24:0")  # Mañana
    assert "mar 24/11/2026" in bot.texto and "(2 en total)" in bot.texto
    assert "ag:d:2026-11-23:0" in bot.botones and "ag:d:2026-11-25:0" in bot.botones


@pytest.mark.ac("AC-007-09")
def test_otra_fecha_pide_formato_repregunta_si_es_invalida_y_no_cambia_la_pantalla() -> None:
    f = Fake()
    f.agregar(1, dia=date(2026, 12, 1))
    bot = Bot(f)
    bot.toca("ag:hoy")
    bot.toca("ag:otra")
    assert bot.texto == mensajes.AG_PEDIR_FECHA and bot.botones == ["cancelar"]
    consultas = f.veces("agenda")
    for malo in ("31/02/2026", "mañana", "2026-12-01", "1/12/2026", ""):
        bot.escribe(malo)
        assert bot.texto == mensajes.AG_FECHA_INVALIDA and bot.botones == ["cancelar"], malo
    assert f.veces("agenda") == consultas  # la pantalla no cambia: no se consulta nada
    bot.escribe("01/12/2026")
    assert "mar 01/12/2026" in bot.texto and "(1 en total)" in bot.texto
    assert f.llamadas[-1][2] == date(2026, 12, 1)
    assert bot.estados == {k: None for k in bot.estados}  # la conversacion termino


@pytest.mark.ac("AC-007-09")
def test_fecha_fuera_de_rango_rechazada_por_el_backend_repregunta() -> None:
    f = Fake()
    bot = Bot(f)
    bot.toca("ag:otra")
    f.err["agenda"] = SolicitudInvalida("fuera de rango")
    bot.escribe("01/01/0001")
    assert bot.texto == mensajes.AG_FECHA_INVALIDA
    del f.err["agenda"]
    bot.escribe("01/12/2026")
    assert "Agenda del" in bot.texto


@pytest.mark.parametrize(
    ("texto", "esperada"),
    [("25/11/2026", date(2026, 11, 25)), (" 25/11/2026 ", date(2026, 11, 25)), ("29/02/2028", date(2028, 2, 29)),
     ("29/02/2027", None), ("25-11-2026", None), ("5/1/2026", None), ("abc", None)],
)
def test_parsear_fecha_estricto(texto: str, esperada: date | None) -> None:
    assert parsear_fecha(texto) == esperada


@pytest.mark.ac("AC-007-17")
def test_cancelar_en_otra_fecha_vuelve_a_la_agenda_sin_cambios() -> None:
    f = Fake()
    f.agregar(1)
    bot = Bot(f)
    bot.toca("ag:hoy")
    bot.toca("ag:otra")
    bot.toca("cancelar")
    assert bot.textos[0] == mensajes.CANCELADO_SIN_CAMBIOS and "Agenda del lun 23/11/2026" in bot.texto
    assert "ag_flujo" not in bot.data


@pytest.mark.ac("AC-007-16")
def test_error_al_consultar_la_agenda_ofrece_reintentar_sin_trazas() -> None:
    f = Fake()
    f.err["agenda"] = RuntimeError("psycopg2 traza")
    bot = Bot(f)
    bot.toca("ag:hoy")
    assert bot.texto == mensajes.SERVICIO_NO_DISPONIBLE and "psycopg2" not in bot.texto
    assert "ag:hoy" in bot.botones and "🔁 Reintentar" in bot.etiquetas
    del f.err["agenda"]
    bot.toca("ag:hoy")
    assert "Agenda del" in bot.texto
    f.err["agenda"] = RuntimeError("x")
    bot.toca("ag:d:2026-11-24:0")
    assert "ag:d:2026-11-24:0" in bot.botones  # Reintentar repite la misma fecha


# ---------------------------------------------------------------- roles y aislamiento
@pytest.mark.ac("AC-007-10")
def test_el_administrador_ve_la_agenda_y_el_detalle_sin_botones_de_atencion() -> None:
    f = Fake()
    f.rol = Rol.ADMINISTRADOR
    f.agregar(1)
    bot = Bot(f)
    bot.toca("ag:hoy")
    bot.toca(f"ag:ver:{f.filas[0].id}")
    assert "Cliente: Cliente 00" in bot.texto
    assert not [c for c in bot.botones if c.startswith(("ag:ini:", "ag:fin:"))]


@pytest.mark.ac("AC-007-10")
@pytest.mark.ac("AC-007-06")
def test_el_administrador_no_puede_cambiar_estados_con_un_boton_viejo() -> None:
    f = Fake()
    f.rol = Rol.ADMINISTRADOR
    f.agregar(1)
    bot = Bot(f)
    bot.toca(f"ag:ini:{f.filas[0].id}")
    assert bot.texto == errores.NO_AUTORIZADO and f.filas[0].estado == CONF and f.historial == []


@pytest.mark.ac("AC-007-06")
@pytest.mark.parametrize("cb", ["ag:hoy", "ag:d:2026-11-23:0", "ag:otra", "ag:ver:", "ag:ini:", "ag:fin:"])
def test_un_cliente_es_denegado_en_cada_punto_de_entrada(cb: str) -> None:
    f = Fake()
    f.rol = Rol.CLIENTE
    f.agregar(1)
    bot = Bot(f)
    bot.toca(cb + (str(f.filas[0].id) if cb.endswith(":") and cb != "ag:d:" else ""))
    assert bot.texto == errores.NO_AUTORIZADO
    assert f.historial == [] and f.filas[0].estado == CONF and "ag_flujo" not in bot.data


@pytest.mark.ac("AC-007-06")
def test_un_empleado_desactivado_o_sin_perfil_recibe_mensaje_claro() -> None:
    from src.modules.identidad_acceso.domain.modelo import MembresiaDesactivada

    f = Fake()
    f.err["agenda"] = MembresiaDesactivada("x")
    bot = Bot(f)
    bot.toca("ag:hoy")
    assert bot.texto == errores.DESACTIVADO


# ---------------------------------------------------------------- detalle (AC-007-02, AC-007-08)
@pytest.mark.ac("AC-007-02")
def test_detalle_muestra_cliente_vehiculo_servicio_horas_duracion_precio_observaciones_y_estado() -> None:
    f = Fake()
    f.agregar(1)
    bot = Bot(f)
    bot.toca("ag:hoy")
    bot.toca(f"ag:ver:{f.filas[0].id}")
    for esperado in (
        "Cliente: Cliente 00", "Vehículo: Auto", "Servicio: Lavado 00", "Inicio: 23/11/2026 08:00",
        "Fin: 23/11/2026 09:00", "Duración: 45 min", "Precio: $15.000", "Estado: 🟢 Confirmada",
        "Observaciones: Sin cera",
    ):
        assert esperado in bot.texto
    assert bot.botones == [f"ag:ini:{f.filas[0].id}", "ag:d:2026-11-23:0", "cancelar"]
    bot.verificar_pantallas()


@pytest.mark.ac("AC-007-08")
def test_detalle_de_cancelada_no_muestra_datos_y_vuelve_a_la_agenda() -> None:
    f = Fake()
    f.agregar(1)
    bot = Bot(f)
    bot.toca("ag:hoy")
    f.filas[0].estado = CANC  # se cancelo despues de mostrar la agenda
    bot.toca(f"ag:ver:{f.filas[0].id}")
    assert mensajes.RESERVA_NO_ACTIVA in bot.textos and "Cliente 00" not in "".join(bot.textos[:1])
    assert "Agenda del lun 23/11/2026" in bot.texto


@pytest.mark.ac("AC-007-08")
def test_detalle_de_finalizada_se_muestra_sin_botones_de_accion() -> None:
    f = Fake()
    f.agregar(1, estado=FIN)
    bot = Bot(f)
    bot.toca(f"ag:ver:{f.filas[0].id}")
    assert "Estado: ✅ Finalizada" in bot.texto
    assert not [c for c in bot.botones if c.startswith(("ag:ini:", "ag:fin:"))]


@pytest.mark.ac("AC-007-14")
def test_reserva_de_otro_lavadero_o_inexistente_responde_lo_mismo() -> None:
    f = Fake()
    f.filas.append(Fila(0, HOY, lav=uuid4()))  # de otro lavadero
    bot = Bot(f)
    for cb in (f"ag:ver:{f.filas[0].id}", f"ag:ver:{uuid4()}", f"ag:ini:{f.filas[0].id}", f"ag:fin:{uuid4()}"):
        bot.toca(cb)
        assert errores.NO_ENCONTRADO in bot.textos
    assert f.filas[0].estado == CONF and f.historial == []


@pytest.mark.ac("AC-007-16")
def test_error_al_obtener_el_detalle_ofrece_reintentar() -> None:
    f = Fake()
    f.agregar(1)
    bot = Bot(f)
    f.err["ver"] = RuntimeError("x")
    bot.toca(f"ag:ver:{f.filas[0].id}")
    assert bot.texto == mensajes.SERVICIO_NO_DISPONIBLE and f"ag:ver:{f.filas[0].id}" in bot.botones


# ---------------------------------------------------------------- atencion (AC-007-03, 04, 05, 11, 12, 16)
@pytest.mark.ac("AC-007-03")
@pytest.mark.ac("AC-007-04")
@pytest.mark.ac("AC-007-12")
def test_iniciar_y_finalizar_cambian_el_estado_y_muestran_el_nuevo() -> None:
    f = Fake(hoy=date(2026, 12, 25))  # sin restriccion horaria: fecha distinta a la actual
    f.agregar(1)
    rid = f.filas[0].id
    bot = Bot(f)
    bot.toca("ag:hoy")
    bot.toca(f"ag:ver:{rid}")
    bot.toca(f"ag:ini:{rid}")
    assert bot.textos[0] == mensajes.AG_INICIADA and "Estado: 🟡 En atención" in bot.texto
    assert bot.botones == [f"ag:fin:{rid}", "ag:d:2026-12-25:0", "cancelar"]
    bot.toca(f"ag:fin:{rid}")
    assert bot.textos[0] == mensajes.AG_FINALIZADA and "Estado: ✅ Finalizada" in bot.texto
    assert not [c for c in bot.botones if c.startswith(("ag:ini:", "ag:fin:"))]
    assert f.historial == [(CONF, ATEN), (ATEN, FIN)]
    assert [ll[2] for ll in f.llamadas if ll[0] == "cambiar"] == [EstadoReserva.EN_ATENCION, EstadoReserva.FINALIZADA]
    bot.verificar_pantallas()


@pytest.mark.ac("AC-007-11")
def test_doble_toque_responde_ya_estaba_sin_error_ni_historial_nuevo() -> None:
    f = Fake()
    f.agregar(1)
    rid = f.filas[0].id
    bot = Bot(f)
    bot.toca(f"ag:ini:{rid}")
    bot.toca(f"ag:ini:{rid}")
    assert bot.textos[0] == mensajes.AG_YA_INICIADA and len(f.historial) == 1
    bot.toca(f"ag:fin:{rid}")
    bot.toca(f"ag:fin:{rid}")
    assert bot.textos[0] == mensajes.AG_YA_FINALIZADA and len(f.historial) == 2


@pytest.mark.ac("AC-007-05")
@pytest.mark.parametrize(("estado", "cb"), [(CONF, "ag:fin:"), (FIN, "ag:ini:")])
def test_transicion_no_permitida_se_rechaza_y_muestra_el_estado_vigente(estado: str, cb: str) -> None:
    f = Fake()
    f.agregar(1, estado=estado)
    rid = f.filas[0].id
    bot = Bot(f)
    bot.toca(f"{cb}{rid}")
    assert mensajes.TRANSICION_INVALIDA in bot.textos
    assert f.filas[0].estado == estado and f.historial == []
    assert "Estado:" in bot.texto  # se redibuja el detalle con el estado real


@pytest.mark.ac("AC-007-16")
def test_error_tecnico_al_cambiar_el_estado_ofrece_reintentar_y_no_cambia() -> None:
    f = Fake()
    f.agregar(1)
    rid = f.filas[0].id
    bot = Bot(f)
    f.err["cambiar"] = ErrorGuardado("bd")
    bot.toca(f"ag:ini:{rid}")
    assert bot.texto == mensajes.AG_ERROR_GUARDADO and f.filas[0].estado == CONF
    assert "🔁 Reintentar" in bot.etiquetas and f"ag:ini:{rid}" in bot.botones and "Guardar" not in bot.texto
    f.err["cambiar"] = RuntimeError("traza")
    bot.toca(f"ag:ini:{rid}")
    assert bot.texto == mensajes.SERVICIO_NO_DISPONIBLE and f"ag:ini:{rid}" in bot.botones
    del f.err["cambiar"]
    bot.toca(f"ag:ini:{rid}")  # Reintentar
    assert f.filas[0].estado == ATEN


# ---------------------------------------------------------------- navegacion y pantallas (AC-007-17)
@pytest.mark.ac("AC-007-17")
def test_cancelar_sube_detalle_a_agenda_y_agenda_al_menu_del_rol() -> None:
    f = Fake()
    f.agregar(1)
    bot = Bot(f)
    ident, _ = f.apis()
    navegacion.registrar_principal(ident)
    bot.toca("ag:hoy")
    bot.toca(f"ag:ver:{f.filas[0].id}")
    bot.toca("cancelar")
    assert "Agenda del lun 23/11/2026" in bot.texto  # detalle -> agenda
    bot.toca("cancelar")
    assert bot.texto == mensajes.MENU_PRINCIPAL  # agenda -> menu principal
    assert "ag:hoy" in bot.botones


@pytest.mark.ac("AC-007-17")
def test_cancelar_sin_estado_en_memoria_muestra_el_menu_del_rol() -> None:
    f = Fake()
    bot = Bot(f)
    bot.toca("cancelar")
    assert bot.texto == mensajes.MENU_PRINCIPAL and "ag:hoy" in bot.botones


@pytest.mark.ac("AC-007-17")
def test_volver_a_la_agenda_desde_el_detalle_conserva_fecha_y_pagina() -> None:
    f = Fake()
    f.agregar(10, dia=date(2026, 11, 24))
    bot = Bot(f)
    bot.toca("ag:d:2026-11-24:1")
    bot.toca(next(c for c in bot.botones if c.startswith("ag:ver:")))
    assert "ag:d:2026-11-24:1" in bot.botones  # Volver a la agenda
    bot.toca("ag:d:2026-11-24:1")
    assert "Página 2 de 2." in bot.texto


@pytest.mark.ac("AC-007-17")
def test_callbacks_de_la_spec_miden_64_bytes_o_menos() -> None:
    rid = uuid4()
    assert len(f"{teclados.CB_AG_VER}{rid}".encode()) == 43
    assert len(f"{teclados.CB_AG_INI}{rid}".encode()) == 43
    assert len(f"{teclados.CB_AG_DIA}2026-11-24:99".encode()) == 18
    assert len(f"{teclados.CB_AG_DIA}2026-11-24:999999".encode()) <= 64


@pytest.mark.ac("AC-007-17")
def test_ningun_boton_del_flujo_queda_mudo() -> None:
    f = Fake()
    f.agregar(2)
    rid = f.filas[0].id
    bot = Bot(f)
    for cb in ("ag:hoy", "ag:d:2026-11-23:0", f"ag:ver:{rid}", f"ag:ini:{rid}", f"ag:fin:{rid}", "ag:otra", "cancelar"):
        bot.toca(cb)
        assert bot.query.answer.await_count == 1, cb
        assert bot.msg.reply_text.await_count >= 1, cb


@pytest.mark.ac("AC-007-16")
@pytest.mark.parametrize(("cb", "inicial", "final"), [("ini", CONF, ATEN), ("fin", ATEN, FIN)])
def test_error_de_guardado_ofrece_reintentar_idempotente_con_callback_corto(cb: str, inicial: str, final: str) -> None:
    """BUG-007-02: ErrorGuardado ofrece Reintentar (mismo callback, <= 64 bytes); repetirlo tras el exito es idempotente."""
    f = Fake()
    f.agregar(1, estado=inicial)
    rid = f.filas[0].id
    bot = Bot(f)
    f.err["cambiar"] = ErrorGuardado("bd")
    bot.toca(f"ag:{cb}:{rid}")
    assert bot.texto == mensajes.AG_ERROR_GUARDADO and f.filas[0].estado == inicial
    assert "🔁 Reintentar" in bot.etiquetas and f"ag:{cb}:{rid}" in bot.botones
    assert all(len(b.encode()) <= 64 for b in bot.botones)
    del f.err["cambiar"]
    bot.toca(f"ag:{cb}:{rid}")  # Reintentar
    assert f.filas[0].estado == final
    bot.toca(f"ag:{cb}:{rid}")  # segundo Reintentar: "ya estaba ...", sin error
    assert bot.textos[0] in (mensajes.AG_YA_INICIADA, mensajes.AG_YA_FINALIZADA)


@pytest.mark.ac("AC-007-16")
def test_reintentar_comprueba_el_rol_en_el_caso_de_uso() -> None:
    f = Fake()
    f.agregar(1)
    rid = f.filas[0].id
    bot = Bot(f)
    f.err["cambiar"] = ErrorGuardado("bd")
    bot.toca(f"ag:ini:{rid}")
    f.err.clear()
    f.rol = Rol.CLIENTE  # el rol cambio entre el fallo y el reintento
    bot.toca(f"ag:ini:{rid}")
    assert f.filas[0].estado == CONF and "🔁 Reintentar" not in bot.etiquetas


@pytest.mark.ac("AC-007-09")
@pytest.mark.parametrize("texto", ["01/01/0001", "31/12/1899", "01/01/2201", "31/12/9999"])
def test_fechas_fuera_de_rango_son_invalidas_y_repreguntan_sin_consultar(texto: str) -> None:
    f = Fake()
    bot = Bot(f)
    bot.toca("ag:otra")
    bot.escribe(texto)
    assert bot.texto == mensajes.AG_FECHA_INVALIDA and bot.botones == ["cancelar"]
    assert f.veces("agenda") == 0
    assert parsear_fecha(texto) is None
    assert parsear_fecha("01/01/1900") == date(1900, 1, 1) and parsear_fecha("31/12/2200") == date(2200, 12, 31)


@pytest.mark.ac("AC-007-09")
@pytest.mark.parametrize("cb", ["ag:d:0001-01-01:0", "ag:d:9999-12-31:0", "ag:d:1899-12-31:0", "ag:d:2201-01-01:0"])
def test_un_callback_forjado_con_fecha_extrema_responde_fecha_invalida_sin_excepcion(cb: str) -> None:
    f = Fake()
    bot = Bot(f)
    bot.toca(cb)
    assert bot.texto == mensajes.AG_FECHA_INVALIDA and f.veces("agenda") == 0


@pytest.mark.ac("AC-007-09")
def test_ayer_y_manana_se_calculan_de_forma_segura_en_los_limites_de_date() -> None:
    def datos(fecha: date) -> list[str]:
        return [b.callback_data for fila in teclados._ag_fechas(fecha, 0) for b in fila]

    assert datos(date.min) == ["ag:d:0001-01-02:0", "ag:otra", "ag:d:0001-01-01:0"]  # sin "Ayer"
    assert datos(date.max) == ["ag:d:9999-12-30:0", "ag:otra", "ag:d:9999-12-31:0"]
    assert datos(date(2026, 11, 24)) == ["ag:d:2026-11-23:0", "ag:d:2026-11-25:0", "ag:otra", "ag:d:2026-11-24:0"]
    for extremo in (date.min, date.max, date.min + timedelta(days=1), date.max - timedelta(days=1)):
        teclados.ag_lista([], extremo, 0, False, False)  # no puede lanzar OverflowError
