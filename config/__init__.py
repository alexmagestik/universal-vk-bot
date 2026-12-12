"""Модуль конфигурации и системных промптов."""

from .prompts import ROLE_PROMPTS, RoleInfo, get_role_info, get_role_prompt
from .settings import Settings, settings

__all__ = (
    "ROLE_PROMPTS",
    "RoleInfo",
    "Settings",
    "get_role_info",
    "get_role_prompt",
    "settings",
)
