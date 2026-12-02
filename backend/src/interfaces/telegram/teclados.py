"""Teclados inline."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from src.interfaces.telegram import emojis as E
from src.interfaces.telegram.mensajes import DIAS_SEMANA, MENU, REGLAS
from src.shared.contexto import Rol

CB_CANCELAR = "cancelar"
CB_DEMO = "dm:"  # + rol (cliente|empleado|administrador): maximo 16 bytes
CB_PROX = "prox:"
CB_CFG_MENU = "cfg:menu"
CB_CFG_VER = "cfg:ver"
CB_CFG_DATOS = "cfg:datos"
CB_CFG_HORARIO = "cfg:horario"
CB_CFG_REGLAS = "cfg:reglas"
CB_CFG_DIA = "cfg:dia:"
CB_CFG_REGLA = "cfg:regla:"
CB_CFG_CERRADO = "cfg:cerrado"
CB_CFG_IGUAL = "cfg:igual"
CB_CFG_GUARDAR = "cfg:guardar"
CB_EMP_MENU = "emp:menu"
CB_EMP_LISTA = "emp:lista"
CB_EMP_VINCULAR = "emp:vin"
CB_EMP_PAG = "emp:pg:"
CB_EMP_DESACT = "emp:des:"  # + usuario_id (UUID, 36): 44 bytes, bajo el limite de 64 de callback_data
CB_EMP_OK_VIN = "emp:okv"
CB_EMP_OK_DES = "emp:okd"
CB_EMP_SIN_NOMBRE = "emp:sn"
CB_SRV_MENU = "srv:menu"
CB_SRV_LISTA = "srv:lista"
CB_SRV_PAG = "srv:pg:"
CB_SRV_NUEVO = "srv:nuevo"
CB_SRV_VER = "srv:ver:"  # + servicio_id (UUID, 36): 44 bytes, bajo el limite de 64
CB_SRV_EDITAR = "srv:ed:"  # + servicio_id
CB_SRV_CAMPO = "srv:cp:"  # + n | d | p
CB_SRV_ACTIVAR = "srv:act:"
CB_SRV_DESACTIVAR = "srv:des:"
CB_SRV_OK_CREAR = "srv:okc"
CB_SRV_OK_EDITAR = "srv:oke"
CB_SRV_OK_ACT = "srv:oka"
CB_SRV_OK_DES = "srv:okd"
CB_SRV_SIN_DESC = "srv:sd"
CB_CAT_MENU = "cat:menu"  # menu intermedio de "Servicios y tarifas"
CB_TIP_LISTA = "tip:lista"
CB_TIP_PAG = "tip:pg:"
CB_TIP_NUEVO = "tip:nuevo"
CB_TIP_VER = "tip:ver:"  # + tipo_id (UUID, 36): 44 bytes, bajo el limite de 64
CB_TIP_EDITAR = "tip:ed:"
CB_TIP_ACTIVAR = "tip:act:"
CB_TIP_DESACTIVAR = "tip:des:"
CB_TIP_OK_CREAR = "tip:okc"
CB_TIP_OK_EDITAR = "tip:oke"
CB_TIP_OK_ACT = "tip:oka"
CB_TIP_OK_DES = "tip:okd"
CB_TAR_MENU = "tar:menu"
CB_TAR_SPAG = "tar:sp:"  # + pagina de servicios
CB_TAR_SERV = "tar:s:"  # + servicio_id (UUID, 36)
CB_TAR_TPAG = "tar:tp:"  # + pagina + ":" + servicio_id (como maximo 7 + 6 + 1 + 36 = 50 bytes)
CB_TAR_TIPO = "tar:t:"  # + tipo_id (el servicio viaja en el estado del flujo)
CB_TAR_OK = "tar:ok"
CB_RV_MENU = "rv:menu"  # SPEC-003: flujo de reserva del cliente (todo <= 64 bytes)
CB_RV_TIPO = "rv:t:"  # + tipo_id (UUID, 36)
CB_RV_TIPO_PAG = "rv:tp:"  # + pagina
CB_RV_SERV = "rv:s:"  # + servicio_id (UUID, 36)
CB_RV_SERV_PAG = "rv:sp:"
CB_RV_FECHA = "rv:d:"  # + AAAA-MM-DD
CB_RV_FECHA_PAG = "rv:dp:"
CB_RV_HORA = "rv:h:"  # + HHMM (la fecha viaja en el estado)
CB_RV_HORA_PAG = "rv:hp:"
CB_RV_OMITIR = "rv:om"
CB_RV_OK = "rv:ok:"  # + token (32 caracteres hex): 38 bytes
CB_RV_ALT = "rv:a:"  # + indice de la alternativa
CB_RV_OTRA = "rv:otra"
CB_RV_FIN = "rv:fin"
CB_HP_MENU = "hp:menu"  # SPEC-012: Horarios y puestos (el horario usa cfg:horario; la duracion, srv:lista)
CB_HP_PUESTOS = "hp:pu"
CB_HP_OK = "hp:ok"
CB_TF_MENU = "tf:menu"  # SPEC-001: Ver servicios y tarifas (cliente, solo lectura)
CB_TF_LISTA = "tf:l:"  # + pagina
CB_TF_SERV = "tf:s:"  # + servicio_id (UUID, 36): 41 bytes
CB_TF_TPAG = "tf:tp:"  # + pagina de tipos (el servicio viaja en el estado)
CB_TF_TIPO = "tf:t:"  # + tipo_id (UUID, 36): 41 bytes
CB_MR_MENU = "mr:menu"  # SPEC-006: Mis reservas (cliente)
CB_MR_PROX = "mr:prox:"  # + pagina
CB_MR_HIST = "mr:hist:"  # + a|r + ":" + pagina (a = todas, r = solo realizadas)
CB_MR_DET = "mr:d:"  # + reserva_id (UUID, 36): 41 bytes
CB_MR_MOD = "mr:mod:"  # SPEC-004: + reserva_id (UUID, 36): 43 bytes
CB_MR_MFECHA = "mr:md:"  # + AAAA-MM-DD
CB_MR_MFECHA_PAG = "mr:mdp:"  # + pagina de fechas
CB_MR_HORA = "mr:h:"  # + HHMM (la fecha viaja en el estado)
CB_MR_HORA_PAG = "mr:hp:"  # + pagina de horas
CB_MR_ALT = "mr:a:"  # + indice de la alternativa (hasta 5)
CB_MR_MOK = "mr:mok:"  # + reserva_id + ":" + AAAAMMDDHHMM (inicio mostrado en el resumen): 56 bytes
CB_MR_CX = "mr:cx:"  # + reserva_id: pide confirmar la cancelacion (42 bytes)
CB_MR_COK = "mr:cok:"  # + reserva_id: "Si, cancelar reserva" (43 bytes)
CB_AG_HOY = "ag:hoy"  # SPEC-007: agenda de hoy (empleado y administrador)
CB_AG_DIA = "ag:d:"  # + AAAA-MM-DD + ":" + pagina (como maximo 5 + 10 + 1 + 6 = 22 bytes)
CB_AG_OTRA = "ag:otra"
CB_AG_VER = "ag:ver:"  # + reserva_id (UUID, 36): 43 bytes
CB_AG_INI = "ag:ini:"  # + reserva_id: iniciar atencion (43 bytes)
CB_AG_FIN = "ag:fin:"  # + reserva_id: finalizar (43 bytes)
CB_AG_MOD = "ag:mod:"  # SPEC-008 (administrador): + reserva_id, "Modificar fecha" (43 bytes)
CB_AG_MFECHA = "ag:md:"  # + AAAA-MM-DD (la reserva viaja en el estado)
CB_AG_MFECHA_PAG = "ag:mdp:"  # + pagina de fechas
CB_AG_HORA = "ag:h:"  # + HHMM
CB_AG_HORA_PAG = "ag:hp:"  # + pagina de horas
CB_AG_ALT = "ag:a:"  # + indice de la alternativa (hasta 5)
CB_AG_MOK = "ag:mok:"  # + reserva_id + ":" + AAAAMMDDHHMM (inicio del resumen, BUG-004-01): 56 bytes
CB_AG_CX = "ag:cx:"  # + reserva_id: "Cancelar esta reserva" (42 bytes)
CB_AG_COK = "ag:cok:"  # + reserva_id: "Si, cancelar reserva" (43 bytes)
CB_RP_MENU = "rp:menu"  # SPEC-014: Reportes (administrador)
CB_RP_PERIODO = "rp:p:"  # + hoy | 7d | 30d | mes (OpcionPeriodo)
CB_RP_RANGO = "rp:rango"  # periodo propio por texto dd/mm/aaaa dd/mm/aaaa
CB_DP_MENU = "dp:menu"  # SPEC-002: Ver disponibilidad (cliente); sin estado en memoria (DEC-093)
CB_DP_SPAG = "dp:sp:"  # + pagina de servicios
CB_DP_FECHAS = "dp:f:"  # + servicio_id + ":" + pagina de fechas (como maximo 5 + 36 + 1 + 6 = 48 bytes)
CB_DP_DIA = "dp:d:"  # + servicio_id + ":" + AAAA-MM-DD (52 bytes)
CB_RP_VER = "rp:r:"  # + AAAAMMDD:AAAAMMDD:<pagina> (como maximo 5 + 17 + 1 + 6 = 29 bytes, DEC-092)

# Textos de los botones comunes, con su emoji (los callback_data no cambian)
CANCELAR = E.con(E.CANCELAR, "Cancelar")
ANTERIOR = E.con(E.ANTERIOR, "Anterior")
SIGUIENTE = f"Siguiente {E.SIGUIENTE}"
VOLVER = E.con(E.VOLVER, "Volver")
REINTENTAR = E.con(E.REINTENTAR, "Reintentar")
ACTUALIZAR = E.con(E.ACTUALIZAR, "Actualizar")
OTRA_FECHA = E.con(E.OTRO, "Otra fecha")
VOLVER_LISTA = E.con(E.VOLVER, "Volver a la lista")


_ENTRADAS = {  # clave del menu -> callback de la funcionalidad ya construida
    "reservar": CB_RV_MENU,
    "configuracion": CB_CFG_MENU,
    "empleados": CB_EMP_MENU,
    "servicios": CB_CAT_MENU,
    "horarios": CB_HP_MENU,
    "tarifas": CB_TF_MENU,
    "mis_reservas": CB_MR_MENU,
    "agenda": CB_AG_HOY,  # SPEC-007: empleado y administrador
    "atencion": CB_AG_HOY,  # P07-06: "Atender reservas" abre la misma agenda
    "reportes": CB_RP_MENU,  # SPEC-014: administrador
    "disponibilidad": CB_DP_MENU,  # SPEC-002: cliente
}


MENU_CORTO = 20  # caracteres del texto (sin emoji) para compartir fila en el menu principal


def _boton_menu(clave: str, texto: str) -> InlineKeyboardButton:
    etiqueta = E.con(E.MENU_PRINCIPAL[clave], texto) if clave in E.MENU_PRINCIPAL else texto
    if clave in _ENTRADAS:
        return InlineKeyboardButton(etiqueta, callback_data=_ENTRADAS[clave])
    return InlineKeyboardButton(f"{etiqueta} (próximamente)", callback_data=f"{CB_PROX}{clave}")


def menu_por_rol(rol: Rol) -> InlineKeyboardMarkup:
    """Mismo orden de siempre; dos botones seguidos de texto corto comparten fila (solo presentacion)."""
    opciones = MENU[rol]
    filas: list[list[InlineKeyboardButton]] = []
    i = 0
    while i < len(opciones):
        clave, texto = opciones[i]
        if i + 1 < len(opciones) and len(texto) <= MENU_CORTO and len(opciones[i + 1][1]) <= MENU_CORTO:
            filas.append([_boton_menu(clave, texto), _boton_menu(*opciones[i + 1])])
            i += 2
        else:
            filas.append([_boton_menu(clave, texto)])
            i += 1
    return InlineKeyboardMarkup(filas)


def cancelar() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton(CANCELAR, callback_data=CB_CANCELAR)]])


def _b(texto: str, cb: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(texto, callback_data=cb)


def _con_cancelar(*filas: list[InlineKeyboardButton]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([*filas, [_b(CANCELAR, CB_CANCELAR)]])


def menu_configuracion() -> InlineKeyboardMarkup:
    return _con_cancelar(
        [
            _b(E.con(E.VER, "Ver configuración"), CB_CFG_VER),
            _b(E.con(E.EDITAR, "Editar datos"), CB_CFG_DATOS),
        ],
        [
            _b(E.con(E.HORARIOS, "Editar horario"), CB_CFG_HORARIO),
            _b(E.con(E.REGLAS, "Editar reglas"), CB_CFG_REGLAS),
        ],
    )


def dejar_igual() -> InlineKeyboardMarkup:
    return _con_cancelar([_b(E.con(E.OMITIR, "Dejar igual"), CB_CFG_IGUAL)])


def elegir_dia() -> InlineKeyboardMarkup:
    return _con_cancelar(*[[_b(n, f"{CB_CFG_DIA}{i}")] for i, n in enumerate(DIAS_SEMANA)])


def dia_cerrado() -> InlineKeyboardMarkup:
    return _con_cancelar([_b(E.con(E.CERRADO, "Día cerrado"), CB_CFG_CERRADO)])


def elegir_regla() -> InlineKeyboardMarkup:
    return _con_cancelar(*[[_b(et, f"{CB_CFG_REGLA}{k}")] for k, (_, et) in REGLAS.items()])


def guardar_o_cancelar() -> InlineKeyboardMarkup:
    return _con_cancelar([_b(E.con(E.CONFIRMAR, "Guardar"), CB_CFG_GUARDAR)])


def menu_empleados() -> InlineKeyboardMarkup:
    return _con_cancelar(
        [
            _b(E.con(E.VER, "Ver empleados"), CB_EMP_LISTA),
            _b(E.con(E.CREAR, "Vincular empleado"), CB_EMP_VINCULAR),
        ],
    )


def lista_empleados(
    activos: list[tuple[str, str]], pagina: int, hay_anterior: bool, hay_siguiente: bool
) -> InlineKeyboardMarkup:
    """`activos`: (usuario_id, nombre) de los empleados activos de la pagina; un boton cada uno."""
    filas = [
        [_b(E.con(E.DESACTIVAR, f"Desactivar: {nombre[:30]}"), f"{CB_EMP_DESACT}{uid}")]
        for uid, nombre in activos
    ]
    nav = []
    if hay_anterior:
        nav.append(_b(ANTERIOR, f"{CB_EMP_PAG}{pagina - 1}"))
    if hay_siguiente:
        nav.append(_b(SIGUIENTE, f"{CB_EMP_PAG}{pagina + 1}"))
    if nav:
        filas.append(nav)
    filas.append([_b(E.con(E.CREAR, "Vincular empleado"), CB_EMP_VINCULAR)])
    return _con_cancelar(*filas)


def omitir_nombre() -> InlineKeyboardMarkup:
    return _con_cancelar([_b(E.con(E.OMITIR, "Sin nombre"), CB_EMP_SIN_NOMBRE)])


def confirmar_vincular() -> InlineKeyboardMarkup:
    return _con_cancelar([_b(E.con(E.CONFIRMAR, "Vincular"), CB_EMP_OK_VIN)])


def confirmar_desactivar() -> InlineKeyboardMarkup:
    return _con_cancelar([_b(E.con(E.CONFIRMAR, "Desactivar"), CB_EMP_OK_DES)])


def menu_servicios() -> InlineKeyboardMarkup:
    return _con_cancelar(
        [_b(E.con(E.VER, "Ver servicios"), CB_SRV_LISTA), _b(E.con(E.CREAR, "Crear servicio"), CB_SRV_NUEVO)],
    )


def lista_servicios(
    servicios: list[tuple[str, str]], pagina: int, hay_anterior: bool, hay_siguiente: bool
) -> InlineKeyboardMarkup:
    """`servicios`: (servicio_id, nombre) de la pagina; un boton cada uno abre su detalle."""
    filas = [[_b(nombre[:40], f"{CB_SRV_VER}{sid}")] for sid, nombre in servicios]
    nav = []
    if hay_anterior:
        nav.append(_b(ANTERIOR, f"{CB_SRV_PAG}{pagina - 1}"))
    if hay_siguiente:
        nav.append(_b(SIGUIENTE, f"{CB_SRV_PAG}{pagina + 1}"))
    if nav:
        filas.append(nav)
    filas.append([_b(E.con(E.CREAR, "Crear servicio"), CB_SRV_NUEVO)])
    return _con_cancelar(*filas)


def detalle_servicio(servicio_id: str, activo: bool) -> InlineKeyboardMarkup:
    cambio = (
        [_b(E.con(E.DESACTIVAR, "Desactivar"), f"{CB_SRV_DESACTIVAR}{servicio_id}")]
        if activo
        else [_b(E.con(E.ACTIVAR, "Activar"), f"{CB_SRV_ACTIVAR}{servicio_id}")]
    )
    return _con_cancelar(
        [_b(E.con(E.EDITAR, "Editar"), f"{CB_SRV_EDITAR}{servicio_id}")],
        cambio,
        [_b(VOLVER_LISTA, CB_SRV_LISTA)],
    )


def sin_descripcion() -> InlineKeyboardMarkup:
    return _con_cancelar([_b(E.con(E.OMITIR, "Sin descripción"), CB_SRV_SIN_DESC)])


def elegir_campo_servicio() -> InlineKeyboardMarkup:
    return _con_cancelar(
        [_b(E.con(E.EDITAR, "Nombre"), f"{CB_SRV_CAMPO}n")],
        [_b(E.con(E.DURACION, "Duración"), f"{CB_SRV_CAMPO}d")],
        [_b(E.con(E.NOTA, "Descripción"), f"{CB_SRV_CAMPO}p")],
    )


def confirmar_servicio(cb: str, texto: str) -> InlineKeyboardMarkup:
    return _con_cancelar([_b(E.con(E.CONFIRMAR, texto), cb)])


# ---------------------------------------------------------------- Tipos de vehiculo y tarifas (SPEC-011)
def menu_catalogo() -> InlineKeyboardMarkup:
    return _con_cancelar(
        [
            _b(E.con(E.SERVICIO, "Servicios"), CB_SRV_MENU),
            _b(E.con(E.VEHICULO, "Tipos de vehículo"), CB_TIP_LISTA),
        ],
        [_b(E.con(E.PRECIO, "Tarifas"), CB_TAR_MENU)],
    )


def menu_tipos() -> InlineKeyboardMarkup:
    return _con_cancelar(
        [_b(E.con(E.VER, "Ver tipos"), CB_TIP_LISTA), _b(E.con(E.CREAR, "Crear tipo"), CB_TIP_NUEVO)],
        [_b(VOLVER, CB_CAT_MENU)],
    )


def _nav(prefijo: str, pagina: int, hay_anterior: bool, hay_siguiente: bool, sufijo: str = "") -> list[
    InlineKeyboardButton
]:
    nav = []
    if hay_anterior:
        nav.append(_b(ANTERIOR, f"{prefijo}{pagina - 1}{sufijo}"))
    if hay_siguiente:
        nav.append(_b(SIGUIENTE, f"{prefijo}{pagina + 1}{sufijo}"))
    return nav


def _etiqueta(nombre: str, activo: bool, largo: int = 40) -> str:
    return nombre[:largo] if activo else f"{nombre[:largo]} (inactivo)"


def lista_tipos(
    tipos: list[tuple[str, str, bool]], pagina: int, hay_anterior: bool, hay_siguiente: bool
) -> InlineKeyboardMarkup:
    """`tipos`: (tipo_id, nombre, activo) de la pagina; un boton cada uno abre su detalle."""
    filas = [[_b(_etiqueta(n, a), f"{CB_TIP_VER}{tid}")] for tid, n, a in tipos]
    nav = _nav(CB_TIP_PAG, pagina, hay_anterior, hay_siguiente)
    if nav:
        filas.append(nav)
    filas.append([_b(E.con(E.CREAR, "Crear tipo"), CB_TIP_NUEVO)])
    filas.append([_b(VOLVER, CB_CAT_MENU)])
    return _con_cancelar(*filas)


def detalle_tipo(tipo_id: str, activo: bool) -> InlineKeyboardMarkup:
    cambio = (
        [_b(E.con(E.DESACTIVAR, "Desactivar"), f"{CB_TIP_DESACTIVAR}{tipo_id}")]
        if activo
        else [_b(E.con(E.ACTIVAR, "Activar"), f"{CB_TIP_ACTIVAR}{tipo_id}")]
    )
    return _con_cancelar(
        [_b(E.con(E.EDITAR, "Editar nombre"), f"{CB_TIP_EDITAR}{tipo_id}")],
        cambio,
        [_b(VOLVER_LISTA, CB_TIP_LISTA)],
    )


def lista_servicios_tarifa(
    servicios: list[tuple[str, str, bool]], pagina: int, hay_anterior: bool, hay_siguiente: bool
) -> InlineKeyboardMarkup:
    """`servicios`: (servicio_id, nombre, activo); el boton elige el servicio cuyas tarifas se editan."""
    filas = [[_b(_etiqueta(n, a), f"{CB_TAR_SERV}{sid}")] for sid, n, a in servicios]
    nav = _nav(CB_TAR_SPAG, pagina, hay_anterior, hay_siguiente)
    if nav:
        filas.append(nav)
    filas.append([_b(VOLVER, CB_CAT_MENU)])
    return _con_cancelar(*filas)


def lista_tipos_tarifa(
    servicio_id: str,
    filas_tipos: list[tuple[str, str, bool, str]],
    pagina: int,
    hay_anterior: bool,
    hay_siguiente: bool,
) -> InlineKeyboardMarkup:
    """`filas_tipos`: (tipo_id, nombre, activo, precio ya formateado o 'Sin tarifa')."""
    filas = [
        [_b(f"{_etiqueta(n, a, 25)} - {precio}", f"{CB_TAR_TIPO}{tid}")] for tid, n, a, precio in filas_tipos
    ]
    nav = _nav(CB_TAR_TPAG, pagina, hay_anterior, hay_siguiente, f":{servicio_id}")
    if nav:
        filas.append(nav)
    filas.append([_b(E.con(E.OTRO, "Elegir otro servicio"), CB_TAR_MENU)])
    return _con_cancelar(*filas)


def tras_tarifa(servicio_id: str) -> InlineKeyboardMarkup:
    return _con_cancelar(
        [_b(E.con(E.PRECIO, "Ver tarifas del servicio"), f"{CB_TAR_TPAG}0:{servicio_id}")],
        [_b(E.con(E.OTRO, "Elegir otro servicio"), CB_TAR_MENU)],
        [_b(VOLVER, CB_CAT_MENU)],
    )


# ---------------------------------------------------------------- Reservar turno (SPEC-003)
def _rejilla(botones: list[InlineKeyboardButton], columnas: int) -> list[list[InlineKeyboardButton]]:
    return [botones[i : i + columnas] for i in range(0, len(botones), columnas)]


def rv_lista(
    opciones: list[tuple[str, str]], columnas: int, prefijo_pag: str, pagina: int,
    hay_anterior: bool, hay_siguiente: bool,
) -> InlineKeyboardMarkup:
    """`opciones`: (texto, callback_data) de la pagina; navegacion anterior/siguiente y Cancelar."""
    filas = _rejilla([_b(t, c) for t, c in opciones], columnas)
    nav = _nav(prefijo_pag, pagina, hay_anterior, hay_siguiente)
    if nav:
        filas.append(nav)
    return _con_cancelar(*filas)


def rv_omitir() -> InlineKeyboardMarkup:
    return _con_cancelar([_b(E.con(E.OMITIR, "Omitir"), CB_RV_OMITIR)])


def rv_confirmar(token: str) -> InlineKeyboardMarkup:
    return _con_cancelar([_b(E.con(E.CONFIRMAR, "Confirmar"), f"{CB_RV_OK}{token}")])


def rv_alternativas(horas: list[str]) -> InlineKeyboardMarkup:
    """`horas`: texto HH:MM de cada alternativa; el callback lleva su indice."""
    botones = [_b(h, f"{CB_RV_ALT}{i}") for i, h in enumerate(horas)]
    return _con_cancelar(*_rejilla(botones, 3), [_b(E.con(E.OTRO, "Elegir otra hora"), CB_RV_OTRA)])


def rv_fin() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[_b(E.con(E.INICIO, "Volver al menú"), CB_RV_FIN)]])


# ---------------------------------------------------------------- Horarios y puestos (SPEC-012)
def menu_horarios_puestos() -> InlineKeyboardMarkup:
    """Puestos (hp:*), horario (flujo de SPEC-009, `cfg:horario`) y atajo a los servicios (SPEC-010)."""
    return _con_cancelar(
        [_b(E.con(E.PUESTOS, "Puestos"), CB_HP_PUESTOS)],
        [_b(E.con(E.HORARIOS, "Horario de atención"), CB_CFG_HORARIO)],
        [_b(E.con(E.DURACION, "Duración de servicios"), CB_SRV_LISTA)],
    )


def hp_guardar() -> InlineKeyboardMarkup:
    return _con_cancelar([_b(E.con(E.CONFIRMAR, "Guardar"), CB_HP_OK)])


# ---------------------------------------------------------------- Ver servicios y tarifas (SPEC-001)
def volver() -> InlineKeyboardMarkup:
    """Solo 'Volver' (usa Cancelar: sube un nivel)."""
    return InlineKeyboardMarkup([[_b(VOLVER, CB_CANCELAR)]])


def reintentar(cb: str) -> InlineKeyboardMarkup:
    """Reintentar repite la misma consulta (el callback es el de la pantalla que falló)."""
    return _con_cancelar([_b(REINTENTAR, cb)])


def tf_servicios(
    servicios: list[tuple[str, str]], pagina: int, hay_anterior: bool, hay_siguiente: bool
) -> InlineKeyboardMarkup:
    filas = [[_b(nombre[:40], f"{CB_TF_SERV}{sid}")] for sid, nombre in servicios]
    nav = _nav(CB_TF_LISTA, pagina, hay_anterior, hay_siguiente)
    if nav:
        filas.append(nav)
    return _con_cancelar(*filas)


def tf_tipos(
    tipos: list[tuple[str, str]], pagina: int, hay_anterior: bool, hay_siguiente: bool
) -> InlineKeyboardMarkup:
    filas = [[_b(nombre[:40], f"{CB_TF_TIPO}{tid}")] for tid, nombre in tipos]
    nav = _nav(CB_TF_TPAG, pagina, hay_anterior, hay_siguiente)
    if nav:
        filas.append(nav)
    filas.append([_b(E.con(E.OTRO, "Ver otros servicios"), CB_TF_MENU)])
    return _con_cancelar(*filas)


def tf_sin_tipos() -> InlineKeyboardMarkup:
    return _con_cancelar([_b(E.con(E.OTRO, "Ver otros servicios"), CB_TF_MENU)])


def tf_tras_precio(servicio_id: str) -> InlineKeyboardMarkup:
    return _con_cancelar(
        [_b(E.con(E.OTRO, "Elegir otro tipo"), f"{CB_TF_SERV}{servicio_id}")],
        [_b(E.con(E.OTRO, "Ver otros servicios"), CB_TF_MENU)],
    )


# ---------------------------------------------------------------- Mis reservas (SPEC-006)
def mr_menu() -> InlineKeyboardMarkup:
    return _con_cancelar(
        [
            _b(E.con(E.AGENDA, "Próximas"), f"{CB_MR_PROX}0"),
            _b(E.con(E.VER, "Historial"), f"{CB_MR_HIST}a:0"),
        ],
    )


def mr_lista(
    reservas: list[tuple[str, str]], prefijo_pag: str, pagina: int, hay_anterior: bool, hay_siguiente: bool,
    filtro: str | None,
) -> InlineKeyboardMarkup:
    """`reservas`: (reserva_id, etiqueta). `filtro`: 'a' (historial, ofrece Solo realizadas), 'r' (ofrece
    Ver todas) o None (próximas). `prefijo_pag` ya incluye el filtro (p. ej. `mr:hist:a:`)."""
    filas = [[_b(et[:40], f"{CB_MR_DET}{rid}")] for rid, et in reservas]
    nav = _nav(prefijo_pag, pagina, hay_anterior, hay_siguiente)
    if nav:
        filas.append(nav)
    if filtro == "a":
        filas.append([_b(E.con(E.FINALIZAR, "Solo realizadas"), f"{CB_MR_HIST}r:0")])
    elif filtro == "r":
        filas.append([_b(E.con(E.VER, "Ver todas"), f"{CB_MR_HIST}a:0")])
    return _con_cancelar(*filas)


def mr_vacia(filtro: str | None) -> InlineKeyboardMarkup:
    if filtro == "r":
        return _con_cancelar([_b(E.con(E.VER, "Ver todas"), f"{CB_MR_HIST}a:0")])
    return volver()


def mr_detalle(
    lista_cb: str, reserva_id: str | None = None, accionable: bool = False
) -> InlineKeyboardMarkup:
    """Modificar y cancelar solo se ofrecen en una reserva `confirmada` (DEC-062); el backend decide igual."""
    acciones = (
        [
            [_b(E.con(E.MODIFICAR_FECHA, "Modificar fecha"), f"{CB_MR_MOD}{reserva_id}")],
            [_b(E.con(E.CANCELAR_RESERVA, "Cancelar esta reserva"), f"{CB_MR_CX}{reserva_id}")],
        ]
        if accionable and reserva_id
        else []
    )
    return _con_cancelar(*acciones, [_b(VOLVER_LISTA, lista_cb)])


def mr_mok_callback(reserva_id: str, inicio: datetime) -> str:
    """Callback de confirmar: lleva la hora que muestra el resumen (BUG-004-01); 56 bytes."""
    return f"{CB_MR_MOK}{reserva_id}:{inicio:%Y%m%d%H%M}"


def mr_mod_confirmar(reserva_id: str, inicio: datetime) -> InlineKeyboardMarkup:
    return _con_cancelar([_b(E.con(E.CONFIRMAR, "Sí, mover reserva"), mr_mok_callback(reserva_id, inicio))])


def mr_mod_alternativas(horas: list[str]) -> InlineKeyboardMarkup:
    """`horas`: HH:MM de cada alternativa; el callback lleva su indice. Siempre se puede elegir otra hora."""
    botones = [_b(h, f"{CB_MR_ALT}{i}") for i, h in enumerate(horas)]
    return _con_cancelar(*_rejilla(botones, 3), [_b(E.con(E.OTRO, "Elegir otra hora"), f"{CB_MR_HORA_PAG}0")])


def mr_cx_confirmar(reserva_id: str) -> InlineKeyboardMarkup:
    return _con_cancelar([_b(E.con(E.CONFIRMAR, "Sí, cancelar reserva"), f"{CB_MR_COK}{reserva_id}")])


def mr_fin() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[_b(E.con(E.LISTA, "Ver mis reservas"), f"{CB_MR_PROX}0")]])


# ---------------------------------------------------------------- Agenda y atencion (SPEC-007)
def _ag_fechas(fecha: date, pagina: int) -> list[list[InlineKeyboardButton]]:
    """Ayer y Mañana solo se dibujan si existen (en date.min / date.max no hay dia anterior / siguiente)."""
    navegar = []
    if fecha > date.min:
        ayer = f"{CB_AG_DIA}{(fecha - timedelta(days=1)).isoformat()}:0"
        navegar.append(_b(E.con(E.ANTERIOR, "Ayer"), ayer))
    if fecha < date.max:
        navegar.append(_b(f"Mañana {E.SIGUIENTE}", f"{CB_AG_DIA}{(fecha + timedelta(days=1)).isoformat()}:0"))
    filas = [navegar] if navegar else []
    filas.append([_b(OTRA_FECHA, CB_AG_OTRA), _b(ACTUALIZAR, f"{CB_AG_DIA}{fecha.isoformat()}:{pagina}")])
    return filas


def ag_lista(
    reservas: list[tuple[str, str]], fecha: date, pagina: int, hay_anterior: bool, hay_siguiente: bool
) -> InlineKeyboardMarkup:
    """`reservas`: (reserva_id, etiqueta) de la pagina; navegacion de paginas y de fecha."""
    filas = [[_b(et[:40], f"{CB_AG_VER}{rid}")] for rid, et in reservas]
    nav = _nav(f"{CB_AG_DIA}{fecha.isoformat()}:", pagina, hay_anterior, hay_siguiente)
    if nav:
        filas.append(nav)
    return _con_cancelar(*filas, *_ag_fechas(fecha, pagina))


def ag_detalle(
    lista_cb: str, reserva_id: str, puede_iniciar: bool, puede_finalizar: bool, puede_gestionar: bool = False
) -> InlineKeyboardMarkup:
    acciones = []
    if puede_iniciar:
        acciones.append([_b(E.con(E.INICIAR, "Iniciar atención"), f"{CB_AG_INI}{reserva_id}")])
    if puede_finalizar:
        acciones.append([_b(E.con(E.FINALIZAR, "Finalizar"), f"{CB_AG_FIN}{reserva_id}")])
    if puede_gestionar:  # SPEC-008: administrador y reserva confirmada (AC-008-18); el backend decide igual
        acciones.append([_b(E.con(E.MODIFICAR_FECHA, "Modificar fecha"), f"{CB_AG_MOD}{reserva_id}")])
        acciones.append([_b(E.con(E.CANCELAR_RESERVA, "Cancelar esta reserva"), f"{CB_AG_CX}{reserva_id}")])
    return _con_cancelar(*acciones, [_b(E.con(E.VOLVER, "Volver a la agenda"), lista_cb)])


# ---------------------------------------------------------------- Gestion por el negocio (SPEC-008)
def ag_mok_callback(reserva_id: str, inicio: datetime) -> str:
    """Confirmar lleva la hora que muestra el resumen (BUG-004-01): un resumen viejo no ejecuta otra hora."""
    return f"{CB_AG_MOK}{reserva_id}:{inicio:%Y%m%d%H%M}"


def ag_mod_confirmar(reserva_id: str, inicio: datetime) -> InlineKeyboardMarkup:
    return _con_cancelar([_b(E.con(E.CONFIRMAR, "Sí, mover reserva"), ag_mok_callback(reserva_id, inicio))])


def ag_mod_alternativas(horas: list[str]) -> InlineKeyboardMarkup:
    """`horas`: HH:MM de cada alternativa; el callback lleva su indice. Siempre se puede elegir otra hora."""
    botones = [_b(h, f"{CB_AG_ALT}{i}") for i, h in enumerate(horas)]
    return _con_cancelar(*_rejilla(botones, 3), [_b(E.con(E.OTRO, "Elegir otra hora"), f"{CB_AG_HORA_PAG}0")])


def ag_cx_confirmar(reserva_id: str) -> InlineKeyboardMarkup:
    return _con_cancelar([_b(E.con(E.CONFIRMAR, "Sí, cancelar reserva"), f"{CB_AG_COK}{reserva_id}")])


def ag_fin(lista_cb: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[_b(E.con(E.VOLVER, "Volver a la agenda"), lista_cb)]])


# ---------------------------------------------------------------- Reportes (SPEC-014)
def rp_ver_callback(desde: date, hasta: date, pagina: int) -> str:
    """El periodo viaja en el boton (DEC-092): la pagina no depende del estado en memoria."""
    return f"{CB_RP_VER}{desde:%Y%m%d}:{hasta:%Y%m%d}:{pagina}"


def rp_menu() -> InlineKeyboardMarkup:
    return _con_cancelar(
        [
            _b(E.con(E.FECHA, "Hoy"), f"{CB_RP_PERIODO}hoy"),
            _b(E.con(E.FECHA, "Últimos 7 días"), f"{CB_RP_PERIODO}7d"),
        ],
        [
            _b(E.con(E.FECHA, "Últimos 30 días"), f"{CB_RP_PERIODO}30d"),
            _b(E.con(E.AGENDA, "Este mes"), f"{CB_RP_PERIODO}mes"),
        ],
        [_b(E.con(E.EDITAR, "Rango de fechas"), CB_RP_RANGO)],
    )


def rp_reporte(desde: date, hasta: date, pagina: int, total_paginas: int) -> InlineKeyboardMarkup:
    filas = []
    nav = []
    if pagina > 0:
        nav.append(_b(ANTERIOR, rp_ver_callback(desde, hasta, pagina - 1)))
    if pagina + 1 < total_paginas:
        nav.append(_b(SIGUIENTE, rp_ver_callback(desde, hasta, pagina + 1)))
    if nav:
        filas.append(nav)
    filas.append(
        [_b(ACTUALIZAR, rp_ver_callback(desde, hasta, pagina)), _b(E.con(E.OTRO, "Otro periodo"), CB_RP_MENU)]
    )
    return _con_cancelar(*filas)


# ---------------------------------------------------------------- Ver disponibilidad (SPEC-002, cliente)
def dp_dia_callback(servicio_id: str, fecha: date) -> str:
    """52 bytes: el servicio y la fecha viajan en el boton (sin estado en memoria, DEC-093)."""
    return f"{CB_DP_DIA}{servicio_id}:{fecha.isoformat()}"


def dp_fechas_callback(servicio_id: str, pagina: int = 0) -> str:
    return f"{CB_DP_FECHAS}{servicio_id}:{pagina}"


def dp_horas(servicio_id: str, fecha: date) -> InlineKeyboardMarkup:
    return _con_cancelar(
        [
            _b(ACTUALIZAR, dp_dia_callback(servicio_id, fecha)),
            _b(OTRA_FECHA, dp_fechas_callback(servicio_id)),
        ],
        [_b(E.con(E.RESERVAR, "Reservar este servicio"), CB_RV_MENU)],
    )


def dp_sugerencias(servicio_id: str, fechas: list[tuple[str, date]]) -> InlineKeyboardMarkup:
    """`fechas`: (etiqueta, fecha) de las otras fechas con cupo, en orden cronologico (AC-002-02)."""
    botones = [_b(t, dp_dia_callback(servicio_id, f)) for t, f in fechas]
    return _con_cancelar(*_rejilla(botones, 2), [_b(OTRA_FECHA, dp_fechas_callback(servicio_id))])


def dp_sin_disponibilidad(servicio_id: str, fecha: date) -> InlineKeyboardMarkup:
    """Sin ningun dia con cupo: sin botones de fecha (AC-002-03)."""
    return _con_cancelar([_b(ACTUALIZAR, dp_dia_callback(servicio_id, fecha))])


def demo_roles() -> InlineKeyboardMarkup:
    """/demo_rol sin argumento: un boton por rol (modo demo)."""
    roles = ((E.ROL_CLIENTE, "Cliente", Rol.CLIENTE), (E.ROL_EMPLEADO, "Empleado", Rol.EMPLEADO),
             (E.ROL_ADMINISTRADOR, "Administrador", Rol.ADMINISTRADOR))
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(E.con(emoji, nombre), callback_data=f"{CB_DEMO}{rol.value}")]
         for emoji, nombre, rol in roles]
    )
