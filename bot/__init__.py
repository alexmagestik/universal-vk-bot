"""Модуль VK-бота: инициализация зависимостей, состояния и обработчики событий VKBottle."""

from .dependencies import (
    ai_service,
    api,
    dialog_manager,
    labeler,
    memory_manager,
    state_dispenser,
    storage,
)
from .handlers import register_handlers
from .states import DialogStates

__all__ = (
    "DialogStates",
    "ai_service",
    "api",
    "dialog_manager",
    "labeler",
    "memory_manager",
    "register_handlers",
    "state_dispenser",
    "storage",
)
