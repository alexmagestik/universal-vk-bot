"""Контейнер зависимостей (DI) для связывания VKBottle с сервисным слоем и JSON-хранилищем."""

import ssl

import aiohttp
import certifi
from vkbottle import API, AiohttpClient, BuiltinStateDispenser
from vkbottle.bot import BotLabeler

from config.settings import settings
from services.ai_service import AIService
from services.dialog_manager import DialogManager
from services.memory_manager import MemoryManager
from storage.json_storage import JSONUserStorage


class CertifiAiohttpClient(AiohttpClient):
    """
    HTTP-клиент VKBottle с явно подключённым корневым сертификатом certifi.
    Решает проблему `SSLCertVerificationError` на macOS Python 3.12+ при запросах к `api.vk.ru`.
    """

    def __init__(self) -> None:
        self._ssl_context = ssl.create_default_context(cafile=certifi.where())
        super().__init__()

    async def _ensure_connector(self) -> None:
        if "connector" not in self._session_params or getattr(
            self._session_params["connector"], "closed", True
        ):
            self._session_params["connector"] = aiohttp.TCPConnector(
                ssl=self._ssl_context
            )

    def request(self, url: str, method: str = "GET", data=None, **kwargs):  # type: ignore[override]
        kwargs.setdefault("ssl", self._ssl_context)
        return super().request(url, method, data, **kwargs)


# VKBottle ядро
http_client = CertifiAiohttpClient()
api = API(token=settings.vk_token, http_client=http_client)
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
