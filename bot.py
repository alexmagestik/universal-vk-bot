"""
Точка входа для запуска интеллектуального AI-помощника ВКонтакте на базе VKBottle и OpenAI API (gpt-4o-mini).
"""

from vkbottle import Bot, VKAPIError

from bot.dependencies import api, labeler, state_dispenser
from bot.handlers import register_handlers
from config.settings import settings
from utils.logger import get_logger, setup_logging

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


def main() -> None:
    """Запускает Long Poll цикл обработки событий ВКонтакте."""
    vk_bot = create_bot()
    logger.info(
        "Запуск VK AI-бота (модель=%s, хранилище=%s)...",
        settings.openai_model,
        settings.users_storage_dir,
    )
    vk_bot.run_forever()


if __name__ == "__main__":
    main()
