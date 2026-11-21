"""Utilidades compartidas por las pruebas de SPEC-003 (integracion, concurrencia y rendimiento).
Siembra con SQL directo un lavadero con horario 08:00-18:00 todos los dias, un cliente, un servicio de 60 min
(2 franjas), un tipo de vehiculo y su tarifa; y compone las APIs reales con un reloj falso."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from itertools import count
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from src.bootstrap.container import (
    componer_catalogo,
    componer_configuracion,
    componer_identidad,
    componer_lectura_configuracion,
    componer_reservas,
)
from src.modules.reservas.application import ConfirmarReservaCmd, PrepararReservaCmd
from src.shared.clock import RelojFalso
from src.shared.contexto import Contexto, Rol

ZONA = ZoneInfo("America/Bogota")
# Lunes 2030-03-04 08:00 en Bogota (UTC-5, sin horario de verano)
AHORA = datetime(2030, 3, 4, 13, 0, tzinfo=UTC)
PRECIO = Decimal("50000.00")
_TG = count(970_000_000 + (uuid4().int % 1_000_000) * 1000)


def local(dias: int, hora: int, minuto: int = 0, base: datetime = AHORA) -> datetime:
    """Instante a `hora:minuto` de Bogota, `dias` despues de la fecha local de `base`."""
    fecha = (base.astimezone(ZONA) + timedelta(days=dias)).date()
    return datetime.combine(fecha, time(hora, minuto), tzinfo=ZONA)


def token() -> str:
    return uuid4().hex


@dataclass
class Escenario:
    engine: Engine
    sf: sessionmaker[Session]
    lav: UUID
    reloj: RelojFalso
    reservas: object
    catalogo: object
    configuracion: object
    identidad: object
    cliente: Contexto
    servicio: UUID
    tipo: UUID
    telegram_ids: list[int] = field(default_factory=list)
    lavaderos: list[UUID] = field(default_factory=list)

    # ---- siembra
    def _uno(self, sql: str, **p: object) -> UUID:
        with self.engine.begin() as cx:
            return cx.execute(text(sql), p).scalar_one()

    def nuevo_usuario(self, rol: str = "cliente", lav: UUID | None = None) -> Contexto:
        lav = lav or self.lav
        tg = next(_TG)
        self.telegram_ids.append(tg)
        uid = self._uno("INSERT INTO usuario (telegram_id, nombre) VALUES (:t, 'U') RETURNING id", t=tg)
        self._uno("INSERT INTO membresia (usuario_id, lavadero_id, rol) VALUES (:u, :l, :r) RETURNING id",
                  u=uid, l=lav, r=rol)
        return Contexto(uid, lav, Rol(rol))

    def nuevo_servicio(self, duracion: int = 60, activo: bool = True, lav: UUID | None = None) -> UUID:
        return self._uno(
            "INSERT INTO servicio (lavadero_id, nombre, duracion_min, activo) VALUES (:l, 'Srv', :d, :a) RETURNING id",
            l=lav or self.lav, d=duracion, a=activo)

    def nuevo_tipo(self, activo: bool = True, lav: UUID | None = None) -> UUID:
        return self._uno(
            "INSERT INTO tipo_vehiculo (lavadero_id, nombre, activo) VALUES (:l, 'Tipo', :a) RETURNING id",
            l=lav or self.lav, a=activo)

    def tarifa(self, servicio: UUID, tipo: UUID, precio: int = 50000, lav: UUID | None = None) -> None:
        with self.engine.begin() as cx:
            cx.execute(text(
                "INSERT INTO tarifa (lavadero_id, servicio_id, tipo_vehiculo_id, precio) VALUES (:l,:s,:t,:p) "
                "ON CONFLICT (servicio_id, tipo_vehiculo_id) DO UPDATE SET precio = :p"),
                {"l": lav or self.lav, "s": servicio, "t": tipo, "p": precio})

    def otro_lavadero(self, puestos: int = 1) -> UUID:
        lav = _crear_lavadero(self.engine, puestos)
        self.lavaderos.append(lav)
        return lav

    def sql(self, sql: str, **p: object) -> None:
        with self.engine.begin() as cx:
            cx.execute(text(sql), p)

    def escalar(self, sql: str, **p: object) -> object:
        with self.engine.connect() as cx:
            return cx.execute(text(sql), p).scalar_one()

    def total_reservas(self, lav: UUID | None = None) -> int:
        return int(self.escalar("SELECT count(*) FROM reserva WHERE lavadero_id = :l", l=lav or self.lav))  # type: ignore[arg-type]

    def reservar_directo(self, inicio: datetime, franjas: int = 2, cliente: Contexto | None = None) -> None:
        """Inserta una reserva activa sin pasar por los casos de uso (ocupa cupo)."""
        c = cliente or self.nuevo_usuario()
        mem = self.escalar("SELECT id FROM membresia WHERE usuario_id=:u AND lavadero_id=:l", u=c.usuario_id, l=c.lavadero_id)
        self.sql(
            "INSERT INTO reserva (lavadero_id, cliente_membresia_id, servicio_id, tipo_vehiculo_id, inicio, fin, "
            "franjas, duracion_minutos, precio, estado, clave_idempotencia) VALUES (:l, :m, :s, :t, :i, :f, :n, :d, "
            "50000, 'confirmada', :c)",
            l=self.lav, m=mem, s=self.servicio, t=self.tipo, i=inicio, f=inicio + timedelta(minutes=30 * franjas),
            n=franjas, d=30 * franjas, c="dir-" + uuid4().hex)

    # ---- atajos de casos de uso
    def preparar(self, inicio: datetime, observaciones: str | None = None, ctx: Contexto | None = None,
                 servicio: UUID | None = None, tipo: UUID | None = None):
        return self.reservas.preparar_reserva(  # type: ignore[attr-defined]
            PrepararReservaCmd(servicio or self.servicio, tipo or self.tipo, inicio, observaciones),
            ctx or self.cliente)

    def confirmar(self, inicio: datetime, tok: str | None = None, observaciones: str | None = None,
                  ctx: Contexto | None = None, servicio: UUID | None = None, tipo: UUID | None = None):
        return self.reservas.confirmar_reserva(  # type: ignore[attr-defined]
            ConfirmarReservaCmd(token() if tok is None else tok, servicio or self.servicio, tipo or self.tipo, inicio, observaciones),
            ctx or self.cliente)

    def limpiar(self) -> None:
        with self.engine.begin() as cx:
            for lav in self.lavaderos:
                for t in ("historial_estado", "recordatorio", "reserva", "tarifa", "servicio", "tipo_vehiculo",
                          "horario_atencion", "membresia"):
                    cx.execute(text(f"DELETE FROM {t} WHERE lavadero_id = :l"), {"l": lav})
                cx.execute(text("DELETE FROM lavadero WHERE id = :l"), {"l": lav})
            if self.telegram_ids:
                cx.execute(text("DELETE FROM usuario WHERE telegram_id = ANY(:t)"), {"t": self.telegram_ids})


def _crear_lavadero(engine: Engine, puestos: int) -> UUID:
    with engine.begin() as cx:
        lav = cx.execute(text("INSERT INTO lavadero (nombre, puestos) VALUES ('S003', :p) RETURNING id"),
                         {"p": puestos}).scalar_one()
        for d in range(7):
            cx.execute(text("INSERT INTO horario_atencion (lavadero_id, dia_semana, apertura, cierre) "
                            "VALUES (:l, :d, '08:00', '18:00')"), {"l": lav, "d": d})
    return lav


def crear_escenario(engine: Engine, puestos: int = 1, reloj: RelojFalso | None = None,
                    sf: sessionmaker[Session] | None = None) -> Escenario:
    lav = _crear_lavadero(engine, puestos)
    sf = sf or sessionmaker(engine, expire_on_commit=False)
    reloj = reloj or RelojFalso(AHORA)
    lectura = componer_lectura_configuracion(sf)
    ident = componer_identidad(sf, lectura)
    cfg = componer_configuracion(sf, ident, lectura)
    cat = componer_catalogo(sf, ident)
    api = componer_reservas(sf, ident, cat, cfg, reloj)
    esc = Escenario(engine, sf, lav, reloj, api, cat, cfg, ident, Contexto(uuid4(), lav, Rol.CLIENTE),
                    uuid4(), uuid4())
    esc.lavaderos.append(lav)
    esc.cliente = esc.nuevo_usuario()
    esc.servicio = esc.nuevo_servicio()
    esc.tipo = esc.nuevo_tipo()
    esc.tarifa(esc.servicio, esc.tipo)
    return esc
