"""E2E SPEC-003: ConversationHandler real de Reservar turno (Update falso) + casos de uso reales + PostgreSQL real.
Cada prueba verifica el estado persistido en la base, no solo el mensaje. Reloj falso: lunes 2030-03-04 08:00 Bogota;
horario 08:00-18:00 todos los dias, 1 puesto, servicio de 60 min (2 franjas), tarifa 50 000.

Comprobaciones transversales en `Bot._enviar` (aplican a TODAS las pruebas): ningun texto ni boton enviado contiene un
UUID (ids solo en callback_data), todo callback_data cabe en 64 bytes, ningun mensaje supera 4096 caracteres y no hay
mojibake. El despacho imita a python-telegram-bot (entry points sin estado; estados y fallbacks con estado; handler
global de Cancelar al final).
"""
from __future__ import annotations

import asyncio
import re
import threading
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID

import pytest
from sqlalchemy import text
from telegram.ext import ConversationHandler

from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.handlers import comun
from src.interfaces.telegram.handlers.navegacion import crear_handlers_navegacion
from src.interfaces.telegram.handlers.reservas import FLUJO, OBS, PASO, crear_handlers_reservas
from tests.helpers_telegram import TextoVisible, normalizar_texto, visibles
from tests.spec003_helpers import AHORA, Escenario, crear_escenario, local

END = ConversationHandler.END
_UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
_MOJIBAKE = re.compile("[ÃâÂ€�]")


class Bot:
    """Un usuario de Telegram contra los handlers reales de reservas."""

    def __init__(self, esc: Escenario, tid: int, data: dict | None = None) -> None:
        (self.conv,) = crear_handlers_reservas(esc.identidad, esc.catalogo, esc.configuracion, esc.reservas, esc.reloj)
        self.globales = crear_handlers_navegacion(esc.identidad)
        self.tid = tid
        self.data: dict = data if data is not None else {comun.LAVADERO_ACTIVO: str(esc.lav)}
        self.estado: int | None = None
        self.msg = None

    @staticmethod
    def _atiende(h, data, texto) -> bool:
        if data is not None:
            return hasattr(h, "pattern") and h.pattern is not None and h.pattern.match(data) is not None
        if texto is not None and texto.startswith("/"):
            return type(h).__name__ == "CommandHandler" and texto[1:] in h.commands
        return texto is not None and type(h).__name__ == "MessageHandler"

    def _handler(self, data, texto):
        grupos = [self.conv.entry_points] if self.estado is None else [self.conv.states[self.estado], self.conv.fallbacks]
        for g in (*grupos, self.globales):
            for h in g:
                if self._atiende(h, data, texto):
                    return h
        return None

    def hay_handler(self, data=None, texto=None) -> bool:
        return self._handler(data, texto) is not None

    def _enviar(self, data=None, texto=None) -> int | None:
        h = self._handler(data, texto)
        assert h is not None, f"sin handler para {data!r}/{texto!r} en estado {self.estado}"
        msg = SimpleNamespace(text=texto, reply_text=AsyncMock())
        query = SimpleNamespace(answer=AsyncMock(), data=data)
        upd = SimpleNamespace(effective_user=SimpleNamespace(id=self.tid), effective_message=msg,
                              callback_query=query if data else None)
        self.msg = msg
        res = asyncio.run(h.callback(upd, SimpleNamespace(args=[], user_data=self.data)))
        if h not in self.globales:
            self.estado = None if res == END else res
        for c in msg.reply_text.call_args_list:  # transversales
            assert not _UUID.search(c.args[0]), f"UUID en texto al usuario: {c.args[0]!r}"
            assert len(c.args[0]) <= 4096
            assert not _MOJIBAKE.search(c.args[0]), f"mojibake en texto: {c.args[0]!r}"
            mk = c.kwargs.get("reply_markup")
            for fila in (mk.inline_keyboard if mk else []):
                for b in fila:
                    assert not _UUID.search(b.text), f"UUID en boton: {b.text!r}"
                    assert not _MOJIBAKE.search(b.text), f"mojibake en boton: {b.text!r}"
                    assert len(b.callback_data.encode()) <= 64, b.callback_data
        return res

    def toca(self, data: str):
        return self._enviar(data=data)

    def escribe(self, texto: str):
        return self._enviar(texto=texto)

    @property
    def texto(self) -> str:
        return TextoVisible(self.msg.reply_text.call_args.args[0])

    @property
    def textos(self) -> list[str]:
        return visibles(c.args[0] for c in self.msg.reply_text.call_args_list)

    def _mk(self):
        return self.msg.reply_text.call_args.kwargs.get("reply_markup")

    @property
    def botones(self) -> list[str]:
        mk = self._mk()
        return [b.callback_data for fila in mk.inline_keyboard for b in fila] if mk else []

    @property
    def etiquetas(self) -> list[str]:
        mk = self._mk()
        return visibles(b.text for fila in mk.inline_keyboard for b in fila) if mk else []


# ------------------------------------------------------------------ fixtures y ayudas
@pytest.fixture
def esc(engine):
    e = crear_escenario(engine, puestos=1)
    yield e
    e.limpiar()


def tg_de(esc: Escenario, ctx) -> int:
    return int(esc.escalar("SELECT telegram_id FROM usuario WHERE id = :u", u=ctx.usuario_id))


def bot_cliente(esc: Escenario, ctx=None) -> Bot:
    return Bot(esc, tg_de(esc, ctx or esc.cliente))


def hhmm(dt) -> str:
    return f"{dt:%H%M}"


def reservas_filas(esc: Escenario, lav: UUID | None = None) -> list:
    with esc.engine.connect() as cx:
        return cx.execute(text(
            "SELECT estado, precio, duracion_minutos, inicio, fin, franjas, observaciones, servicio_id, tipo_vehiculo_id,"
            " cliente_membresia_id, clave_idempotencia FROM reserva WHERE lavadero_id = :l ORDER BY id"),
            {"l": lav or esc.lav}).all()


def a_resumen(bot: Bot, esc: Escenario, fecha, hora: str, obs: str | None = None, servicio=None, tipo=None) -> None:
    """Menu -> tipo -> servicio -> fecha -> hora -> observaciones (omitir o texto) -> resumen."""
    assert bot.toca(teclados.CB_RV_MENU) == PASO
    assert f"{teclados.CB_RV_TIPO}{tipo or esc.tipo}" in bot.botones
    assert bot.toca(f"{teclados.CB_RV_TIPO}{tipo or esc.tipo}") == PASO
    assert f"{teclados.CB_RV_SERV}{servicio or esc.servicio}" in bot.botones
    assert bot.toca(f"{teclados.CB_RV_SERV}{servicio or esc.servicio}") == PASO
    assert bot.toca(f"{teclados.CB_RV_FECHA}{fecha.isoformat()}") == PASO
    assert bot.toca(f"{teclados.CB_RV_HORA}{hora}") == OBS
    if obs is None:
        assert bot.toca(teclados.CB_RV_OMITIR) == PASO
    else:
        assert bot.escribe(obs) == PASO
    assert bot.texto.startswith("Revisa tu reserva"), bot.texto


def boton_confirmar(bot: Bot) -> str:
    (b,) = [x for x in bot.botones if x.startswith(teclados.CB_RV_OK)]
    return b


def fecha_n(dias: int):
    return local(dias, 0).date()  # fecha local de Bogota a `dias` del reloj base


def horas_ofrecidas(bot: Bot) -> list[str]:
    """Recorre las paginas de horas (pantalla actual = primera pagina) y devuelve los HHMM ofrecidos."""
    out = [b.removeprefix(teclados.CB_RV_HORA) for b in bot.botones if b.startswith(teclados.CB_RV_HORA)]
    pag = 1
    while f"{teclados.CB_RV_HORA_PAG}{pag}" in bot.botones:
        bot.toca(f"{teclados.CB_RV_HORA_PAG}{pag}")
        out += [b.removeprefix(teclados.CB_RV_HORA) for b in bot.botones if b.startswith(teclados.CB_RV_HORA)]
        pag += 1
    return out


def fechas_ofrecidas(bot: Bot) -> list[str]:
    out = [b.removeprefix(teclados.CB_RV_FECHA) for b in bot.botones if b.startswith(teclados.CB_RV_FECHA)
           and not b.startswith(teclados.CB_RV_FECHA_PAG)]
    pag = 1
    while f"{teclados.CB_RV_FECHA_PAG}{pag}" in bot.botones:
        bot.toca(f"{teclados.CB_RV_FECHA_PAG}{pag}")
        out += [b.removeprefix(teclados.CB_RV_FECHA) for b in bot.botones if b.startswith(teclados.CB_RV_FECHA)
                and not b.startswith(teclados.CB_RV_FECHA_PAG)]
        pag += 1
    return out


def a_fechas(bot: Bot, esc: Escenario) -> None:
    bot.toca(teclados.CB_RV_MENU)
    bot.toca(f"{teclados.CB_RV_TIPO}{esc.tipo}")
    bot.toca(f"{teclados.CB_RV_SERV}{esc.servicio}")


# ================================================================== AC-003-01 flujo completo
@pytest.mark.ac("AC-003-01")
def test_e2e_flujo_completo_confirma_y_persiste_confirmada_con_historial(esc):
    bot = bot_cliente(esc)
    fecha = fecha_n(1)
    ini = local(1, 10, 30)
    a_resumen(bot, esc, fecha, "1030", obs="Lavar tapetes")
    assert reservas_filas(esc) == []  # el resumen no crea nada
    assert bot.toca(boton_confirmar(bot)) == PASO
    assert bot.texto.startswith("Reserva confirmada")
    assert "ya estaba registrada" not in bot.texto
    (r,) = reservas_filas(esc)
    assert r.estado == "confirmada"
    assert (r.inicio, r.fin) == (ini, ini + timedelta(hours=1))
    assert r.franjas == 2 and r.duracion_minutos == 60 and r.precio == 50000
    assert r.observaciones == "Lavar tapetes"
    assert r.servicio_id == esc.servicio and r.tipo_vehiculo_id == esc.tipo
    mem = esc.escalar("SELECT id FROM membresia WHERE usuario_id=:u AND lavadero_id=:l",
                      u=esc.cliente.usuario_id, l=esc.lav)
    assert r.cliente_membresia_id == mem  # a nombre del propio cliente
    assert esc.escalar("SELECT count(*) FROM historial_estado WHERE lavadero_id=:l", l=esc.lav) == 1
    assert esc.escalar("SELECT count(*) FROM recordatorio WHERE lavadero_id=:l", l=esc.lav) == 0  # DEC-040
    assert teclados.CB_RV_FIN in bot.botones
    # volver al menu limpia el flujo
    assert bot.toca(teclados.CB_RV_FIN) == END
    assert FLUJO not in bot.data
    assert bot.texto == mensajes.MENU_PRINCIPAL


# ================================================================== AC-003-02 doble toque
@pytest.mark.ac("AC-003-02")
def test_e2e_doble_toque_en_confirmar_deja_una_sola_reserva_y_avisa_ya_registrada(esc):
    bot = bot_cliente(esc)
    a_resumen(bot, esc, fecha_n(1), "1100")
    cb = boton_confirmar(bot)
    bot.toca(cb)
    assert bot.texto.startswith("Reserva confirmada")
    (primera,) = reservas_filas(esc)
    bot.toca(cb)  # segundo toque con el mismo token
    assert bot.texto.startswith("Tu reserva ya estaba registrada")
    assert "Hora: 11:00" in bot.texto
    bot.toca(cb)  # tercero
    assert bot.texto.startswith("Tu reserva ya estaba registrada")
    assert reservas_filas(esc) == [primera]  # misma fila, sin duplicado
    assert esc.escalar("SELECT count(*) FROM historial_estado WHERE lavadero_id=:l", l=esc.lav) == 1


@pytest.mark.ac("AC-003-02")
def test_e2e_doble_toque_simultaneo_en_confirmar_crea_una_sola_reserva(esc):
    bots = [bot_cliente(esc), bot_cliente(esc)]  # mismo cliente, dos dispositivos con el mismo token no existen:
    a_resumen(bots[0], esc, fecha_n(1), "1130")  # se reusa el user_data del primero para el reenvio simultaneo
    bots[1] = Bot(esc, bots[0].tid, data=bots[0].data)
    bots[1].estado = bots[0].estado
    cb = boton_confirmar(bots[0])
    barrera = threading.Barrier(2)
    errores_hilo: list[BaseException] = []

    def tocar(b: Bot) -> None:
        try:
            barrera.wait()
            b.toca(cb)
        except BaseException as exc:  # noqa: BLE001
            errores_hilo.append(exc)

    hilos = [threading.Thread(target=tocar, args=(b,)) for b in bots]
    [h.start() for h in hilos]
    [h.join() for h in hilos]
    assert not errores_hilo, errores_hilo
    assert len(reservas_filas(esc)) == 1
    titulos = sorted((b.texto.split("\n")[0] for b in bots), key=normalizar_texto)
    assert titulos == ["Reserva confirmada", "Tu reserva ya estaba registrada"]


# ================================================================== AC-003-03 cupo ocupado antes de confirmar
@pytest.mark.ac("AC-003-03")
def test_e2e_cupo_ocupado_antes_de_confirmar_avisa_y_ofrece_alternativas_elegibles(esc):
    bot = bot_cliente(esc)
    fecha = fecha_n(1)
    a_resumen(bot, esc, fecha, "1200")
    cb = boton_confirmar(bot)
    esc.reservar_directo(local(1, 12, 0), franjas=2)  # otro cliente se queda 12:00-13:00
    assert bot.toca(cb) == PASO
    assert bot.texto == mensajes.RV_SIN_CUPO_ALTERNATIVAS
    assert len(reservas_filas(esc)) == 1  # solo la del otro cliente
    alts = [b for b in bot.botones if b.startswith(teclados.CB_RV_ALT)]
    etiquetas = [e for e in bot.etiquetas if re.fullmatch(r"\d\d:\d\d", e)]
    # P03-28: las 5 mas cercanas del mismo dia, cronologicas, sin pisar 12:00-13:00
    assert etiquetas == ["10:00", "10:30", "11:00", "13:00", "13:30"]
    assert len(alts) == 5
    assert teclados.CB_RV_OTRA in bot.botones and teclados.CB_CANCELAR in bot.botones
    # elegir una alternativa lleva al resumen y se puede confirmar
    assert bot.toca(f"{teclados.CB_RV_ALT}2") == PASO  # 11:00
    assert "Hora: 11:00" in bot.texto and bot.texto.startswith("Revisa tu reserva")
    bot.toca(boton_confirmar(bot))
    assert bot.texto.startswith("Reserva confirmada")
    propias = [r for r in reservas_filas(esc) if r.inicio == local(1, 11, 0)]
    assert len(propias) == 1 and propias[0].estado == "confirmada"
    assert len(reservas_filas(esc)) == 2


@pytest.mark.ac("AC-003-03")
def test_e2e_sin_cupo_en_todo_el_dia_dice_que_no_quedan_horas(esc):
    bot = bot_cliente(esc)
    a_resumen(bot, esc, fecha_n(1), "1200")
    cb = boton_confirmar(bot)
    for h in range(8, 18):  # el otro cliente llena todo el dia (1 puesto)
        esc.reservar_directo(local(1, h, 0), franjas=2)
    bot.toca(cb)
    assert bot.texto == mensajes.RV_SIN_CUPO_SIN_ALTERNATIVAS
    assert not [b for b in bot.botones if b.startswith(teclados.CB_RV_ALT)]
    assert teclados.CB_RV_OTRA in bot.botones
    assert len(reservas_filas(esc)) == 10  # ninguna es del cliente


@pytest.mark.ac("AC-003-03")
def test_e2e_horas_ofrecidas_excluyen_las_que_pisan_una_reserva_existente(esc):
    esc.reservar_directo(local(1, 12, 0), franjas=2)
    bot = bot_cliente(esc)
    a_fechas(bot, esc)
    bot.toca(f"{teclados.CB_RV_FECHA}{fecha_n(1).isoformat()}")
    horas = horas_ofrecidas(bot)
    assert "1130" not in horas and "1200" not in horas and "1230" not in horas  # pisan 12:00-13:00
    assert "1100" in horas and "1300" in horas


# ================================================================== AC-003-04 ventana de anticipacion
@pytest.mark.ac("AC-003-04")
def test_e2e_fechas_ofrecidas_van_de_hoy_a_exactamente_30_dias(esc):
    bot = bot_cliente(esc)
    a_fechas(bot, esc)
    fechas = fechas_ofrecidas(bot)
    assert fechas[0] == fecha_n(0).isoformat()  # hoy: aun hay inicios >= ahora + 2 h
    assert fechas[-1] == fecha_n(30).isoformat()  # +30 dias inclusive
    assert fecha_n(31).isoformat() not in fechas
    assert len(fechas) == 31


@pytest.mark.ac("AC-003-04")
def test_e2e_primera_hora_del_dia_es_exactamente_ahora_mas_2h_inclusiva(esc):
    bot = bot_cliente(esc)
    a_fechas(bot, esc)
    bot.toca(f"{teclados.CB_RV_FECHA}{fecha_n(0).isoformat()}")
    horas = horas_ofrecidas(bot)
    assert horas[0] == "1000"  # 08:00 + 2 h exactas: permitido
    assert "0930" not in horas and "0900" not in horas
    # con 1 minuto mas de reloj, 10:00 deja de poder elegirse
    esc.reloj.fijar(AHORA + timedelta(minutes=1))
    bot2 = bot_cliente(esc)
    a_fechas(bot2, esc)
    bot2.toca(f"{teclados.CB_RV_FECHA}{fecha_n(0).isoformat()}")
    assert horas_ofrecidas(bot2)[0] == "1030"


@pytest.mark.ac("AC-003-04")
def test_e2e_confirmar_con_la_ventana_vencida_rechaza_y_no_crea(esc):
    bot = bot_cliente(esc)
    a_resumen(bot, esc, fecha_n(0), "1000")  # exactamente 2 h: el resumen se acepta
    esc.reloj.fijar(AHORA + timedelta(minutes=1))  # ahora faltan 1 h 59 min
    assert bot.toca(boton_confirmar(bot)) == PASO
    assert mensajes.RV_FUERA_DE_VENTANA in bot.textos
    assert reservas_filas(esc) == []
    assert f"{teclados.CB_RV_FECHA}{fecha_n(1).isoformat()}" in bot.botones  # vuelve a elegir fecha


@pytest.mark.ac("AC-003-04")
def test_e2e_inicio_pasado_el_maximo_de_30_dias_se_rechaza_al_confirmar(esc):
    bot = bot_cliente(esc)
    a_resumen(bot, esc, fecha_n(30), "0800")  # exactamente ahora + 30 dias: dentro (inclusivo)
    esc.reloj.fijar(AHORA - timedelta(minutes=1))  # ahora el inicio queda a 30 dias y 1 minuto
    bot.toca(boton_confirmar(bot))
    assert mensajes.RV_FUERA_DE_VENTANA in bot.textos
    assert reservas_filas(esc) == []


@pytest.mark.ac("AC-003-04")
def test_e2e_fecha_forzada_fuera_de_ventana_se_rechaza_y_no_ofrece_horas(esc):
    bot = bot_cliente(esc)
    a_fechas(bot, esc)
    bot.toca(f"{teclados.CB_RV_FECHA}{fecha_n(31).isoformat()}")  # boton que nunca se ofrecio
    assert mensajes.rv_sin_franjas(fecha_n(31)) in bot.textos  # ninguna hora ofrecida; vuelve a las fechas
    assert not [b for b in bot.botones if b.startswith(teclados.CB_RV_HORA)]
    assert f"{teclados.CB_RV_FECHA}{fecha_n(1).isoformat()}" in bot.botones
    # forzar ademas la hora de ese dia en el resumen tambien se rechaza
    bot.toca(f"{teclados.CB_RV_HORA}1000")
    bot.toca(teclados.CB_RV_OMITIR)
    assert mensajes.RV_FUERA_DE_VENTANA in bot.textos
    assert reservas_filas(esc) == []


# ================================================================== AC-003-05 y 007: par sin tarifa / inactivo
@pytest.mark.ac("AC-003-05")
def test_e2e_par_sin_tarifa_no_se_ofrece_y_forzarlo_no_crea(esc):
    srv2 = esc.nuevo_servicio(duracion=30)  # sin tarifa para esc.tipo
    tipo2 = esc.nuevo_tipo()
    esc.tarifa(srv2, tipo2, 20000)  # srv2 solo tiene tarifa para tipo2
    bot = bot_cliente(esc)
    bot.toca(teclados.CB_RV_MENU)
    bot.toca(f"{teclados.CB_RV_TIPO}{esc.tipo}")
    assert f"{teclados.CB_RV_SERV}{esc.servicio}" in bot.botones
    assert f"{teclados.CB_RV_SERV}{srv2}" not in bot.botones  # BR-24: no se ofrece
    # forzar el boton del par sin tarifa: se rechaza y se vuelve a ofrecer lo vigente
    bot.toca(f"{teclados.CB_RV_SERV}{srv2}")
    assert bot.textos[0] == mensajes.RV_SERVICIO_INACTIVO
    assert f"{teclados.CB_RV_SERV}{srv2}" not in bot.botones
    assert reservas_filas(esc) == []
    # el otro tipo si ofrece el servicio 2 y no el servicio 1
    bot.toca(teclados.CB_RV_MENU)
    bot.toca(f"{teclados.CB_RV_TIPO}{tipo2}")
    assert f"{teclados.CB_RV_SERV}{srv2}" in bot.botones
    assert f"{teclados.CB_RV_SERV}{esc.servicio}" not in bot.botones


@pytest.mark.ac("AC-003-05")
def test_e2e_tarifa_eliminada_entre_el_resumen_y_confirmar_rechaza_sin_crear(esc):
    bot = bot_cliente(esc)
    a_resumen(bot, esc, fecha_n(1), "0900")
    esc.sql("DELETE FROM tarifa WHERE servicio_id=:s AND tipo_vehiculo_id=:t", s=esc.servicio, t=esc.tipo)
    bot.toca(boton_confirmar(bot))
    assert errores._RESERVAS["sin_tarifa"] in bot.textos
    assert reservas_filas(esc) == []


@pytest.mark.ac("AC-003-07")
def test_e2e_servicio_o_tipo_inactivo_no_se_ofrece_y_las_reservas_existentes_no_cambian(esc):
    esc.reservar_directo(local(2, 9, 0), franjas=2)
    antes = reservas_filas(esc)
    srv_off = esc.nuevo_servicio(activo=False)
    esc.tarifa(srv_off, esc.tipo, 10000)
    tipo_off = esc.nuevo_tipo(activo=False)
    esc.tarifa(esc.servicio, tipo_off, 10000)
    bot = bot_cliente(esc)
    bot.toca(teclados.CB_RV_MENU)
    assert f"{teclados.CB_RV_TIPO}{tipo_off}" not in bot.botones
    assert f"{teclados.CB_RV_TIPO}{esc.tipo}" in bot.botones
    bot.toca(f"{teclados.CB_RV_TIPO}{tipo_off}")  # forzado
    assert bot.textos[0] == mensajes.RV_TIPO_INACTIVO
    bot.toca(f"{teclados.CB_RV_TIPO}{esc.tipo}")
    assert f"{teclados.CB_RV_SERV}{srv_off}" not in bot.botones
    bot.toca(f"{teclados.CB_RV_SERV}{srv_off}")  # forzado
    assert bot.textos[0] == mensajes.RV_SERVICIO_INACTIVO
    assert reservas_filas(esc) == antes


@pytest.mark.ac("AC-003-07")
def test_e2e_servicio_desactivado_entre_resumen_y_confirmar_rechaza_y_conserva_las_existentes(esc):
    esc.reservar_directo(local(2, 9, 0), franjas=2)
    antes = reservas_filas(esc)
    bot = bot_cliente(esc)
    a_resumen(bot, esc, fecha_n(1), "1400")
    esc.sql("UPDATE servicio SET activo=false WHERE id=:s", s=esc.servicio)
    bot.toca(boton_confirmar(bot))
    assert mensajes.RV_SERVICIO_INACTIVO in bot.textos
    assert reservas_filas(esc) == antes  # ni la nueva ni cambios en la existente
    assert esc.escalar("SELECT estado FROM reserva WHERE lavadero_id=:l", l=esc.lav) == "confirmada"


@pytest.mark.ac("AC-003-07")
def test_e2e_tipo_desactivado_entre_resumen_y_confirmar_rechaza(esc):
    bot = bot_cliente(esc)
    a_resumen(bot, esc, fecha_n(1), "1400")
    esc.sql("UPDATE tipo_vehiculo SET activo=false WHERE id=:t", t=esc.tipo)
    bot.toca(boton_confirmar(bot))
    assert mensajes.RV_TIPO_INACTIVO in bot.textos
    assert reservas_filas(esc) == []


# ================================================================== AC-003-06 ultimo cupo
@pytest.mark.ac("AC-003-06")
def test_e2e_dos_clientes_por_el_ultimo_cupo_solo_uno_queda_confirmado(esc):
    ctxs = [esc.nuevo_usuario() for _ in range(2)]
    bots = [bot_cliente(esc, c) for c in ctxs]
    for b in bots:
        a_resumen(b, esc, fecha_n(1), "1500")
    cbs = [boton_confirmar(b) for b in bots]
    barrera = threading.Barrier(2)
    fallos: list[BaseException] = []

    def tocar(b: Bot, cb: str) -> None:
        try:
            barrera.wait()
            b.toca(cb)
        except BaseException as exc:  # noqa: BLE001
            fallos.append(exc)

    hilos = [threading.Thread(target=tocar, args=(b, cb)) for b, cb in zip(bots, cbs, strict=True)]
    [h.start() for h in hilos]
    [h.join() for h in hilos]
    assert not fallos, fallos
    filas = reservas_filas(esc)
    assert len(filas) == 1 and filas[0].estado == "confirmada"
    confirmadas = [b for b in bots if b.texto.startswith("Reserva confirmada")]
    perdedoras = [b for b in bots if b.texto == mensajes.RV_SIN_CUPO_ALTERNATIVAS]
    assert len(confirmadas) == 1 and len(perdedoras) == 1
    # la perdedora recibe alternativas que no pisan 15:00-16:00
    et = [e for e in perdedoras[0].etiquetas if re.fullmatch(r"\d\d:\d\d", e)]
    assert et and not {"14:30", "15:00", "15:30"} & set(et)


@pytest.mark.ac("AC-003-06")
def test_e2e_seis_clientes_por_el_ultimo_cupo_una_sola_reserva_y_cinco_rechazos(esc):
    ctxs = [esc.nuevo_usuario() for _ in range(6)]
    bots = [bot_cliente(esc, c) for c in ctxs]
    for b in bots:
        a_resumen(b, esc, fecha_n(2), "1000")
    cbs = [boton_confirmar(b) for b in bots]
    barrera = threading.Barrier(6)
    fallos: list[BaseException] = []

    def tocar(b: Bot, cb: str) -> None:
        try:
            barrera.wait()
            b.toca(cb)
        except BaseException as exc:  # noqa: BLE001
            fallos.append(exc)

    hilos = [threading.Thread(target=tocar, args=(b, cb)) for b, cb in zip(bots, cbs, strict=True)]
    [h.start() for h in hilos]
    [h.join() for h in hilos]
    assert not fallos, fallos
    assert len(reservas_filas(esc)) == 1
    assert sum(b.texto.startswith("Reserva confirmada") for b in bots) == 1
    assert sum(b.texto == mensajes.RV_SIN_CUPO_ALTERNATIVAS for b in bots) == 5


@pytest.mark.ac("AC-003-06")
def test_e2e_con_dos_puestos_el_tercer_cliente_es_rechazado(engine):
    esc2 = crear_escenario(engine, puestos=2)
    try:
        ctxs = [esc2.nuevo_usuario() for _ in range(3)]
        bots = [bot_cliente(esc2, c) for c in ctxs]
        for b in bots:
            a_resumen(b, esc2, fecha_n(1), "1000")
        for b in bots:
            b.toca(boton_confirmar(b))
        assert [b.texto.split("\n")[0] for b in bots].count("Reserva confirmada") == 2
        assert bots[2].texto == mensajes.RV_SIN_CUPO_ALTERNATIVAS
        assert len(reservas_filas(esc2)) == 2
    finally:
        esc2.limpiar()


# ================================================================== AC-003-08 cierre, pasado, alineacion
@pytest.mark.ac("AC-003-08")
def test_e2e_ultima_hora_ofrecida_termina_exactamente_al_cierre(esc):
    bot = bot_cliente(esc)
    a_fechas(bot, esc)
    bot.toca(f"{teclados.CB_RV_FECHA}{fecha_n(1).isoformat()}")
    horas = horas_ofrecidas(bot)
    assert horas[0] == "0800" and horas[-1] == "1700"  # 17:00 + 60 min = 18:00 (cierre)
    assert "1730" not in horas  # terminaria 18:30
    assert len(horas) == 19


@pytest.mark.ac("AC-003-08")
@pytest.mark.parametrize("hora,mensaje", [
    ("1730", mensajes.RV_FUERA_DE_HORARIO),  # cruza el cierre: 17:30-18:30
    ("1015", mensajes.RV_NO_ALINEADO),  # no alineado a 30 min
    ("1745", mensajes.RV_NO_ALINEADO),
])
def test_e2e_hora_forzada_cierre_o_no_alineada_se_rechaza_y_no_crea(esc, hora, mensaje):
    bot = bot_cliente(esc)
    a_fechas(bot, esc)
    bot.toca(f"{teclados.CB_RV_FECHA}{fecha_n(1).isoformat()}")
    assert bot.toca(f"{teclados.CB_RV_HORA}{hora}") == OBS
    bot.toca(teclados.CB_RV_OMITIR)
    assert mensaje in bot.textos
    assert reservas_filas(esc) == []
    assert f"{teclados.CB_RV_HORA}0800" in bot.botones  # vuelve a las horas


@pytest.mark.ac("AC-003-08")
def test_e2e_hora_en_el_pasado_se_rechaza_y_no_crea(esc):
    bot = bot_cliente(esc)
    a_fechas(bot, esc)
    bot.toca(f"{teclados.CB_RV_FECHA}{fecha_n(0).isoformat()}")
    assert bot.toca(f"{teclados.CB_RV_HORA}0700") == OBS  # 07:00 ya paso (ahora 08:00)
    bot.toca(teclados.CB_RV_OMITIR)
    assert mensajes.RV_EN_EL_PASADO in bot.textos
    assert reservas_filas(esc) == []
    assert f"{teclados.CB_RV_FECHA}{fecha_n(1).isoformat()}" in bot.botones  # vuelve a la fecha


@pytest.mark.ac("AC-003-08")
def test_e2e_reserva_que_termina_exactamente_al_cierre_se_confirma(esc):
    bot = bot_cliente(esc)
    a_resumen(bot, esc, fecha_n(1), "1700")
    bot.toca(boton_confirmar(bot))
    assert bot.texto.startswith("Reserva confirmada")
    (r,) = reservas_filas(esc)
    assert r.fin == local(1, 18, 0)


# ================================================================== AC-003-09 resumen, token y Cancelar
@pytest.mark.ac("AC-003-09")
def test_e2e_resumen_muestra_los_datos_y_sin_confirmar_no_se_crea_nada(esc):
    esc.sql("UPDATE tipo_vehiculo SET nombre='Camioneta' WHERE id=:t", t=esc.tipo)
    esc.sql("UPDATE servicio SET nombre='Lavado completo' WHERE id=:s", s=esc.servicio)
    bot = bot_cliente(esc)
    a_resumen(bot, esc, fecha_n(1), "1030", obs="Sin cera")
    for dato in ("Camioneta", "Lavado completo", "10:30", "$50.000", "60 min", "Sin cera"):
        assert dato in bot.texto or dato.replace("$50.000", "50") in bot.texto, (dato, bot.texto)
    assert re.search(r"50[.,]?000", bot.texto)
    assert fecha_n(1).strftime("%d/%m/%Y") in bot.texto
    assert re.fullmatch(r"rv:ok:[0-9a-f]{32}", boton_confirmar(bot))
    assert teclados.CB_CANCELAR in bot.botones
    assert reservas_filas(esc) == []
    assert esc.escalar("SELECT count(*) FROM historial_estado WHERE lavadero_id=:l", l=esc.lav) == 0


@pytest.mark.ac("AC-003-09")
def test_e2e_cancelar_sube_un_nivel_en_cada_paso_y_nunca_crea(esc):
    bot = bot_cliente(esc)
    a_resumen(bot, esc, fecha_n(1), "1030")
    # resumen -> observaciones
    assert bot.toca(teclados.CB_CANCELAR) == OBS
    assert bot.texto == mensajes.RV_OBSERVACIONES
    assert teclados.CB_RV_OMITIR in bot.botones
    # observaciones -> horas
    assert bot.toca(teclados.CB_CANCELAR) == PASO
    assert f"{teclados.CB_RV_HORA}1030" in bot.botones
    # horas -> fechas
    assert bot.toca(teclados.CB_CANCELAR) == PASO
    assert f"{teclados.CB_RV_FECHA}{fecha_n(1).isoformat()}" in bot.botones
    # fechas -> servicios
    assert bot.toca(teclados.CB_CANCELAR) == PASO
    assert f"{teclados.CB_RV_SERV}{esc.servicio}" in bot.botones
    # servicios -> tipos
    assert bot.toca(teclados.CB_CANCELAR) == PASO
    assert f"{teclados.CB_RV_TIPO}{esc.tipo}" in bot.botones
    # tipos -> menu del cliente, con aviso de que no se creo reserva
    assert bot.toca(teclados.CB_CANCELAR) == END
    assert mensajes.RV_CANCELADO in bot.textos
    assert bot.texto == mensajes.MENU_PRINCIPAL
    assert reservas_filas(esc) == []


@pytest.mark.ac("AC-003-09")
def test_e2e_comando_cancelar_en_el_resumen_tambien_sube_un_nivel(esc):
    bot = bot_cliente(esc)
    a_resumen(bot, esc, fecha_n(1), "1030")
    assert bot.escribe("/cancelar") == OBS
    assert bot.texto == mensajes.RV_OBSERVACIONES
    assert reservas_filas(esc) == []


@pytest.mark.ac("AC-003-09")
def test_e2e_cancelar_y_luego_confirmar_con_el_token_viejo_no_reserva_nada_inesperado(esc):
    """Tras Cancelar el resumen ya no esta vigente: confirmar con el token anterior se trata como sesion vencida."""
    bot = bot_cliente(esc)
    a_resumen(bot, esc, fecha_n(1), "1030")
    cb = boton_confirmar(bot)
    bot.toca(teclados.CB_CANCELAR)  # sube a observaciones: el resumen se descarta
    bot.toca(cb)
    assert mensajes.RV_SESION_EXPIRADA in bot.textos
    assert reservas_filas(esc) == []


# ================================================================== AC-003-10 otro lavadero
@pytest.mark.ac("AC-003-10")
def test_e2e_servicio_o_tipo_de_otro_lavadero_no_se_ofrece_no_se_filtra_y_no_crea(esc):
    lav_b = esc.otro_lavadero()
    srv_b = esc.nuevo_servicio(lav=lav_b)
    tipo_b = esc.nuevo_tipo(lav=lav_b)
    esc.tarifa(srv_b, tipo_b, 99999, lav=lav_b)
    esc.sql("UPDATE tipo_vehiculo SET nombre='TIPO-SECRETO-B' WHERE id=:t", t=tipo_b)
    esc.sql("UPDATE servicio SET nombre='SERVICIO-SECRETO-B' WHERE id=:s", s=srv_b)
    bot = bot_cliente(esc)
    bot.toca(teclados.CB_RV_MENU)
    assert f"{teclados.CB_RV_TIPO}{tipo_b}" not in bot.botones
    assert "TIPO-SECRETO-B" not in " ".join(bot.etiquetas) + bot.texto
    bot.toca(f"{teclados.CB_RV_TIPO}{tipo_b}")  # forzado
    assert bot.textos[0] == mensajes.RV_TIPO_INACTIVO
    assert "SECRETO" not in " ".join(bot.textos)
    bot.toca(f"{teclados.CB_RV_TIPO}{esc.tipo}")
    bot.toca(f"{teclados.CB_RV_SERV}{srv_b}")  # servicio de B con tipo de A
    assert bot.textos[0] == mensajes.RV_SERVICIO_INACTIVO
    assert "SECRETO" not in " ".join(bot.textos)
    assert reservas_filas(esc) == [] and reservas_filas(esc, lav_b) == []


@pytest.mark.ac("AC-003-10")
def test_e2e_ids_ajenos_en_el_resumen_responden_no_encontrado_y_no_crean(esc):
    lav_b = esc.otro_lavadero()
    srv_b = esc.nuevo_servicio(lav=lav_b)
    tipo_b = esc.nuevo_tipo(lav=lav_b)
    esc.tarifa(srv_b, tipo_b, 99999, lav=lav_b)
    for sid, tid in ((srv_b, esc.tipo), (esc.servicio, tipo_b), (srv_b, tipo_b)):
        bot = bot_cliente(esc)
        a_resumen(bot, esc, fecha_n(1), "1030")
        bot.data[FLUJO]["resumen"]["sid"] = str(sid)  # estado manipulado (id de otro lavadero)
        bot.data[FLUJO]["resumen"]["tid"] = str(tid)
        bot.toca(boton_confirmar(bot))
        assert errores.NO_ENCONTRADO in bot.textos
        assert reservas_filas(esc) == [] and reservas_filas(esc, lav_b) == []
        assert f"{teclados.CB_RV_TIPO}{esc.tipo}" in bot.botones  # vuelve a empezar


@pytest.mark.ac("AC-003-10")
def test_e2e_cliente_de_a_no_ve_ni_afecta_el_cupo_de_b(esc):
    lav_b = esc.otro_lavadero()
    cliente_b = esc.nuevo_usuario(lav=lav_b)
    esc.reservar_directo(local(1, 10, 0), franjas=2)  # A ocupado a las 10
    srv_b, tipo_b = esc.nuevo_servicio(lav=lav_b), esc.nuevo_tipo(lav=lav_b)
    esc.tarifa(srv_b, tipo_b, 1000, lav=lav_b)
    bot = bot_cliente(esc, cliente_b)  # su lavadero activo es B
    bot.data[comun.LAVADERO_ACTIVO] = str(lav_b)
    a_resumen(bot, esc, fecha_n(1), "1000", servicio=srv_b, tipo=tipo_b)
    bot.toca(boton_confirmar(bot))
    assert bot.texto.startswith("Reserva confirmada")  # la reserva de A no ocupa cupo en B
    assert len(reservas_filas(esc, lav_b)) == 1 and len(reservas_filas(esc)) == 1


# ================================================================== AC-003-11 snapshot
@pytest.mark.ac("AC-003-11")
def test_e2e_la_reserva_conserva_precio_y_duracion_aunque_cambien_despues(esc):
    bot = bot_cliente(esc)
    a_resumen(bot, esc, fecha_n(1), "1000")
    cb = boton_confirmar(bot)
    bot.toca(cb)
    (r,) = reservas_filas(esc)
    assert (r.precio, r.duracion_minutos, r.franjas) == (50000, 60, 2)
    esc.tarifa(esc.servicio, esc.tipo, 80000)
    esc.sql("UPDATE servicio SET duracion_min=90 WHERE id=:s", s=esc.servicio)
    (r2,) = reservas_filas(esc)
    assert (r2.precio, r2.duracion_minutos, r2.franjas, r2.fin) == (50000, 60, 2, r.fin)
    # al repetir el toque, el mensaje muestra lo guardado, no lo vigente
    bot.toca(cb)
    assert bot.texto.startswith("Tu reserva ya estaba registrada")
    assert "60 min" in bot.texto and "90 min" not in bot.texto
    assert re.search(r"50[.,]?000", bot.texto) and not re.search(r"80[.,]?000", bot.texto)
    # una reserva nueva si usa los valores vigentes: 90 min = 3 franjas, 80 000
    bot2 = bot_cliente(esc)
    a_resumen(bot2, esc, fecha_n(1), "1400")
    assert "90 min" in bot2.texto and re.search(r"80[.,]?000", bot2.texto)
    bot2.toca(boton_confirmar(bot2))
    nueva = [x for x in reservas_filas(esc) if x.inicio == local(1, 14, 0)][0]
    assert (nueva.precio, nueva.duracion_minutos, nueva.franjas) == (80000, 90, 3)
    assert nueva.fin == local(1, 15, 30)


# ================================================================== AC-003-12 observaciones y rol
@pytest.mark.ac("AC-003-12")
def test_e2e_observaciones_de_301_caracteres_se_rechazan_y_se_repregunta(esc):
    bot = bot_cliente(esc)
    a_fechas(bot, esc)
    bot.toca(f"{teclados.CB_RV_FECHA}{fecha_n(1).isoformat()}")
    assert bot.toca(f"{teclados.CB_RV_HORA}1000") == OBS
    assert bot.escribe("x" * 301) == OBS  # sigue esperando texto
    assert mensajes.RV_OBSERVACIONES_LARGA in bot.texto
    assert reservas_filas(esc) == []
    assert bot.escribe("y" * 300) == PASO  # 300 exactos: se acepta
    assert bot.texto.startswith("Revisa tu reserva") and "y" * 300 in bot.texto
    bot.toca(boton_confirmar(bot))
    (r,) = reservas_filas(esc)
    assert r.observaciones == "y" * 300


@pytest.mark.ac("AC-003-12")
def test_e2e_observaciones_largas_forzadas_en_el_estado_se_rechazan_en_el_servidor(esc):
    bot = bot_cliente(esc)
    a_resumen(bot, esc, fecha_n(1), "1000")
    bot.data[FLUJO]["resumen"]["obs"] = "z" * 301  # el borde ya no lo impide: lo rechaza el caso de uso
    bot.toca(boton_confirmar(bot))
    assert mensajes.RV_OBSERVACIONES_LARGA in bot.texto
    assert reservas_filas(esc) == []


@pytest.mark.ac("AC-003-12")
@pytest.mark.parametrize("rol", ["empleado", "administrador"])
def test_e2e_empleado_y_administrador_no_pueden_reservar(esc, rol):
    ctx = esc.nuevo_usuario(rol)
    bot = bot_cliente(esc, ctx)
    bot.toca(teclados.CB_RV_MENU)
    assert bot.texto == errores.NO_AUTORIZADO
    assert not [b for b in bot.botones if b.startswith(teclados.CB_RV_TIPO)]
    # tampoco por un boton forzado a mitad de flujo
    bot.toca(f"{teclados.CB_RV_TIPO}{esc.tipo}")
    bot.toca(f"{teclados.CB_RV_SERV}{esc.servicio}")
    assert not any(t.startswith("Revisa tu reserva") for t in bot.textos)
    assert reservas_filas(esc) == []


@pytest.mark.ac("AC-003-12")
def test_e2e_rol_cambiado_a_mitad_del_flujo_no_permite_confirmar(esc):
    ctx = esc.nuevo_usuario("cliente")
    bot = bot_cliente(esc, ctx)
    a_resumen(bot, esc, fecha_n(1), "1000")
    esc.sql("UPDATE membresia SET rol='empleado' WHERE usuario_id=:u AND lavadero_id=:l", u=ctx.usuario_id, l=esc.lav)
    bot.toca(boton_confirmar(bot))
    assert errores.NO_AUTORIZADO in bot.textos
    assert reservas_filas(esc) == []


# ================================================================== estado perdido y transversales
@pytest.mark.ac("AC-003-09")
def test_e2e_estado_perdido_en_el_resumen_avisa_y_no_crea(esc):
    bot = bot_cliente(esc)
    a_resumen(bot, esc, fecha_n(1), "1000")
    cb = boton_confirmar(bot)
    reiniciado = Bot(esc, bot.tid, data={})  # el bot se reinicio: sin user_data ni conversacion
    assert reiniciado.hay_handler(data=cb)  # el boton viejo llega a un entry point
    assert reiniciado.toca(cb) == END
    assert mensajes.RV_SESION_EXPIRADA in reiniciado.textos
    assert reiniciado.texto == mensajes.MENU_PRINCIPAL
    assert reservas_filas(esc) == []
    # texto suelto sin conversacion: no lo atiende ningun handler de reservas
    assert not reiniciado.hay_handler(texto="mi observacion")
    # Cancelar sin conversacion: menu principal
    reiniciado.toca(teclados.CB_CANCELAR)
    assert reiniciado.texto == mensajes.MENU_PRINCIPAL


@pytest.mark.ac("AC-003-09")
def test_e2e_botones_viejos_de_pasos_intermedios_con_estado_perdido_avisan(esc):
    reiniciado = Bot(esc, tg_de(esc, esc.cliente), data={})
    for cb in (f"{teclados.CB_RV_TIPO}{esc.tipo}", f"{teclados.CB_RV_SERV}{esc.servicio}",
               f"{teclados.CB_RV_FECHA}{fecha_n(1).isoformat()}", f"{teclados.CB_RV_HORA}1000",
               teclados.CB_RV_OMITIR, f"{teclados.CB_RV_ALT}0"):
        reiniciado.estado = None
        reiniciado.data = {}
        reiniciado.toca(cb)
        assert mensajes.RV_SESION_EXPIRADA in reiniciado.textos, cb
    assert reservas_filas(esc) == []


@pytest.mark.ac("AC-003-01")
def test_e2e_callback_data_menor_o_igual_a_64_bytes_y_sin_uuid_en_texto_visible(esc):
    """Recorre todo el flujo con nombres largos; el arnes valida cada mensaje enviado (UUID, 64 bytes, mojibake)."""
    esc.sql("UPDATE tipo_vehiculo SET nombre=:n WHERE id=:t", n="T" * 120, t=esc.tipo)
    esc.sql("UPDATE servicio SET nombre=:n WHERE id=:s", n="S" * 120, s=esc.servicio)
    bot = bot_cliente(esc)
    a_resumen(bot, esc, fecha_n(1), "1000", obs="o" * 300)
    assert len(boton_confirmar(bot).encode()) == len("rv:ok:") + 32  # token hex de 32
    bot.toca(boton_confirmar(bot))
    assert bot.texto.startswith("Reserva confirmada")
    assert len(bot.texto) <= 4096
