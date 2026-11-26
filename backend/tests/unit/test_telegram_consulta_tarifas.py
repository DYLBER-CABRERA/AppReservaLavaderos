"""Handlers de Ver servicios y tarifas (SPEC-001) con Update simulado y casos de uso falsos."""
from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy.exc import OperationalError

from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.handlers.consulta_tarifas import crear_handlers_consulta_tarifas
from src.interfaces.telegram.handlers.navegacion import crear_handlers_navegacion
from src.modules.catalogo.application import (
    ParCatalogoDto,
    ServicioDto,
    TarifaParDto,
    TipoVehiculoDto,
)
from src.modules.identidad_acceso.application import EstadoInicio, IdentidadApi, ResultadoInicio
from src.modules.identidad_acceso.domain.modelo import MembresiaDesactivada, SinPerfilEnLavadero
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado, NoEncontrado
from tests.helpers_telegram import Bot as BotBase

LAV = uuid4()
OTRO_LAV = uuid4()


class Fake:
    def __init__(self, servicios: int = 2, tipos: int = 2) -> None:
        self.servicios = [
            ServicioDto(uuid4(), LAV, f"Servicio {i:02d}", f"Descripcion {i}", 45, True) for i in range(servicios)
        ]
        self.tipos = [TipoVehiculoDto(uuid4(), LAV, f"Tipo {i}", True) for i in range(tipos)]
        self.precios: dict[tuple, Decimal] = {
            (s.id, t.id): Decimal("15000") for s in self.servicios for t in self.tipos
        }
        self.rol = Rol.CLIENTE
        self.ctx = Contexto(uuid4(), LAV, Rol.CLIENTE)
        self.err: dict[str, Exception] = {}
        self.llamadas: list[tuple] = []

    def veces(self, nombre: str) -> int:
        return sum(1 for ll in self.llamadas if ll[0] == nombre)

    def _falla(self, clave: str) -> None:
        if clave in self.err:
            raise self.err[clave]

    def apis(self):  # type: ignore[no-untyped-def]
        def exigir(ctx, *roles):
            self.llamadas.append(("exigir", roles))
            self._falla("exigir")
            if self.rol != Rol.CLIENTE:
                raise NoAutorizado("no")
            return uuid4()

        ident = IdentidadApi(
            lambda cmd: ResultadoInicio(EstadoInicio.RECONOCIDO, LAV, self.ctx.usuario_id, "Ana", self.rol),
            None,
            lambda tid, lav: Contexto(self.ctx.usuario_id, lav, self.rol),  # type: ignore[arg-type]
            lambda t: t,
            SimpleNamespace(exigir=exigir),  # type: ignore[arg-type]
        )

        def servicios_activos(lav):
            self.llamadas.append(("servicios_activos", lav))
            self._falla("servicios_activos")
            return sorted((s for s in self.servicios if s.activo and s.lavadero_id == lav), key=lambda s: s.nombre)

        def tipos_activos(lav):
            self.llamadas.append(("tipos_activos", lav))
            self._falla("tipos_activos")
            return [t for t in self.tipos if t.activo and t.lavadero_id == lav]

        def servicio(lav, sid):
            self.llamadas.append(("servicio", lav, sid))
            self._falla("servicio")
            s = next((s for s in self.servicios if s.id == sid and s.lavadero_id == lav), None)
            if s is None:
                raise NoEncontrado("Servicio no encontrado")
            return s

        def par(lav, sid, tid):
            self.llamadas.append(("par", lav, sid, tid))
            self._falla("par")
            s = next((s for s in self.servicios if s.id == sid and s.lavadero_id == lav), None)
            t = next((t for t in self.tipos if t.id == tid and t.lavadero_id == lav), None)
            if s is None or t is None:
                raise NoEncontrado("no encontrado")
            return ParCatalogoDto(s, t, TarifaParDto(sid, tid, self.precios.get((sid, tid))))

        def tarifa(lav, sid, tid):
            self.llamadas.append(("tarifa", lav, sid, tid))
            self._falla("tarifa")
            return TarifaParDto(sid, tid, self.precios.get((sid, tid)))

        cat = SimpleNamespace(
            lectura=SimpleNamespace(
                servicios_activos=servicios_activos,
                tipos_activos=tipos_activos,
                servicio=servicio,
                par=par,
                tarifa=tarifa,
            )
        )
        return ident, cat


class Bot(BotBase):
    def __init__(self, fake: Fake) -> None:
        ident, cat = fake.apis()
        super().__init__(
            [*crear_handlers_consulta_tarifas(ident, cat), *crear_handlers_navegacion(ident)],  # type: ignore[arg-type]
            data={"lavadero_activo": str(LAV)},
        )
        self.fake = fake

    def abrir(self) -> None:
        self.toca(teclados.CB_TF_MENU)

    def servicio(self, i: int = 0) -> None:
        self.toca(f"{teclados.CB_TF_SERV}{self.fake.servicios[i].id}")

    def tipo(self, i: int = 0) -> None:
        self.toca(f"{teclados.CB_TF_TIPO}{self.fake.tipos[i].id}")


# ---------------------------------------------------------------- menu
def test_menu_del_cliente_abre_la_consulta_sin_proximamente() -> None:
    boton = next(b for f in teclados.menu_por_rol(Rol.CLIENTE).inline_keyboard for b in f if "tarifas" in b.text)
    assert boton.text == "💲 Ver servicios y tarifas" and boton.callback_data == teclados.CB_TF_MENU


# ---------------------------------------------------------------- lista
@pytest.mark.ac("AC-001-01")
def test_lista_servicios_con_nombre_y_descripcion_en_el_orden_del_backend() -> None:
    fake = Fake(servicios=3)
    fake.servicios[1] = ServicioDto(fake.servicios[1].id, LAV, "Servicio 01", None, 45, True)  # sin descripcion
    bot = Bot(fake)
    bot.abrir()
    lineas = bot.texto.splitlines()
    assert lineas[1:] == ["1. Servicio 00: Descripcion 0", "2. Servicio 01", "3. Servicio 02: Descripcion 2"]
    assert bot.etiquetas == ["Servicio 00", "Servicio 01", "Servicio 02", "❌ Cancelar"]
    assert fake.veces("exigir") == 1 and fake.llamadas[0][1] == (Rol.CLIENTE,)
    assert ("servicios_activos", LAV) in fake.llamadas  # solo el lavadero del cliente
    bot.verificar_pantallas()


@pytest.mark.ac("AC-001-04")
def test_sin_servicios_informa_y_ofrece_volver() -> None:
    bot = Bot(Fake(servicios=0))
    bot.abrir()
    assert bot.texto == "📭 No hay servicios disponibles en este momento."
    assert bot.etiquetas == ["◀️ Volver"]
    bot.toca(teclados.CB_CANCELAR)
    assert bot.texto == mensajes.MENU_PRINCIPAL


@pytest.mark.ac("AC-001-05")
def test_mas_de_10_servicios_se_pagina_de_a_10_y_cabe_en_un_mensaje() -> None:
    fake = Fake(servicios=25)
    fake.servicios = [
        ServicioDto(s.id, LAV, f"S{i:02d} " + "n" * 115, "d" * 1000, 45, True) for i, s in enumerate(fake.servicios)
    ]
    bot = Bot(fake)
    bot.abrir()
    assert "Página 1 de 3" in bot.texto
    assert sum(1 for b in bot.botones if b.startswith(teclados.CB_TF_SERV)) == 10
    assert f"{teclados.CB_TF_LISTA}1" in bot.botones and f"{teclados.CB_TF_LISTA}-1" not in bot.botones
    assert len(bot.texto) <= 4096
    bot.verificar_pantallas()
    bot.toca(f"{teclados.CB_TF_LISTA}2")
    assert "Página 3 de 3" in bot.texto and sum(1 for b in bot.botones if b.startswith(teclados.CB_TF_SERV)) == 5
    assert f"{teclados.CB_TF_LISTA}1" in bot.botones and f"{teclados.CB_TF_LISTA}3" not in bot.botones
    bot.toca(f"{teclados.CB_TF_LISTA}99")  # fuera de rango: la ultima
    assert "Página 3 de 3" in bot.texto


@pytest.mark.ac("AC-001-06")
def test_servicios_y_tipos_inactivos_no_se_ofrecen() -> None:
    fake = Fake(servicios=2, tipos=2)
    fake.servicios[1] = ServicioDto(fake.servicios[1].id, LAV, "Inactivo", None, 45, False)
    fake.tipos[1] = TipoVehiculoDto(fake.tipos[1].id, LAV, "Tipo viejo", False)
    bot = Bot(fake)
    bot.abrir()
    assert "Inactivo" not in bot.texto and bot.etiquetas == ["Servicio 00", "❌ Cancelar"]
    bot.servicio(0)
    assert bot.etiquetas == ["Tipo 0", "🔁 Ver otros servicios", "❌ Cancelar"]


# ---------------------------------------------------------------- servicio y tipo
@pytest.mark.ac("AC-001-02")
def test_detalle_del_servicio_muestra_el_precio_de_cada_tipo_con_tarifa() -> None:
    fake = Fake(tipos=2)
    fake.tipos[0] = TipoVehiculoDto(fake.tipos[0].id, LAV, "Auto", True)
    fake.tipos[1] = TipoVehiculoDto(fake.tipos[1].id, LAV, "Camión", True)
    sid = fake.servicios[0].id
    fake.precios[(sid, fake.tipos[0].id)] = Decimal("20000")
    fake.precios[(sid, fake.tipos[1].id)] = Decimal("35000")
    bot = Bot(fake)
    bot.abrir()
    bot.servicio(0)
    assert "Auto: $20.000" in bot.texto.splitlines() and "Camión: $35.000" in bot.texto.splitlines()
    assert "sin precio" not in bot.texto
    assert bot.etiquetas == ["Auto", "Camión", "🔁 Ver otros servicios", "❌ Cancelar"]  # siguen los botones
    assert all(ll[1] == LAV for ll in fake.llamadas if ll[0] == "tarifa")  # solo el lavadero del cliente
    bot.verificar_pantallas()


@pytest.mark.ac("AC-001-03")
def test_detalle_del_servicio_marca_sin_precio_los_tipos_sin_tarifa() -> None:
    fake = Fake(tipos=2)
    del fake.precios[(fake.servicios[0].id, fake.tipos[1].id)]
    bot = Bot(fake)
    bot.abrir()
    bot.servicio(0)
    lineas = bot.texto.splitlines()
    assert "Tipo 0: $15.000" in lineas and "Tipo 1: sin precio" in lineas
    assert bot.etiquetas[:2] == ["Tipo 0", "Tipo 1"]  # el detalle del tipo explica que no se reserva
    bot.tipo(1)
    assert "No es posible reservarlo" in bot.texto


@pytest.mark.ac("AC-001-03")
def test_detalle_del_servicio_sin_ninguna_tarifa_sigue_informando_precios() -> None:
    fake = Fake(tipos=2)
    fake.precios.clear()
    bot = Bot(fake)
    bot.abrir()
    bot.servicio(0)
    assert "Tipo 0: sin precio" in bot.texto and "Tipo 1: sin precio" in bot.texto
    assert "$" not in bot.texto


@pytest.mark.ac("AC-001-05")
def test_precios_por_tipo_se_paginan_y_cada_pagina_cabe_en_4096() -> None:
    fake = Fake(tipos=20)
    fake.tipos = [TipoVehiculoDto(t.id, LAV, f"T{i:02d} " + "x" * 115, True) for i, t in enumerate(fake.tipos)]
    fake.servicios[0] = ServicioDto(fake.servicios[0].id, LAV, "S" * 120, "d" * 500, 45, True)
    sid = fake.servicios[0].id
    fake.precios = {(sid, t.id): Decimal(1000 * (i + 1)) for i, t in enumerate(fake.tipos)}
    del fake.precios[(sid, fake.tipos[19].id)]  # el ultimo sin tarifa
    bot = Bot(fake)
    bot.abrir()
    bot.servicio(0)
    vistos = []
    for pagina in range(3):
        if pagina:
            bot.toca(f"{teclados.CB_TF_TPAG}{pagina}")
        assert f"Página {pagina + 1} de 3" in bot.texto and len(bot.texto) <= 4096
        vistos += [ln for ln in bot.texto.splitlines() if ln.startswith("T") and ": " in ln]
    assert len(vistos) == 20  # ningun tipo se pierde entre paginas
    assert vistos[0].endswith(": $1.000") and vistos[19].endswith(": sin precio")
    bot.verificar_pantallas()


@pytest.mark.ac("AC-001-02")
@pytest.mark.parametrize(
    ("minutos", "texto"), [(45, "45 min"), (60, "1 h"), (90, "1 h 30 min"), (30, "30 min"), (150, "2 h 30 min")]
)
def test_duracion_y_precio_del_par(minutos: int, texto: str) -> None:
    fake = Fake()
    s = fake.servicios[0]
    fake.servicios[0] = ServicioDto(s.id, LAV, "Lavado completo", None, minutos, True)
    fake.tipos[0] = TipoVehiculoDto(fake.tipos[0].id, LAV, "Auto", True)
    fake.precios[(s.id, fake.tipos[0].id)] = Decimal("15000")
    bot = Bot(fake)
    bot.abrir()
    bot.servicio(0)
    assert f"Duración: {texto}" in bot.texto and "sin descripción" in bot.texto
    bot.tipo(0)
    assert bot.texto == f"💲 Lavado completo para Auto: {texto}, $15.000"
    assert bot.etiquetas == ["🔁 Elegir otro tipo", "🔁 Ver otros servicios", "❌ Cancelar"]
    bot.verificar_pantallas()


@pytest.mark.ac("AC-001-03")
def test_par_sin_tarifa_no_muestra_precio_y_dice_que_no_se_puede_reservar() -> None:
    fake = Fake()
    del fake.precios[(fake.servicios[0].id, fake.tipos[1].id)]
    bot = Bot(fake)
    bot.abrir()
    bot.servicio(0)
    bot.tipo(1)
    assert "no está disponible para Tipo 1" in bot.texto and "No es posible reservarlo" in bot.texto
    assert "$" not in bot.texto


@pytest.mark.ac("AC-001-07")
def test_sin_tipos_activos_informa() -> None:
    bot = Bot(Fake(tipos=0))
    bot.abrir()
    bot.servicio(0)
    assert bot.texto == "📭 No hay tipos de vehículo disponibles en este momento."
    assert "🔁 Ver otros servicios" in bot.etiquetas


@pytest.mark.ac("AC-001-08")
def test_servicio_desactivado_mientras_navegaba_avisa_y_vuelve_a_la_lista() -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.abrir()
    s = fake.servicios[0]
    fake.servicios[0] = ServicioDto(s.id, LAV, s.nombre, s.descripcion, 45, False)
    bot.servicio(0)
    assert bot.textos[0] == mensajes.TF_SERVICIO_NO_DISPONIBLE
    assert "Servicio 00" not in bot.texto and bot.etiquetas == ["Servicio 01", "❌ Cancelar"]


@pytest.mark.ac("AC-001-08")
def test_tipo_desactivado_mientras_navegaba_avisa_y_vuelve_al_servicio() -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.abrir()
    bot.servicio(0)
    fake.tipos[0] = TipoVehiculoDto(fake.tipos[0].id, LAV, "Tipo 0", False)
    bot.tipo(0)
    assert bot.textos[0] == mensajes.TF_TIPO_NO_DISPONIBLE
    assert "Servicio: Servicio 00" in bot.texto and "Tipo 0" not in bot.etiquetas


@pytest.mark.ac("AC-001-08")
def test_servicio_desactivado_al_elegir_el_tipo() -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.abrir()
    bot.servicio(0)
    s = fake.servicios[0]
    fake.servicios[0] = ServicioDto(s.id, LAV, s.nombre, s.descripcion, 45, False)
    bot.tipo(0)
    assert bot.textos[0] == mensajes.TF_SERVICIO_NO_DISPONIBLE and "Servicio 00" not in bot.texto


@pytest.mark.ac("AC-001-09")
def test_precio_editado_se_ve_al_consultar_de_nuevo() -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.abrir()
    bot.servicio(0)
    bot.tipo(0)
    assert "$15.000" in bot.texto
    fake.precios[(fake.servicios[0].id, fake.tipos[0].id)] = Decimal("18500")
    bot.tipo(0)
    assert "$18.500" in bot.texto


# ---------------------------------------------------------------- permisos y aislamiento
@pytest.mark.ac("AC-001-10")
@pytest.mark.parametrize("rol", [Rol.EMPLEADO, Rol.ADMINISTRADOR])
def test_empleado_y_administrador_son_denegados_incluso_con_callback_tf(rol: Rol) -> None:
    fake = Fake()
    fake.rol = rol
    bot = Bot(fake)
    for cb in (teclados.CB_TF_MENU, f"{teclados.CB_TF_SERV}{fake.servicios[0].id}", f"{teclados.CB_TF_LISTA}0"):
        bot.toca(cb)
        assert bot.texto == errores.NO_AUTORIZADO
    bot.abrir()
    assert bot.texto == errores.NO_AUTORIZADO
    assert fake.veces("servicios_activos") == 0 and fake.veces("servicio") == 0 and fake.veces("par") == 0


@pytest.mark.ac("AC-001-10")
@pytest.mark.parametrize(
    ("exc", "esperado"),
    [(SinPerfilEnLavadero("x"), errores.SIN_PERFIL), (MembresiaDesactivada("x"), errores.DESACTIVADO)],
)
def test_sin_perfil_o_desactivado_se_pide_el_enlace_del_lavadero(exc: Exception, esperado: str) -> None:
    fake = Fake()
    fake.err["exigir"] = exc
    bot = Bot(fake)
    bot.abrir()
    assert bot.texto == esperado and fake.veces("servicios_activos") == 0
    assert bot.etiquetas == []  # sin Reintentar: no es un fallo tecnico


@pytest.mark.ac("AC-001-11")
def test_servicio_ajeno_responde_no_encontrado_sin_revelar_su_existencia() -> None:
    fake = Fake()
    ajeno = ServicioDto(uuid4(), OTRO_LAV, "Ajeno", None, 30, True)
    fake.servicios.append(ajeno)
    bot = Bot(fake)
    bot.abrir()
    assert "Ajeno" not in bot.texto  # el catalogo solo lista datos del lavadero del cliente
    bot.toca(f"{teclados.CB_TF_SERV}{ajeno.id}")
    assert bot.textos[0] == errores.NO_ENCONTRADO and "Ajeno" not in bot.texto
    assert ("servicio", LAV, ajeno.id) in fake.llamadas  # siempre con el lavadero del contexto


@pytest.mark.ac("AC-001-11")
def test_tipo_ajeno_responde_no_encontrado() -> None:
    fake = Fake()
    ajeno = TipoVehiculoDto(uuid4(), OTRO_LAV, "Tipo ajeno", True)
    fake.tipos.append(ajeno)
    bot = Bot(fake)
    bot.abrir()
    bot.servicio(0)
    assert "Tipo ajeno" not in bot.etiquetas
    bot.toca(f"{teclados.CB_TF_TIPO}{ajeno.id}")
    assert bot.textos[0] == errores.NO_ENCONTRADO and "Tipo ajeno" not in bot.texto


# ---------------------------------------------------------------- errores y estado
@pytest.mark.ac("AC-001-13")
def test_error_del_backend_en_la_lista_ofrece_reintentar() -> None:
    fake = Fake()
    fake.err["servicios_activos"] = OperationalError("select", {}, Exception("password=secreto"))
    bot = Bot(fake)
    bot.abrir()
    assert bot.texto == mensajes.SERVICIO_NO_DISPONIBLE and "secreto" not in bot.texto
    assert bot.etiquetas == ["🔁 Reintentar", "❌ Cancelar"] and bot.botones[0] == teclados.CB_TF_MENU
    del fake.err["servicios_activos"]
    bot.toca(bot.botones[0])
    assert "Servicio 00" in bot.texto


@pytest.mark.ac("AC-001-13")
def test_error_del_backend_en_servicio_y_en_precio_repite_la_misma_consulta() -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.abrir()
    fake.err["servicio"] = RuntimeError("caido")
    bot.servicio(0)
    assert bot.texto == mensajes.SERVICIO_NO_DISPONIBLE
    assert bot.botones[0] == f"{teclados.CB_TF_SERV}{fake.servicios[0].id}"
    del fake.err["servicio"]
    bot.toca(bot.botones[0])
    assert "Servicio: Servicio 00" in bot.texto
    fake.err["par"] = RuntimeError("caido")
    bot.tipo(0)
    assert bot.texto == mensajes.SERVICIO_NO_DISPONIBLE and bot.etiquetas == ["🔁 Reintentar", "❌ Cancelar"]
    del fake.err["par"]
    bot.toca(bot.botones[0])  # el servicio sigue en memoria: la misma consulta responde
    assert "$15.000" in bot.texto


@pytest.mark.ac("AC-001-12")
def test_callbacks_de_la_spec_y_sin_uuid_en_ningun_texto() -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.abrir()
    assert bot.botones[0] == f"tf:s:{fake.servicios[0].id}" and len(bot.botones[0]) == 41
    bot.verificar_pantallas()
    bot.servicio(0)
    assert bot.botones[0] == f"tf:t:{fake.tipos[0].id}" and len(bot.botones[0]) == 41
    bot.verificar_pantallas()


def test_tipo_sin_estado_pide_abrir_de_nuevo_la_consulta() -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.abrir()
    bot.servicio(0)
    bot.data.pop("tf_flujo")  # reinicio del bot (DEC-051)
    bot.tipo(0)
    assert mensajes.TF_SESION_PERDIDA in bot.textos
    assert fake.veces("par") == 0


def test_muchos_tipos_se_paginan() -> None:
    bot = Bot(Fake(tipos=20))
    bot.abrir()
    bot.servicio(0)
    assert "Página 1 de 3" in bot.texto
    assert sum(1 for b in bot.botones if b.startswith(teclados.CB_TF_TIPO)) == 8
    bot.toca(f"{teclados.CB_TF_TPAG}2")
    assert "Página 3 de 3" in bot.texto


# ---------------------------------------------------------------- Cancelar sube un nivel
@pytest.mark.ac("AC-001-14")
def test_cancelar_sube_un_nivel_hasta_el_menu_del_cliente() -> None:
    fake = Fake()
    bot = Bot(fake)
    bot.abrir()
    bot.servicio(0)
    bot.tipo(0)
    bot.toca(teclados.CB_CANCELAR)  # resultado -> tipos del servicio
    assert "Servicio: Servicio 00" in bot.texto
    bot.toca(teclados.CB_CANCELAR)  # tipos -> lista de servicios
    assert "Servicios del lavadero" in bot.texto
    bot.toca(teclados.CB_CANCELAR)  # lista -> menu del cliente
    assert bot.texto == mensajes.MENU_PRINCIPAL and "💲 Ver servicios y tarifas" in bot.etiquetas


@pytest.mark.ac("AC-001-14")
def test_cancelar_desde_una_pagina_posterior_vuelve_a_esa_pagina() -> None:
    bot = Bot(Fake(servicios=15))
    bot.abrir()
    bot.toca(f"{teclados.CB_TF_LISTA}1")
    bot.toca(bot.botones[0])  # un servicio de la pagina 2
    bot.toca(teclados.CB_CANCELAR)
    assert "Página 2 de 2" in bot.texto


@pytest.mark.ac("AC-001-14")
def test_cancelar_sin_estado_en_memoria_muestra_el_menu_principal_del_rol() -> None:
    bot = Bot(Fake())
    bot.abrir()
    bot.servicio(0)
    bot.data.pop("nav_cancelar")
    bot.toca(teclados.CB_CANCELAR)
    assert bot.texto == mensajes.MENU_PRINCIPAL


def test_abrir_ver_servicios_descarta_los_flujos_de_texto_pendientes() -> None:
    bot = Bot(Fake())
    for clave in ("cfg_flujo", "emp_flujo", "srv_flujo", "cat_flujo", "hp_flujo", "rv_flujo"):
        bot.data[clave] = {"paso": "texto"}
    bot.abrir()
    assert not any(k.endswith("_flujo") and k != "tf_flujo" for k in bot.data)
