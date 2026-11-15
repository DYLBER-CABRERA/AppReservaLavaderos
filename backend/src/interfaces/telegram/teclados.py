"""Teclados inline."""
from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from src.interfaces.telegram.mensajes import MENU
from src.shared.contexto import Rol

CB_CANCELAR = "cancelar"
CB_PROX = "prox:"


def menu_por_rol(rol: Rol) -> InlineKeyboardMarkup:
    filas = [
        [InlineKeyboardButton(f"{texto} (proximamente)", callback_data=f"{CB_PROX}{clave}")]
        for clave, texto in MENU[rol]
    ]
    return InlineKeyboardMarkup(filas)


def cancelar() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton("Cancelar", callback_data=CB_CANCELAR)]])
