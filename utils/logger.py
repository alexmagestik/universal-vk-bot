"""Настройка централизованного логирования приложения."""

import logging
import sys
from typing import Optional

from loguru import logger as loguru_logger

from config.settings import settings


def setup_logging(level: Optional[str] = None) -> None:
    """Конфигурирует стандартный логгер Python и loguru (для VKBottle) с единым уровнем логирования."""
    log_level_name = (level or settings.log_level).upper()
    numeric_level = getattr(logging, log_level_name, logging.INFO)

    logging.basicConfig(
        level=numeric_level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout)],
        force=True,
    )
    # Уменьшаем шум от низкоуровневых сетевых логов и DEBUG-логов VKBottle
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("vkbottle").setLevel(numeric_level)

    loguru_logger.remove()
    loguru_logger.add(
        sys.stderr,
        level=log_level_name,
        format="<level>{level: <8}</level> | {time:YYYY-MM-DD HH:mm:ss} | {name}:{function}:{line} > <level>{message}</level>",
    )


def get_logger(name: str) -> logging.Logger:
    """Возвращает именованный логгер для модуля."""
    return logging.getLogger(name)
