"""Textos de usuario (espanol, simples y cortos)."""
from __future__ import annotations

from src.shared.contexto import Rol

PEDIR_NOMBRE = "Hola. Para registrarte escribe tu nombre."
CANCELADO = "Listo, cancelado. Para empezar de nuevo usa el enlace del lavadero."
PROXIMAMENTE = "Esta opcion estara disponible pronto."
SIN_ENLACE = "Usa el enlace del lavadero para empezar."
NOMBRE_NO_TEXTO = "Escribe tu nombre con texto, por favor."
SERVICIO_NO_DISPONIBLE = "El servicio no esta disponible en este momento. Intenta de nuevo en unos minutos."
REINTENTAR_NOMBRE = "No pudimos registrarte por un problema temporal. Envia tu nombre para reintentar."

_ROLES = {Rol.CLIENTE: "cliente", Rol.EMPLEADO: "empleado", Rol.ADMINISTRADOR: "administrador"}

MENU: dict[Rol, list[tuple[str, str]]] = {
    Rol.CLIENTE: [
        ("reservar", "Reservar turno"),
        ("mis_reservas", "Mis reservas"),
        ("tarifas", "Ver servicios y tarifas"),
    ],
    Rol.EMPLEADO: [
        ("agenda", "Agenda del dia"),
        ("atencion", "Atender reservas"),
    ],
    Rol.ADMINISTRADOR: [
        ("agenda", "Agenda del dia"),
        ("servicios", "Servicios y tarifas"),
        ("horarios", "Horarios y puestos"),
        ("empleados", "Empleados"),
        ("reportes", "Reportes"),
    ],
}


def bienvenida(nombre: str | None, rol: Rol, nuevo: bool = False) -> str:
    if nuevo and nombre:
        saludo = f"Listo, {nombre}. Quedaste registrado."
    elif nombre:
        saludo = f"Hola, {nombre}."
    else:
        saludo = "Hola."
    return f"{saludo} Tu rol en este lavadero es {_ROLES[rol]}. Elige una opcion:"


def mi_id(telegram_id: int) -> str:
    return (
        f"Tu ID de Telegram es: {telegram_id}\n"
        "Entregalo al administrador del lavadero si te va a vincular como empleado."
    )
