"""Teclados inline."""
from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from src.interfaces.telegram.mensajes import DIAS_SEMANA, MENU, REGLAS
from src.shared.contexto import Rol

CB_CANCELAR = "cancelar"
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


def menu_por_rol(rol: Rol) -> InlineKeyboardMarkup:
    filas = [
        [InlineKeyboardButton(texto, callback_data=CB_CFG_MENU)]
        if clave == "configuracion"
        else [InlineKeyboardButton(texto, callback_data=CB_EMP_MENU)]
        if clave == "empleados"
        else [InlineKeyboardButton(texto, callback_data=CB_SRV_MENU)]
        if clave == "servicios"
        else [InlineKeyboardButton(f"{texto} (proximamente)", callback_data=f"{CB_PROX}{clave}")]
        for clave, texto in MENU[rol]
    ]
    return InlineKeyboardMarkup(filas)


def cancelar() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton("Cancelar", callback_data=CB_CANCELAR)]])


def _b(texto: str, cb: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(texto, callback_data=cb)


def _con_cancelar(*filas: list[InlineKeyboardButton]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([*filas, [_b("Cancelar", CB_CANCELAR)]])


def menu_configuracion() -> InlineKeyboardMarkup:
    return _con_cancelar(
        [_b("Ver configuracion", CB_CFG_VER)],
        [_b("Editar datos", CB_CFG_DATOS)],
        [_b("Editar horario", CB_CFG_HORARIO)],
        [_b("Editar reglas", CB_CFG_REGLAS)],
    )


def dejar_igual() -> InlineKeyboardMarkup:
    return _con_cancelar([_b("Dejar igual", CB_CFG_IGUAL)])


def elegir_dia() -> InlineKeyboardMarkup:
    return _con_cancelar(*[[_b(n, f"{CB_CFG_DIA}{i}")] for i, n in enumerate(DIAS_SEMANA)])


def dia_cerrado() -> InlineKeyboardMarkup:
    return _con_cancelar([_b("Dia cerrado", CB_CFG_CERRADO)])


def elegir_regla() -> InlineKeyboardMarkup:
    return _con_cancelar(*[[_b(et, f"{CB_CFG_REGLA}{k}")] for k, (_, et) in REGLAS.items()])


def guardar_o_cancelar() -> InlineKeyboardMarkup:
    return _con_cancelar([_b("Guardar", CB_CFG_GUARDAR)])


def menu_empleados() -> InlineKeyboardMarkup:
    return _con_cancelar(
        [_b("Ver empleados", CB_EMP_LISTA)],
        [_b("Vincular empleado", CB_EMP_VINCULAR)],
    )


def lista_empleados(
    activos: list[tuple[str, str]], pagina: int, hay_anterior: bool, hay_siguiente: bool
) -> InlineKeyboardMarkup:
    """`activos`: (usuario_id, nombre) de los empleados activos de la pagina; un boton cada uno."""
    filas = [[_b(f"Desactivar: {nombre[:30]}", f"{CB_EMP_DESACT}{uid}")] for uid, nombre in activos]
    nav = []
    if hay_anterior:
        nav.append(_b("◀ Anterior", f"{CB_EMP_PAG}{pagina - 1}"))
    if hay_siguiente:
        nav.append(_b("Siguiente ▶", f"{CB_EMP_PAG}{pagina + 1}"))
    if nav:
        filas.append(nav)
    filas.append([_b("Vincular empleado", CB_EMP_VINCULAR)])
    return _con_cancelar(*filas)


def omitir_nombre() -> InlineKeyboardMarkup:
    return _con_cancelar([_b("Sin nombre", CB_EMP_SIN_NOMBRE)])


def confirmar_vincular() -> InlineKeyboardMarkup:
    return _con_cancelar([_b("Vincular", CB_EMP_OK_VIN)])


def confirmar_desactivar() -> InlineKeyboardMarkup:
    return _con_cancelar([_b("Desactivar", CB_EMP_OK_DES)])


def menu_servicios() -> InlineKeyboardMarkup:
    return _con_cancelar(
        [_b("Ver servicios", CB_SRV_LISTA)],
        [_b("Crear servicio", CB_SRV_NUEVO)],
    )


def lista_servicios(
    servicios: list[tuple[str, str]], pagina: int, hay_anterior: bool, hay_siguiente: bool
) -> InlineKeyboardMarkup:
    """`servicios`: (servicio_id, nombre) de la pagina; un boton cada uno abre su detalle."""
    filas = [[_b(nombre[:40], f"{CB_SRV_VER}{sid}")] for sid, nombre in servicios]
    nav = []
    if hay_anterior:
        nav.append(_b("◀ Anterior", f"{CB_SRV_PAG}{pagina - 1}"))
    if hay_siguiente:
        nav.append(_b("Siguiente ▶", f"{CB_SRV_PAG}{pagina + 1}"))
    if nav:
        filas.append(nav)
    filas.append([_b("Crear servicio", CB_SRV_NUEVO)])
    return _con_cancelar(*filas)


def detalle_servicio(servicio_id: str, activo: bool) -> InlineKeyboardMarkup:
    cambio = (
        [_b("Desactivar", f"{CB_SRV_DESACTIVAR}{servicio_id}")]
        if activo
        else [_b("Activar", f"{CB_SRV_ACTIVAR}{servicio_id}")]
    )
    return _con_cancelar(
        [_b("Editar", f"{CB_SRV_EDITAR}{servicio_id}")], cambio, [_b("Volver a la lista", CB_SRV_LISTA)]
    )


def sin_descripcion() -> InlineKeyboardMarkup:
    return _con_cancelar([_b("Sin descripcion", CB_SRV_SIN_DESC)])


def elegir_campo_servicio() -> InlineKeyboardMarkup:
    return _con_cancelar(
        [_b("Nombre", f"{CB_SRV_CAMPO}n")],
        [_b("Duracion", f"{CB_SRV_CAMPO}d")],
        [_b("Descripcion", f"{CB_SRV_CAMPO}p")],
    )


def confirmar_servicio(cb: str, texto: str) -> InlineKeyboardMarkup:
    return _con_cancelar([_b(texto, cb)])
