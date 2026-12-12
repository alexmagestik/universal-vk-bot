"""
Точка входа для запуска интеллектуального AI-помощника ВКонтакте на базе VKBottle и OpenAI API (gpt-4o-mini).
"""

from bot import create_bot
from config.settings import settings
from utils.logger import get_logger

logger = get_logger(__name__)


def main() -> None:
    """Запускает Long Poll цикл обработки событий ВКонтакте."""
    vk_bot = create_bot()
    logger.info(
        "Запуск VK AI-бота (модель=%s, хранилище=%s)...",
        settings.openai_model,
        settings.users_storage_dir,
    )
    vk_bot.run()


if __name__ == "__main__":
    main()
