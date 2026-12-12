"""Модуль VK-бота: инициализация зависимостей, состояния и обработчики событий VKBottle."""

from vkbottle import Bot, VKAPIError

from utils.logger import get_logger, setup_logging
from config.settings import settings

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

logger = get_logger(__name__)


def create_bot() -> Bot:
    """Создаёт, конфигурирует и возвращает экземпляр VKBottle Bot."""
    setup_logging()
    settings.validate()

    # Создаём директорию для JSON-файлов пользователей (`users/`), если она ещё не создана
    settings.users_storage_dir.mkdir(parents=True, exist_ok=True)

    # Регистрируем обработчики сообщений и кнопок
    register_handlers(labeler)

    vk_bot = Bot(
        api=api,
        labeler=labeler,
        state_dispenser=state_dispenser,
    )

    @vk_bot.error_handler.register_error_handler(VKAPIError)
    async def vk_api_error_handler(err: VKAPIError) -> None:
        logger.error("Ошибка VK API [%s]: %s", err.code, err.error_msg)

    @vk_bot.error_handler.register_error_handler(Exception)
    async def global_exception_handler(err: Exception) -> None:
        logger.exception("Необработанное исключение в VKBottle: %s", err)

    return vk_bot


__all__ = (
    "DialogStates",
    "ai_service",
    "api",
    "create_bot",
    "dialog_manager",
    "labeler",
    "memory_manager",
    "register_handlers",
    "state_dispenser",
    "storage",
)

