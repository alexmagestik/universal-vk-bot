"""Инструменты UX ВКонтакте: асинхронная имитация печати (typing) и статус «Бот думает...»."""

import asyncio
from contextlib import suppress
from typing import Optional

from vkbottle import API
from vkbottle.bot import Message

from utils.logger import get_logger

logger = get_logger(__name__)


class TypingIndicator:
    """
    Асинхронный контекстный менеджер, который поддерживает статус
    «печатает...» (`messages.setActivity(type='typing')`) в диалоге ВКонтакте,
    пока выполняется запрос к LLM.
    """

    def __init__(self, api: API, peer_id: int, interval: float = 4.0) -> None:
        self._api = api
        self._peer_id = peer_id
        self._interval = interval
        self._task: Optional[asyncio.Task[None]] = None
        self._running = False

    async def _loop(self) -> None:
        while self._running:
            try:
                await self._api.messages.set_activity(
                    peer_id=self._peer_id,
                    type="typing",
                )
            except Exception as exc:
                logger.debug("Не удалось обновить статус typing для peer_id=%s: %s", self._peer_id, exc)
            await asyncio.sleep(self._interval)

    async def __aenter__(self) -> "TypingIndicator":
        self._running = True
        self._task = asyncio.create_task(self._loop())
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task


async def send_thinking_status(message: Message) -> Optional[int]:
    """
    Отправляет временное сообщение «⏳ Бот думает...» и возвращает его conversation_message_id
    или message_id, чтобы при возможности удалить или заменить его после генерации ответа.
    """
    try:
        response = await message.answer("⏳ Бот думает над ответом...")
        if isinstance(response, int):
            return response
    except Exception as exc:
        logger.debug("Не удалось отправить статус 'Бот думает...': %s", exc)
    return None
