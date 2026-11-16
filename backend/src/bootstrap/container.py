"""Composicion manual de dependencias (sin contenedor DI). Los modulos agregan aqui sus casos de uso."""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from src.bootstrap.config import Config, cargar_config
from src.modules.identidad_acceso.application import (
    Autorizacion,
    IdentidadApi,
    IniciarBot,
    ObtenerMiId,
    RegistrarCliente,
    ResolverContexto,
)
from src.modules.identidad_acceso.application.demo import CambiarRolDemo
from src.modules.identidad_acceso.infrastructure.demo_sql import MembresiaDemoSql
from src.modules.identidad_acceso.infrastructure.sql import IdentidadUowSql
from src.shared.clock import Clock, RelojSistema


def crear_engine(config: Config) -> Engine:
    return create_engine(config.database_url, pool_pre_ping=True)


@dataclass
class Aplicacion:
    config: Config
    engine: Engine
    session_factory: sessionmaker[Session]
    reloj: Clock
    identidad: IdentidadApi
    cambiar_rol_demo: CambiarRolDemo | None = None  # solo si DEMO_MODE=true
    # Specs posteriores: casos de uso por modulo (identidad, catalogo, reservas, ...).


def componer_identidad(sf: sessionmaker[Session]) -> IdentidadApi:
    def uow() -> IdentidadUowSql:
        return IdentidadUowSql(sf)

    return IdentidadApi(
        iniciar_bot=IniciarBot(uow),
        registrar_cliente=RegistrarCliente(uow),
        resolver_contexto=ResolverContexto(uow),
        obtener_mi_id=ObtenerMiId(),
        autorizacion=Autorizacion(uow),
    )


def componer(config: Config | None = None, reloj: Clock | None = None) -> Aplicacion:
    config = config or cargar_config()
    engine = crear_engine(config)
    sf = sessionmaker(engine, expire_on_commit=False)
    cambiar_rol_demo = (
        CambiarRolDemo(MembresiaDemoSql(sf), True, config.demo_lavadero_id)
        if config.demo_mode
        else None
    )
    return Aplicacion(
        config=config,
        engine=engine,
        session_factory=sf,
        identidad=componer_identidad(sf),
        cambiar_rol_demo=cambiar_rol_demo,
        reloj=reloj or RelojSistema(),
    )
