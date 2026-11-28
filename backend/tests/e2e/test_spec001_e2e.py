"""E2E SPEC-001 (Consulta de servicios y tarifas): handlers REALES `tf:*` de Ver servicios y tarifas (Update falso) +
casos de uso reales + PostgreSQL real. Cada prueba verifica el estado persistido (la consulta es de solo lectura) y no
solo el mensaje. Arnes y comprobaciones transversales (sin UUID, callback_data <= 64 bytes, mensajes <= 4096, sin
mojibake): `tests/lote_a_helpers.py`.

Datos base: servicio "Lavado completo" (45 min, "Incluye aspirado"), tipo "Auto" con tarifa 15 000.
"""
from __future__ import annotations

from dataclasses import replace
from uuid import uuid4

import pytest
from sqlalchemy import text

from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.handlers import comun
from src.interfaces.telegram.handlers.consulta_tarifas import FLUJO as TF_FLUJO
from src.modules.catalogo.application import DefinirTarifaCmd
from src.modules.reservas.application import SinTarifa
from src.shared.contexto import Rol
from tests.lote_a_helpers import Bot, bot_de, servicio, tipo
from tests.spec003_helpers import Escenario, crear_escenario, local

TF_SERV, TF_TIPO, TF_LISTA, TF_TPAG = teclados.CB_TF_SERV, teclados.CB_TF_TIPO, teclados.CB_TF_LISTA, teclados.CB_TF_TPAG


@pytest.fixture
def esc(engine):
    e = crear_escenario(engine, puestos=2)
    e.sql("UPDATE servicio SET nombre = 'Lavado completo', descripcion = 'Incluye aspirado', duracion_min = 45 "
          "WHERE id = :s", s=e.servicio)
    e.sql("UPDATE tipo_vehiculo SET nombre = 'Auto' WHERE id = :t", t=e.tipo)
    e.sql("UPDATE tarifa SET precio = 15000 WHERE servicio_id = :s AND tipo_vehiculo_id = :t", s=e.servicio, t=e.tipo)
    yield e
    e.limpiar()


@pytest.fixture
def cliente(esc):
    return bot_de(esc, esc.cliente)


def poner_tarifa(esc: Escenario, srv, tip, precio: int, lav=None) -> None:
    esc.tarifa(srv, tip, precio, lav=lav)


def foto_catalogo(esc: Escenario) -> list[tuple]:
    """Servicios, tipos y tarifas de los lavaderos de la prueba: la consulta no debe cambiar nada."""
    with esc.engine.connect() as cx:
        ls = [str(x) for x in esc.lavaderos]
        filas = []
        for t, cols in (("servicio", "id, nombre, descripcion, duracion_min, activo"),
                        ("tipo_vehiculo", "id, nombre, activo"), ("tarifa", "id, servicio_id, tipo_vehiculo_id, precio")):
            filas += [(t, *r) for r in cx.execute(text(
                f"SELECT {cols} FROM {t} WHERE lavadero_id::text = ANY(:l) ORDER BY id"), {"l": ls}).all()]
        return filas


def total_reservas_global(esc: Escenario) -> int:
    return int(esc.escalar("SELECT count(*) FROM reserva WHERE lavadero_id::text = ANY(:l)", l=[str(x) for x in esc.lavaderos]))


class LecturaInestable:
    """Envuelve `ConsultarCatalogo`: los metodos de `falla` lanzan un error con una traza secreta."""

    def __init__(self, real) -> None:
        self._real, self.falla = real, set()

    def __getattr__(self, nombre):
        real = getattr(self._real, nombre)
        if nombre not in self.falla:
            return real

        def roto(*a, **k):
            raise RuntimeError("TRAZA-SECRETA db caida")

        return roto


def botones_de_servicio(bot: Bot) -> list[str]:
    return [b for b in bot.botones if b.startswith(TF_SERV)]


def botones_de_tipo(bot: Bot) -> list[str]:
    return [b for b in bot.botones if b.startswith(TF_TIPO)]


# ================================================================== AC-001-01 lista de servicios activos
@pytest.mark.ac("AC-001-01")
def test_e2e_lista_servicios_activos_de_su_lavadero_con_nombre_y_descripcion_ordenados_por_nombre(esc, cliente):
    zeta = servicio(esc, "Zeta", 30, "Ultimo")
    medio = servicio(esc, "Medio", 30, None)  # sin descripcion: solo el nombre
    alfa = servicio(esc, "Alfa", 30, "Primero")
    antes = foto_catalogo(esc)
    assert cliente.toca(teclados.CB_TF_MENU) is None
    assert cliente.texto.splitlines()[1:] == [
        "1. Alfa: Primero", "2. Lavado completo: Incluye aspirado", "3. Medio", "4. Zeta: Ultimo"]
    assert botones_de_servicio(cliente) == [f"{TF_SERV}{alfa}", f"{TF_SERV}{esc.servicio}", f"{TF_SERV}{medio}",
                                            f"{TF_SERV}{zeta}"]
    assert cliente.etiquetas[:4] == ["Alfa", "Lavado completo", "Medio", "Zeta"]
    assert foto_catalogo(esc) == antes  # solo lectura


@pytest.mark.ac("AC-001-01")
def test_e2e_la_lista_trae_solo_los_servicios_del_lavadero_del_cliente(esc, cliente):
    lav_b = esc.otro_lavadero()
    servicio(esc, "Solo en B", 30, "No debe verse", lav=lav_b)
    cliente.toca(teclados.CB_TF_MENU)
    assert "Solo en B" not in cliente.texto
    assert cliente.etiquetas[:-1] == ["Lavado completo"]  # + Cancelar


@pytest.mark.ac("AC-001-01")
def test_e2e_el_menu_del_cliente_ofrece_ver_servicios_y_tarifas_sin_proximamente(esc):
    bot = bot_de(esc, esc.cliente, data={})
    bot.toca(teclados.CB_CANCELAR)  # menu principal del rol real
    assert teclados.CB_TF_MENU in bot.botones and "Ver servicios y tarifas" in bot.etiquetas
    assert not [e for e in bot.etiquetas if "proximamente" in e.lower()]
    assert bot.botones[:3] == [teclados.CB_RV_MENU, teclados.CB_MR_MENU, teclados.CB_TF_MENU]


# ================================================================== AC-001-02 duracion y precio del par
@pytest.mark.ac("AC-001-02")
@pytest.mark.parametrize(("minutos", "esperado"), [(45, "45 min"), (60, "1 h"), (90, "1 h 30 min"), (5, "5 min"),
                                                    (61, "1 h 1 min"), (120, "2 h"), (1440, "24 h")])
def test_e2e_duracion_y_precio_del_par_con_los_formatos_de_la_spec(esc, cliente, minutos, esperado):
    esc.sql("UPDATE servicio SET duracion_min = :d WHERE id = :s", d=minutos, s=esc.servicio)
    cliente.toca(teclados.CB_TF_MENU)
    cliente.toca(f"{TF_SERV}{esc.servicio}")
    assert f"Duración: {esperado}" in cliente.texto
    cliente.toca(f"{TF_TIPO}{esc.tipo}")
    assert cliente.texto == f"Lavado completo para Auto: {esperado}, $15.000"


@pytest.mark.ac("AC-001-02")
@pytest.mark.parametrize(("precio", "esperado"), [(15000, "$15.000"), (500, "$500"), (1250000, "$1.250.000"),
                                                   (100, "$100"), (999999999, "$999.999.999")])
def test_e2e_precio_en_pesos_colombianos_con_separador_de_miles(esc, cliente, precio, esperado):
    poner_tarifa(esc, esc.servicio, esc.tipo, precio)
    cliente.toca(teclados.CB_TF_MENU)
    cliente.toca(f"{TF_SERV}{esc.servicio}")
    cliente.toca(f"{TF_TIPO}{esc.tipo}")
    assert cliente.texto.endswith(f", {esperado}")
    assert esperado in cliente.texto


@pytest.mark.ac("AC-001-02")
def test_e2e_detalle_del_servicio_muestra_descripcion_duracion_y_el_precio_de_cada_tipo(esc, cliente):
    camion = tipo(esc, "Camión")  # sin tarifa
    moto = tipo(esc, "Moto")
    poner_tarifa(esc, esc.servicio, moto, 8000)
    antes = foto_catalogo(esc)
    cliente.toca(teclados.CB_TF_MENU)
    cliente.toca(f"{TF_SERV}{esc.servicio}")
    t = cliente.texto
    assert "Servicio: Lavado completo" in t
    assert "Descripción: Incluye aspirado" in t
    assert "Duración: 45 min" in t
    assert t.splitlines()[t.splitlines().index("Precios por tipo de vehículo:") + 1:][:3] == [
        "Auto: $15.000", "Camión: sin precio", "Moto: $8.000"]
    assert set(botones_de_tipo(cliente)) == {f"{TF_TIPO}{esc.tipo}", f"{TF_TIPO}{camion}", f"{TF_TIPO}{moto}"}
    assert foto_catalogo(esc) == antes


@pytest.mark.ac("AC-001-02")
def test_e2e_servicio_sin_descripcion_dice_sin_descripcion(esc, cliente):
    sid = servicio(esc, "Simple", 30, None)
    poner_tarifa(esc, sid, esc.tipo, 7000)
    cliente.toca(teclados.CB_TF_MENU)
    cliente.toca(f"{TF_SERV}{sid}")
    assert "Descripción: sin descripción" in cliente.texto
    assert "Auto: $7.000" in cliente.texto


@pytest.mark.ac("AC-001-02")
def test_e2e_recorrido_completo_no_cambia_nada_en_la_base_y_ofrece_elegir_otro_tipo_o_servicio(esc, cliente):
    antes, reservas = foto_catalogo(esc), total_reservas_global(esc)
    cliente.toca(teclados.CB_TF_MENU)
    cliente.toca(f"{TF_SERV}{esc.servicio}")
    cliente.toca(f"{TF_TIPO}{esc.tipo}")
    assert cliente.botones == [f"{TF_SERV}{esc.servicio}", teclados.CB_TF_MENU, teclados.CB_CANCELAR]
    assert cliente.etiquetas == ["Elegir otro tipo", "Ver otros servicios", "Cancelar"]
    assert foto_catalogo(esc) == antes and total_reservas_global(esc) == reservas == 0


# ================================================================== AC-001-03 par sin tarifa (BR-24)
@pytest.mark.ac("AC-001-03")
def test_e2e_par_sin_tarifa_informa_que_no_esta_disponible_y_no_muestra_precio(esc, cliente):
    camion = tipo(esc, "Camión")
    antes = foto_catalogo(esc)
    cliente.toca(teclados.CB_TF_MENU)
    cliente.toca(f"{TF_SERV}{esc.servicio}")
    cliente.toca(f"{TF_TIPO}{camion}")
    assert cliente.texto == "Lavado completo no está disponible para Camión. No es posible reservarlo."
    assert "$" not in cliente.texto and "15" not in cliente.texto
    assert foto_catalogo(esc) == antes  # no se invento una tarifa
    # y el mismo par NO se puede reservar (BR-24, regla compartida con SPEC-003)
    with pytest.raises(SinTarifa):
        esc.confirmar(local(1, 10), servicio=esc.servicio, tipo=camion)
    assert total_reservas_global(esc) == 0


@pytest.mark.ac("AC-001-03")
def test_e2e_un_servicio_con_tarifa_solo_para_otro_tipo_no_filtra_su_precio_al_tipo_sin_tarifa(esc, cliente):
    camion = tipo(esc, "Camión")
    poner_tarifa(esc, esc.servicio, esc.tipo, 15000)
    cliente.toca(teclados.CB_TF_MENU)
    cliente.toca(f"{TF_SERV}{esc.servicio}")
    cliente.toca(f"{TF_TIPO}{camion}")
    assert "$15.000" not in cliente.texto
    cliente.toca(f"{TF_SERV}{esc.servicio}")  # "Elegir otro tipo"
    cliente.toca(f"{TF_TIPO}{esc.tipo}")
    assert cliente.texto.endswith("$15.000")


# ================================================================== AC-001-04 sin servicios activos
@pytest.mark.ac("AC-001-04")
@pytest.mark.parametrize("variante", ["ninguno", "solo_inactivos", "solo_de_otro_lavadero"])
def test_e2e_sin_servicios_activos_informa_y_ofrece_volver_al_menu(esc, cliente, variante):
    esc.sql("DELETE FROM tarifa WHERE lavadero_id = :l", l=esc.lav)
    if variante == "ninguno":
        esc.sql("DELETE FROM servicio WHERE lavadero_id = :l", l=esc.lav)
    elif variante == "solo_inactivos":
        esc.sql("UPDATE servicio SET activo = false WHERE lavadero_id = :l", l=esc.lav)
    else:
        esc.sql("DELETE FROM servicio WHERE lavadero_id = :l", l=esc.lav)
        servicio(esc, "De B", 30, lav=esc.otro_lavadero())
    cliente.toca(teclados.CB_TF_MENU)
    assert cliente.texto == "No hay servicios disponibles en este momento."
    assert cliente.etiquetas == ["Volver"] and cliente.botones == [teclados.CB_CANCELAR]
    cliente.toca(teclados.CB_CANCELAR)  # Volver = Cancelar: al menu del cliente
    assert cliente.texto == mensajes.MENU_PRINCIPAL
    assert teclados.CB_TF_MENU in cliente.botones


# ================================================================== AC-001-05 paginacion
@pytest.mark.ac("AC-001-05")
def test_e2e_mas_de_10_servicios_se_paginan_de_a_10_con_anterior_y_siguiente(esc, cliente):
    ids = [servicio(esc, f"S{i:02d}", 30, "d" * 1000) for i in range(1, 25)]  # + "Lavado completo" = 25
    esc.sql("UPDATE servicio SET nombre = 'S00' WHERE id = :s", s=esc.servicio)
    cliente.toca(teclados.CB_TF_MENU)
    assert len(botones_de_servicio(cliente)) == 10
    assert cliente.etiquetas[0] == "S00" and cliente.etiquetas[9] == "S09"
    assert f"{TF_LISTA}1" in cliente.botones and f"{TF_LISTA}-1" not in cliente.botones
    assert "◀️ Anterior" not in cliente.etiquetas and "Siguiente ▶️" in cliente.etiquetas
    assert "Página 1 de 3." in cliente.texto and len(cliente.texto) <= 4096
    cliente.toca(f"{TF_LISTA}1")
    assert cliente.etiquetas[0] == "S10" and "Página 2 de 3." in cliente.texto
    assert f"{TF_LISTA}0" in cliente.botones and f"{TF_LISTA}2" in cliente.botones
    cliente.toca(f"{TF_LISTA}2")
    assert len(botones_de_servicio(cliente)) == 5  # 25 = 10 + 10 + 5
    assert cliente.etiquetas[0] == "S20" and "Siguiente ▶️" not in cliente.etiquetas
    assert "Página 3 de 3." in cliente.texto
    # pedir una pagina fuera de rango muestra la ultima
    cliente.toca(f"{TF_LISTA}99")
    assert "Página 3 de 3." in cliente.texto
    assert len(ids) == 24


@pytest.mark.ac("AC-001-05")
def test_e2e_diez_servicios_con_descripcion_maxima_caben_en_un_mensaje(esc, cliente):
    for _ in range(9):
        servicio(esc, "N" * 120, 30, "d" * 1000)
    esc.sql("UPDATE servicio SET descripcion = :d WHERE id = :s", d="d" * 1000, s=esc.servicio)
    cliente.toca(teclados.CB_TF_MENU)
    assert len(botones_de_servicio(cliente)) == 10
    assert len(cliente.texto) <= 4096
    assert "…" in cliente.texto  # la descripcion de la lista se recorta (el detalle la muestra completa)


@pytest.mark.ac("AC-001-05")
def test_e2e_detalle_con_descripcion_maxima_y_8_tipos_de_nombre_largo_cabe_en_un_mensaje(esc, cliente):
    esc.sql("UPDATE servicio SET descripcion = :d WHERE id = :s", d="d" * 1000, s=esc.servicio)
    for i in range(7):  # 7 tipos nuevos + Auto = 8 (una pagina)
        t = tipo(esc, f"{i}" + "T" * 59)
        poner_tarifa(esc, esc.servicio, t, 123456)
    cliente.toca(teclados.CB_TF_MENU)
    cliente.toca(f"{TF_SERV}{esc.servicio}")
    assert "d" * 1000 in cliente.texto  # el detalle muestra la descripcion completa
    assert len(cliente.texto) <= 4096 and len(botones_de_tipo(cliente)) == 8


@pytest.mark.ac("AC-001-05")
def test_e2e_los_tipos_se_paginan_de_a_8(esc, cliente):
    for i in range(1, 11):  # 10 tipos nuevos + Auto = 11
        t = tipo(esc, f"T{i:02d}")
        poner_tarifa(esc, esc.servicio, t, 1000 * i)
    cliente.toca(teclados.CB_TF_MENU)
    cliente.toca(f"{TF_SERV}{esc.servicio}")
    assert len(botones_de_tipo(cliente)) == 8 and f"{TF_TPAG}1" in cliente.botones
    assert "Página 1 de 2." in cliente.texto
    cliente.toca(f"{TF_TPAG}1")
    assert len(botones_de_tipo(cliente)) == 3 and f"{TF_TPAG}0" in cliente.botones
    assert "Página 2 de 2." in cliente.texto and len(cliente.texto) <= 4096


# ================================================================== AC-001-06 inactivos no aparecen
@pytest.mark.ac("AC-001-06")
def test_e2e_servicios_y_tipos_inactivos_no_aparecen_en_las_listas(esc, cliente):
    viejo = servicio(esc, "Viejo", 30, "Inactivo", activo=False)
    bici = tipo(esc, "Bici", activo=False)
    poner_tarifa(esc, viejo, esc.tipo, 1000)
    poner_tarifa(esc, esc.servicio, bici, 2000)  # con tarifa, pero el tipo esta inactivo
    cliente.toca(teclados.CB_TF_MENU)
    assert "Viejo" not in cliente.texto and f"{TF_SERV}{viejo}" not in cliente.botones
    cliente.toca(f"{TF_SERV}{esc.servicio}")
    assert "Bici" not in cliente.texto and f"{TF_TIPO}{bici}" not in cliente.botones
    assert botones_de_tipo(cliente) == [f"{TF_TIPO}{esc.tipo}"]


@pytest.mark.ac("AC-001-06")
def test_e2e_un_servicio_reactivado_vuelve_a_aparecer(esc, cliente):
    sid = servicio(esc, "Temporal", 30, activo=False)
    cliente.toca(teclados.CB_TF_MENU)
    assert "Temporal" not in cliente.texto
    esc.sql("UPDATE servicio SET activo = true WHERE id = :s", s=sid)
    cliente.toca(teclados.CB_TF_MENU)
    assert "Temporal" in cliente.texto


# ================================================================== AC-001-07 sin tipos activos
@pytest.mark.ac("AC-001-07")
@pytest.mark.parametrize("variante", ["ninguno", "solo_inactivos"])
def test_e2e_sin_tipos_activos_informa_al_abrir_un_servicio(esc, cliente, variante):
    if variante == "ninguno":
        esc.sql("DELETE FROM tarifa WHERE lavadero_id = :l", l=esc.lav)
        esc.sql("DELETE FROM tipo_vehiculo WHERE lavadero_id = :l", l=esc.lav)
    else:
        esc.sql("UPDATE tipo_vehiculo SET activo = false WHERE lavadero_id = :l", l=esc.lav)
    cliente.toca(teclados.CB_TF_MENU)
    cliente.toca(f"{TF_SERV}{esc.servicio}")
    assert cliente.texto == "No hay tipos de vehículo disponibles en este momento."
    assert cliente.botones == [teclados.CB_TF_MENU, teclados.CB_CANCELAR]
    assert botones_de_tipo(cliente) == []
    cliente.toca(teclados.CB_TF_MENU)  # "Ver otros servicios"
    assert "Lavado completo" in cliente.texto


# ================================================================== AC-001-08 desactivado mientras navegaba
@pytest.mark.ac("AC-001-08")
def test_e2e_servicio_desactivado_tras_mostrarse_informa_y_vuelve_a_la_lista(esc, cliente):
    otro = servicio(esc, "Otro", 30, "Sigue activo")
    poner_tarifa(esc, otro, esc.tipo, 9000)
    cliente.toca(teclados.CB_TF_MENU)
    assert f"{TF_SERV}{esc.servicio}" in cliente.botones
    esc.sql("UPDATE servicio SET activo = false WHERE id = :s", s=esc.servicio)  # el admin lo desactiva
    cliente.toca(f"{TF_SERV}{esc.servicio}")
    assert cliente.textos[0] == "Ese servicio ya no está disponible."
    assert "Servicios del lavadero" in cliente.texto  # vuelve a la lista, sin error tecnico
    assert f"{TF_SERV}{esc.servicio}" not in cliente.botones and f"{TF_SERV}{otro}" in cliente.botones
    assert mensajes.SERVICIO_NO_DISPONIBLE not in cliente.textos


@pytest.mark.ac("AC-001-08")
def test_e2e_tipo_desactivado_tras_mostrarse_informa_y_vuelve_al_servicio(esc, cliente):
    moto = tipo(esc, "Moto")
    poner_tarifa(esc, esc.servicio, moto, 8000)
    cliente.toca(teclados.CB_TF_MENU)
    cliente.toca(f"{TF_SERV}{esc.servicio}")
    esc.sql("UPDATE tipo_vehiculo SET activo = false WHERE id = :t", t=moto)
    cliente.toca(f"{TF_TIPO}{moto}")
    assert cliente.textos[0] == "Ese tipo de vehículo ya no está disponible."
    assert cliente.texto.startswith("Servicio: Lavado completo")  # vuelve al servicio, sin el tipo
    assert f"{TF_TIPO}{moto}" not in cliente.botones and f"{TF_TIPO}{esc.tipo}" in cliente.botones


@pytest.mark.ac("AC-001-08")
def test_e2e_servicio_desactivado_mientras_se_ve_el_servicio_vuelve_a_la_lista_al_tocar_un_tipo(esc, cliente):
    cliente.toca(teclados.CB_TF_MENU)
    cliente.toca(f"{TF_SERV}{esc.servicio}")
    esc.sql("UPDATE servicio SET activo = false WHERE id = :s", s=esc.servicio)
    cliente.toca(f"{TF_TIPO}{esc.tipo}")
    assert cliente.textos[0] == "Ese servicio ya no está disponible."
    assert cliente.texto == "No hay servicios disponibles en este momento."


@pytest.mark.ac("AC-001-08")
def test_e2e_reservas_existentes_de_un_servicio_desactivado_no_se_tocan(esc, cliente):
    r = esc.confirmar(local(1, 10)).reserva
    esc.sql("UPDATE servicio SET activo = false WHERE id = :s", s=esc.servicio)
    cliente.toca(teclados.CB_TF_MENU)
    cliente.toca(f"{TF_SERV}{esc.servicio}")
    assert esc.escalar("SELECT estado FROM reserva WHERE id = :r", r=r.id) == "confirmada"  # DEC-016


# ================================================================== AC-001-09 tarifa editada en SPEC-011
@pytest.mark.ac("AC-001-09")
def test_e2e_tarifa_editada_por_el_administrador_se_ve_al_consultar_de_nuevo(esc, cliente):
    admin = esc.nuevo_usuario("administrador")
    cliente.toca(teclados.CB_TF_MENU)
    cliente.toca(f"{TF_SERV}{esc.servicio}")
    assert "Auto: $15.000" in cliente.texto
    cliente.toca(f"{TF_TIPO}{esc.tipo}")
    assert cliente.texto.endswith("$15.000")
    esc.catalogo.definir_tarifa(DefinirTarifaCmd(esc.servicio, esc.tipo, 18500), admin)  # SPEC-011 real
    assert int(esc.escalar("SELECT precio FROM tarifa WHERE servicio_id = :s AND tipo_vehiculo_id = :t",
                           s=esc.servicio, t=esc.tipo)) == 18500
    cliente.toca(f"{TF_TIPO}{esc.tipo}")  # la misma pantalla, consultada de nuevo
    assert cliente.texto.endswith("$18.500") and "$15.000" not in cliente.texto
    cliente.toca(f"{TF_SERV}{esc.servicio}")
    assert "Auto: $18.500" in cliente.texto


@pytest.mark.ac("AC-001-09")
def test_e2e_duracion_editada_se_ve_al_consultar_de_nuevo(esc, cliente):
    cliente.toca(teclados.CB_TF_MENU)
    cliente.toca(f"{TF_SERV}{esc.servicio}")
    assert "Duración: 45 min" in cliente.texto
    esc.sql("UPDATE servicio SET duracion_min = 90 WHERE id = :s", s=esc.servicio)
    cliente.toca(f"{TF_TIPO}{esc.tipo}")
    assert cliente.texto == "Lavado completo para Auto: 1 h 30 min, $15.000"


# ================================================================== AC-001-10 permisos por rol
@pytest.mark.ac("AC-001-10")
@pytest.mark.parametrize("rol", ["empleado", "administrador"])
def test_e2e_empleado_y_administrador_no_usan_la_consulta_ni_con_callbacks_conocidos(esc, rol):
    bot = bot_de(esc, esc.nuevo_usuario(rol))
    antes = foto_catalogo(esc)
    for cb in (teclados.CB_TF_MENU, f"{TF_LISTA}0", f"{TF_SERV}{esc.servicio}"):
        bot.toca(cb)
        assert bot.texto == errores.NO_AUTORIZADO, cb
        assert bot.botones == []
    # callback de tipo con el estado ya armado (forjado): tambien se deniega
    bot.data[TF_FLUJO] = {"sid": str(esc.servicio), "pag": 0}
    bot.toca(f"{TF_TIPO}{esc.tipo}")
    bot.toca(f"{TF_TPAG}0")
    assert bot.texto == errores.NO_AUTORIZADO
    assert "$" not in "".join(bot.textos)
    assert foto_catalogo(esc) == antes


@pytest.mark.ac("AC-001-10")
def test_e2e_los_menus_de_empleado_y_administrador_no_ofrecen_ver_servicios_y_tarifas(esc):
    for rol in ("empleado", "administrador"):
        bot = bot_de(esc, esc.nuevo_usuario(rol), data={})
        bot.toca(teclados.CB_CANCELAR)
        assert teclados.CB_TF_MENU not in bot.botones, rol
        assert "Ver servicios y tarifas" not in bot.etiquetas, rol
    for rol in (Rol.EMPLEADO, Rol.ADMINISTRADOR):
        assert teclados.CB_TF_MENU not in [b.callback_data for f in teclados.menu_por_rol(rol).inline_keyboard for b in f]


@pytest.mark.ac("AC-001-10")
def test_e2e_sin_perfil_en_el_lavadero_se_pide_el_enlace_de_inicio(esc):
    lav_b = esc.otro_lavadero()
    de_b = esc.nuevo_usuario("cliente", lav_b)  # tiene perfil solo en B
    bot = bot_de(esc, de_b, data={comun.LAVADERO_ACTIVO: str(esc.lav)})  # su sesion apunta a A
    bot.toca(teclados.CB_TF_MENU)
    assert bot.texto == errores.SIN_PERFIL and "enlace" in bot.texto.lower()
    bot.toca(f"{TF_SERV}{esc.servicio}")
    assert bot.texto == errores.SIN_PERFIL
    desconocido = Bot(esc, 9_000_000_000 + uuid4().int % 1_000_000, data={})  # nunca se registro
    desconocido.toca(teclados.CB_TF_MENU)
    assert "enlace" in desconocido.texto.lower() and "$" not in desconocido.texto


@pytest.mark.ac("AC-001-10")
def test_e2e_cliente_con_membresia_desactivada_no_consulta(esc):
    esc.sql("UPDATE membresia SET activo = false WHERE usuario_id = :u AND lavadero_id = :l",
            u=esc.cliente.usuario_id, l=esc.lav)
    bot = bot_de(esc, esc.cliente)
    bot.toca(teclados.CB_TF_MENU)
    assert bot.texto == errores.DESACTIVADO
    assert "$" not in bot.texto


# ================================================================== AC-001-11 aislamiento por lavadero
@pytest.mark.ac("AC-001-11")
def test_e2e_servicio_de_otro_lavadero_responde_no_encontrado_igual_que_un_id_inexistente(esc, cliente):
    lav_b = esc.otro_lavadero()
    sid_b = servicio(esc, "Secreto de B", 30, "No debe verse", lav=lav_b)
    tipo_b = tipo(esc, "Tipo de B", lav=lav_b)
    poner_tarifa(esc, sid_b, tipo_b, 99000, lav=lav_b)
    cliente.toca(teclados.CB_TF_MENU)
    cliente.toca(f"{TF_SERV}{sid_b}")
    ajeno = list(cliente.textos)
    assert ajeno[0] == errores.NO_ENCONTRADO
    assert "Secreto de B" not in "".join(ajeno) and "99" not in "".join(ajeno)
    assert "Servicios del lavadero" in ajeno[-1]  # vuelve a la lista propia
    cliente.toca(f"{TF_SERV}{uuid4()}")  # id inexistente: la MISMA respuesta (no revela existencia)
    assert list(cliente.textos) == ajeno


@pytest.mark.ac("AC-001-11")
def test_e2e_tipo_de_otro_lavadero_o_par_mixto_responde_no_encontrado_sin_precio(esc, cliente):
    lav_b = esc.otro_lavadero()
    sid_b = servicio(esc, "Srv de B", 30, lav=lav_b)
    tipo_b = tipo(esc, "Tipo de B", lav=lav_b)
    poner_tarifa(esc, sid_b, tipo_b, 99000, lav=lav_b)
    cliente.toca(teclados.CB_TF_MENU)
    cliente.toca(f"{TF_SERV}{esc.servicio}")
    cliente.toca(f"{TF_TIPO}{tipo_b}")  # servicio de A con tipo de B
    assert cliente.textos[0] == errores.NO_ENCONTRADO
    assert "Tipo de B" not in "".join(cliente.textos) and "99" not in "".join(cliente.textos)
    # par totalmente de B con el flujo forjado
    cliente.data[TF_FLUJO] = {"sid": str(sid_b), "pag": 0}
    cliente.toca(f"{TF_TIPO}{tipo_b}")
    assert cliente.textos[0] == errores.NO_ENCONTRADO
    assert "$" not in "".join(cliente.textos)


@pytest.mark.ac("AC-001-11")
def test_e2e_el_catalogo_solo_lista_datos_del_lavadero_del_cliente_aunque_b_tenga_mas(esc, cliente):
    lav_b = esc.otro_lavadero()
    for i in range(15):
        servicio(esc, f"B{i:02d}", 30, lav=lav_b)
    tipo(esc, "Tipo exclusivo de B", lav=lav_b)
    cliente.toca(teclados.CB_TF_MENU)
    assert cliente.etiquetas[:-1] == ["Lavado completo"]
    assert "Página" not in cliente.texto  # 1 servicio propio: no hay mas paginas
    cliente.toca(f"{TF_SERV}{esc.servicio}")
    assert "Tipo exclusivo" not in cliente.texto
    # el cliente de B ve lo de B y nada de A
    cli_b = bot_de(esc, esc.nuevo_usuario("cliente", lav_b))
    cli_b.toca(teclados.CB_TF_MENU)
    assert "Lavado completo" not in cli_b.texto and "Página 1 de 2." in cli_b.texto


# ================================================================== AC-001-12 sin UUID y callback_data <= 64
@pytest.mark.ac("AC-001-12")
def test_e2e_callbacks_de_servicio_y_tipo_miden_41_bytes_y_ninguna_pantalla_muestra_uuid(esc, cliente):
    camion = tipo(esc, "Camión")
    cliente.toca(teclados.CB_TF_MENU)
    cliente.toca(f"{TF_SERV}{esc.servicio}")
    cliente.toca(f"{TF_TIPO}{camion}")  # sin tarifa
    cliente.toca(f"{TF_TIPO}{esc.tipo}")
    cliente.toca(f"{TF_SERV}{uuid4()}")  # no encontrado
    assert f"{TF_SERV}{esc.servicio}" in cliente.vistos and f"{TF_TIPO}{esc.tipo}" in cliente.vistos
    assert len(f"{TF_SERV}{esc.servicio}".encode()) == 41 and len(f"{TF_TIPO}{esc.tipo}".encode()) == 41
    assert max(len(c.encode()) for c in cliente.vistos) <= 64
    assert cliente.enviados == 5  # el arnes reviso cada mensaje de las 5 interacciones (UUID, 4096, mojibake)


# ================================================================== AC-001-13 error del backend con Reintentar
@pytest.mark.ac("AC-001-13")
def test_e2e_error_al_cargar_la_lista_da_mensaje_claro_y_reintentar_repite_la_consulta(esc):
    lectura = LecturaInestable(esc.catalogo.lectura)
    lectura.falla.add("servicios_activos")
    bot = bot_de(esc, esc.cliente, catalogo=replace(esc.catalogo, lectura=lectura))
    bot.toca(teclados.CB_TF_MENU)
    assert bot.texto == mensajes.SERVICIO_NO_DISPONIBLE
    assert "TRAZA" not in bot.texto and "Traceback" not in bot.texto
    assert bot.botones == [teclados.CB_TF_MENU, teclados.CB_CANCELAR] and bot.etiquetas[0] == "Reintentar"
    lectura.falla.clear()  # el backend se recupera
    bot.toca(teclados.CB_TF_MENU)  # Reintentar
    assert "Lavado completo" in bot.texto and f"{TF_SERV}{esc.servicio}" in bot.botones


@pytest.mark.ac("AC-001-13")
def test_e2e_error_al_abrir_un_servicio_ofrece_reintentar_con_el_mismo_callback(esc):
    lectura = LecturaInestable(esc.catalogo.lectura)
    bot = bot_de(esc, esc.cliente, catalogo=replace(esc.catalogo, lectura=lectura))
    bot.toca(teclados.CB_TF_MENU)
    lectura.falla.add("tipos_activos")
    bot.toca(f"{TF_SERV}{esc.servicio}")
    assert bot.texto == mensajes.SERVICIO_NO_DISPONIBLE and "TRAZA" not in bot.texto
    assert bot.botones[0] == f"{TF_SERV}{esc.servicio}" and bot.etiquetas[0] == "Reintentar"
    lectura.falla.clear()
    bot.toca(bot.botones[0])
    assert bot.texto.startswith("Servicio: Lavado completo")


@pytest.mark.ac("AC-001-13")
def test_e2e_error_al_consultar_el_par_ofrece_reintentar_y_no_muestra_precio(esc):
    lectura = LecturaInestable(esc.catalogo.lectura)
    bot = bot_de(esc, esc.cliente, catalogo=replace(esc.catalogo, lectura=lectura))
    bot.toca(teclados.CB_TF_MENU)
    bot.toca(f"{TF_SERV}{esc.servicio}")
    lectura.falla.add("par")
    bot.toca(f"{TF_TIPO}{esc.tipo}")
    assert bot.texto == mensajes.SERVICIO_NO_DISPONIBLE and "$" not in bot.texto
    assert bot.botones[0] == f"{TF_TIPO}{esc.tipo}"
    lectura.falla.clear()
    bot.toca(bot.botones[0])
    assert bot.texto == "Lavado completo para Auto: 45 min, $15.000"


@pytest.mark.ac("AC-001-13")
def test_e2e_error_en_paginas_reintenta_la_misma_pagina(esc):
    for i in range(12):
        servicio(esc, f"P{i:02d}", 30)
    lectura = LecturaInestable(esc.catalogo.lectura)
    bot = bot_de(esc, esc.cliente, catalogo=replace(esc.catalogo, lectura=lectura))
    bot.toca(teclados.CB_TF_MENU)
    lectura.falla.add("servicios_activos")
    bot.toca(f"{TF_LISTA}1")
    assert bot.botones[0] == f"{TF_LISTA}1" and bot.etiquetas[0] == "Reintentar"
    lectura.falla.clear()
    bot.toca(bot.botones[0])
    assert "Página 2 de 2." in bot.texto


# ================================================================== AC-001-14 Cancelar sube un nivel
@pytest.mark.ac("AC-001-14")
def test_e2e_cancelar_sube_un_nivel_resultado_tipos_lista_menu_sin_cambiar_datos(esc, cliente):
    antes = foto_catalogo(esc)
    cliente.toca(teclados.CB_TF_MENU)
    cliente.toca(f"{TF_SERV}{esc.servicio}")
    cliente.toca(f"{TF_TIPO}{esc.tipo}")
    assert cliente.texto.startswith("Lavado completo para Auto")
    cliente.toca(teclados.CB_CANCELAR)  # resultado -> tipos del servicio
    assert cliente.texto.startswith("Servicio: Lavado completo")
    cliente.toca(teclados.CB_CANCELAR)  # tipos -> lista de servicios
    assert cliente.texto.startswith("Servicios del lavadero")
    cliente.toca(teclados.CB_CANCELAR)  # lista -> menu del cliente
    assert cliente.texto == mensajes.MENU_PRINCIPAL and teclados.CB_TF_MENU in cliente.botones
    assert foto_catalogo(esc) == antes


@pytest.mark.ac("AC-001-14")
def test_e2e_cancelar_desde_el_servicio_vuelve_a_la_misma_pagina_de_la_lista(esc, cliente):
    for i in range(14):
        servicio(esc, f"Z{i:02d}", 30)
    cliente.toca(teclados.CB_TF_MENU)
    cliente.toca(f"{TF_LISTA}1")
    sid = botones_de_servicio(cliente)[0].removeprefix(TF_SERV)
    cliente.toca(f"{TF_SERV}{sid}")
    cliente.toca(teclados.CB_CANCELAR)
    assert "Página 2 de 2." in cliente.texto and cliente.etiquetas[0].startswith("Z")


@pytest.mark.ac("AC-001-14")
def test_e2e_cancelar_desde_sin_tipos_vuelve_a_la_lista_de_servicios(esc, cliente):
    esc.sql("UPDATE tipo_vehiculo SET activo = false WHERE lavadero_id = :l", l=esc.lav)
    cliente.toca(teclados.CB_TF_MENU)
    cliente.toca(f"{TF_SERV}{esc.servicio}")
    assert cliente.texto == mensajes.TF_SIN_TIPOS
    cliente.toca(teclados.CB_CANCELAR)
    assert cliente.texto.startswith("Servicios del lavadero")


@pytest.mark.ac("AC-001-14")
def test_e2e_cancelar_desde_tipo_no_disponible_sube_al_servicio_y_luego_a_la_lista(esc, cliente):
    camion = tipo(esc, "Camión")
    cliente.toca(teclados.CB_TF_MENU)
    cliente.toca(f"{TF_SERV}{esc.servicio}")
    cliente.toca(f"{TF_TIPO}{camion}")
    assert "no está disponible" in cliente.texto
    cliente.toca(teclados.CB_CANCELAR)
    assert cliente.texto.startswith("Servicio: Lavado completo")
    cliente.toca(teclados.CB_CANCELAR)
    assert cliente.texto.startswith("Servicios del lavadero")


@pytest.mark.ac("AC-001-14")
def test_e2e_cancelar_sin_estado_en_memoria_muestra_el_menu_principal_del_rol(esc):
    bot = bot_de(esc, esc.cliente, data={})  # bot reiniciado
    bot.toca(teclados.CB_CANCELAR)
    assert bot.texto == mensajes.MENU_PRINCIPAL
    assert bot.botones[:3] == [teclados.CB_RV_MENU, teclados.CB_MR_MENU, teclados.CB_TF_MENU]
    adm = bot_de(esc, esc.nuevo_usuario("administrador"), data={})
    adm.toca(teclados.CB_CANCELAR)
    assert teclados.CB_TF_MENU not in adm.botones and teclados.CB_HP_MENU in adm.botones  # rol real, no asumido


@pytest.mark.ac("AC-001-14")
def test_e2e_estado_perdido_en_el_resultado_pide_abrir_de_nuevo_la_consulta(esc, cliente):
    cliente.toca(teclados.CB_TF_MENU)
    cliente.toca(f"{TF_SERV}{esc.servicio}")
    cliente.data.pop(TF_FLUJO)  # el bot reinicio entre pantallas
    cliente.toca(f"{TF_TIPO}{esc.tipo}")
    assert cliente.textos[0] == mensajes.TF_SESION_PERDIDA
    assert cliente.texto == mensajes.MENU_PRINCIPAL  # y vuelve al menu del rol
    cliente.data.pop(TF_FLUJO, None)
    cliente.toca(f"{TF_TPAG}1")
    assert cliente.textos[0] == mensajes.TF_SESION_PERDIDA


@pytest.mark.ac("AC-001-14")
def test_e2e_cancelar_con_el_estado_de_navegacion_de_otro_rol_no_muestra_la_consulta(esc):
    # un empleado con el estado de navegacion de la consulta (forjado): el backend lo deniega al redibujar
    emp = bot_de(esc, esc.nuevo_usuario("empleado"))
    emp.data["nav_cancelar"] = {"actual": f"tf:rs|0|{esc.servicio}", "aborta": False}
    emp.toca(teclados.CB_CANCELAR)
    assert emp.texto == errores.NO_AUTORIZADO
    assert "$" not in "".join(emp.textos) and "Lavado completo" not in "".join(emp.textos)
