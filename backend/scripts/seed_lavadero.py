"""Crea un lavadero y su administrador inicial (BR-17, BR-19).

Uso: python scripts/seed_lavadero.py --telegram-id 123456789 [--nombre "Lavadero X"]
     [--nombre-admin "Admin"] [--zona-horaria America/Bogota]
Si el telegram_id ya existe como usuario se reutiliza (un usuario puede administrar varios lavaderos).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import Engine, text  # noqa: E402

from src.bootstrap.container import componer  # noqa: E402


def sembrar(engine: Engine, telegram_id: int, nombre: str, nombre_admin: str, zona: str) -> tuple[str, str]:
    with engine.begin() as cx:
        lav = cx.execute(
            text("INSERT INTO lavadero (nombre, zona_horaria) VALUES (:n, :z) RETURNING id"),
            {"n": nombre, "z": zona},
        ).scalar_one()
        usr = cx.execute(
            text(
                "INSERT INTO usuario (telegram_id, nombre) VALUES (:t, :n) "
                "ON CONFLICT (telegram_id) DO UPDATE SET telegram_id = EXCLUDED.telegram_id "
                "RETURNING id"
            ),
            {"t": telegram_id, "n": nombre_admin},
        ).scalar_one()
        cx.execute(
            text(
                "INSERT INTO membresia (usuario_id, lavadero_id, rol, activo) "
                "VALUES (:u, :l, 'administrador', true)"
            ),
            {"u": usr, "l": lav},
        )
    return str(lav), str(usr)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--telegram-id", type=int, required=True)
    p.add_argument("--nombre", default="Lavadero Demo")
    p.add_argument("--nombre-admin", default="Administrador")
    p.add_argument("--zona-horaria", default="America/Bogota")
    a = p.parse_args()
    app = componer()
    lav, _ = sembrar(app.engine, a.telegram_id, a.nombre, a.nombre_admin, a.zona_horaria)
    print(f"Lavadero creado: {lav}")
    print(f"Enlace de inicio: https://t.me/<BOT>?start={lav}")


if __name__ == "__main__":
    main()
