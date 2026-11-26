"""Handlers de Mis reservas (SPEC-006) con Update simulado y casos de uso falsos."""
from __future__ import annotations

import pathlib
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from math import ceil
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from sqlalchemy.exc import OperationalError

from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.handlers import mis_reservas as modulo
from src.interfaces.telegram.handlers.mis_reservas import crear_handlers_mis_reservas
from src.interfaces.telegram.handlers.navegacion import crear_handlers_navegacion
from src.modules.identidad_acceso.application import EstadoInicio, IdentidadApi, ResultadoInicio
from src.modules.identidad_acceso.domain.modelo import SinPerfilEnLavadero
from src.modules.reservas.application import (
    ESTADOS_ACTIVOS,
    EstadoReserva,
    ReservaDto,
    ReservasApi,
    VistaReservas,
)
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado, NoEncontrado
from src.shared.paginacion import Pagina
from tests.helpers_telegram import Bot as BotBase

LAV = uuid4()
ZONA = "America/Bogota"
AHORA = datetime(2026, 11, 21, 15, 0, tzinfo=UTC)  # 10:00 en Bogota
OTRO_CLIENTE = uuid4()


def reserva(
    i: int, estado: EstadoReserva = EstadoReserva.CONFIRMADA, dueno: UUID | None = None, **kw
) -> tuple[UUID | None, ReservaDto]:
    inicio = AHORA + timedelta(days=i, hours=1)  # i=0: hoy 11:00 local
    datos = dict(
        servicio_nombre=f"Lavado {i:02d}", tipo_vehiculo_nombre="Auto", precio=Decimal("15000"),
        duracion_minutos=45, observaciones=None,
    )
    datos.update(kw)
    dto = ReservaDto(
        uuid4(), LAV, uuid4(), datos["servicio_nombre"], uuid4(), datos["tipo_vehiculo_nombre"], inicio,
        inicio + timedelta(minutes=datos["duracion_minutos"]), ZONA, datos["precio"],
        datos["duracion_minutos"], estado.value, datos["observaciones"],
    )
    return dueno, dto


class Fake:
    def __init__(self) -> None:
        self.yo = uuid4()  # membresia del cliente
        self.filas: list[tuple[UUID | None, ReservaDto]] = []
        self.rol = Rol.CLIENTE
        self.err: dict[str, Exception] = {}
        self.llamadas: list[tuple] = []

    def agregar(self, n: int, **kw) -> None:  # type: ignore[no-untyped-def]
        self.filas += [reserva(i, dueno=self.yo, **kw) for i in range(n)]

    def veces(self, nombre: str) -> int:
        return sum(1 for ll in self.llamadas if ll[0] == nombre)

    def _falla(self, clave: str) -> None:
        if clave in self.err:
            raise self.err[clave]

    def apis(self):  # type: ignore[no-untyped-def]
        def listar(ctx, vista=VistaReservas.HISTORIAL, pagina=0, tamano=5):
            self.llamadas.append(("listar", ctx, vista, pagina, tamano))
            self._falla("listar")
            if self.rol != Rol.CLIENTE:
                raise NoAutorizado("no")
            mias = [r for d, r in self.filas if d == self.yo and r.lavadero_id == ctx.lavadero_id]
            if vista is VistaReservas.PROXIMAS:
                mias = sorted(
                    (r for r in mias if r.estado in [e.value for e in ESTADOS_ACTIVOS] and r.fin > AHORA),
                    key=lambda r: r.inicio,
                )
            else:
                if vista is VistaReservas.REALIZADAS:
                    mias = [r for r in mias if r.estado == EstadoReserva.FINALIZADA.value]
                mias = sorted(mias, key=lambda r: r.inicio, reverse=True)
            total_paginas = max(1, ceil(len(mias) / tamano))
            pagina = min(max(pagina, 0), total_paginas - 1)
            return Pagina(tuple(mias[pagina * tamano:(pagina + 1) * tamano]), pagina, total_paginas, len(mias))

        def obtener(ctx, rid):
            self.llamadas.append(("obtener", ctx, rid))
            self._falla("obtener")
            if self.rol != Rol.CLIENTE:
                raise NoAutorizado("no")
            for d, r in self.filas:
                if r.id == rid and d == self.yo and r.lavadero_id == ctx.lavadero_id:
                    return r
            raise NoEncontrado("Reserva no encontrada")

        def resolver(tid, lav):
            self._falla("resolver")
            return Contexto(uuid4(), lav, self.rol)

        def iniciar(cmd):
            if "iniciar" in self.err:
                raise self.err["iniciar"]
            return ResultadoInicio(EstadoInicio.RECONOCIDO, LAV, uuid4(), "Ana", self.rol)

        def exigir(ctx, *roles):
            self.llamadas.append(("exigir", ctx, roles))
            if ctx.rol not in roles:
                raise NoAutorizado("no")

        ident = IdentidadApi(iniciar, None, resolver, lambda t: t, SimpleNamespace(exigir=exigir))  # type: ignore[arg-type]
        return ident, ReservasApi(None, None, None, None, listar, obtener)  # type: ignore[arg-type]


class Bot(BotBase):
    def __init__(self, fake: Fake) -> None:
        ident, res = fake.apis()
        super().__init__(
            [*crear_handlers_mis_reservas(ident, res), *crear_handlers_navegacion(ident)],
            data={"lavadero_activo": str(LAV)},
        )
        self.fake = fake

    def lista(self, cb: str) -> None:
        self.toca(teclados.CB_MR_MENU)
        self.toca(cb)

    def detalle(self) -> None:
        """Abre el detalle de la primera reserva de la lista."""
        self.toca(next(c for c in self.botones if c.startswith(teclados.CB_MR_DET)))


# ---------------------------------------------------------------- menu
def test_boton_del_menu_abre_mis_reservas_sin_proximamente() -> None:
    boton = next(b for f in teclados.menu_por_rol(Rol.CLIENTE).inline_keyboard for b in f if b.text == "📋 Mis reservas")
    assert boton.callback_data == teclados.CB_MR_MENU
    assert not any("proximamente" in b.text for f in teclados.menu_por_rol(Rol.CLIENTE).inline_keyboard for b in f)


def test_menu_tiene_proximas_e_historial() -> None:
    bot = Bot(Fake())
    bot.toca(teclados.CB_MR_MENU)
    assert bot.texto == mensajes.MR_MENU
    assert bot.etiquetas == ["📅 Próximas", "📋 Historial", "❌ Cancelar"]
    assert bot.botones == ["mr:prox:0", "mr:hist:a:0", "cancelar"]


# ---------------------------------------------------------------- historial
@pytest.mark.ac("AC-006-01")
def test_historial_pagina_de_a_5_y_pagina_fuera_de_rango_muestra_la_ultima() -> None:
    fake = Fake()
    fake.agregar(12)
    bot = Bot(fake)
    bot.lista("mr:hist:a:0")
    assert fake.llamadas[-1][2:] == (VistaReservas.HISTORIAL, 0, 5)
    assert "Página 1 de 3" in bot.texto
    assert len([b for b in bot.botones if b.startswith(teclados.CB_MR_DET)]) == 5
    assert "mr:hist:a:1" in bot.botones and "mr:hist:a:-1" not in bot.botones
    bot.toca("mr:hist:a:1")
    assert "Página 2 de 3" in bot.texto and "mr:hist:a:0" in bot.botones and "mr:hist:a:2" in bot.botones
    bot.toca("mr:hist:a:99")  # fuera de rango: el backend devuelve la ultima
    assert "Página 3 de 3" in bot.texto
    assert len([b for b in bot.botones if b.startswith(teclados.CB_MR_DET)]) == 2
    assert "mr:hist:a:1" in bot.botones and "mr:hist:a:3" not in bot.botones  # solo "anterior"
    bot.verificar_pantallas()


@pytest.mark.ac("AC-006-01")
def test_ningun_mensaje_supera_4096_caracteres_con_nombres_largos() -> None:
    fake = Fake()
    fake.filas = [
        reserva(i, dueno=fake.yo, servicio_nombre="S" * 120, tipo_vehiculo_nombre="T" * 120) for i in range(5)
    ]
    bot = Bot(fake)
    bot.lista("mr:hist:a:0")
    assert len(bot.texto) <= 4096
    bot.verificar_pantallas()


@pytest.mark.ac("AC-006-02")
def test_solo_se_listan_las_reservas_propias_del_lavadero_del_contexto() -> None:
    fake = Fake()
    fake.agregar(2)
    fake.filas.append(reserva(5, dueno=OTRO_CLIENTE, servicio_nombre="De otro cliente"))
    bot = Bot(fake)
    bot.lista("mr:hist:a:0")
    assert "De otro cliente" not in bot.texto and "2 reservas" not in bot.texto
    assert len([b for b in bot.botones if b.startswith(teclados.CB_MR_DET)]) == 2
    assert fake.llamadas[-1][1].lavadero_id == LAV


@pytest.mark.ac("AC-006-03")
def test_sin_reservas_informa_y_ofrece_volver() -> None:
    bot = Bot(Fake())
    bot.lista("mr:hist:a:0")
    assert bot.texto == "📭 Aún no tienes reservas."
    assert bot.etiquetas == ["◀️ Volver"]
    bot.toca(teclados.CB_CANCELAR)
    assert bot.texto == mensajes.MR_MENU


@pytest.mark.ac("AC-006-04")
def test_historial_incluye_todos_los_estados_en_zona_local_mas_reciente_primero() -> None:
    fake = Fake()
    fake.filas = [
        reserva(0, EstadoReserva.CONFIRMADA, fake.yo),
        reserva(-1, EstadoReserva.FINALIZADA, fake.yo, precio=Decimal("20000")),
        reserva(-2, EstadoReserva.CANCELADA, fake.yo),
        reserva(-3, EstadoReserva.EN_ATENCION, fake.yo),
    ]
    bot = Bot(fake)
    bot.lista("mr:hist:a:0")
    lineas = bot.texto.splitlines()
    assert lineas[0] == "📋 Historial de reservas"
    assert lineas[1] == "1. 21/11/2026 11:00 - Lavado 00 (Auto) - 🟢 Confirmada - $15.000"
    assert lineas[2] == "2. 20/11/2026 11:00 - Lavado -1 (Auto) - ✅ Finalizada - $20.000"
    assert "Cancelada" in lineas[3] and "En atención" in lineas[4]
    assert bot.etiquetas[0].startswith("1. 21/11 11:00 Lavado 00")


@pytest.mark.ac("AC-006-05")
def test_filtro_solo_realizadas_y_ver_todas() -> None:
    fake = Fake()
    fake.filas = [
        reserva(0, EstadoReserva.CONFIRMADA, fake.yo),
        reserva(-1, EstadoReserva.FINALIZADA, fake.yo, servicio_nombre="Hecho"),
    ]
    bot = Bot(fake)
    bot.lista("mr:hist:a:0")
    assert "✅ Solo realizadas" in bot.etiquetas
    bot.toca("mr:hist:r:0")
    assert fake.llamadas[-1][2] == VistaReservas.REALIZADAS
    assert "Hecho" in bot.texto and "Lavado 00" not in bot.texto
    assert "📋 Ver todas" in bot.etiquetas and "✅ Solo realizadas" not in bot.etiquetas
    bot.toca("mr:hist:a:0")
    assert "Lavado 00" in bot.texto


@pytest.mark.ac("AC-006-05")
def test_sin_realizadas_informa_y_ofrece_ver_todas() -> None:
    fake = Fake()
    fake.agregar(1)
    bot = Bot(fake)
    bot.lista("mr:hist:r:0")
    assert bot.texto == "📭 Aún no tienes servicios realizados."
    assert bot.etiquetas == ["📋 Ver todas", "❌ Cancelar"]


# ---------------------------------------------------------------- proximas
@pytest.mark.ac("AC-006-06")
def test_proximas_lista_solo_activas_futuras_en_orden_ascendente() -> None:
    fake = Fake()
    fake.filas = [
        reserva(3, EstadoReserva.CONFIRMADA, fake.yo, servicio_nombre="Tercera"),
        reserva(1, EstadoReserva.CONFIRMADA, fake.yo, servicio_nombre="Primera"),
        reserva(2, EstadoReserva.CANCELADA, fake.yo, servicio_nombre="Cancelada"),
        reserva(-2, EstadoReserva.CONFIRMADA, fake.yo, servicio_nombre="Pasada"),
    ]
    bot = Bot(fake)
    bot.lista("mr:prox:0")
    assert fake.llamadas[-1][2:] == (VistaReservas.PROXIMAS, 0, 5)
    assert bot.texto.splitlines()[0] == "📋 Próximas reservas"
    assert bot.texto.index("Primera") < bot.texto.index("Tercera")
    assert "Cancelada" not in bot.texto and "Pasada" not in bot.texto
    assert "✅ Solo realizadas" not in bot.etiquetas


@pytest.mark.ac("AC-006-06")
def test_sin_proximas_informa() -> None:
    bot = Bot(Fake())
    bot.lista("mr:prox:0")
    assert bot.texto == "📭 No tienes reservas próximas." and bot.etiquetas == ["◀️ Volver"]


# ---------------------------------------------------------------- detalle
@pytest.mark.ac("AC-006-07")
def test_detalle_muestra_los_datos_sin_historial_ni_uuid() -> None:
    fake = Fake()
    fake.filas = [reserva(0, dueno=fake.yo, observaciones="Lavar tapicería", duracion_minutos=90)]
    bot = Bot(fake)
    bot.lista("mr:hist:a:0")
    bot.detalle()
    assert bot.texto == (
        "🧽 Servicio: Lavado 00\n🚗 Vehículo: Auto\n📆 Inicio: 21/11/2026 11:00\n🕒 Fin: 21/11/2026 12:30\n"
        "⏱️ Duración: 1 h 30 min\n💲 Precio: $15.000\nEstado: 🟢 Confirmada\n📝 Observaciones: Lavar tapicería"
    )
    assert "historial" not in bot.texto.lower()
    # SPEC-004 (DEC-062): una reserva confirmada ofrece Modificar y Cancelar esta reserva antes de Volver
    assert bot.etiquetas == ["📆 Modificar fecha", "🚫 Cancelar esta reserva", "◀️ Volver a la lista", "❌ Cancelar"]
    bot.verificar_pantallas()


def test_detalle_sin_observaciones() -> None:
    fake = Fake()
    fake.agregar(1)
    bot = Bot(fake)
    bot.lista("mr:hist:a:0")
    bot.detalle()
    assert bot.texto.endswith("Observaciones: ninguna")


@pytest.mark.ac("AC-006-08")
def test_detalle_de_reserva_ajena_responde_no_encontrado_y_vuelve_a_la_lista() -> None:
    fake = Fake()
    fake.agregar(1)
    ajena = reserva(2, dueno=OTRO_CLIENTE, servicio_nombre="Ajena")[1]
    fake.filas.append((OTRO_CLIENTE, ajena))
    bot = Bot(fake)
    bot.lista("mr:hist:a:0")
    bot.toca(f"{teclados.CB_MR_DET}{ajena.id}")
    assert bot.textos[0] == errores.NO_ENCONTRADO
    assert "Ajena" not in "".join(bot.textos) and "Lavado 00" in bot.texto  # de vuelta en SU lista
    bot.toca(f"{teclados.CB_MR_DET}{uuid4()}")  # inexistente: igual respuesta
    assert bot.textos[0] == errores.NO_ENCONTRADO


@pytest.mark.ac("AC-006-08")
def test_id_malformado_en_el_callback_responde_no_encontrado() -> None:
    bot = Bot(Fake())
    with pytest.raises(AssertionError):  # el patron solo acepta 36 caracteres hex/guion: no llega al caso de uso
        bot.toca(f"{teclados.CB_MR_DET}no-es-un-uuid")
    bot.toca(f"{teclados.CB_MR_DET}{'-' * 36}")
    assert bot.texto == errores.NO_ENCONTRADO and bot.fake.veces("obtener") == 0


@pytest.mark.ac("AC-006-11")
def test_detalle_muestra_precio_y_duracion_guardados_en_la_reserva() -> None:
    fake = Fake()
    fake.filas = [reserva(0, EstadoReserva.FINALIZADA, fake.yo, precio=Decimal("12000"), duracion_minutos=30)]
    bot = Bot(fake)
    bot.lista("mr:hist:a:0")
    assert "$12.000" in bot.texto and "(Auto)" in bot.texto
    bot.detalle()
    assert "Precio: $12.000" in bot.texto and "Duración: 30 min" in bot.texto


# ---------------------------------------------------------------- permisos
@pytest.mark.ac("AC-006-09")
@pytest.mark.parametrize("rol", [Rol.EMPLEADO, Rol.ADMINISTRADOR])
def test_empleado_y_administrador_son_denegados_incluso_con_callbacks_mr(rol: Rol) -> None:
    fake = Fake()
    fake.agregar(1)
    fake.rol = rol
    bot = Bot(fake)
    for cb in ("mr:prox:0", "mr:hist:a:0", "mr:hist:r:0", f"mr:d:{fake.filas[0][1].id}"):
        bot.toca(cb)
        assert bot.texto == errores.NO_AUTORIZADO and bot.etiquetas == []


@pytest.mark.ac("AC-006-09")
def test_sin_perfil_se_pide_el_enlace_del_lavadero() -> None:
    fake = Fake()
    fake.err["listar"] = SinPerfilEnLavadero("x")
    bot = Bot(fake)
    bot.lista("mr:hist:a:0")
    assert bot.texto == errores.SIN_PERFIL


# ---------------------------------------------------------------- etiquetas de estado
@pytest.mark.ac("AC-006-10")
@pytest.mark.parametrize(
    ("estado", "etiqueta"),
    [
        (EstadoReserva.CONFIRMADA, "🟢 Confirmada"), (EstadoReserva.EN_ATENCION, "🟡 En atención"),
        (EstadoReserva.FINALIZADA, "✅ Finalizada"), (EstadoReserva.CANCELADA, "🔴 Cancelada"),
    ],
)
def test_etiquetas_de_estado(estado: EstadoReserva, etiqueta: str) -> None:
    assert mensajes.mr_estado(estado.value) == etiqueta


@pytest.mark.ac("AC-006-10")
def test_todo_estado_del_enum_tiene_etiqueta_y_la_interfaz_no_escribe_estados_a_mano() -> None:
    assert set(mensajes._ESTADOS_ETIQUETA) == set(EstadoReserva)
    fuentes = [pathlib.Path(modulo.__file__), pathlib.Path(mensajes.__file__)]
    for ruta in fuentes:
        texto = ruta.read_text(encoding="utf-8")
        for e in EstadoReserva:
            assert f'"{e.value}"' not in texto and f"'{e.value}'" not in texto, (ruta.name, e.value)


# ---------------------------------------------------------------- callbacks, errores y Cancelar
@pytest.mark.ac("AC-006-12")
def test_callbacks_de_la_spec_y_sin_uuid_en_los_textos() -> None:
    fake = Fake()
    fake.agregar(3)
    bot = Bot(fake)
    bot.lista("mr:hist:a:0")
    detalle = next(c for c in bot.botones if c.startswith(teclados.CB_MR_DET))
    assert len(detalle) == 41 and detalle == f"mr:d:{fake.filas[2][1].id}"
    assert f"{teclados.CB_MR_HIST}r:12" == "mr:hist:r:12" and len("mr:hist:r:12") == 12
    bot.verificar_pantallas()
    bot.toca(detalle)
    bot.verificar_pantallas()


@pytest.mark.ac("AC-006-13")
def test_error_del_backend_ofrece_reintentar_con_el_mismo_callback() -> None:
    fake = Fake()
    fake.agregar(1)
    fake.err["listar"] = OperationalError("select", {}, Exception("password=secreto"))
    bot = Bot(fake)
    bot.toca(teclados.CB_MR_MENU)
    bot.toca("mr:hist:a:0")
    assert bot.texto == mensajes.SERVICIO_NO_DISPONIBLE and "secreto" not in bot.texto
    assert bot.etiquetas == ["🔁 Reintentar", "❌ Cancelar"] and bot.botones[0] == "mr:hist:a:0"
    del fake.err["listar"]
    bot.toca(bot.botones[0])
    assert "Lavado 00" in bot.texto


@pytest.mark.ac("AC-006-13")
def test_error_del_backend_en_el_detalle_ofrece_reintentar() -> None:
    fake = Fake()
    fake.agregar(1)
    bot = Bot(fake)
    bot.lista("mr:hist:a:0")
    cb = next(c for c in bot.botones if c.startswith(teclados.CB_MR_DET))
    fake.err["obtener"] = RuntimeError("caido")
    bot.toca(cb)
    assert bot.texto == mensajes.SERVICIO_NO_DISPONIBLE and bot.botones[0] == cb
    del fake.err["obtener"]
    bot.toca(cb)
    assert "Servicio: Lavado 00" in bot.texto


@pytest.mark.ac("AC-006-14")
def test_cancelar_sube_un_nivel_detalle_lista_menu_y_menu_del_cliente() -> None:
    fake = Fake()
    fake.agregar(8)
    bot = Bot(fake)
    bot.toca(teclados.CB_MR_MENU)
    bot.toca("mr:hist:a:0")
    bot.toca("mr:hist:a:1")  # pagina 2
    bot.toca(next(c for c in bot.botones if c.startswith(teclados.CB_MR_DET)))
    assert bot.texto.startswith("🧽 Servicio:")
    bot.toca(teclados.CB_CANCELAR)  # detalle -> lista (misma pagina)
    assert bot.texto.startswith("📋 Historial de reservas") and "Página 2 de 2" in bot.texto
    bot.toca(teclados.CB_CANCELAR)  # lista -> menu Mis reservas
    assert bot.texto == mensajes.MR_MENU
    bot.toca(teclados.CB_CANCELAR)  # menu -> menu del cliente
    assert bot.texto == mensajes.MENU_PRINCIPAL and "📋 Mis reservas" in bot.etiquetas


@pytest.mark.ac("AC-006-14")
def test_volver_a_la_lista_desde_el_detalle_y_cancelar_sin_estado() -> None:
    fake = Fake()
    fake.agregar(2)
    bot = Bot(fake)
    bot.lista("mr:prox:0")
    bot.toca(next(c for c in bot.botones if c.startswith(teclados.CB_MR_DET)))
    assert "mr:prox:0" in bot.botones  # Volver a la lista (proximas)
    bot.toca("mr:prox:0")
    assert bot.texto.startswith("📋 Próximas reservas")
    bot.data.clear()
    bot.data["lavadero_activo"] = str(LAV)
    bot.toca(teclados.CB_CANCELAR)  # sin estado en memoria: menu principal del rol
    assert bot.texto == mensajes.MENU_PRINCIPAL


# ---------------------------------------------------------------- menu: rol y descarte de flujos (BUG-006-01)
@pytest.mark.ac("AC-006-09")
@pytest.mark.parametrize("rol", [Rol.EMPLEADO, Rol.ADMINISTRADOR])
def test_el_menu_mis_reservas_exige_rol_cliente(rol: Rol) -> None:
    fake = Fake()
    fake.rol = rol
    bot = Bot(fake)
    bot.toca(teclados.CB_MR_MENU)
    assert bot.texto == errores.NO_AUTORIZADO  # el mismo mensaje que las listas y el detalle
    assert bot.botones == [] and mensajes.MR_MENU not in bot.textos
    bot.toca("mr:prox:0")
    assert bot.texto == errores.NO_AUTORIZADO


@pytest.mark.ac("AC-006-09")
def test_el_menu_mis_reservas_sin_perfil_no_se_muestra() -> None:
    fake = Fake()
    bot = Bot(fake)
    fake.err["resolver"] = SinPerfilEnLavadero("x")
    bot.toca(teclados.CB_MR_MENU)
    assert mensajes.MR_MENU not in bot.textos


def test_abrir_mis_reservas_descarta_los_flujos_de_texto_pendientes() -> None:
    bot = Bot(Fake())
    for clave in ("cfg_flujo", "emp_flujo", "srv_flujo", "cat_flujo", "hp_flujo", "rv_flujo"):
        bot.data[clave] = {"paso": "texto"}
    bot.toca(teclados.CB_MR_MENU)
    assert bot.texto == mensajes.MR_MENU
    assert not any(k.endswith("_flujo") and k != "mr_flujo" for k in bot.data)
