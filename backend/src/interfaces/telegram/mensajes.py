"""Textos de usuario (espanol, simples y cortos)."""
from __future__ import annotations

from typing import Any

from src.modules.reservas.application import EstadoReserva
from src.shared.contexto import Rol
from src.shared.paginacion import paginar_texto

PEDIR_NOMBRE = "Hola. Para registrarte escribe tu nombre."
CANCELADO = "Listo, cancelado. Para empezar de nuevo usa el enlace del lavadero."
CANCELADO_SIN_CAMBIOS = "Listo, no se hizo ningun cambio."
MENU_PRINCIPAL = "Menu principal. Elige una opcion:"
PROXIMAMENTE ="Esta opcion estara disponible pronto."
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
        ("disponibilidad", "Ver disponibilidad"),  # SPEC-002
    ],
    Rol.EMPLEADO: [
        ("agenda", "Agenda del dia"),
        ("atencion", "Atender reservas"),
    ],
    Rol.ADMINISTRADOR: [
        ("agenda", "Agenda del dia"),
        ("servicios", "Servicios y tarifas"),
        ("configuracion", "Configuracion"),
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


# ---------------------------------------------------------------- Configuracion (SPEC-009)
DIAS_SEMANA = ["Lunes", "Martes", "Miercoles", "Jueves", "Viernes", "Sabado", "Domingo"]

CFG_MENU = "Configuracion del lavadero. Que quieres hacer?"
CFG_CANCELADO = "Listo, no se guardo ningun cambio."
# Literal de AC-012-11 (SPEC-012) para Cancelar el horario abierto desde "Horarios y puestos".
HORARIO_CANCELADO = "Listo, no se hizo ningún cambio."
CFG_GUARDADO_DATOS = "Datos guardados."
CFG_GUARDADO_HORARIO = "Horario guardado."
CFG_GUARDADO_REGLAS = "Reglas guardadas."
CFG_ERROR_GUARDADO = "No pudimos guardar los cambios. Toca Guardar para reintentar o Cancelar."
CFG_SESION_PERDIDA = "Esta pantalla ya no esta vigente. Abre de nuevo la configuracion desde el menu."
CFG_PEDIR_NOMBRE = "Escribe el nuevo nombre del lavadero."
CFG_PEDIR_ZONA = "Escribe la zona horaria, por ejemplo America/Bogota."
CFG_ELEGIR_DIA = "Que dia quieres editar? Los demas dias se conservan."
CFG_PEDIR_TRAMOS = (
    "Escribe los tramos de atencion en formato HH:MM-HH:MM, separados por coma.\n"
    "Ejemplo: 08:00-12:00, 14:00-18:00\n"
    "O toca Dia cerrado."
)
CFG_TRAMOS_FORMATO = "No entendi los tramos. Usa HH:MM-HH:MM, por ejemplo 08:00-12:00, 14:00-18:00."
CFG_BOTON_OBSOLETO = (
    "Ese boton es de una pantalla anterior. Usa los botones del ultimo mensaje o toca Cancelar."
)
CFG_ELEGIR_REGLA = "Que regla quieres cambiar?"
CFG_NUMERO_INVALIDO = "Escribe solo un numero entero, por ejemplo 2."
CFG_NO_TEXTO = "Escribe el valor con texto, por favor."

REGLAS: dict[str, tuple[str, str]] = {
    "min": ("min_anticipacion_horas", "Anticipacion minima (horas)"),
    "max": ("max_anticipacion_dias", "Anticipacion maxima (dias)"),
    "lim": ("limite_cambio_horas", "Limite para modificar o cancelar (horas)"),
    "a1": ("aviso_1_horas", "Aviso 1 (horas antes de la cita)"),
    "a2": ("aviso_2_horas", "Aviso 2 (horas antes de la cita)"),
}


def _tramos_texto(tramos: list[tuple[str, str]]) -> str:
    return ", ".join(f"{a}-{c}" for a, c in tramos) if tramos else "Cerrado"


def tramos_texto(tramos: list[tuple[str, str]]) -> str:
    """Tramos de UN dia en una sola linea (o "Cerrado")."""
    return _tramos_texto(tramos)


def semana_texto(semana: dict[int, list[tuple[str, str]]], marcar: int | None = None) -> str:
    return "\n".join(
        f"{'> ' if d == marcar else ''}{DIAS_SEMANA[d]}: {_tramos_texto(semana.get(d, []))}"
        for d in range(7)
    )


def datos_texto(nombre: str, zona: str) -> str:
    return f"Nombre: {nombre}\nZona horaria: {zona}"


def reglas_texto(valores: dict[str, int], nuevo: tuple[str, int] | None = None) -> str:
    lineas = []
    for _clave, (campo, etiqueta) in REGLAS.items():
        v = valores[campo]
        if nuevo is not None and nuevo[0] == campo:
            lineas.append(f"{etiqueta}: {v} -> {nuevo[1]}")
        else:
            lineas.append(f"{etiqueta}: {v}")
    return "\n".join(lineas)


# ---------------------------------------------------------------- Empleados (SPEC-013)
EMP_MENU = "Empleados del lavadero. Que quieres hacer?"
EMP_CANCELADO = "Listo, no se hizo ningun cambio."
EMP_SESION_PERDIDA = "Esta pantalla ya no esta vigente. Abre de nuevo Empleados desde el menu."
EMP_SIN_EMPLEADOS = "Todavia no hay empleados vinculados."
EMP_PEDIR_ID = (
    "Escribe el ID numerico de Telegram del empleado. "
    "El empleado lo obtiene escribiendo /miid al bot."
)
EMP_ID_INVALIDO = (
    "El ID debe ser un numero entero positivo, por ejemplo 123456789. "
    "Escribelo de nuevo o toca Cancelar."
)
EMP_PEDIR_NOMBRE = "Escribe el nombre del empleado (opcional). Si ya tiene perfil se conserva el suyo."
EMP_ERROR_GUARDADO = "No pudimos completar la operacion. Toca el boton para reintentar o Cancelar."


def emp_linea(n: int, nombre: str, telegram_id: int, activo: bool) -> str:
    return f"{n}. {nombre[:120]} (ID {telegram_id}) - {'activo' if activo else 'inactivo'}"


def emp_lista(lineas: list[str], pagina: int, total_paginas: int, total: int) -> str:
    cabecera = f"Empleados (pagina {pagina + 1} de {total_paginas}, {total} en total):"
    return "\n".join([cabecera, *lineas])


def emp_confirmar_vincular(telegram_id: str, nombre: str | None) -> str:
    return (
        "Vas a vincular como empleado a:\n"
        f"ID de Telegram: {telegram_id}\n"
        f"Nombre: {nombre or 'sin nombre (se usara el de su perfil, si existe)'}"
    )


def emp_confirmar_desactivar(nombre: str) -> str:
    return f"Vas a desactivar a {nombre}. Perdera el acceso de inmediato. Confirmas?"


def emp_vinculado(accion: str, nombre: str) -> str:
    if accion == "cambiar_rol":
        return f"Listo. {nombre} era cliente y ahora es empleado. Se conserva su historial."
    if accion == "reactivar":
        return f"Listo. {nombre} estaba desactivado y vuelve a ser empleado."
    return f"Listo. {nombre} quedo vinculado como empleado."


def emp_desactivado(nombre: str) -> str:
    return f"Listo. {nombre} fue desactivado y ya no tiene acceso."


# ---------------------------------------------------------------- Servicios (SPEC-010)
SRV_MENU = "Servicios del lavadero. Que quieres hacer?"
SRV_CANCELADO = "Listo, no se hizo ningun cambio."
SRV_SESION_PERDIDA = "Esta pantalla ya no esta vigente. Abre de nuevo Servicios desde el menu."
SRV_SIN_SERVICIOS = "Todavia no hay servicios. Crea el primero."
SRV_PEDIR_NOMBRE = "Escribe el nombre del servicio (maximo 120 caracteres)."
SRV_PEDIR_DURACION = "Escribe la duracion en minutos, como numero entero. Ejemplo: 45"
SRV_PEDIR_DESCRIPCION = "Escribe una descripcion (opcional, maximo 1000 caracteres) o toca Sin descripcion."
SRV_PEDIR_DESCRIPCION_EDIT = "Escribe la nueva descripcion (maximo 1000 caracteres). Para borrarla escribe -"
SRV_ELEGIR_CAMPO = "Que quieres cambiar?"
SRV_ERROR_GUARDADO = "No pudimos guardar el cambio. Toca el boton para reintentar o Cancelar."
SRV_NO_TEXTO = "Escribe el valor con texto, por favor."
SRV_BORRAR_DESCRIPCION = "-"

CAMPOS_SERVICIO = {"n": "nombre", "d": "duracion", "p": "descripcion"}
_PEDIR_CAMPO = {"n": SRV_PEDIR_NOMBRE, "d": SRV_PEDIR_DURACION, "p": SRV_PEDIR_DESCRIPCION_EDIT}


def srv_pedir_campo(campo: str) -> str:
    return _PEDIR_CAMPO[campo]


def srv_reintentar(motivo: str, pedir: str) -> str:
    return f"{motivo}\n{pedir}"


def srv_linea(n: int, nombre: str, duracion_min: int, activo: bool) -> str:
    return f"{n}. {nombre[:120]} - {duracion_min} min - {'activo' if activo else 'inactivo'}"


def srv_lista(lineas: list[str], pagina: int, total_paginas: int, total: int) -> str:
    cabecera = f"Servicios (pagina {pagina + 1} de {total_paginas}, {total} en total):"
    return "\n".join([cabecera, *lineas, "Toca un servicio para ver, editar o cambiar su estado."])


def srv_detalle(nombre: str, duracion_min: int, descripcion: str | None, activo: bool) -> str:
    return (
        f"Servicio: {nombre}\n"
        f"Duracion: {duracion_min} min\n"
        f"Descripcion: {descripcion or 'sin descripcion'}\n"
        f"Estado: {'activo' if activo else 'inactivo'}"
    )


def srv_confirmar_crear(nombre: str, duracion_min: int, descripcion: str | None) -> str:
    return (
        "Vas a crear este servicio:\n"
        f"Nombre: {nombre}\n"
        f"Duracion: {duracion_min} min\n"
        f"Descripcion: {descripcion or 'sin descripcion'}"
    )


def srv_confirmar_editar(campo: str, antes: str, despues: str) -> str:
    return f"Vas a cambiar la {campo}:\nAntes: {antes}\nAhora: {despues}"


def srv_confirmar_activar(nombre: str) -> str:
    return f"Vas a activar {nombre}. Volvera a ofrecerse para nuevas reservas. Confirmas?"


def srv_confirmar_desactivar(nombre: str) -> str:
    return (
        f"Vas a desactivar {nombre}. Las reservas ya hechas no se afectan; "
        "solo dejara de poder reservarse. Confirmas?"
    )


def srv_creado(nombre: str) -> str:
    return f"Listo. El servicio {nombre} quedo creado y activo."


def srv_editado(nombre: str) -> str:
    return f"Listo. El servicio {nombre} quedo actualizado."


def srv_activado(nombre: str) -> str:
    return f"Listo. {nombre} esta activo y se puede reservar."


def srv_desactivado(nombre: str) -> str:
    return f"Listo. {nombre} esta desactivado. Las reservas ya hechas se mantienen."


# ---------------------------------------------------------------- Tipos de vehiculo y tarifas (SPEC-011)
CAT_MENU = "Servicios y tarifas. Que quieres gestionar?"
CAT_CANCELADO = "Listo, no se hizo ningun cambio."
CAT_SESION_PERDIDA = "Esta pantalla ya no esta vigente. Abre de nuevo Servicios y tarifas desde el menu."
CAT_ERROR_GUARDADO = "No pudimos guardar el cambio. Toca el boton para reintentar o Cancelar."
TIP_SIN_TIPOS = "Todavia no hay tipos de vehiculo. Crea el primero."
TIP_PEDIR_NOMBRE = "Escribe el nombre del tipo de vehiculo (maximo 120 caracteres). Ejemplo: Moto"
TIP_PEDIR_NOMBRE_EDIT = "Escribe el nuevo nombre del tipo de vehiculo (maximo 120 caracteres)."
TIP_AVISO_DESACTIVAR = (
    "Las reservas ya hechas se atienden normalmente. "
    "El tipo dejara de ofrecerse para nuevas reservas."
)
TAR_SIN_SERVICIOS = "Todavia no hay servicios. Crea uno desde Servicios para definir sus tarifas."
TAR_SIN_TIPOS = "Todavia no hay tipos de vehiculo. Crea uno desde Tipos de vehiculo para definir tarifas."
TAR_ELEGIR_SERVICIO_PIE = "Toca un servicio para ver y definir sus tarifas."
TAR_ELEGIR_TIPO_PIE = "Toca un tipo de vehiculo para definir o cambiar su precio."
TAR_PEDIR_PRECIO = (
    "Escribe el precio en pesos, solo con numeros, sin puntos, comas ni simbolos. Ejemplo: 15000"
)


def formato_precio(valor: object) -> str:
    """Salida: $15.000 (separador de miles con punto). La entrada es estricta, solo digitos (P11-02)."""
    return "$" + f"{int(valor):,}".replace(",", ".")  # type: ignore[call-overload]


def estado_texto(activo: bool) -> str:
    return "activo" if activo else "inactivo"


def tip_linea(n: int, nombre: str, activo: bool) -> str:
    return f"{n}. {nombre[:120]} - {estado_texto(activo)}"


def tip_lista(lineas: list[str], pagina: int, total_paginas: int, total: int) -> str:
    cabecera = f"Tipos de vehiculo (pagina {pagina + 1} de {total_paginas}, {total} en total):"
    return "\n".join([cabecera, *lineas, "Toca un tipo para ver, editar o cambiar su estado."])


def tip_detalle(nombre: str, activo: bool) -> str:
    return f"Tipo de vehiculo: {nombre}\nEstado: {estado_texto(activo)}"


def tip_confirmar_crear(nombre: str) -> str:
    return f"Vas a crear este tipo de vehiculo:\nNombre: {nombre}"


def tip_confirmar_editar(antes: str, despues: str) -> str:
    return f"Vas a cambiar el nombre:\nAntes: {antes}\nAhora: {despues}"


def tip_confirmar_activar(nombre: str) -> str:
    return f"Vas a activar {nombre}. Volvera a ofrecerse para nuevas reservas. Confirmas?"


def tip_confirmar_desactivar(nombre: str) -> str:
    return f"Vas a desactivar {nombre}. {TIP_AVISO_DESACTIVAR} Confirmas?"


def tip_creado(nombre: str) -> str:
    return f"Listo. El tipo de vehiculo {nombre} quedo creado y activo."


def tip_editado(nombre: str) -> str:
    return f"Listo. El tipo de vehiculo ahora se llama {nombre}."


def tip_activado(nombre: str) -> str:
    return f"Listo. {nombre} esta activo y se puede ofrecer en nuevas reservas."


def tip_desactivado(nombre: str) -> str:
    return f"Listo. {nombre} esta desactivado. Las reservas ya hechas se atienden normalmente."


def tar_servicio_linea(n: int, nombre: str, activo: bool) -> str:
    return f"{n}. {nombre[:120]} - {estado_texto(activo)}"


def tar_servicios_lista(lineas: list[str], pagina: int, total_paginas: int, total: int) -> str:
    cabecera = f"Elige un servicio (pagina {pagina + 1} de {total_paginas}, {total} en total):"
    return "\n".join([cabecera, *lineas, TAR_ELEGIR_SERVICIO_PIE])


def tar_tipo_linea(n: int, nombre: str, activo: bool, precio: object | None) -> str:
    valor = "Sin tarifa" if precio is None else formato_precio(precio)
    return f"{n}. {nombre[:120]} - {valor} - {estado_texto(activo)}"


def tar_tipos_lista(
    servicio: str, lineas: list[str], pagina: int, total_paginas: int, total: int, activo: bool
) -> str:
    aviso = [] if activo else ["Este servicio esta inactivo: las tarifas se guardan pero no se ofrece."]
    cabecera = (
        f"Tarifas de {servicio[:120]} (pagina {pagina + 1} de {total_paginas}, {total} tipos):"
    )
    return "\n".join([cabecera, *aviso, *lineas, TAR_ELEGIR_TIPO_PIE])


def tar_pedir_precio(servicio: str, tipo: str, actual: object | None) -> str:
    vigente = "Sin tarifa definida." if actual is None else f"Precio actual: {formato_precio(actual)}."
    return f"Servicio: {servicio}\nTipo de vehiculo: {tipo}\n{vigente}\n{TAR_PEDIR_PRECIO}"


def tar_confirmar(servicio: str, tipo: str, actual: object | None, nuevo: object) -> str:
    antes = "sin tarifa" if actual is None else formato_precio(actual)
    return (
        "Vas a guardar esta tarifa:\n"
        f"Servicio: {servicio}\nTipo de vehiculo: {tipo}\n"
        f"Antes: {antes}\nAhora: {formato_precio(nuevo)}\n"
        "Las reservas ya hechas conservan su precio."
    )


def tar_guardada(servicio: str, tipo: str, precio: object) -> str:
    return f"Listo. {servicio} para {tipo} cuesta {formato_precio(precio)}."


def con_motivo(motivo: str, pedir: str) -> str:
    return f"{motivo}\n{pedir}"


# ---------------------------------------------------------------- Reservar turno (SPEC-003, cliente)
RV_SESION_EXPIRADA = "La sesión expiró, empieza de nuevo."
RV_CANCELADO = "Listo, no se creó ninguna reserva."
RV_ELEGIR_TIPO = "¿Qué tipo de vehículo tienes?"
RV_SIN_TIPOS = "Por ahora no hay tipos de vehículo disponibles para reservar."
RV_SIN_FECHAS = "Por ahora no hay días con atención dentro del plazo para reservar."
RV_OBSERVACIONES = (
    "¿Quieres dejar alguna observación? Es opcional (máximo 300 caracteres).\n"
    "Escríbela o toca Omitir."
)
RV_OBSERVACIONES_LARGA = "Las observaciones son muy largas (máximo 300 caracteres)."
RV_ERROR_GUARDADO = "No pudimos guardar la reserva. Toca Confirmar para reintentar o Cancelar."
RV_SOLICITUD_INVALIDA = "No pudimos procesar tu solicitud. Empieza de nuevo."
RV_SIN_CUPO = "Ese horario ya no está disponible."
RV_SIN_CUPO_ALTERNATIVAS = "Ese horario ya no está disponible. Estas horas del mismo día sí están libres:"
RV_SIN_CUPO_SIN_ALTERNATIVAS = "Ese horario ya no está disponible y no quedan otras horas ese día."
RV_FUERA_DE_VENTANA = (
    "Esa fecha no está permitida. Reserva con la anticipación mínima y máxima que define el lavadero."
)
RV_EN_EL_PASADO = "Esa hora ya pasó. Elige otra fecha."
RV_NO_ALINEADO = "Esa hora no es válida. Elige una de las horas disponibles."
RV_FUERA_DE_HORARIO = "Esa hora queda fuera del horario de atención. Elige otra."
RV_SERVICIO_INACTIVO = "Ese servicio ya no está disponible. Elige otro."
RV_TIPO_INACTIVO = "Ese tipo de vehículo ya no está disponible. Elige otro."
RV_SIN_TARIFA = "Ese servicio no tiene precio para tu tipo de vehículo. Elige otro."

_DIAS_CORTOS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]


def rv_fecha_corta(d: object) -> str:
    """sáb 22/11 (d es un date)."""
    return f"{_DIAS_CORTOS[d.weekday()]} {d:%d/%m}"  # type: ignore[attr-defined]


def rv_fecha_larga(d: object) -> str:
    return f"{_DIAS_CORTOS[d.weekday()]} {d:%d/%m/%Y}"  # type: ignore[attr-defined]


def rv_hora(dt: object) -> str:
    return f"{dt:%H:%M}"


def rv_pagina(texto: str, pagina: int, total_paginas: int) -> str:
    return texto if total_paginas <= 1 else f"{texto}\nPágina {pagina + 1} de {total_paginas}."


def rv_elegir_servicio(tipo: str, lineas: list[str]) -> str:
    return f"Vehículo: {tipo}\n¿Qué servicio quieres?\n" + "\n".join(lineas)


def rv_servicio_linea(n: int, nombre: str, precio: object, duracion_min: int) -> str:
    return f"{n}. {nombre} - {formato_precio(precio)} - {duracion_min} min"


def rv_sin_servicios(tipo: str) -> str:
    return f"Por ahora no hay servicios con precio para {tipo}. Elige otro tipo de vehículo."


def rv_elegir_fecha(tipo: str, servicio: str) -> str:
    return f"Vehículo: {tipo}\nServicio: {servicio}\n¿Para qué día?"


def rv_elegir_hora(fecha: object, servicio: str) -> str:
    return f"{servicio}, {rv_fecha_larga(fecha)}\n¿A qué hora?"


def rv_sin_franjas(fecha: object) -> str:
    return f"No hay horas libres el {rv_fecha_larga(fecha)}. Elige otro día."


def rv_datos(
    tipo: str, servicio: str, fecha: object, hora: str, precio: object, duracion_min: int,
    observaciones: str | None,
) -> str:
    return (
        f"Vehículo: {tipo}\nServicio: {servicio}\nFecha: {rv_fecha_larga(fecha)}\nHora: {hora}\n"
        f"Precio: {formato_precio(precio)}\nDuración: {duracion_min} min\n"
        f"Observaciones: {observaciones or 'ninguna'}"
    )


def rv_resumen(datos: str) -> str:
    return f"Revisa tu reserva:\n{datos}\n¿Confirmas?"


def rv_confirmada(datos: str, ya_registrada: bool) -> str:
    titulo = "Tu reserva ya estaba registrada" if ya_registrada else "Reserva confirmada"
    return f"{titulo}\n{datos}"


# ------------------------------------------------------------ Horarios y puestos (SPEC-012, administrador)
HP_SESION_PERDIDA = "Esta pantalla ya no está vigente. Abre de nuevo Horarios y puestos desde el menú."
HP_ERROR_GUARDADO = "No pudimos guardar los puestos. Toca Guardar para reintentar o Cancelar."
HP_TOPE_FRANJAS = 10  # BR-21, DEC-044: como máximo 10 franjas en el aviso; el resto se resume


def fecha_hora(dt: object) -> str:
    """dd/mm/aaaa HH:MM (DEC-054); `dt` ya viene en la zona del lavadero."""
    return f"{dt:%d/%m/%Y %H:%M}"  # type: ignore[str-format]


def hp_menu(puestos: int) -> str:
    return f"Horarios y puestos. Puestos actuales: {puestos}.\n¿Qué quieres hacer?"


def hp_pedir_puestos(actual: int) -> str:
    return f"Puestos actuales: {actual}.\nEscribe el nuevo número de puestos (entero de 1 a 50)."


def hp_reintentar_puestos(motivo: str) -> str:
    return f"{motivo}\nEscribe un número entero de 1 a 50 o toca Cancelar."


def hp_sobrecupo(franjas: list[tuple[object, int]], puestos: int, guardado: bool) -> str:
    """Aviso de franjas en sobrecupo: `franjas` = (inicio local, reservas activas), cronológicas."""
    if not franjas:
        return ""
    cabecera = (
        f"Atención: con {puestos} puestos estas franjas quedaron en sobrecupo."
        if guardado
        else f"Atención: con {puestos} puestos estas franjas quedarían en sobrecupo."
    )
    lineas = [
        f"- {fecha_hora(inicio)}: {n} reserva{'s' if n != 1 else ''}"
        for inicio, n in franjas[:HP_TOPE_FRANJAS]
    ]
    if len(franjas) > HP_TOPE_FRANJAS:
        lineas.append(f"... y {len(franjas) - HP_TOPE_FRANJAS} más.")
    return "\n".join([cabecera, *lineas, "Las reservas existentes no se cancelan ni se modifican."])


def hp_resumen(actual: int, nuevo: int, aviso: str) -> str:
    base = f"Vas a cambiar los puestos:\nAntes: {actual}\nAhora: {nuevo}"
    if nuevo == actual:
        base += "\nEs el mismo valor: no habrá cambios."
    return f"{base}\n{aviso}" if aviso else base


def hp_guardado(puestos: int, anterior: int, cambio: bool, aviso: str) -> str:
    if not cambio:
        return f"Sin cambios: el lavadero ya tiene {puestos} puestos."
    base = f"Listo. Los puestos pasaron de {anterior} a {puestos}. Aplican a las nuevas reservas."
    return f"{base}\n{aviso}" if aviso else base


# ---------------------------------------------------------------- Ver servicios y tarifas (SPEC-001, cliente)
TF_SIN_SERVICIOS = "No hay servicios disponibles en este momento."
TF_SIN_TIPOS = "No hay tipos de vehículo disponibles en este momento."
TF_SESION_PERDIDA = "Esta pantalla ya no está vigente. Abre de nuevo Ver servicios y tarifas desde el menú."
TF_SERVICIO_NO_DISPONIBLE = "Ese servicio ya no está disponible."
TF_TIPO_NO_DISPONIBLE = "Ese tipo de vehículo ya no está disponible."
TF_DESCRIPCION_LISTA_MAX = 200  # 10 servicios por página deben caber en 4096 caracteres (BR-21)


def formato_duracion(minutos: int) -> str:
    """45 -> '45 min'; 60 -> '1 h'; 90 -> '1 h 30 min'."""
    horas, resto = divmod(minutos, 60)
    if horas == 0:
        return f"{resto} min"
    return f"{horas} h" if resto == 0 else f"{horas} h {resto} min"


def tf_linea(n: int, nombre: str, descripcion: str | None) -> str:
    if not descripcion:
        return f"{n}. {nombre}"
    corta = descripcion if len(descripcion) <= TF_DESCRIPCION_LISTA_MAX else (
        descripcion[: TF_DESCRIPCION_LISTA_MAX - 1] + "…"
    )
    return f"{n}. {nombre}: {corta}"


def tf_lista(lineas: list[str], pagina: int, total_paginas: int) -> str:
    cabecera = "Servicios del lavadero. Toca uno para ver su duración y precio:"
    return rv_pagina("\n".join([cabecera, *lineas]), pagina, total_paginas)


def tf_servicio(
    nombre: str,
    descripcion: str | None,
    duracion_min: int,
    precios: list[tuple[str, object | None]],
    pagina: int,
    total: int,
) -> str:
    """`precios`: (tipo, precio) de los tipos de ESTA pagina; precio None = sin tarifa (BR-24)."""
    lineas = [f"{tipo}: {formato_precio(p) if p is not None else 'sin precio'}" for tipo, p in precios]
    texto = (
        f"Servicio: {nombre}\n"
        f"Descripción: {descripcion or 'sin descripción'}\n"
        f"Duración: {formato_duracion(duracion_min)}\n"
        "Precios por tipo de vehículo:\n" + "\n".join(lineas) + "\n"
        "Toca un tipo de vehículo para ver el detalle."
    )
    return rv_pagina(texto, pagina, total)


def tf_precio(servicio: str, tipo: str, duracion_min: int, precio: object) -> str:
    return f"{servicio} para {tipo}: {formato_duracion(duracion_min)}, {formato_precio(precio)}"


def tf_sin_tarifa(servicio: str, tipo: str) -> str:
    return f"{servicio} no está disponible para {tipo}. No es posible reservarlo."


# ---------------------------------------------------------------- Mis reservas (SPEC-006, cliente)
MR_MENU = "Mis reservas. ¿Qué quieres ver?"
MR_SIN_RESERVAS = "Aún no tienes reservas."
MR_SIN_REALIZADAS = "Aún no tienes servicios realizados."
MR_SIN_PROXIMAS = "No tienes reservas próximas."
MR_TAMANO_PAGINA = 5  # DEC-053

_ESTADOS_ETIQUETA = {  # DEC-054: derivadas de EstadoReserva, sin cadenas de estado a mano
    EstadoReserva.CONFIRMADA: "Confirmada",
    EstadoReserva.EN_ATENCION: "En atención",
    EstadoReserva.FINALIZADA: "Finalizada",
    EstadoReserva.CANCELADA: "Cancelada",
}


def mr_estado(valor: str) -> str:
    try:
        return _ESTADOS_ETIQUETA[EstadoReserva(valor)]
    except (ValueError, KeyError):
        return "Desconocido"


def mr_linea(n: int, inicio: object, servicio: str, tipo: str, estado: str, precio: object) -> str:
    return f"{n}. {fecha_hora(inicio)} - {servicio} ({tipo}) - {mr_estado(estado)} - {formato_precio(precio)}"


def mr_lista(titulo: str, lineas: list[str], pagina: int, total_paginas: int) -> str:
    texto = "\n".join([titulo, *lineas, "Toca una reserva para ver el detalle."])
    texto = rv_pagina(texto, pagina, total_paginas)
    return texto if len(texto) <= 4096 else texto[:4095] + "…"


def mr_detalle(
    servicio: str, tipo: str, inicio: object, fin: object, duracion_min: int, precio: object, estado: str,
    observaciones: str | None,
) -> str:
    return (
        f"Servicio: {servicio}\nVehículo: {tipo}\n"
        f"Inicio: {fecha_hora(inicio)}\nFin: {fecha_hora(fin)}\n"
        f"Duración: {formato_duracion(duracion_min)}\nPrecio: {formato_precio(precio)}\n"
        f"Estado: {mr_estado(estado)}\nObservaciones: {observaciones or 'ninguna'}"
    )


# ---------------------------------------------------------------- Modificar y cancelar (SPEC-004, cliente)
MR_NO_VIGENTE = "Esta pantalla ya no está vigente. Abre Mis reservas de nuevo."
MR_MOD_SIN_FECHAS = "Por ahora no hay días con atención dentro del plazo para mover tu reserva."
MR_MOD_ERROR_GUARDADO = "No pudimos guardar el cambio. Tu reserva sigue igual. Toca Reintentar o Cancelar."
MR_CX_ERROR_GUARDADO = "No pudimos cancelar la reserva. Sigue igual. Toca Reintentar o Cancelar."
MR_MOD_YA = "Tu reserva ya estaba modificada."
MR_CX_YA = "Tu reserva ya estaba cancelada."
MR_CX_HECHA = "Reserva cancelada. El horario quedó libre."
MR_MOD_HECHA = "Reserva modificada."
MR_SIN_CAMBIOS = "La nueva fecha es igual a la actual. Elige otra hora."


def mr_mod_elegir_fecha(servicio: str, inicio: object) -> str:
    return f"{servicio}\nReserva actual: {fecha_hora(inicio)}\n¿Para qué día quieres moverla?"


def mr_mod_resumen(servicio: str, tipo: str, antes: object, despues: object, precio: object) -> str:
    return (
        f"Vas a mover tu reserva:\nServicio: {servicio}\nVehículo: {tipo}\n"
        f"Antes: {fecha_hora(antes)}\nDespués: {fecha_hora(despues)}\n"
        f"Precio: {formato_precio(precio)}\n¿Confirmas?"
    )


def mr_mod_hecha(servicio: str, inicio: object, fin: object, ya: bool) -> str:
    titulo = MR_MOD_YA if ya else MR_MOD_HECHA
    return f"{titulo}\nServicio: {servicio}\nInicio: {fecha_hora(inicio)}\nFin: {fecha_hora(fin)}"


def mr_cx_resumen(servicio: str, tipo: str, inicio: object, precio: object) -> str:
    return (
        f"Vas a cancelar esta reserva:\nServicio: {servicio}\nVehículo: {tipo}\n"
        f"Fecha: {fecha_hora(inicio)}\nPrecio: {formato_precio(precio)}\n¿Confirmas?"
    )


def mr_cx_hecha(servicio: str, inicio: object, ya: bool) -> str:
    titulo = MR_CX_YA if ya else MR_CX_HECHA
    return f"{titulo}\nServicio: {servicio}\nFecha: {fecha_hora(inicio)}"


def fuera_de_limite(horas: int) -> str:
    unidad = "hora" if horas == 1 else "horas"
    return f"Solo puedes modificar o cancelar una reserva con al menos {horas} {unidad} de anticipación."


RESERVA_NO_MODIFICABLE = "Solo se puede modificar o cancelar una reserva confirmada."
SIN_CAMBIOS = "La nueva fecha es igual a la actual."
TRANSICION_INVALIDA = "Ese cambio de estado no está permitido. Actualiza la agenda para ver el estado actual."
RESERVA_NO_ACTIVA = "La reserva ya no está activa."


# ---------------------------------------------------------------- Agenda y atencion (SPEC-007)
AG_VACIA = "No hay actividad para ese día."
AG_PEDIR_FECHA = "Escribe la fecha como dd/mm/aaaa. Ejemplo: 25/11/2026."
AG_FECHA_INVALIDA = "No entendí esa fecha. Escríbela como dd/mm/aaaa. Ejemplo: 25/11/2026."
AG_INICIADA = "Listo, la reserva quedó en atención."
AG_FINALIZADA = "Listo, el servicio quedó finalizado."
AG_YA_INICIADA = "La reserva ya estaba en atención."
AG_YA_FINALIZADA = "La reserva ya estaba finalizada."
AG_ERROR_GUARDADO = "No pudimos completar la operación. El estado no cambia. Toca Reintentar o Cancelar."
AG_NO_VIGENTE = "Esta pantalla ya no está vigente. Abre la agenda de nuevo desde el menú."


def ag_linea(inicio: object, fin: object, servicio: str, tipo: str, cliente: str, estado: str) -> str:
    """HH:MM-HH:MM · servicio · tipo · cliente · estado (DEC-067)."""
    return (
        f"{inicio:%H:%M}-{fin:%H:%M} · {servicio[:40]} · {tipo[:30]} · {cliente[:40]} · {mr_estado(estado)}"
    )


def ag_lista(fecha: object, lineas: list[str], pagina: int, total_paginas: int, total: int) -> str:
    cabecera = f"Agenda del {rv_fecha_larga(fecha)} ({total} en total):"
    if not lineas:
        return f"Agenda del {rv_fecha_larga(fecha)}\n{AG_VACIA}"
    cuerpo = "\n".join([cabecera, *lineas, "Toca una reserva para ver el detalle."])
    texto = rv_pagina(cuerpo, pagina, total_paginas)
    return texto if len(texto) <= 4096 else texto[:4095] + "…"


def ag_detalle(
    cliente: str, tipo: str, servicio: str, inicio: object, fin: object, duracion_min: int, precio: object,
    estado: str, observaciones: str | None,
) -> str:
    texto = (
        f"Cliente: {cliente}\nVehículo: {tipo}\nServicio: {servicio}\n"
        f"Inicio: {fecha_hora(inicio)}\nFin: {fecha_hora(fin)}\n"
        f"Duración: {formato_duracion(duracion_min)}\nPrecio: {formato_precio(precio)}\n"
        f"Estado: {mr_estado(estado)}\nObservaciones: {observaciones or 'ninguna'}"
    )
    return texto if len(texto) <= 4096 else texto[:4095] + "…"


# ---------------------------------------------------------------- Gestion por el negocio (SPEC-008)
AG_DIAS_MODIFICAR = 60  # P08-06: el administrador elige entre los proximos 60 dias con atencion (interfaz)
AG_MOD_SIN_FECHAS = "No hay días con atención en los próximos 60 días para mover la reserva."
AG_MOD_HECHA = "Reserva modificada."
AG_MOD_YA = "La reserva ya estaba modificada."
AG_CX_HECHA = "Reserva cancelada. El horario quedó libre."
AG_CX_YA = "La reserva ya estaba cancelada."
AG_MOD_ERROR_GUARDADO = "No pudimos guardar el cambio. La reserva sigue igual. Toca Reintentar o Cancelar."
AG_CX_ERROR_GUARDADO = "No pudimos cancelar la reserva. Sigue igual. Toca Reintentar o Cancelar."


def ag_mod_elegir_fecha(cliente: str, servicio: str, inicio: object) -> str:
    return (
        f"Cliente: {cliente[:80]}\nServicio: {servicio[:80]}\nReserva actual: {fecha_hora(inicio)}\n"
        "¿Para qué día quieres moverla?"
    )


def ag_mod_resumen(
    cliente: str, servicio: str, tipo: str, antes: object, despues: object, precio: object
) -> str:
    return (
        f"Vas a mover la reserva de {cliente[:80]}:\nServicio: {servicio[:80]}\nVehículo: {tipo[:80]}\n"
        f"Antes: {fecha_hora(antes)}\nDespués: {fecha_hora(despues)}\n"
        f"Precio: {formato_precio(precio)}\n¿Confirmas?"
    )


def ag_mod_hecha(servicio: str, inicio: object, fin: object, ya: bool) -> str:
    titulo = AG_MOD_YA if ya else AG_MOD_HECHA
    return f"{titulo}\nServicio: {servicio[:80]}\nInicio: {fecha_hora(inicio)}\nFin: {fecha_hora(fin)}"


def ag_cx_resumen(cliente: str, servicio: str, tipo: str, inicio: object, precio: object) -> str:
    return (
        f"Vas a cancelar la reserva de {cliente[:80]}:\nServicio: {servicio[:80]}\nVehículo: {tipo[:80]}\n"
        f"Fecha: {fecha_hora(inicio)}\nPrecio: {formato_precio(precio)}\n¿Confirmas?"
    )


def ag_cx_hecha(servicio: str, inicio: object, ya: bool) -> str:
    titulo = AG_CX_YA if ya else AG_CX_HECHA
    return f"{titulo}\nServicio: {servicio[:80]}\nFecha: {fecha_hora(inicio)}"


# ---------------------------------------------------------------- Avisos al cliente (SPEC-005)
def _aviso_datos(lavadero: str, servicio: str, tipo: str, inicio: object, etiqueta: str = "Fecha") -> str:
    return (
        f"Lavadero: {lavadero[:120]}\nServicio: {servicio[:120]}\nVehículo: {tipo[:120]}\n"
        f"{etiqueta}: {fecha_hora(inicio)}"
    )


def aviso_confirmacion(lavadero: str, servicio: str, tipo: str, inicio: object, precio: object) -> str:
    """DEC-084: la confirmacion es el unico aviso con precio."""
    return (
        f"Tu reserva quedó confirmada.\n{_aviso_datos(lavadero, servicio, tipo, inicio)}\n"
        f"Precio: {formato_precio(precio)}"
    )


def aviso_recordatorio(lavadero: str, servicio: str, tipo: str, inicio: object) -> str:
    return f"Recordatorio de tu reserva.\n{_aviso_datos(lavadero, servicio, tipo, inicio)}"


def aviso_cambio(lavadero: str, servicio: str, tipo: str, inicio: object) -> str:
    return f"Tu reserva cambió de fecha.\n{_aviso_datos(lavadero, servicio, tipo, inicio, 'Nueva fecha')}"


def aviso_cancelacion(lavadero: str, servicio: str, tipo: str, inicio: object) -> str:
    return f"Tu reserva fue cancelada.\n{_aviso_datos(lavadero, servicio, tipo, inicio)}"


# ---------------------------------------------------------------- Reportes (SPEC-014, administrador)
RP_MENU = "Reportes. ¿De qué periodo quieres el resumen?"
RP_PEDIR_RANGO = (
    "Escribe el periodo como dd/mm/aaaa dd/mm/aaaa (máximo 366 días).\nEjemplo: 01/11/2026 30/11/2026"
)
RP_CANCELADO = "Listo, no se generó ningún reporte."
RP_ERROR = "No pudimos generar el reporte. Toca Reintentar o Cancelar."
RP_NO_VIGENTE = "Esta pantalla ya no está vigente. Abre Reportes de nuevo desde el menú."
RP_SIN_RESERVAS = "Sin reservas en el periodo."
RP_LIMITE_PAGINA = 3800  # BR-21: margen bajo los 4096 caracteres para la cabecera y el pie


def rp_periodo_invalido(motivo: str) -> str:
    return f"Periodo no válido: {motivo}.\n{RP_PEDIR_RANGO}"


def formato_porcentaje(valor: object) -> str:
    """50,0 % (un decimal, coma decimal)."""
    return f"{valor:.1f}".replace(".", ",") + " %"  # type: ignore[str-format]


def _rp_titulo(desde: object, hasta: object) -> str:
    if desde == hasta:
        return f"Reporte del {rv_fecha_larga(desde)}"
    return f"Reporte del {rv_fecha_larga(desde)} al {rv_fecha_larga(hasta)}"


def rp_resumen(rep: object) -> str:
    """Pagina 1: las cuatro secciones del Resumen (AC-014-03). `rep` es un ReporteDto."""
    r: Any = rep
    lineas = [_rp_titulo(r.periodo.desde, r.periodo.hasta), f"Actualizado: {fecha_hora(r.generado_en)}"]
    if r.sin_reservas:
        lineas.append(RP_SIN_RESERVAS)
    lineas += ["", "1. Reservas por periodo", f"Total: {r.total_reservas}"]
    lineas += [f"- {mr_estado(e.estado)}: {e.cantidad}" for e in r.por_estado]
    if not r.sin_reservas:
        lineas.append("El detalle por día está en las páginas siguientes.")
    lineas += ["", "2. Servicios más solicitados"]
    if r.servicios_mas_solicitados:
        lineas += [
            f"{i}. {s.nombre[:80]}: {s.reservas} reserva{'s' if s.reservas != 1 else ''}"
            for i, s in enumerate(r.servicios_mas_solicitados, start=1)
        ]
    else:
        lineas.append("Sin reservas.")
    o = r.ocupacion
    lineas += ["", "3. Ocupación"]
    if o.porcentaje is None:
        lineas.append("Sin horario de atención en el periodo.")
    else:
        lineas.append(
            f"{formato_porcentaje(o.porcentaje)} ({o.franjas_ocupadas} de {o.franjas_disponibles} "
            "franjas de 30 min)"
        )
    c = r.cancelaciones
    lineas += [
        "", "4. Cancelaciones", f"Total: {c.total} ({formato_porcentaje(c.porcentaje)} de las reservas)",
        f"- Por el cliente: {c.por_cliente}", f"- Por el negocio: {c.por_negocio}",
    ]
    if c.sin_responsable:
        lineas.append(f"- Sin responsable registrado: {c.sin_responsable}")
    return "\n".join(lineas)


def rp_paginas(rep: object) -> list[str]:
    """Pagina 1 = resumen; las siguientes = conteo de cada dia del periodo con `paginar_texto` (AC-014-01,
    DEC-092). Se muestran todos los dias, tambien los de cero, para que la suma coincida con el total
    (P14-06). Sin reservas no hay paginas de detalle."""
    r: Any = rep
    paginas = [rp_resumen(r)]
    if r.sin_reservas:
        return paginas
    cabecera = f"Reservas por día ({r.total_reservas} en total):"
    dias = [f"{rv_fecha_larga(d.dia)}: {d.cantidad}" for d in r.por_dia]
    paginas += [f"{cabecera}\n{bloque}" for bloque in paginar_texto(dias, RP_LIMITE_PAGINA)]
    return paginas


# ---------------------------------------------------------------- Ver disponibilidad (SPEC-002, cliente)
DP_ELEGIR_SERVICIO = "¿De qué servicio quieres ver la disponibilidad?"
DP_SIN_SERVICIOS = "No hay servicios disponibles en este momento."
DP_DIA_SIN_ATENCION = "Ese día no hay atención. Elige otra fecha."
DP_AVISO = "La disponibilidad puede cambiar; se confirma al reservar."
DP_ERROR = "No pudimos consultar la disponibilidad. Toca Reintentar o Cancelar."
DP_NO_VIGENTE = "Esta pantalla ya no está vigente. Abre Ver disponibilidad de nuevo desde el menú."
DP_HORAS_POR_LINEA = 6  # DEC-096


def dp_servicio_linea(n: int, nombre: str, duracion_min: int) -> str:
    return f"{n}. {nombre[:120]} - {formato_duracion(duracion_min)}"


def dp_elegir_fecha(servicio: str, duracion_min: int) -> str:
    return (
        f"Servicio: {servicio[:120]}\nDuración: {formato_duracion(duracion_min)}\n"
        "¿Qué día quieres consultar?"
    )


def dp_horas(servicio: str, fecha: object, duracion_min: int, horas: list[str]) -> str:
    """Inicios libres en lineas de 6 horas (DEC-096): como maximo 48 al dia, muy por debajo de 4096."""
    filas = ["  ".join(horas[i : i + DP_HORAS_POR_LINEA]) for i in range(0, len(horas), DP_HORAS_POR_LINEA)]
    return (
        f"{servicio[:120]}, {rv_fecha_larga(fecha)}\nDuración: {formato_duracion(duracion_min)}\n"
        "Horas libres para empezar:\n" + "\n".join(filas) + f"\n{DP_AVISO}"
    )


def dp_sin_cupo(servicio: str, fecha: object) -> str:
    return (
        f"No hay horas libres para {servicio[:120]} el {rv_fecha_larga(fecha)}.\n"
        "Estas otras fechas tienen cupo:"
    )


def dp_sin_disponibilidad(servicio: str, fecha: object, dias: int) -> str:
    unidad = "día" if dias == 1 else "días"
    return (
        f"No hay horas libres para {servicio[:120]} el {rv_fecha_larga(fecha)}.\n"
        f"No hay disponibilidad en los próximos {dias} {unidad}."
    )
