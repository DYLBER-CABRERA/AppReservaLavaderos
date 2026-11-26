"""Agenda y atencion del servicio (SPEC-007): empleado y administrador. Solo DTOs <-> mensajes.

Agenda de una fecha (hoy por defecto, zona del lavadero), 8 por pagina, con "Ayer", "Manana", "Otra fecha"
(texto `dd/mm/aaaa`) y "Actualizar" (cada consulta lee la base, DEC-072). Del detalle de una reserva el
empleado puede "Iniciar atencion" o "Finalizar"; el administrador solo lee (DEC-066): los botones salen de los
indicadores `puede_iniciar` / `puede_finalizar` del DTO y el backend decide igualmente (BR-11).
Rol, lavadero y membresia activa los exige cada caso de uso; aqui solo se pasa el contexto resuelto.

Callbacks (todos <= 64 bytes; el id de la reserva solo viaja en `callback_data`, nunca en el texto):
`ag:hoy`, `ag:d:AAAA-MM-DD:<pagina>`, `ag:otra`, `ag:ver:<id>`, `ag:ini:<id>`, `ag:fin:<id>`.
"Otra fecha" es un paso de texto: conversacion `ag` (estado en `user_data["ag_flujo"]`), registrada en
`navegacion.CONVERSACIONES` para que abrir otra pantalla la descarte.

SPEC-008 (administrador): el detalle de una reserva con `puede_gestionar` ofrece "Modificar fecha"
(`ag:mod:<id>` -> fecha `ag:md:` -> hora `ag:h:HHMM` -> resumen "antes -> despues" ->
`ag:mok:<id>:<AAAAMMDDHHMM>`) y "Cancelar esta reserva" (`ag:cx:<id>` -> `ag:cok:<id>`), con los casos de
uso `*_negocio` (politica de administrador, DEC-074). Solo botones, sin paso de texto: el estado de la
modificacion vive en `user_data["ag_mod"]` y se conserva tras confirmar para que un segundo toque llegue al
backend ("ya estaba ...", DEC-060). Cancelar en cualquier paso vuelve al detalle de la reserva (como P04-11).
Las fechas que se ofrecen son los proximos 60 dias con atencion (P08-06, decision de la interfaz).
Tras un cambio real (no en "ya estaba ...") se pide el aviso al cliente a `NotificacionesApi` (AC-008-17).
"""
from __future__ import annotations

import logging
import re
from datetime import date, datetime, time, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from telegram import Update
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from src.interfaces.telegram import errores, mensajes, teclados
from src.interfaces.telegram.avisos import pedir_aviso
from src.interfaces.telegram.errores import mensaje_de_error
from src.interfaces.telegram.handlers import navegacion
from src.interfaces.telegram.handlers.comun import ejecutar, resolver_contexto
from src.modules.configuracion.application import ConfiguracionApi
from src.modules.identidad_acceso.application import IdentidadApi
from src.modules.notificaciones.application import NotificacionesApi
from src.modules.reservas.application import (
    TAMANO_AGENDA,
    ConsultarFranjasModificarCmd,
    EstadoReserva,
    FueraDeHorario,
    FueraDeVentana,
    InicioEnElPasado,
    InicioNoAlineado,
    ModificarReservaCmd,
    ReservaNoActiva,
    ReservaNoModificable,
    ReservasApi,
    SinCambios,
    SinCupo,
    SolicitudInvalida,
    TransicionInvalida,
)
from src.shared.clock import Clock, RelojSistema
from src.shared.contexto import Contexto, Rol
from src.shared.errores import ErrorDominio, NoEncontrado
from src.shared.paginacion import LIMITE_TELEGRAM, paginar

log = logging.getLogger(__name__)
Ctx = ContextTypes.DEFAULT_TYPE

FLUJO = "ag_flujo"  # paso de texto de "Otra fecha"
LISTA = "ag_lista"  # callback de la ultima agenda mostrada (a donde vuelve el detalle)
MOD = "ag_mod"  # SPEC-008: estado de la modificacion del administrador (solo botones)
FECHA = 0
TAM_FECHAS = 7
TAM_HORAS = 12
_UUID_RE = "[0-9a-fA-F-]{36}"
_FECHA_TEXTO = re.compile(r"^(\d{2})/(\d{2})/(\d{4})$")
FECHA_MIN = date(1900, 1, 1)  # fuera de [FECHA_MIN, FECHA_MAX] la fecha es invalida (BUG-007-01)
FECHA_MAX = date(2200, 12, 31)


def fecha_en_rango(fecha: date) -> bool:
    return FECHA_MIN <= fecha <= FECHA_MAX


def parsear_fecha(texto: str) -> date | None:
    """`dd/mm/aaaa` estricto; None si no es una fecha real (31/02/2026, texto)."""
    m = _FECHA_TEXTO.match(texto.strip())
    if m is None:
        return None
    try:
        fecha = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None
    return fecha if fecha_en_rango(fecha) else None


def crear_handlers_agenda(
    identidad: IdentidadApi, reservas: ReservasApi, configuracion: ConfiguracionApi | None = None,
    reloj: Clock | None = None, notificaciones: NotificacionesApi | None = None,
) -> list[Any]:
    reloj = reloj or RelojSistema()

    async def responder(update: Update, texto: str, teclado: Any = None) -> None:
        if update.effective_message is not None:
            if len(texto) > LIMITE_TELEGRAM:  # BR-21: red de seguridad; la agenda ya va paginada
                texto = texto[: LIMITE_TELEGRAM - 1] + "…"
            await update.effective_message.reply_text(texto, reply_markup=teclado)

    async def ack(update: Update, texto: str | None = None, alerta: bool = False) -> None:
        if update.callback_query is not None:
            await update.callback_query.answer(texto, show_alert=alerta)

    def dato(update: Update, prefijo: str) -> str:
        return update.callback_query.data.removeprefix(prefijo)  # type: ignore[union-attr]

    def id_de(update: Update, prefijo: str) -> UUID | None:
        try:
            return UUID(dato(update, prefijo))
        except ValueError:
            return None

    async def error(update: Update, exc: Exception, reintento: str) -> None:
        """Mensaje claro sin trazas; un fallo del backend ofrece Reintentar (AC-007-16)."""
        if isinstance(exc, ErrorDominio) and exc.codigo != "error_guardado":
            await responder(update, mensaje_de_error(exc))
            return
        # fallo tecnico (ErrorGuardado u otro): el estado no cambia y se ofrece Reintentar (AC-007-16)
        texto = mensajes.AG_ERROR_GUARDADO if isinstance(exc, ErrorDominio) else mensaje_de_error(exc)
        await responder(update, texto, teclados.reintentar(reintento))

    def lista_actual(context: Ctx) -> str:
        return str(context.user_data.get(LISTA, teclados.CB_AG_HOY))  # type: ignore[union-attr]

    # ------------------------------------------------------------------ agenda
    async def mostrar_agenda(update: Update, context: Ctx, fecha: date | None, pagina: int) -> str:
        """Dibuja la agenda. Devuelve "ok", "invalida" (fecha fuera de rango) o "error"."""
        reintento = (
            teclados.CB_AG_HOY if fecha is None else f"{teclados.CB_AG_DIA}{fecha.isoformat()}:{pagina}"
        )
        try:
            ctx = await resolver_contexto(identidad, update, context)
            if fecha is not None and not fecha_en_rango(fecha):
                # fecha extrema (p. ej. un callback forjado): invalida, sin consultar ni dibujar botones;
                # el rol se exige igualmente en el caso de uso
                await ejecutar(identidad.autorizacion.exigir, ctx, Rol.EMPLEADO, Rol.ADMINISTRADOR)
                return "invalida"
            res = await ejecutar(reservas.consultar_agenda, ctx, fecha, pagina, TAMANO_AGENDA)
        except SolicitudInvalida:
            return "invalida"
        except Exception as exc:
            await error(update, exc, reintento)
            return "error"
        pg = res.pagina
        actual = f"{teclados.CB_AG_DIA}{res.fecha.isoformat()}:{pg.pagina}"  # el backend acota la pagina
        context.user_data[LISTA] = actual  # type: ignore[index]
        navegacion.pantalla(context, actual)
        lineas = [
            mensajes.ag_linea(
                i.inicio, i.fin, i.servicio_nombre, i.tipo_vehiculo_nombre, i.cliente_nombre, i.estado
            )
            for i in pg.items
        ]
        etiquetas = [
            (str(i.reserva_id), f"{i.inicio:%H:%M} {i.servicio_nombre} - {i.cliente_nombre}")
            for i in pg.items
        ]
        await responder(
            update,
            mensajes.ag_lista(res.fecha, lineas, pg.pagina, pg.total_paginas, pg.total_items),
            teclados.ag_lista(etiquetas, res.fecha, pg.pagina, pg.hay_anterior, pg.hay_siguiente),
        )
        return "ok"

    async def hoy(update: Update, context: Ctx) -> int:
        await ack(update)
        await mostrar_agenda(update, context, None, 0)
        return ConversationHandler.END

    async def dia(update: Update, context: Ctx) -> int:
        texto, _, pagina = dato(update, teclados.CB_AG_DIA).partition(":")
        try:
            fecha = date.fromisoformat(texto)
            n = max(int(pagina), 0)
        except ValueError:
            await ack(update, mensajes.AG_NO_VIGENTE, alerta=True)
            return ConversationHandler.END
        await ack(update)
        if await mostrar_agenda(update, context, fecha, n) == "invalida":
            await responder(update, mensajes.AG_FECHA_INVALIDA)
        return ConversationHandler.END

    # ------------------------------------------------------------------ "Otra fecha" (texto)
    async def otra_fecha(update: Update, context: Ctx) -> int:
        await ack(update)
        try:  # AC-007-06: el rol se exige tambien al abrir el paso de texto
            ctx = await resolver_contexto(identidad, update, context)
            await ejecutar(identidad.autorizacion.exigir, ctx, Rol.EMPLEADO, Rol.ADMINISTRADOR)
        except Exception as exc:
            await error(update, exc, teclados.CB_AG_OTRA)
            return ConversationHandler.END
        context.user_data[FLUJO] = {"paso": "fecha"}  # type: ignore[index]
        navegacion.iniciar_flujo(context, mensajes.CANCELADO_SIN_CAMBIOS, lista_actual(context))
        await responder(update, mensajes.AG_PEDIR_FECHA, teclados.cancelar())
        return FECHA

    async def fecha_recibida(update: Update, context: Ctx) -> int:
        if FLUJO not in context.user_data:  # type: ignore[operator]
            await responder(update, mensajes.AG_NO_VIGENTE)
            return ConversationHandler.END
        texto = (update.effective_message.text or "") if update.effective_message else ""
        fecha = parsear_fecha(texto)
        if fecha is None:  # validacion inmediata: se repregunta y la pantalla no cambia
            await responder(update, mensajes.AG_FECHA_INVALIDA, teclados.cancelar())
            return FECHA
        resultado = await mostrar_agenda(update, context, fecha, 0)
        if resultado == "invalida":
            await responder(update, mensajes.AG_FECHA_INVALIDA, teclados.cancelar())
            return FECHA
        context.user_data.pop(FLUJO, None)  # type: ignore[union-attr]
        return ConversationHandler.END

    # ------------------------------------------------------------------ detalle y acciones
    async def mostrar_detalle(update: Update, context: Ctx, rid: UUID, lista: str) -> None:
        try:
            ctx = await resolver_contexto(identidad, update, context)
            d = await ejecutar(reservas.obtener_reserva_de_agenda, ctx, rid)
        except NoEncontrado:  # inexistente o de otro lavadero: misma respuesta (AC-007-14)
            await responder(update, errores.NO_ENCONTRADO)
            await volver_a(update, context, lista)
            return
        except ReservaNoActiva as exc:  # cancelada: no se muestran sus datos (AC-007-08)
            await responder(update, mensaje_de_error(exc))
            await volver_a(update, context, lista)
            return
        except Exception as exc:
            await error(update, exc, f"{teclados.CB_AG_VER}{rid}")
            return
        r = d.reserva
        navegacion.pantalla(context, f"ag:ver|{lista}|{rid}")
        await responder(
            update,
            mensajes.ag_detalle(
                d.cliente_nombre, r.tipo_vehiculo_nombre, r.servicio_nombre, _local(r.inicio, r.zona_horaria),
                _local(r.fin, r.zona_horaria), r.duracion_minutos, r.precio, r.estado, r.observaciones,
            ),
            teclados.ag_detalle(lista, str(r.id), d.puede_iniciar, d.puede_finalizar, d.puede_gestionar),
        )

    async def ver(update: Update, context: Ctx) -> int:
        await ack(update)
        rid = id_de(update, teclados.CB_AG_VER)
        if rid is None:
            await responder(update, errores.NO_ENCONTRADO)
            return ConversationHandler.END
        await mostrar_detalle(update, context, rid, lista_actual(context))
        return ConversationHandler.END

    async def _cambiar(update: Update, context: Ctx, prefijo: str, nuevo: EstadoReserva) -> int:
        await ack(update)
        rid = id_de(update, prefijo)
        lista = lista_actual(context)
        if rid is None:
            await responder(update, errores.NO_ENCONTRADO)
            return ConversationHandler.END
        try:
            ctx = await resolver_contexto(identidad, update, context)
            res = await ejecutar(reservas.cambiar_estado_reserva, ctx, rid, nuevo)
        except NoEncontrado:
            await responder(update, errores.NO_ENCONTRADO)
            await volver_a(update, context, lista)
            return ConversationHandler.END
        except TransicionInvalida as exc:  # el estado no cambio: se muestra el vigente
            await responder(update, mensaje_de_error(exc))
            await mostrar_detalle(update, context, rid, lista)
            return ConversationHandler.END
        except Exception as exc:  # AC-007-16: el estado no cambia; Reintentar
            await error(update, exc, f"{prefijo}{rid}")
            return ConversationHandler.END
        if nuevo is EstadoReserva.EN_ATENCION:
            texto = mensajes.AG_YA_INICIADA if res.ya_estaba else mensajes.AG_INICIADA
        else:
            texto = mensajes.AG_YA_FINALIZADA if res.ya_estaba else mensajes.AG_FINALIZADA
        await responder(update, texto)
        await mostrar_detalle(update, context, rid, lista)
        return ConversationHandler.END

    async def iniciar(update: Update, context: Ctx) -> int:
        return await _cambiar(update, context, teclados.CB_AG_INI, EstadoReserva.EN_ATENCION)

    async def finalizar(update: Update, context: Ctx) -> int:
        return await _cambiar(update, context, teclados.CB_AG_FIN, EstadoReserva.FINALIZADA)

    # ================================================================== SPEC-008: gestion del administrador
    async def aviso(update: Update, texto: str = mensajes.AG_NO_VIGENTE) -> None:
        """Boton de un paso que ya no esta vigente: alerta sin llamar al backend (ningun boton queda mudo)."""
        await ack(update, texto, alerta=True)

    def estado_mod(context: Ctx) -> dict[str, Any] | None:
        return context.user_data.get(MOD)  # type: ignore[union-attr]

    def detalle_de(lista: str, rid: UUID | str) -> str:
        return f"ag:ver|{lista}|{rid}"

    async def contexto_admin(update: Update, context: Ctx) -> Contexto:
        """El caso de uso de autorizacion exige rol administrador y membresia activa (AC-008-10)."""
        ctx = await resolver_contexto(identidad, update, context)
        await ejecutar(identidad.autorizacion.exigir, ctx, Rol.ADMINISTRADOR)
        return ctx

    async def reserva_ajena(update: Update, context: Ctx, lista: str) -> None:
        """Inexistente o de otro lavadero: misma respuesta y se vuelve a la agenda (AC-008-13)."""
        context.user_data.pop(MOD, None)  # type: ignore[union-attr]
        await responder(update, errores.NO_ENCONTRADO)
        await volver_a(update, context, lista)

    # ------------------------------------------------------------------ modificar: entrada y fecha
    async def mod_iniciar(update: Update, context: Ctx) -> int:
        rid = id_de(update, teclados.CB_AG_MOD)
        if rid is None:
            await aviso(update)
            return ConversationHandler.END
        await ack(update)
        lista = lista_actual(context)
        try:
            ctx = await contexto_admin(update, context)
            d = await ejecutar(reservas.obtener_reserva_de_agenda, ctx, rid)
        except NoEncontrado:
            await reserva_ajena(update, context, lista)
            return ConversationHandler.END
        except ReservaNoActiva as exc:  # ya cancelada
            await responder(update, mensaje_de_error(exc))
            await volver_a(update, context, lista)
            return ConversationHandler.END
        except Exception as exc:
            await error(update, exc, f"{teclados.CB_AG_MOD}{rid}")
            return ConversationHandler.END
        if not d.puede_gestionar:  # en atencion o finalizada: no se gestiona (AC-008-03, AC-008-05)
            await responder(update, mensajes.RESERVA_NO_MODIFICABLE)
            await mostrar_detalle(update, context, rid, lista)
            return ConversationHandler.END
        r = d.reserva
        context.user_data[MOD] = {  # type: ignore[index]
            "rid": str(rid), "lista": lista, "zona": r.zona_horaria, "servicio": r.servicio_nombre,
            "cliente": d.cliente_nombre, "actual": _local(r.inicio, r.zona_horaria).isoformat(),
        }
        # Cancelar en cualquier paso aborta sin cambios y vuelve al detalle de la reserva (AC-008-14)
        navegacion.iniciar_flujo(context, mensajes.CANCELADO_SIN_CAMBIOS, detalle_de(lista, rid))
        await paso_mod_fecha(update, context, 0)
        return ConversationHandler.END

    def dias_para_modificar(cfg: Any, zona: str) -> list[date]:
        """P08-06: hoy y los proximos dias, hasta AG_DIAS_MODIFICAR, con atencion (sin la ventana de 2 h/30 d,
        DEC-019); el backend valida igualmente que el inicio sea futuro, alineado, en horario y con cupo."""
        hoy = reloj.ahora().astimezone(ZoneInfo(zona)).date()
        dias = [hoy + timedelta(days=i) for i in range(mensajes.AG_DIAS_MODIFICAR)]
        if cfg is None:
            return dias
        horario = cfg.horario
        return [d for d in dias if any(t.apertura is not None for t in horario.tramos_del_dia(d.weekday()))]

    async def paso_mod_fecha(update: Update, context: Ctx, pagina: int) -> None:
        st = estado_mod(context)
        if st is None:
            await aviso(update)
            return
        cfg = None
        try:
            ctx = await contexto_admin(update, context)
            if configuracion is not None:
                cfg = await ejecutar(configuracion.lectura.consultar, ctx.lavadero_id)
                st["zona"] = cfg.zona_horaria
        except Exception as exc:
            await error(update, exc, f"{teclados.CB_AG_MFECHA_PAG}{pagina}")
            return
        st.pop("fecha", None)
        st.pop("inicio", None)
        dias = dias_para_modificar(cfg, st["zona"])
        if not dias:
            await responder(update, mensajes.AG_MOD_SIN_FECHAS, teclados.cancelar())
            return
        pg = paginar(dias, pagina, TAM_FECHAS)
        await responder(
            update,
            mensajes.rv_pagina(
                mensajes.ag_mod_elegir_fecha(
                    st["cliente"], st["servicio"], datetime.fromisoformat(st["actual"])
                ),
                pg.pagina, pg.total_paginas,
            ),
            teclados.rv_lista(
                [(mensajes.rv_fecha_corta(x), f"{teclados.CB_AG_MFECHA}{x.isoformat()}") for x in pg.items],
                2, teclados.CB_AG_MFECHA_PAG, pg.pagina, pg.hay_anterior, pg.hay_siguiente,
            ),
        )

    async def mod_fechas_pagina(update: Update, context: Ctx) -> int:
        if estado_mod(context) is None:
            await aviso(update)
            return ConversationHandler.END
        await ack(update)
        await paso_mod_fecha(update, context, _entero(dato(update, teclados.CB_AG_MFECHA_PAG)))
        return ConversationHandler.END

    async def mod_fecha_elegida(update: Update, context: Ctx) -> int:
        st = estado_mod(context)
        try:
            fecha: date | None = date.fromisoformat(dato(update, teclados.CB_AG_MFECHA))
        except ValueError:
            fecha = None
        if st is None or fecha is None:
            await aviso(update)
            return ConversationHandler.END
        await ack(update)
        st["fecha"] = fecha.isoformat()
        st.pop("inicio", None)
        await paso_mod_hora(update, context, 0)
        return ConversationHandler.END

    # ------------------------------------------------------------------ modificar: hora
    async def paso_mod_hora(update: Update, context: Ctx, pagina: int) -> None:
        st = estado_mod(context)
        if st is None or "fecha" not in st:
            await aviso(update)
            return
        fecha = date.fromisoformat(st["fecha"])
        try:
            ctx = await contexto_admin(update, context)
            dto = await ejecutar(
                reservas.consultar_franjas_para_modificar_negocio,
                ConsultarFranjasModificarCmd(UUID(st["rid"]), fecha), ctx,
            )
        except Exception as exc:
            await error_mod(update, context, exc, f"{teclados.CB_AG_MFECHA}{fecha.isoformat()}")
            return
        st["zona"] = dto.zona_horaria
        if not dto.inicios:
            await responder(update, mensajes.rv_sin_franjas(fecha))
            await paso_mod_fecha(update, context, 0)
            return
        horas = [_local(i, dto.zona_horaria) for i in dto.inicios]
        pg = paginar(horas, pagina, TAM_HORAS)
        await responder(
            update,
            mensajes.rv_pagina(
                mensajes.rv_elegir_hora(fecha, dto.servicio_nombre), pg.pagina, pg.total_paginas
            ),
            teclados.rv_lista(
                [(mensajes.rv_hora(h), f"{teclados.CB_AG_HORA}{h:%H%M}") for h in pg.items],
                3, teclados.CB_AG_HORA_PAG, pg.pagina, pg.hay_anterior, pg.hay_siguiente,
            ),
        )

    async def mod_horas_pagina(update: Update, context: Ctx) -> int:
        st = estado_mod(context)
        if st is None or "fecha" not in st:
            await aviso(update)
            return ConversationHandler.END
        await ack(update)
        await paso_mod_hora(update, context, _entero(dato(update, teclados.CB_AG_HORA_PAG)))
        return ConversationHandler.END

    async def mod_hora_elegida(update: Update, context: Ctx) -> int:
        st = estado_mod(context)
        texto = dato(update, teclados.CB_AG_HORA)
        try:
            hora = time(int(texto[:2]), int(texto[2:]))
            inicio = datetime.combine(
                date.fromisoformat(st["fecha"]), hora, tzinfo=ZoneInfo(st["zona"])  # type: ignore[index]
            )
        except (ValueError, KeyError, TypeError):
            await aviso(update)
            return ConversationHandler.END
        await ack(update)
        await paso_mod_resumen(update, context, inicio)
        return ConversationHandler.END

    # ------------------------------------------------------------------ modificar: resumen (AC-008-14)
    async def paso_mod_resumen(update: Update, context: Ctx, inicio: datetime) -> None:
        st = estado_mod(context)
        if st is None:
            await aviso(update)
            return
        try:
            ctx = await contexto_admin(update, context)
            res = await ejecutar(
                reservas.preparar_modificacion_negocio, ModificarReservaCmd(UUID(st["rid"]), inicio), ctx
            )
        except Exception as exc:
            await error_mod(update, context, exc, f"{teclados.CB_AG_HORA}{inicio:%H%M}")
            return
        r = res.reserva
        st["inicio"] = inicio.isoformat()
        st.pop("alts", None)
        await responder(
            update,
            mensajes.ag_mod_resumen(
                st["cliente"], r.servicio_nombre, r.tipo_vehiculo_nombre, _local(r.inicio, r.zona_horaria),
                _local(res.inicio_nuevo, r.zona_horaria), r.precio,
            ),
            teclados.ag_mod_confirmar(st["rid"], inicio),
        )

    async def mod_alternativa(update: Update, context: Ctx) -> int:
        st = estado_mod(context)
        try:
            inicio = datetime.fromisoformat(st["alts"][int(dato(update, teclados.CB_AG_ALT))])  # type: ignore[index]
        except (KeyError, IndexError, ValueError, TypeError):
            await aviso(update)
            return ConversationHandler.END
        await ack(update)
        await paso_mod_resumen(update, context, inicio)
        return ConversationHandler.END

    # ------------------------------------------------------------------ modificar: confirmar
    async def mod_confirmar(update: Update, context: Ctx) -> int:
        st = estado_mod(context)
        texto_id, _, token = dato(update, teclados.CB_AG_MOK).partition(":")
        try:
            rid: UUID | None = UUID(texto_id)
        except ValueError:
            rid = None
        # BUG-004-01: el boton solo actua si lleva la hora del resumen vigente; uno viejo no llama al backend
        vigente = (
            st is not None and rid is not None and st.get("rid") == str(rid) and "inicio" in st
            and token == f"{datetime.fromisoformat(st['inicio']):%Y%m%d%H%M}"
        )
        if not vigente or st is None or rid is None:
            await aviso(update)
            return ConversationHandler.END
        await ack(update)
        inicio = datetime.fromisoformat(st["inicio"])
        try:
            ctx = await contexto_admin(update, context)
            res = await ejecutar(
                reservas.confirmar_modificacion_negocio, ModificarReservaCmd(rid, inicio), ctx
            )
        except Exception as exc:
            await error_mod(update, context, exc, teclados.ag_mok_callback(str(rid), inicio))
            return ConversationHandler.END
        r = res.reserva
        # El estado se conserva: un segundo toque llega al backend y responde "ya estaba modificada" (DEC-060)
        navegacion.pantalla(context, detalle_de(st["lista"], rid))
        await responder(
            update,
            mensajes.ag_mod_hecha(
                r.servicio_nombre, _local(r.inicio, r.zona_horaria), _local(r.fin, r.zona_horaria),
                res.ya_modificada,
            ),
            teclados.ag_fin(st["lista"]),
        )
        if not res.ya_modificada:  # SPEC-005: aviso de cambio al cliente (AC-008-17)
            await pedir_aviso(None if notificaciones is None else notificaciones.al_modificar, ctx, r.id)
        return ConversationHandler.END

    async def error_mod(update: Update, context: Ctx, exc: Exception, reintento: str) -> None:
        """Traduce el error del caso de uso y vuelve al paso adecuado; un fallo tecnico ofrece Reintentar
        y la reserva original queda intacta (AC-008-16)."""
        st = estado_mod(context) or {}
        lista = str(st.get("lista", lista_actual(context)))
        if isinstance(exc, SinCupo):  # AC-008-04: hasta 5 alternativas del mismo dia
            alts = [_local(a, st.get("zona", "UTC")) for a in exc.alternativas]
            st["alts"] = [a.isoformat() for a in alts]
            texto = mensajes.RV_SIN_CUPO_ALTERNATIVAS if alts else mensajes.RV_SIN_CUPO_SIN_ALTERNATIVAS
            await responder(update, texto, teclados.ag_mod_alternativas([mensajes.rv_hora(a) for a in alts]))
        elif isinstance(exc, (InicioEnElPasado, FueraDeVentana)):  # AC-008-06
            await responder(update, mensaje_de_error(exc))
            await paso_mod_fecha(update, context, 0)
        elif isinstance(exc, (InicioNoAlineado, FueraDeHorario, SinCambios)):  # AC-008-09
            await responder(update, mensaje_de_error(exc))
            await paso_mod_hora(update, context, 0)
        elif isinstance(exc, NoEncontrado):
            await reserva_ajena(update, context, lista)
        elif isinstance(exc, ReservaNoModificable) and "rid" in st:  # ya no esta confirmada (AC-008-03)
            context.user_data.pop(MOD, None)  # type: ignore[union-attr]
            await responder(update, mensaje_de_error(exc))
            await mostrar_detalle(update, context, UUID(st["rid"]), lista)
        elif isinstance(exc, ErrorDominio) and exc.codigo != "error_guardado":
            context.user_data.pop(MOD, None)  # type: ignore[union-attr]
            await responder(update, mensaje_de_error(exc), teclados.ag_fin(lista))
        else:  # fallo tecnico (ErrorGuardado u otro): la reserva original queda intacta (AC-008-16)
            if not isinstance(exc, ErrorDominio):
                log.error("fallo al modificar (administrador): %s", type(exc).__name__)
            await responder(update, mensajes.AG_MOD_ERROR_GUARDADO, teclados.reintentar(reintento))

    # ------------------------------------------------------------------ cancelar reserva
    async def cx_pedir(update: Update, context: Ctx) -> int:
        rid = id_de(update, teclados.CB_AG_CX)
        if rid is None:
            await aviso(update)
            return ConversationHandler.END
        await ack(update)
        lista = lista_actual(context)
        context.user_data.pop(MOD, None)  # type: ignore[union-attr]
        try:
            ctx = await resolver_contexto(identidad, update, context)
            r = await ejecutar(reservas.preparar_cancelacion_negocio, rid, ctx)  # exige administrador
            d = await ejecutar(reservas.obtener_reserva_de_agenda, ctx, rid)  # nombre del cliente (AC-008-14)
        except NoEncontrado:
            await reserva_ajena(update, context, lista)
            return ConversationHandler.END
        except ReservaNoModificable as exc:  # en atencion, finalizada o ya cancelada (P08-07)
            await responder(update, mensaje_de_error(exc), teclados.ag_fin(lista))
            return ConversationHandler.END
        except Exception as exc:
            await error(update, exc, f"{teclados.CB_AG_CX}{rid}")
            return ConversationHandler.END
        navegacion.iniciar_flujo(context, mensajes.CANCELADO_SIN_CAMBIOS, detalle_de(lista, rid))
        await responder(
            update,
            mensajes.ag_cx_resumen(
                d.cliente_nombre, r.servicio_nombre, r.tipo_vehiculo_nombre, _local(r.inicio, r.zona_horaria),
                r.precio,
            ),
            teclados.ag_cx_confirmar(str(rid)),
        )
        return ConversationHandler.END

    async def cx_confirmar(update: Update, context: Ctx) -> int:
        rid = id_de(update, teclados.CB_AG_COK)
        if rid is None:
            await aviso(update)
            return ConversationHandler.END
        await ack(update)
        lista = lista_actual(context)
        reintento = teclados.reintentar(f"{teclados.CB_AG_COK}{rid}")
        try:
            ctx = await resolver_contexto(identidad, update, context)
            res = await ejecutar(reservas.confirmar_cancelacion_negocio, rid, ctx)
        except NoEncontrado:
            await reserva_ajena(update, context, lista)
            return ConversationHandler.END
        except ErrorDominio as exc:
            if exc.codigo == "error_guardado":  # AC-008-16: la reserva queda intacta
                await responder(update, mensajes.AG_CX_ERROR_GUARDADO, reintento)
            else:
                await responder(update, mensaje_de_error(exc), teclados.ag_fin(lista))
            return ConversationHandler.END
        except Exception as exc:
            log.error("fallo al cancelar (administrador): %s", type(exc).__name__)
            await responder(update, mensajes.AG_CX_ERROR_GUARDADO, reintento)
            return ConversationHandler.END
        r = res.reserva
        context.user_data.pop(MOD, None)  # type: ignore[union-attr]
        navegacion.pantalla(context, detalle_de(lista, rid))  # Cancelar sube a la agenda
        await responder(
            update,
            mensajes.ag_cx_hecha(r.servicio_nombre, _local(r.inicio, r.zona_horaria), res.ya_cancelada),
            teclados.ag_fin(lista),
        )
        if not res.ya_cancelada:  # SPEC-005: aviso de cancelacion al cliente (AC-008-17)
            await pedir_aviso(None if notificaciones is None else notificaciones.al_cancelar, ctx, r.id)
        return ConversationHandler.END

    # ------------------------------------------------------------------ Cancelar: destino de cada pantalla
    async def volver_a(update: Update, context: Ctx, destino: str) -> None:
        if destino.startswith("ag:ver|"):
            _, lista, rid = destino.split("|")
            await mostrar_detalle(update, context, UUID(rid), lista)
        elif destino.startswith(teclados.CB_AG_DIA):
            texto, _, pagina = destino.removeprefix(teclados.CB_AG_DIA).partition(":")
            await mostrar_agenda(update, context, date.fromisoformat(texto), int(pagina or 0))
        else:  # ag:hoy y cualquier otro
            await mostrar_agenda(update, context, None, 0)

    navegacion.registrar_principal(identidad)
    navegacion.registrar(("ag",), volver_a)

    async def cancelar(update: Update, context: Ctx) -> int:
        await ack(update)
        await navegacion.cancelar(update, context)
        return ConversationHandler.END

    def cb(fn: Any, patron: str) -> CallbackQueryHandler:
        return CallbackQueryHandler(navegacion.entrada("ag", fn), pattern=patron)

    acciones = [
        cb(hoy, f"^{teclados.CB_AG_HOY}$"),
        cb(dia, f"^{teclados.CB_AG_DIA}\\d{{4}}-\\d{{2}}-\\d{{2}}:\\d{{1,6}}$"),
        cb(otra_fecha, f"^{teclados.CB_AG_OTRA}$"),
        cb(ver, f"^{teclados.CB_AG_VER}{_UUID_RE}$"),
        cb(iniciar, f"^{teclados.CB_AG_INI}{_UUID_RE}$"),
        cb(finalizar, f"^{teclados.CB_AG_FIN}{_UUID_RE}$"),
        # SPEC-008 (administrador)
        cb(mod_iniciar, f"^{teclados.CB_AG_MOD}{_UUID_RE}$"),
        cb(mod_fechas_pagina, f"^{teclados.CB_AG_MFECHA_PAG}\\d{{1,6}}$"),
        cb(mod_fecha_elegida, f"^{teclados.CB_AG_MFECHA}\\d{{4}}-\\d{{2}}-\\d{{2}}$"),
        cb(mod_horas_pagina, f"^{teclados.CB_AG_HORA_PAG}\\d{{1,6}}$"),
        cb(mod_hora_elegida, f"^{teclados.CB_AG_HORA}\\d{{4}}$"),
        cb(mod_alternativa, f"^{teclados.CB_AG_ALT}\\d{{1,2}}$"),
        cb(mod_confirmar, f"^{teclados.CB_AG_MOK}{_UUID_RE}:\\d{{12}}$"),
        cb(cx_pedir, f"^{teclados.CB_AG_CX}{_UUID_RE}$"),
        cb(cx_confirmar, f"^{teclados.CB_AG_COK}{_UUID_RE}$"),
    ]
    conv = ConversationHandler(
        name="ag",
        entry_points=acciones,
        states={FECHA: [MessageHandler(filters.TEXT & ~filters.COMMAND, fecha_recibida), *acciones]},
        fallbacks=[cb(cancelar, f"^{teclados.CB_CANCELAR}$"), CommandHandler("cancelar", cancelar)],
    )
    return [conv]


def _local(dt: datetime, zona: str) -> datetime:
    return dt.astimezone(ZoneInfo(zona))


def _entero(texto: str) -> int:
    try:
        return max(int(texto), 0)
    except ValueError:
        return 0
