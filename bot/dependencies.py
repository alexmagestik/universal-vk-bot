"""Контейнер зависимостей (DI) для связывания VKBottle с сервисным слоем и JSON-хранилищем."""

from vkbottle import API, BuiltinStateDispenser
from vkbottle.bot import BotLabeler

from config.settings import settings
from services.ai_service import AIService
from services.dialog_manager import DialogManager
from services.memory_manager import MemoryManager
from storage.json_storage import JSONUserStorage

# VKBottle ядро
api = API(token=settings.vk_token)
labeler = BotLabeler()
state_dispenser = BuiltinStateDispenser()

# Хранилище и сервисный слой
storage = JSONUserStorage(storage_dir=settings.users_storage_dir)
dialog_manager = DialogManager(storage=storage)
memory_manager = MemoryManager(
    storage=storage,
    max_messages=settings.max_history_messages,
)
ai_service = AIService()
