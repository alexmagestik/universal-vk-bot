"""
Менеджер памяти (MemoryManager).

Отвечает за:
- Добавление сообщений (`role`, `content`, `timestamp`) в историю конкретного диалога;
- Автоматическое удаление старых сообщений при превышении лимита (максимум 100 последних сообщений);
- Получение истории активного диалога;
- Очистку истории диалога и учёт расхода токенов пользователя.
"""

from typing import List

from config.settings import settings
from models.schemas import ChatMessage, MessageRole, TokenUsage, current_iso_timestamp
from storage.base import AbstractUserStorage
from utils.logger import get_logger

logger = get_logger(__name__)


class MemoryManager:
    """Управляет краткосрочной памятью (до 100 сообщений на каждый диалог пользователя)."""

    def __init__(
        self,
        storage: AbstractUserStorage,
        max_messages: int | None = None,
    ) -> None:
        self.storage = storage
        self.max_messages: int = max_messages or settings.max_history_messages

    async def get_active_history(self, user_id: int) -> List[ChatMessage]:
        """Возвращает последние сообщения (до 100 шт.) активного диалога пользователя."""
        profile = await self.storage.load_user(user_id)
        active_id = profile.active_dialog_id
        messages = profile.history.get(active_id, [])
        return messages[-self.max_messages :]

    async def add_message(
        self,
        user_id: int,
        role: MessageRole | str,
        content: str,
    ) -> ChatMessage:
        """
        Добавляет одно сообщение в историю активного диалога
        и автоматически обрезает историю до `self.max_messages` (100 последних сообщений).
        """
        profile = await self.storage.load_user(user_id)
        active_id = profile.active_dialog_id

        role_str = role.value if isinstance(role, MessageRole) else str(role)
        new_msg = ChatMessage(
            role=role_str,
            content=content,
            timestamp=current_iso_timestamp(),
        )

        dialog_history = profile.history.setdefault(active_id, [])
        dialog_history.append(new_msg)

        # Оставляем максимум 100 последних сообщений
        if len(dialog_history) > self.max_messages:
            profile.history[active_id] = dialog_history[-self.max_messages :]

        active_dialog = profile.get_active_dialog()
        if active_dialog:
            active_dialog.updated_at = current_iso_timestamp()

        await self.storage.save_user(profile)
        return new_msg

    async def save_turn(
        self,
        user_id: int,
        user_text: str,
        assistant_text: str,
        usage: TokenUsage,
    ) -> None:
        """
        Атомарно сохраняет пару сообщений (user + assistant), обрезает историю
        до 100 последних сообщений и обновляет счётчики токенов пользователя.
        """
        profile = await self.storage.load_user(user_id)
        active_id = profile.active_dialog_id

        dialog_history = profile.history.setdefault(active_id, [])
        dialog_history.append(
            ChatMessage(
                role=MessageRole.USER.value,
                content=user_text,
                timestamp=current_iso_timestamp(),
            )
        )
        dialog_history.append(
            ChatMessage(
                role=MessageRole.ASSISTANT.value,
                content=assistant_text,
                timestamp=current_iso_timestamp(),
            )
        )

        # Автоматическое удаление старых сообщений свыше лимита (100)
        if len(dialog_history) > self.max_messages:
            profile.history[active_id] = dialog_history[-self.max_messages :]

        active_dialog = profile.get_active_dialog()
        if active_dialog:
            active_dialog.updated_at = current_iso_timestamp()

        profile.settings.register_usage(usage)
        await self.storage.save_user(profile)

        logger.debug(
            "Сохранён ход диалога user_id=%s, dialog_id=%s (история: %d/%d сообщений)",
            user_id,
            active_id,
            len(profile.history[active_id]),
            self.max_messages,
        )

    async def clear_active_history(self, user_id: int) -> int:
        """Очищает историю сообщений активного диалога и возвращает количество удалённых сообщений."""
        profile = await self.storage.load_user(user_id)
        active_id = profile.active_dialog_id
        removed_count = len(profile.history.get(active_id, []))
        profile.history[active_id] = []

        active_dialog = profile.get_active_dialog()
        if active_dialog:
            active_dialog.updated_at = current_iso_timestamp()

        await self.storage.save_user(profile)
        logger.info(
            "Очищена история активного диалога %s для user_id=%s (удалено %d сообщений)",
            active_id,
            user_id,
            removed_count,
        )
        return removed_count
