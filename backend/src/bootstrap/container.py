"""Composicion manual de dependencias (sin contenedor DI). Los modulos agregan aqui sus casos de uso."""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from src.bootstrap.config import Config, cargar_config
from src.shared.clock import Clock, RelojSistema


def crear_engine(config: Config) -> Engine:
    return create_engine(config.database_url, pool_pre_ping=True)


@dataclass
class Aplicacion:
    config: Config
    engine: Engine
    session_factory: sessionmaker[Session]
    reloj: Clock
    # Specs posteriores: casos de uso por modulo (identidad, catalogo, reservas, ...).


def componer(config: Config | None = None, reloj: Clock | None = None) -> Aplicacion:
    config = config or cargar_config()
    engine = crear_engine(config)
    return Aplicacion(
        config=config,
        engine=engine,
        session_factory=sessionmaker(engine, expire_on_commit=False),
        reloj=reloj or RelojSistema(),
    )
