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


def menu_por_rol(rol: Rol) -> InlineKeyboardMarkup:
    filas = [
        [InlineKeyboardButton(texto, callback_data=CB_CFG_MENU)]
        if clave == "configuracion"
        else [InlineKeyboardButton(texto, callback_data=CB_EMP_MENU)]
        if clave == "empleados"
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
