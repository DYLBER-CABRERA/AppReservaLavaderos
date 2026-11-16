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


def menu_por_rol(rol: Rol) -> InlineKeyboardMarkup:
    filas = [
        [InlineKeyboardButton(texto, callback_data=CB_CFG_MENU)]
        if clave == "configuracion"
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
