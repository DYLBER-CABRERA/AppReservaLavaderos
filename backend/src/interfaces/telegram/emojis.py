"""Emojis de la interfaz de Telegram: el UNICO lugar donde se definen (solo presentacion).

`mensajes.py` y `teclados.py` los usan; los handlers no escriben emojis sueltos. Los mensajes son texto plano
(sin parse_mode). Ojo con BR-21: muchos emojis ocupan 2 unidades UTF-16; ver `mensajes.recortar`.
"""
from __future__ import annotations

# ---------------------------------------------------------------- Botones comunes
CANCELAR = "❌"  # cruz roja
VOLVER = "◀️"  # flecha izquierda
ANTERIOR = "◀️"
SIGUIENTE = "▶️"  # flecha derecha
CONFIRMAR = "✅"  # check verde: Si / Confirmar / Guardar
ACTUALIZAR = "🔄"  # flechas en circulo
OTRO = "🔁"  # repetir: otra fecha, otro periodo, otro servicio...
REINTENTAR = "🔁"
INICIO = "🏠"  # casa: volver al menu
EDITAR = "✏️"  # lapiz
CREAR = "➕"  # signo mas
VER = "📋"  # portapapeles
OMITIR = "⏭️"  # saltar
ACTIVAR = "🔓"  # candado abierto
DESACTIVAR = "🔒"  # candado cerrado
INICIAR = "▶️"
FINALIZAR = "✅"
MODIFICAR_FECHA = "📆"
CANCELAR_RESERVA = "🚫"  # prohibido
CERRADO = "🚫"

# ---------------------------------------------------------------- Temas (menus, titulos y campos)
RESERVAR = "🚗"  # auto
LISTA = "📋"
DISPONIBILIDAD = "🔎"  # lupa
TARIFAS = "💲"  # signo de pesos
AGENDA = "📅"  # calendario
ATENCION = "🧽"  # esponja
CONFIGURACION = "⚙️"  # engranaje
HORARIOS = "🕒"  # reloj
EMPLEADOS = "👥"  # personas
REPORTES = "📊"  # grafico de barras
PUESTOS = "🔢"  # numeros
DURACION = "⏱️"  # cronometro
REGLAS = "📏"  # regla
SERVICIO = "🧽"
VEHICULO = "🚗"
FECHA = "📆"
HORA = "🕒"
PRECIO = "💲"
CLIENTE = "👤"  # persona
LAVADERO = "🏪"  # tienda
NOTA = "📝"  # observaciones
SALUDO = "👋"  # mano
ID = "🆔"
MENU = "🏠"

# ---------------------------------------------------------------- Roles (siempre que un texto nombre un rol)
ROL_CLIENTE = "🚗"  # auto
ROL_EMPLEADO = "🧽"  # esponja
ROL_ADMINISTRADOR = "👑"  # corona

# ---------------------------------------------------------------- Tipos de mensaje
EXITO = "✅"
ERROR = "⚠️"  # advertencia: errores y avisos de "ya estaba..."
AVISO = "⚠️"
SIN_CAMBIOS = "↩️"  # flecha de regreso: "Listo, no se hizo ningun cambio"
PREGUNTA = "❓"
RECORDATORIO = "⏰"  # despertador
CAMBIO = "🔄"
CANCELADA = "❌"
VACIO = "📭"  # buzon vacio: "no hay..." / "aun no tienes..."
PRONTO = "🔜"  # "pronto"
ACTUALIZADO = "🕒"
OCUPACION = "📈"  # grafico en alza

# ---------------------------------------------------------------- Estados de reserva (DEC-054)
ESTADO_CONFIRMADA = "🟢"  # circulo verde
ESTADO_EN_ATENCION = "🟡"  # circulo amarillo
ESTADO_FINALIZADA = "✅"
ESTADO_CANCELADA = "🔴"  # circulo rojo
ESTADO_DESCONOCIDO = "⚪"  # circulo blanco

# ---------------------------------------------------------------- Menu principal: clave del menu -> emoji
MENU_PRINCIPAL: dict[str, str] = {
    "reservar": RESERVAR,
    "mis_reservas": LISTA,
    "tarifas": TARIFAS,
    "disponibilidad": DISPONIBILIDAD,
    "agenda": AGENDA,
    "atencion": ATENCION,
    "servicios": TARIFAS,
    "configuracion": CONFIGURACION,
    "horarios": HORARIOS,
    "empleados": EMPLEADOS,
    "reportes": REPORTES,
}


def con(emoji: str, texto: str) -> str:
    """'emoji texto' (un espacio en medio)."""
    return f"{emoji} {texto}"
