"""Captura las conversaciones del video de demostracion (docs/video).

Ejecuta los handlers REALES de Telegram (arnes `backend/tests/lote_c_helpers.BotC` mas /start), los casos de
uso reales y PostgreSQL, con un reloj falso. Todo ocurre en una base de datos TEMPORAL que se crea en el
mismo servidor, migra con Alembic y borra al terminar (tambien si falla). La base original solo se lee, para
comprobar que no cambio.

Uso (desde la raiz del repo, con el Python de backend/.venv):
    python docs/video/capturar_escenas.py                      # captura todo
    python docs/video/capturar_escenas.py --solo-incrustar     # solo regenera escenas.js

Salidas: escenas.json, timeline.json (las duraciones y titulos ya editados NO se sobrescriben) y escenas.js
(copia de ambos para que simulador.html funcione abierto con doble clic).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

AQUI = Path(__file__).resolve().parent
BACKEND = AQUI.parents[1] / "backend"
ESCENAS = AQUI / "escenas.json"
TIMELINE = AQUI / "timeline.json"
INCRUSTADO = AQUI / "escenas.js"
PREFIJO_BD = "video_demo_tmp_"
UUID_RE = re.compile(r"[0-9a-fA-F]{8}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{12}")


# ============================================================ timeline e incrustado (sin base de datos)
def duracion_sugerida(escena: dict) -> float:
    """Misma ponderacion que usa simulador.html para repartir el tiempo entre los pasos."""
    total = 1.0
    for p in escena["pasos"]:
        if p["t"] == "usuario":
            total += 0.9 + 0.05 * len(p["texto"])
        elif p["t"] == "toca":
            total += 1.3
        elif p["t"] == "bot":
            total += 0.8 + min(4.0, 0.8 + 0.012 * len(p["texto"]))
        elif p["t"] == "fecha":
            total += 0.6
        else:
            total += 2.0
    return float(round(total + 1.0))


def actualizar_timeline(escenas: list[dict]) -> list[dict]:
    previas: dict[str, dict] = {}
    if TIMELINE.exists():
        previas = {e["id"]: e for e in json.loads(TIMELINE.read_text(encoding="utf-8"))["escenas"]}
    ids = [e["id"] for e in escenas]
    salida = []
    for e in escenas:
        base = {"id": e["id"], "rol": e["rol"], "titulo": e["titulo"], "duracion": duracion_sugerida(e)}
        base.update(previas.get(e["id"], {}))  # lo editado a mano gana
        salida.append(base)
    if previas:  # respeta el orden elegido a mano; las escenas nuevas van al final
        orden = [i for i in previas if i in ids]
        orden += [i for i in ids if i not in orden]
        salida.sort(key=lambda x: orden.index(x["id"]))
    return salida


def escribir_json(ruta: Path, dato: Any) -> None:
    ruta.write_text(json.dumps(dato, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def incrustar() -> None:
    escenas = json.loads(ESCENAS.read_text(encoding="utf-8"))
    timeline = json.loads(TIMELINE.read_text(encoding="utf-8")) if TIMELINE.exists() else None
    if timeline is None:
        timeline = {"escenas": actualizar_timeline(escenas["escenas"])}
        escribir_json(TIMELINE, timeline)
    ids = {e["id"] for e in escenas["escenas"]}
    for e in timeline["escenas"]:
        if e["id"] not in ids:
            raise SystemExit(f"timeline.json: la escena {e['id']!r} no existe en escenas.json")
        if not isinstance(e["duracion"], (int, float)) or e["duracion"] <= 0:
            raise SystemExit(f"timeline.json: duracion invalida en {e['id']!r}")
    INCRUSTADO.write_text(
        "// Generado por capturar_escenas.py a partir de escenas.json y timeline.json. No editar.\n"
        f"window.ESCENAS = {json.dumps(escenas, ensure_ascii=False)};\n"
        f"window.TIMELINE = {json.dumps(timeline, ensure_ascii=False)};\n",
        encoding="utf-8", newline="\n")
    total = sum(e["duracion"] for e in timeline["escenas"])
    print(f"escenas.js generado: {len(timeline['escenas'])} escenas, {total:g} s")


# ====================================================================== base de datos temporal
def foto_base(url: Any) -> dict[str, tuple[int, str]]:
    """(filas, huella) por tabla, en una conexion de SOLO LECTURA."""
    from sqlalchemy import create_engine, text

    eng = create_engine(url, connect_args={"options": "-c default_transaction_read_only=on"})
    try:
        with eng.connect() as cx:
            tablas = cx.execute(text(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1")).scalars().all()
            huella = "SELECT count(*), md5(coalesce(string_agg(x::text, '|' ORDER BY x::text), '')) FROM "
            return {t: tuple(cx.execute(text(f'{huella}"{t}" x')).one()) for t in tablas}
    finally:
        eng.dispose()


def capturar_con_base_temporal() -> None:
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(BACKEND))
    from alembic import command
    from alembic.config import Config as AlembicConfig
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url
    from src.bootstrap.config import cargar_config

    original = make_url(cargar_config().database_url)
    if original.host == "localhost":
        original = original.set(host="127.0.0.1")
    nombre = PREFIJO_BD + uuid.uuid4().hex[:10]
    assert original.database != nombre
    temporal = original.set(database=nombre)
    antes = foto_base(original)

    admin = create_engine(original.set(database="postgres"), isolation_level="AUTOCOMMIT")
    creada = False
    previa = os.environ.get("DATABASE_URL")
    try:
        with admin.connect() as cx:
            cx.execute(text(f'CREATE DATABASE "{nombre}"'))
        creada = True
        print(f"base temporal creada: {nombre}")
        os.environ["DATABASE_URL"] = temporal.render_as_string(hide_password=False)
        cargar_config.cache_clear()
        if make_url(cargar_config().database_url).database != nombre:  # antes de migrar
            raise RuntimeError("la configuracion no apunta a la base temporal; no se migra")
        ini = AlembicConfig(str(BACKEND / "alembic.ini"))
        ini.set_main_option("script_location", str(BACKEND / "migrations"))
        command.upgrade(ini, "head")
        engine = create_engine(temporal)
        try:
            with engine.connect() as cx:
                if cx.execute(text("SELECT current_database()")).scalar_one() != nombre:
                    raise RuntimeError("conexion fuera de la base temporal")
            escenas = capturar(engine)
        finally:
            engine.dispose()
        guardar(escenas)
    finally:
        if previa is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = previa
        cargar_config.cache_clear()
        if creada:
            assert nombre.startswith(PREFIJO_BD) and nombre != original.database
            with admin.connect() as cx:
                cx.execute(text(f'DROP DATABASE "{nombre}" WITH (FORCE)'))
                quedan = cx.execute(text("SELECT count(*) FROM pg_database WHERE datname = :n"),
                                    {"n": nombre}).scalar_one()
            print(f"base temporal borrada: {nombre} (quedan {quedan})")
        admin.dispose()
        despues = foto_base(original)
        print("base original (solo lectura), filas antes -> despues:")
        for t in sorted(set(antes) | set(despues)):
            a, d = antes.get(t, (0, "")), despues.get(t, (0, ""))
            print(f"  {t}: {a[0]} -> {d[0]} {'igual' if a == d else 'CAMBIO'}")
        print("base original sin cambios" if antes == despues else
              "AVISO: la base original cambio durante la captura (revisar si el bot estaba en uso)")


def guardar(escenas: list[dict]) -> None:
    dato = {"lavadero": "Lavadero El Brillo", "escenas": escenas}
    crudo = json.dumps(dato, ensure_ascii=False)
    if UUID_RE.search(crudo):
        raise RuntimeError("hay un identificador interno en las escenas")
    escribir_json(ESCENAS, dato)
    escribir_json(TIMELINE, {"escenas": actualizar_timeline(escenas)})
    incrustar()


# ====================================================================== captura
def capturar(engine: Any) -> list[dict]:
    from sqlalchemy import text
    from src.interfaces.telegram import mensajes
    from src.interfaces.telegram.handlers.comun import crear_handlers
    from src.shared.clock import RelojFalso
    from src.shared.contexto import Contexto, Rol
    from telegram.ext import ConversationHandler
    from tests.helpers_telegram import normalizar_texto
    from tests.lote_a_helpers import _Estados, membresia_de, reserva
    from tests.lote_c_helpers import BotC, TelegramFalso, notificaciones_de, pendientes, tick
    from tests.spec003_helpers import crear_escenario

    zona = ZoneInfo("America/Bogota")

    def en(dia: int, hora: int, minuto: int = 0) -> datetime:
        return datetime(2026, 12, dia, hora, minuto, tzinfo=zona)

    AHORA = en(7, 8)  # lunes 07/12/2026 08:00
    reloj = RelojFalso(AHORA)
    esc = crear_escenario(engine, puestos=2, reloj=reloj)
    try:
        # ---------------------------------------------------------- siembra (datos ficticios)
        esc.sql("UPDATE lavadero SET nombre = 'Lavadero El Brillo' WHERE id = :l", l=esc.lav)
        # se quitan el cliente y el catalogo genericos del arnes
        for t in ("tarifa", "servicio", "tipo_vehiculo", "membresia"):
            esc.sql(f"DELETE FROM {t} WHERE lavadero_id = :l", l=esc.lav)
        esc.sql("DELETE FROM usuario WHERE telegram_id = ANY(:t)", t=esc.telegram_ids)

        def persona(nombre: str, rol: Rol, tid: int) -> Contexto:
            uid = esc._uno("INSERT INTO usuario (telegram_id, nombre) VALUES (:t, :n) RETURNING id",
                           t=tid, n=nombre)
            esc._uno("INSERT INTO membresia (usuario_id, lavadero_id, rol) VALUES (:u, :l, :r) RETURNING id",
                     u=uid, l=esc.lav, r=rol.value)
            esc.telegram_ids.append(tid)
            return Contexto(uid, esc.lav, rol)

        TID_CLIENTE, TID_EMPLEADO, TID_ADMIN, TID_NUEVO = 100000001, 100000002, 100000003, 100000004
        persona("Carlos Ruiz", Rol.EMPLEADO, TID_EMPLEADO)
        persona("Marta Díaz", Rol.ADMINISTRADOR, TID_ADMIN)
        andres = persona("Andrés Mora", Rol.CLIENTE, 100000011)
        sofia = persona("Sofía Peña", Rol.CLIENTE, 100000012)
        julian = persona("Julián Vega", Rol.CLIENTE, 100000013)
        esc.telegram_ids += [TID_CLIENTE, TID_NUEVO]

        def servicio(nombre: str, minutos: int, desc: str) -> uuid.UUID:
            return esc._uno(
                "INSERT INTO servicio (lavadero_id, nombre, descripcion, duracion_min, activo) "
                "VALUES (:l, :n, :d, :m, true) RETURNING id", l=esc.lav, n=nombre, d=desc, m=minutos)

        def tipo(nombre: str) -> uuid.UUID:
            return esc._uno("INSERT INTO tipo_vehiculo (lavadero_id, nombre, activo) VALUES (:l, :n, true) "
                            "RETURNING id", l=esc.lav, n=nombre)

        basico = servicio("Lavado básico", 30, "Exterior con shampoo y secado.")
        completo = servicio("Lavado completo", 60, "Exterior, aspirado y limpieza de tablero.")
        polichado = servicio("Polichado", 90, "Brillado de pintura a máquina.")
        carro, camioneta, moto = tipo("Automóvil"), tipo("Camioneta"), tipo("Moto")
        for s, precios in ((basico, (20000, 25000, 12000)), (completo, (35000, 45000, 20000)),
                           (polichado, (70000, 90000, None))):
            for t, p in zip((carro, camioneta, moto), precios, strict=True):
                if p is not None:
                    esc.tarifa(s, t, p)
        esc.servicio, esc.tipo = completo, carro

        def agendar(cli: Contexto, inicio: datetime, srv: uuid.UUID, tip: uuid.UUID) -> None:
            esc.confirmar(inicio, ctx=cli, servicio=srv, tipo=tip)

        agendar(andres, en(7, 10), completo, camioneta)
        agendar(sofia, en(7, 11, 30), basico, moto)
        agendar(julian, en(7, 15), polichado, carro)
        agendar(andres, en(8, 9), basico, carro)
        agendar(sofia, en(11, 10), completo, carro)
        agendar(julian, en(11, 10), basico, camioneta)
        # historia de la semana anterior para Reportes
        for cli, inicio, srv, tip, precio, dur, estado in (
            (andres, en(1, 9), completo, carro, 35000, 60, "finalizada"),
            (sofia, en(1, 14), basico, moto, 12000, 30, "finalizada"),
            (julian, en(2, 10), polichado, camioneta, 90000, 90, "finalizada"),
            (andres, en(3, 11), completo, camioneta, 45000, 60, "finalizada"),
            (sofia, en(4, 9), completo, carro, 35000, 60, "cancelada"),
            (julian, en(5, 16), basico, carro, 20000, 30, "finalizada"),
        ):
            rid_previa = reserva(esc, cli, inicio, estado=estado, srv=srv, tip=tip, precio=precio, dur=dur)
            if estado == "cancelada":  # con responsable, como la deja el caso de uso (Reportes lo distingue)
                esc.sql(
                    "INSERT INTO historial_estado (lavadero_id, reserva_id, estado_anterior, estado_nuevo, "
                    "responsable_membresia_id, fecha) VALUES (:l, :r, 'confirmada', 'cancelada', :m, :f)",
                    l=esc.lav, r=rid_previa, m=membresia_de(esc, cli), f=inicio - timedelta(hours=5))

        notif = notificaciones_de(esc)
        telegram = TelegramFalso()
        escenas: list[dict] = []
        chats: dict[int, dict] = {}

        class Chat(BotC):
            """BotC + /start (registro de `app.py`) que graba cada interaccion."""

            def __init__(self, tid: int) -> None:
                super().__init__(esc, tid, {}, lav=esc.lav)
                self.data.clear()  # el lavadero activo lo fija /start, como en la app
                self.payload: list[str] = []
                registro, *resto = crear_handlers(esc.identidad)
                for hh in [*registro.entry_points, *registro.fallbacks]:
                    if "start" in getattr(hh, "commands", ()):
                        hh.callback = self._con_payload(hh.callback)
                self.handlers[:0] = [registro, *resto]
                convs = [h for h in self.handlers if isinstance(h, ConversationHandler)]
                self.estados = _Estados(convs, (tid, tid))
                chats[tid] = {"n": 0, "teclados": []}

            def _con_payload(self, real: Any) -> Any:
                async def callback(update: Any, context: Any) -> Any:
                    context.args = self.payload
                    return await real(update, context)

                return callback

            def hora(self) -> str:
                return f"{reloj.ahora().astimezone(zona):%H:%M}"

            def mensaje(self, texto: str, markup: Any = None, **extra: Any) -> None:
                estado = chats[self.tid]
                estado["n"] += 1
                filas = markup.inline_keyboard if markup else []
                paso = {"t": "bot", "id": estado["n"], "texto": str(texto), "hora": self.hora(),
                        "teclado": [[str(b.text) for b in f] for f in filas], **extra}
                if filas:
                    estado["teclados"].append((estado["n"], filas))
                escenas[-1]["pasos"].append(paso)

            def _respuestas(self) -> None:
                if self.query is not None and self.msg.text is None:
                    for c in self.query.answer.call_args_list:
                        if c.args and c.args[0]:
                            escenas[-1]["pasos"].append({"t": "toast", "texto": str(c.args[0]),
                                                         "alerta": bool(c.kwargs.get("show_alert"))})
                assert self.msg.reply_text.call_count or self.query.answer.call_count, "sin respuesta"
                for c in self.msg.reply_text.call_args_list:
                    self.mensaje(c.args[0], c.kwargs.get("reply_markup"))

            def dice(self, texto: str, payload: list[str] | None = None) -> None:
                self.payload = payload or []
                escenas[-1]["pasos"].append({"t": "usuario", "texto": texto, "hora": self.hora()})
                self.escribe(texto)
                self._respuestas()

            def pulsa(self, etiqueta: str) -> None:
                """Toca el boton mas reciente cuya etiqueta contiene `etiqueta` (sin emojis ni tildes)."""
                buscada = normalizar_texto(etiqueta).casefold()
                for mid, filas in reversed(chats[self.tid]["teclados"]):
                    for i, f in enumerate(filas):
                        for j, b in enumerate(f):
                            if buscada in normalizar_texto(b.text).casefold():
                                escenas[-1]["pasos"].append(
                                    {"t": "toca", "msg": mid, "fila": i, "col": j, "etiqueta": str(b.text)})
                                self.toca(b.callback_data)
                                self._respuestas()
                                return
                visibles = [str(b.text) for _, fs in chats[self.tid]["teclados"][-2:] for f in fs for b in f]
                raise AssertionError(f"no hay boton {etiqueta!r}; ultimos: {visibles}")

            def recibe_avisos(self) -> None:
                """Un tick del job real de avisos (SPEC-005) y lo que le llega a este chat."""
                ya = len(telegram.a(self.tid))
                tick(notif, telegram)
                nuevos = telegram.a(self.tid)[ya:]
                assert nuevos, "el job no envio ningun aviso"
                for t in nuevos:
                    self.mensaje(t, origen="aviso")

        def escena(eid: str, rol: str, titulo: str, continua: bool = True) -> None:
            escenas.append({"id": eid, "rol": rol, "titulo": titulo, "continua": continua, "pasos": []})

        def separador() -> None:
            f = reloj.ahora().astimezone(zona)
            escenas[-1]["pasos"].append({"t": "fecha", "texto": mensajes.rv_fecha_larga(f.date())})

        # ---------------------------------------------------------- CLIENTE
        c = Chat(TID_CLIENTE)
        escena("cli-inicio", "cliente", "Primer ingreso con /start", continua=False)
        separador()
        c.dice("/start", payload=[str(esc.lav)])  # en Telegram el enlace del lavadero se ve como "/start"
        c.dice("Laura Gómez")

        escena("cli-tarifas", "cliente", "Ver servicios y tarifas")
        c.pulsa("Ver servicios y tarifas")
        c.pulsa("Lavado completo")
        c.pulsa("Automóvil")

        escena("cli-disponibilidad", "cliente", "Ver disponibilidad")
        c.dice("/start")
        c.pulsa("Ver disponibilidad")
        c.pulsa("Lavado completo")
        c.pulsa("09/12")

        escena("cli-reservar", "cliente", "Reservar un turno")
        c.dice("/start")
        c.pulsa("Reservar turno")
        c.pulsa("Automóvil")
        c.pulsa("Lavado completo")
        c.pulsa("09/12")
        c.pulsa("10:00")
        c.dice("Tiene barro en las llantas, por favor revisarlas.")
        c.pulsa("Confirmar")

        escena("cli-doble-toque", "cliente", "Doble toque en Confirmar: no se duplica")
        c.pulsa("Confirmar")

        escena("cli-aviso", "cliente", "Aviso de confirmación")
        c.recibe_avisos()

        escena("cli-recordatorio", "cliente", "Recordatorio antes de la cita")
        rid = esc.escalar("SELECT r.id FROM reserva r JOIN membresia m ON m.id = r.cliente_membresia_id "
                          "JOIN usuario u ON u.id = m.usuario_id WHERE u.telegram_id = :t", t=TID_CLIENTE)
        reloj.fijar(min(pendientes(esc, rid).values()))  # hora programada del primer recordatorio
        separador()
        c.recibe_avisos()

        escena("cli-mis-reservas", "cliente", "Mis reservas y detalle")
        c.dice("/start")
        c.pulsa("Mis reservas")
        c.pulsa("Próximas")
        c.pulsa("09/12 10:00")

        escena("cli-modificar", "cliente", "Modificar la fecha")
        c.pulsa("Modificar fecha")
        c.pulsa("10/12")
        c.pulsa("11:00")
        c.pulsa("mover")
        c.recibe_avisos()

        escena("cli-cancelar", "cliente", "Cancelar la reserva")
        c.dice("/start")
        c.pulsa("Mis reservas")
        c.pulsa("Próximas")
        c.pulsa("10/12 11:00")
        c.pulsa("Cancelar esta reserva")
        c.pulsa("cancelar reserva")
        c.recibe_avisos()

        # ---------------------------------------------------------- EMPLEADO (mismo dia inicial, 10:00)
        reloj.fijar(en(7, 10))
        e = Chat(TID_EMPLEADO)
        escena("emp-agenda", "empleado", "Agenda del día y detalle", continua=False)
        separador()
        e.dice("/start", payload=[str(esc.lav)])
        e.pulsa("Agenda del día")
        e.pulsa("10:00")

        escena("emp-atencion", "empleado", "Iniciar y finalizar la atención")
        e.pulsa("Iniciar atención")
        reloj.fijar(en(7, 11))
        e.pulsa("Finalizar")

        # ---------------------------------------------------------- ADMINISTRADOR
        reloj.fijar(en(7, 12))
        a = Chat(TID_ADMIN)
        escena("adm-menu", "administrador", "Menú del administrador", continua=False)
        separador()
        a.dice("/start", payload=[str(esc.lav)])

        escena("adm-horarios", "administrador", "Horarios y puestos")
        a.pulsa("Horarios y puestos")
        a.pulsa("Puestos")
        a.dice("1")  # BR-23: advierte el sobrecupo y no cancela nada
        a.pulsa("Guardar")

        escena("adm-tarifas", "administrador", "Servicios y tarifas")
        a.dice("/start")
        a.pulsa("Servicios y tarifas")
        a.pulsa("Tarifas")
        a.pulsa("Polichado")
        a.pulsa("Moto")
        a.dice("40000")
        a.pulsa("Guardar")

        escena("adm-empleados", "administrador", "Empleados")
        a.dice("/start")
        a.pulsa("Empleados")
        a.pulsa("Vincular")
        a.dice(str(TID_NUEVO))
        a.dice("Diana López")
        a.pulsa("Vincular")
        a.dice("/start")
        a.pulsa("Empleados")
        a.pulsa("Ver empleados")

        escena("adm-gestion", "administrador", "Gestionar una reserva desde la agenda")
        a.dice("/start")
        a.pulsa("Agenda del día")
        a.pulsa("15:00")
        a.pulsa("Modificar fecha")
        a.pulsa("08/12")
        a.pulsa("11:00")
        a.pulsa("mover")

        escena("adm-reportes", "administrador", "Reportes: resumen")
        a.dice("/start")
        a.pulsa("Reportes")
        a.pulsa("Últimos 7 días")

        with engine.connect() as cx:  # nada escribio fuera del lavadero temporal
            assert cx.execute(text("SELECT count(*) FROM lavadero")).scalar_one() == 1
        return escenas
    finally:
        # el usuario que creo /start y el vinculado como empleado tambien son del lavadero temporal
        esc.limpiar()
        print("lavadero temporal limpiado")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--solo-incrustar", action="store_true", help="regenera escenas.js sin base de datos")
    if ap.parse_args().solo_incrustar:
        incrustar()
    else:
        capturar_con_base_temporal()


if __name__ == "__main__":
    main()
