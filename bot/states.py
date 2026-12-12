"""Состояния FSM (State Dispenser) для многошаговых действий пользователя в боте."""

from vkbottle import BaseStateGroup


class DialogStates(BaseStateGroup):
    """Группа состояний при работе с диалогами."""

    WAITING_FOR_RENAME = "waiting_for_rename"
