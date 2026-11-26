"""Aplicacion de Telegram (long polling, ADR-005). Los casos de uso se inyectan desde bootstrap.

SPEC-005: con `notificaciones` compuesto, el job de avisos arranca en `post_init` y se cancela en
`post_stop`."""
from __future__ import annotations

import logging

from telegram import BotCommand, Update
from telegram.ext import Application, ApplicationBuilder, ContextTypes

from src.interfaces.telegram import mensajes
from src.interfaces.telegram.avisos import detener_avisos, iniciar_avisos
from src.interfaces.telegram.handlers.admin import crear_handlers_admin
from src.interfaces.telegram.handlers.agenda import crear_handlers_agenda
from src.interfaces.telegram.handlers.comun import crear_handlers
from src.interfaces.telegram.handlers.consulta_tarifas import crear_handlers_consulta_tarifas
from src.interfaces.telegram.handlers.demo import CambiarRolDemoFn, comandos_demo, registrar_demo
from src.interfaces.telegram.handlers.disponibilidad import crear_handlers_disponibilidad
from src.interfaces.telegram.handlers.empleados import crear_handlers_empleados
from src.interfaces.telegram.handlers.horarios_puestos import crear_handlers_horarios_puestos
from src.interfaces.telegram.handlers.mis_reservas import crear_handlers_mis_reservas
from src.interfaces.telegram.handlers.navegacion import crear_handlers_navegacion
from src.interfaces.telegram.handlers.reportes import crear_handlers_reportes
from src.interfaces.telegram.handlers.reservas import crear_handlers_reservas
from src.interfaces.telegram.handlers.servicios import crear_handlers_servicios
from src.interfaces.telegram.handlers.tipos_tarifas import crear_handlers_tipos_tarifas
from src.modules.catalogo.application import CatalogoApi
from src.modules.configuracion.application import ConfiguracionApi
from src.modules.consultas.application import ConsultasApi
from src.modules.identidad_acceso.application import IdentidadApi
from src.modules.notificaciones.application import NotificacionesApi
from src.modules.reservas.application import ReservasApi
from src.shared.clock import Clock

log = logging.getLogger(__name__)


async def manejar_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Errores no previstos (p. ej. BD caida): mensaje generico y log sin datos personales ni traza."""
    log.error("error no controlado: %s", type(context.error).__name__)
    if isinstance(update, Update) and update.effective_message is not None:
        try:
            await update.effective_message.reply_text(mensajes.SERVICIO_NO_DISPONIBLE)
        except Exception as exc:
            log.error("no se pudo avisar al usuario: %s", type(exc).__name__)


def comandos_menu(cambiar_rol_demo: CambiarRolDemoFn | None = None) -> list[BotCommand]:
    """Comandos del menu del bot; /demo_rol solo aparece con el modo demo compuesto."""
    base = [BotCommand("start", "Iniciar"), BotCommand("miid", "Ver mi ID de Telegram")]
    return base + comandos_demo(cambiar_rol_demo)


def crear_aplicacion(
    token: str,
    identidad: IdentidadApi,
    cambiar_rol_demo: CambiarRolDemoFn | None = None,
    configuracion: ConfiguracionApi | None = None,
    catalogo: CatalogoApi | None = None,
    reservas: ReservasApi | None = None,
    reloj: Clock | None = None,
    notificaciones: NotificacionesApi | None = None,
    consultas: ConsultasApi | None = None,
) -> Application:
    comandos = comandos_menu(cambiar_rol_demo)

    async def al_iniciar(application: Application) -> None:
        await application.bot.set_my_commands(comandos)
        if notificaciones is not None:  # SPEC-005: job de avisos cada 30 s (DEC-078, AC-005-15)
            iniciar_avisos(application, notificaciones)

    async def al_detener(application: Application) -> None:
        await detener_avisos(application)

    app = ApplicationBuilder().token(token).post_init(al_iniciar).post_stop(al_detener).build()
    for h in crear_handlers(identidad):
        app.add_handler(h)
    if configuracion is not None:
        for h in crear_handlers_admin(identidad, configuracion):
            app.add_handler(h)
    if getattr(identidad, "vincular_empleado", None) is not None:  # SPEC-013 (ausente en algunas pruebas)
        for h in crear_handlers_empleados(identidad):
            app.add_handler(h)
    if catalogo is not None:  # SPEC-010
        for h in crear_handlers_servicios(identidad, catalogo):
            app.add_handler(h)
        for h in crear_handlers_tipos_tarifas(identidad, catalogo):  # SPEC-011
            app.add_handler(h)
    if catalogo is not None and configuracion is not None and reservas is not None:  # SPEC-003
        for h in crear_handlers_reservas(identidad, catalogo, configuracion, reservas, reloj, notificaciones):
            app.add_handler(h)
        # SPEC-002 (cliente): Ver disponibilidad
        for h in crear_handlers_disponibilidad(identidad, catalogo, configuracion, reservas, reloj):
            app.add_handler(h)
    if configuracion is not None and reservas is not None:  # SPEC-012 (puestos y sobrecupo)
        for h in crear_handlers_horarios_puestos(identidad, configuracion, reservas):
            app.add_handler(h)
    if catalogo is not None:  # SPEC-001 (cliente, solo lectura)
        for h in crear_handlers_consulta_tarifas(identidad, catalogo):
            app.add_handler(h)
    if reservas is not None:  # SPEC-006 (cliente)
        # + SPEC-004 (y avisos de SPEC-005)
        for h in crear_handlers_mis_reservas(identidad, reservas, configuracion, reloj, notificaciones):
            app.add_handler(h)
        # SPEC-007 (empleado y administrador) + SPEC-008 (gestion del administrador)
        for h in crear_handlers_agenda(identidad, reservas, configuracion, reloj, notificaciones):
            app.add_handler(h)
    if consultas is not None:  # SPEC-014 (administrador)
        for h in crear_handlers_reportes(identidad, consultas):
            app.add_handler(h)
    for h in crear_handlers_navegacion(identidad):  # Cancelar sin estado en memoria (P11-11)
        app.add_handler(h)
    registrar_demo(app, cambiar_rol_demo)
    app.add_error_handler(manejar_error)
    return app


def ejecutar_polling(
    token: str,
    identidad: IdentidadApi,
    cambiar_rol_demo: CambiarRolDemoFn | None = None,
    configuracion: ConfiguracionApi | None = None,
    catalogo: CatalogoApi | None = None,
    reservas: ReservasApi | None = None,
    reloj: Clock | None = None,
    notificaciones: NotificacionesApi | None = None,
    consultas: ConsultasApi | None = None,
) -> None:
    app = crear_aplicacion(
        token, identidad, cambiar_rol_demo, configuracion, catalogo, reservas, reloj, notificaciones,
        consultas,
    )
    app.run_polling(allowed_updates=Update.ALL_TYPES)
