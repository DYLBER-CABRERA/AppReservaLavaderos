"""Arranque del bot: `python -m src.bootstrap` (long polling)."""
from __future__ import annotations

import logging
import sys

from src.bootstrap.container import componer
from src.interfaces.telegram.app import ejecutar_polling


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # las URLs de httpx incluyen el token
    app = componer()
    token = app.config.telegram_bot_token.get_secret_value()
    if not token:
        print("Falta TELEGRAM_BOT_TOKEN en el .env", file=sys.stderr)
        return 1
    ejecutar_polling(
        token, app.identidad, app.cambiar_rol_demo, app.configuracion, app.catalogo, app.reservas, app.reloj,
        notificaciones=app.notificaciones,  # SPEC-005: avisos y job (P05-10)
        consultas=app.consultas,  # SPEC-014: reportes
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
