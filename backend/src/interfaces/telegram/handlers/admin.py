"""Menu de administrador: Configuracion (SPEC-009). Solo DTOs <-> mensajes; las reglas viven en el backend.

Todo paso verifica rol y lavadero en el caso de uso (ver_configuracion al entrar y cada guardado).
`configurar_horario` REEMPLAZA la semana completa: se relee la configuracion vigente, se cambia solo el dia
elegido y se envia la semana entera.
"""
from __future__ import annotations

import logging
import re
from datetime import time
from typing import Any
from uuid import UUID

from telegram import Update
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from src.interfaces.telegram import mensajes, teclados
from src.interfaces.telegram.errores import mensaje_de_error
from src.interfaces.telegram.handlers import navegacion
from src.interfaces.telegram.handlers.comun import ejecutar
from src.modules.configuracion.application import (
    ActualizarDatosCmd,
    ConfiguracionApi,
    ConfiguracionDto,
    ConfigurarHorarioCmd,
    ConfigurarReglasCmd,
    DiaHorarioDto,
    TramoDto,
)
from src.modules.identidad_acceso.application import IdentidadApi, IniciarBotCmd
from src.shared.contexto import Contexto
from src.shared.errores import ErrorDominio

log = logging.getLogger(__name__)
Ctx = ContextTypes.DEFAULT_TYPE

LAVADERO_ACTIVO = "lavadero_activo"  # lo guarda /start con enlace explicito
FLUJO = "cfg_flujo"

(MENU, NOMBRE, ZONA, CONF_DATOS, DIA, TRAMOS, CONF_HORARIO, REGLA, VALOR, CONF_REGLAS) = range(10)

_TRAMO = re.compile(r"^\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*$")
_ENTERO = re.compile(r"^\d{1,6}$")


def parsear_tramos(texto: str) -> list[tuple[time, time]] | None:
    """Solo el formato HH:MM-HH:MM[, ...]; None si no se entiende. Orden y solapes: backend."""
    tramos: list[tuple[time, time]] = []
    for parte in texto.split(","):
        m = _TRAMO.match(parte)
        if m is None:
            return None
        h1, m1, h2, m2 = (int(g) for g in m.groups())
        try:
            tramos.append((time(h1, m1), time(h2, m2)))
        except ValueError:
            return None
    return tramos


def _hhmm(t: time | None) -> str:
    return t.strftime("%H:%M") if t is not None else "--:--"


def _semana(cfg: ConfiguracionDto) -> dict[int, list[tuple[str, str]]]:
    return {
        d.dia_semana: [(_hhmm(t.apertura), _hhmm(t.cierre)) for t in d.tramos]
        for d in cfg.horario.dias
    }


def _valores_reglas(cfg: ConfiguracionDto) -> dict[str, int]:
    r = cfg.reglas
    return {
        "min_anticipacion_horas": r.min_anticipacion_horas,
        "max_anticipacion_dias": r.max_anticipacion_dias,
        "limite_cambio_horas": r.limite_cambio_horas,
        "aviso_1_horas": r.aviso_1_horas,
        "aviso_2_horas": r.aviso_2_horas,
    }


def _texto_config(cfg: ConfiguracionDto) -> str:
    return (
        f"{mensajes.datos_texto(cfg.nombre, cfg.zona_horaria)}\n\n"
        f"Horario:\n{mensajes.semana_texto(_semana(cfg))}\n\n"
        f"Reglas:\n{mensajes.reglas_texto(_valores_reglas(cfg))}"
    )


def semana_con_dia(
    cfg: ConfiguracionDto, dia: int, tramos: list[tuple[time, time]]
) -> tuple[DiaHorarioDto, ...]:
    """Semana completa vigente con solo `dia` reemplazado (nunca un unico dia)."""
    dias = [d for d in cfg.horario.dias if d.dia_semana != dia]
    if tramos:
        dias.append(DiaHorarioDto(dia, tuple(TramoDto(a, c) for a, c in tramos)))
    return tuple(sorted(dias, key=lambda d: d.dia_semana))


def crear_handlers_admin(identidad: IdentidadApi, config: ConfiguracionApi) -> list[Any]:
    async def responder(update: Update, texto: str, teclado: Any = None) -> None:
        if update.effective_message is not None:
            await update.effective_message.reply_text(texto, reply_markup=teclado)

    async def ack(update: Update) -> None:
        if update.callback_query is not None:
            await update.callback_query.answer()

    def flujo(context: Ctx) -> dict[str, Any]:
        return context.user_data.setdefault(FLUJO, {})  # type: ignore[union-attr]

    def terminar(context: Ctx) -> int:
        context.user_data.pop(FLUJO, None)  # type: ignore[union-attr]
        return ConversationHandler.END

    async def contexto(update: Update, context: Ctx) -> Contexto:
        user = update.effective_user
        assert user is not None
        guardado = context.user_data.get(LAVADERO_ACTIVO)  # type: ignore[union-attr]
        if guardado:
            lavadero_id = UUID(str(guardado))
        else:  # sin enlace en esta sesion: P15-07 (una sola membresia activa)
            res = await ejecutar(identidad.iniciar_bot, IniciarBotCmd(user.id, None))
            lavadero_id = res.lavadero_id
        return await ejecutar(identidad.resolver_contexto, user.id, lavadero_id)

    async def leer(update: Update, context: Ctx) -> ConfiguracionDto:
        """Lee la configuracion vigente; el caso de uso exige rol administrador del lavadero."""
        ctx = await contexto(update, context)
        return await ejecutar(config.ver_configuracion, ctx)

    async def falla(update: Update, context: Ctx, exc: Exception) -> int:
        """Error que cierra el flujo."""
        await responder(update, mensaje_de_error(exc))
        return terminar(context)

    # ------------------------------------------------------------------ menu y vista
    async def menu(update: Update, context: Ctx) -> int:
        await ack(update)
        try:
            await leer(update, context)
        except Exception as exc:
            return await falla(update, context, exc)
        context.user_data[FLUJO] = {}  # type: ignore[index]
        navegacion.pantalla(context, "cfg:menu")
        await responder(update, mensajes.CFG_MENU, teclados.menu_configuracion())
        return MENU

    async def ver(update: Update, context: Ctx) -> int:
        await ack(update)
        try:
            cfg = await leer(update, context)
        except Exception as exc:
            return await falla(update, context, exc)
        navegacion.pantalla(context, "cfg:menu")
        await responder(update, _texto_config(cfg), teclados.menu_configuracion())
        return MENU

    async def cancelar(update: Update, context: Ctx) -> int:
        await ack(update)
        await navegacion.cancelar(update, context)  # un nivel arriba (P11-11)
        return terminar(context)

    async def volver_a(update: Update, context: Ctx, destino: str) -> None:
        """Dibuja de nuevo el menu de configuracion (destino de Cancelar)."""
        try:
            await leer(update, context)
        except Exception as exc:
            await responder(update, mensaje_de_error(exc))
            return
        context.user_data[FLUJO] = {}  # type: ignore[index]
        navegacion.pantalla(context, "cfg:menu")
        await responder(update, mensajes.CFG_MENU, teclados.menu_configuracion())

    navegacion.registrar_principal(identidad)
    navegacion.registrar(("cfg",), volver_a)

    async def vencido(update: Update, context: Ctx) -> int:
        await responder(update, mensajes.CFG_SESION_PERDIDA)
        return terminar(context)

    # ------------------------------------------------------------------ datos
    async def datos_inicio(update: Update, context: Ctx) -> int:
        await ack(update)
        try:
            cfg = await leer(update, context)
        except Exception as exc:
            return await falla(update, context, exc)
        context.user_data[FLUJO] = {"nombre": cfg.nombre, "zona": cfg.zona_horaria}  # type: ignore[index]
        navegacion.iniciar_flujo(context, mensajes.CFG_CANCELADO, "cfg:menu")
        await responder(
            update, f"Nombre actual: {cfg.nombre}\n{mensajes.CFG_PEDIR_NOMBRE}", teclados.dejar_igual()
        )
        return NOMBRE

    async def pedir_zona(update: Update, context: Ctx) -> int:
        await responder(
            update,
            f"Zona horaria actual: {flujo(context).get('zona', '')}\n{mensajes.CFG_PEDIR_ZONA}",
            teclados.dejar_igual(),
        )
        return ZONA

    async def confirmar_datos(update: Update, context: Ctx) -> int:
        f = flujo(context)
        await responder(
            update,
            f"Vas a guardar:\n{mensajes.datos_texto(f['nombre'], f['zona'])}",
            teclados.guardar_o_cancelar(),
        )
        return CONF_DATOS

    async def nombre_texto(update: Update, context: Ctx) -> int:
        flujo(context)["nombre"] = (update.effective_message.text or "").strip()  # type: ignore[union-attr]
        return await pedir_zona(update, context)

    async def nombre_igual(update: Update, context: Ctx) -> int:
        await ack(update)
        return await pedir_zona(update, context)

    async def zona_texto(update: Update, context: Ctx) -> int:
        flujo(context)["zona"] = (update.effective_message.text or "").strip()  # type: ignore[union-attr]
        return await confirmar_datos(update, context)

    async def zona_igual(update: Update, context: Ctx) -> int:
        await ack(update)
        return await confirmar_datos(update, context)

    async def guardar_datos(update: Update, context: Ctx) -> int:
        await ack(update)
        f = flujo(context)
        if "nombre" not in f:
            return await vencido(update, context)
        try:
            ctx = await contexto(update, context)
            res = await ejecutar(config.actualizar_datos, ActualizarDatosCmd(f["nombre"], f["zona"]), ctx)
        except ErrorDominio as exc:
            if exc.codigo == "error_guardado":  # reintentable: sigue en la confirmacion
                await responder(update, mensaje_de_error(exc), teclados.guardar_o_cancelar())
                return CONF_DATOS
            if exc.codigo == "datos_lavadero_invalidos":  # se vuelve a pedir
                await responder(update, f"{mensaje_de_error(exc)}\n{mensajes.CFG_PEDIR_NOMBRE}",
                                teclados.dejar_igual())
                return NOMBRE
            return await falla(update, context, exc)
        except Exception as exc:
            return await falla(update, context, exc)
        await responder(
            update,
            f"{mensajes.CFG_GUARDADO_DATOS}\n{mensajes.datos_texto(res.nombre, res.zona_horaria)}",
            teclados.menu_configuracion(),
        )
        context.user_data[FLUJO] = {}  # type: ignore[index]
        navegacion.pantalla(context, "cfg:menu")
        return MENU

    # ------------------------------------------------------------------ horario
    async def horario_inicio(update: Update, context: Ctx) -> int:
        await ack(update)
        try:
            cfg = await leer(update, context)
        except Exception as exc:
            return await falla(update, context, exc)
        context.user_data[FLUJO] = {}  # type: ignore[index]
        # Desde "Horarios y puestos" (SPEC-012) Cancelar vuelve a ese menu; desde Configuracion, a este.
        origen = navegacion.origen_o(context, ("hp:",), "cfg:menu")
        aviso = mensajes.HORARIO_CANCELADO if origen.startswith("hp:") else mensajes.CFG_CANCELADO
        navegacion.iniciar_flujo(context, aviso, origen)
        await responder(
            update,
            f"Horario actual:\n{mensajes.semana_texto(_semana(cfg))}\n\n{mensajes.CFG_ELEGIR_DIA}",
            teclados.elegir_dia(),
        )
        return DIA

    async def elegir_dia(update: Update, context: Ctx) -> int:
        await ack(update)
        dia = int(update.callback_query.data.removeprefix(teclados.CB_CFG_DIA))  # type: ignore[union-attr]
        try:
            cfg = await leer(update, context)
        except Exception as exc:
            return await falla(update, context, exc)
        f = flujo(context)
        f["dia"] = dia
        f.pop("tramos", None)  # cambiar de dia descarta lo escrito para el dia anterior
        actual = mensajes.tramos_texto(_semana(cfg).get(dia, []))
        await responder(
            update,
            f"{mensajes.DIAS_SEMANA[dia]}: ahora {actual}.\n{mensajes.CFG_PEDIR_TRAMOS}",
            teclados.dia_cerrado(),
        )
        return TRAMOS

    async def boton_obsoleto(update: Update, context: Ctx) -> None:
        """Boton de una pantalla anterior que no aplica en este paso: nunca queda sin respuesta."""
        if update.callback_query is not None:
            await update.callback_query.answer(mensajes.CFG_BOTON_OBSOLETO, show_alert=True)

    async def previsualizar(update: Update, context: Ctx, tramos: list[tuple[time, time]]) -> int:
        f = flujo(context)
        dia = f["dia"]
        try:
            cfg = await leer(update, context)
        except Exception as exc:
            return await falla(update, context, exc)
        f["tramos"] = tramos
        nueva = {
            d.dia_semana: [(_hhmm(t.apertura), _hhmm(t.cierre)) for t in d.tramos]
            for d in semana_con_dia(cfg, dia, tramos)
        }
        await responder(
            update,
            f"Asi quedara el horario (solo cambia {mensajes.DIAS_SEMANA[dia]}):\n"
            f"{mensajes.semana_texto(nueva, marcar=dia)}",
            teclados.guardar_o_cancelar(),
        )
        return CONF_HORARIO

    async def tramos_texto(update: Update, context: Ctx) -> int:
        if "dia" not in flujo(context):
            return await vencido(update, context)
        tramos = parsear_tramos(update.effective_message.text or "")  # type: ignore[union-attr]
        if not tramos:
            await responder(update, mensajes.CFG_TRAMOS_FORMATO, teclados.dia_cerrado())
            return TRAMOS
        return await previsualizar(update, context, tramos)

    async def tramos_cerrado(update: Update, context: Ctx) -> int:
        await ack(update)
        if "dia" not in flujo(context):
            return await vencido(update, context)
        return await previsualizar(update, context, [])

    async def guardar_horario(update: Update, context: Ctx) -> int:
        await ack(update)
        f = flujo(context)
        if "dia" not in f or "tramos" not in f:
            return await vencido(update, context)
        try:
            ctx = await contexto(update, context)
            cfg = await ejecutar(config.ver_configuracion, ctx)  # semana vigente, no la de hace minutos
            cmd = ConfigurarHorarioCmd(semana_con_dia(cfg, f["dia"], f["tramos"]))
            res = await ejecutar(config.configurar_horario, cmd, ctx)
        except ErrorDominio as exc:
            if exc.codigo == "error_guardado":
                await responder(update, mensaje_de_error(exc), teclados.guardar_o_cancelar())
                return CONF_HORARIO
            if exc.codigo == "horario_invalido":  # se vuelve a pedir los tramos del mismo dia
                await responder(update, f"{mensaje_de_error(exc)}\n{mensajes.CFG_PEDIR_TRAMOS}",
                                teclados.dia_cerrado())
                return TRAMOS
            return await falla(update, context, exc)
        except Exception as exc:
            return await falla(update, context, exc)
        semana = {
            d.dia_semana: [(_hhmm(t.apertura), _hhmm(t.cierre)) for t in d.tramos] for d in res.dias
        }
        await responder(
            update,
            f"{mensajes.CFG_GUARDADO_HORARIO}\n{mensajes.semana_texto(semana)}",
            teclados.menu_configuracion(),
        )
        context.user_data[FLUJO] = {}  # type: ignore[index]
        navegacion.pantalla(context, "cfg:menu")
        return MENU

    # ------------------------------------------------------------------ reglas
    async def reglas_inicio(update: Update, context: Ctx) -> int:
        await ack(update)
        try:
            cfg = await leer(update, context)
        except Exception as exc:
            return await falla(update, context, exc)
        context.user_data[FLUJO] = {}  # type: ignore[index]
        navegacion.iniciar_flujo(context, mensajes.CFG_CANCELADO, "cfg:menu")
        await responder(
            update,
            f"{mensajes.reglas_texto(_valores_reglas(cfg))}\n\n{mensajes.CFG_ELEGIR_REGLA}",
            teclados.elegir_regla(),
        )
        return REGLA

    async def elegir_regla(update: Update, context: Ctx) -> int:
        await ack(update)
        clave = update.callback_query.data.removeprefix(teclados.CB_CFG_REGLA)  # type: ignore[union-attr]
        if clave not in mensajes.REGLAS:
            return await vencido(update, context)
        campo, etiqueta = mensajes.REGLAS[clave]
        flujo(context)["campo"] = campo
        await responder(
            update, f"{etiqueta}\nEscribe el nuevo valor (numero entero).", teclados.cancelar()
        )
        return VALOR

    async def valor_texto(update: Update, context: Ctx) -> int:
        f = flujo(context)
        if "campo" not in f:
            return await vencido(update, context)
        texto = (update.effective_message.text or "").strip()  # type: ignore[union-attr]
        if not _ENTERO.match(texto):
            await responder(update, mensajes.CFG_NUMERO_INVALIDO, teclados.cancelar())
            return VALOR
        try:
            cfg = await leer(update, context)
        except Exception as exc:
            return await falla(update, context, exc)
        f["valor"] = int(texto)
        await responder(
            update,
            f"Vas a guardar:\n{mensajes.reglas_texto(_valores_reglas(cfg), (f['campo'], f['valor']))}",
            teclados.guardar_o_cancelar(),
        )
        return CONF_REGLAS

    async def guardar_reglas(update: Update, context: Ctx) -> int:
        await ack(update)
        f = flujo(context)
        if "campo" not in f or "valor" not in f:
            return await vencido(update, context)
        try:
            ctx = await contexto(update, context)
            cfg = await ejecutar(config.ver_configuracion, ctx)
            valores = _valores_reglas(cfg)
            valores[f["campo"]] = f["valor"]
            res = await ejecutar(config.configurar_reglas, ConfigurarReglasCmd(**valores), ctx)
        except ErrorDominio as exc:
            if exc.codigo == "error_guardado":
                await responder(update, mensaje_de_error(exc), teclados.guardar_o_cancelar())
                return CONF_REGLAS
            if exc.codigo == "reglas_invalidas":  # se vuelve a pedir el valor
                await responder(update, f"{mensaje_de_error(exc)}\nEscribe otro valor (numero entero).",
                                teclados.cancelar())
                return VALOR
            return await falla(update, context, exc)
        except Exception as exc:
            return await falla(update, context, exc)
        nuevos = {
            "min_anticipacion_horas": res.min_anticipacion_horas,
            "max_anticipacion_dias": res.max_anticipacion_dias,
            "limite_cambio_horas": res.limite_cambio_horas,
            "aviso_1_horas": res.aviso_1_horas,
            "aviso_2_horas": res.aviso_2_horas,
        }
        await responder(
            update,
            f"{mensajes.CFG_GUARDADO_REGLAS}\n{mensajes.reglas_texto(nuevos)}",
            teclados.menu_configuracion(),
        )
        context.user_data[FLUJO] = {}  # type: ignore[index]
        navegacion.pantalla(context, "cfg:menu")
        return MENU

    def cb(fn: Any, patron: str) -> CallbackQueryHandler:
        return CallbackQueryHandler(navegacion.entrada("cfg", fn), pattern=patron)  # descarta otros flujos

    acciones_menu = [
        cb(ver, f"^{teclados.CB_CFG_VER}$"),
        cb(datos_inicio, f"^{teclados.CB_CFG_DATOS}$"),
        cb(horario_inicio, f"^{teclados.CB_CFG_HORARIO}$"),
        cb(reglas_inicio, f"^{teclados.CB_CFG_REGLAS}$"),
    ]
    texto = filters.TEXT & ~filters.COMMAND
    conv = ConversationHandler(
        name="cfg",
        entry_points=[
            cb(menu, f"^{teclados.CB_CFG_MENU}$"),
            cb(horario_inicio, f"^{teclados.CB_CFG_HORARIO}$"),  # tambien desde Horarios y puestos (DEC-046)
        ],
        states={
            MENU: acciones_menu,
            NOMBRE: [cb(nombre_igual, f"^{teclados.CB_CFG_IGUAL}$"), MessageHandler(texto, nombre_texto)],
            ZONA: [cb(zona_igual, f"^{teclados.CB_CFG_IGUAL}$"), MessageHandler(texto, zona_texto)],
            CONF_DATOS: [cb(guardar_datos, f"^{teclados.CB_CFG_GUARDAR}$")],
            DIA: [cb(elegir_dia, f"^{teclados.CB_CFG_DIA}[0-6]$")],
            TRAMOS: [
                cb(tramos_cerrado, f"^{teclados.CB_CFG_CERRADO}$"),
                cb(elegir_dia, f"^{teclados.CB_CFG_DIA}[0-6]$"),  # otro dia del menu anterior
                MessageHandler(texto, tramos_texto),
            ],
            CONF_HORARIO: [
                cb(guardar_horario, f"^{teclados.CB_CFG_GUARDAR}$"),
                cb(elegir_dia, f"^{teclados.CB_CFG_DIA}[0-6]$"),
            ],
            REGLA: [cb(elegir_regla, f"^{teclados.CB_CFG_REGLA}")],
            VALOR: [MessageHandler(texto, valor_texto)],
            CONF_REGLAS: [cb(guardar_reglas, f"^{teclados.CB_CFG_GUARDAR}$")],
        },
        fallbacks=[
            cb(cancelar, f"^{teclados.CB_CANCELAR}$"),
            CommandHandler("cancelar", cancelar),
            cb(menu, f"^{teclados.CB_CFG_MENU}$"),
            cb(boton_obsoleto, "^cfg:"),  # cualquier otro boton de configuracion fuera de su paso
        ],
    )
    return [conv]
