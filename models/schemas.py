"""Типизированные доменные модели (OOP) для хранения состояния и работы с AI."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional


class MessageRole(str, Enum):
    """Роли сообщений в контекстном окне OpenAI API."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


def current_iso_timestamp() -> str:
    """Возвращает текущее время в формате ISO 8601 (UTC)."""
    return datetime.now(timezone.utc).isoformat()


@dataclass
class ChatMessage:
    """Элемент истории сообщений внутри диалога."""

    role: str
    content: str
    timestamp: str = field(default_factory=current_iso_timestamp)

    def to_dict(self) -> Dict[str, str]:
        """Сериализует сообщение для сохранения в JSON."""
        return {
            "role": self.role,
            "content": self.content,
            "timestamp": self.timestamp,
        }

    def to_openai_dict(self) -> Dict[str, str]:
        """Преобразует сообщение в формат OpenAI Chat Completions API."""
        return {
            "role": self.role,
            "content": self.content,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ChatMessage":
        """Десериализует сообщение из JSON-словаря."""
        return cls(
            role=str(data.get("role", MessageRole.USER.value)),
            content=str(data.get("content", "")),
            timestamp=str(data.get("timestamp", current_iso_timestamp())),
        )


@dataclass
class Dialog:
    """Модель отдельного независимого диалога пользователя."""

    id: str
    title: str
    mode: str = "assistant"
    created_at: str = field(default_factory=current_iso_timestamp)
    updated_at: str = field(default_factory=current_iso_timestamp)

    def to_dict(self) -> Dict[str, Any]:
        """Сериализует метаданные диалога в словарь."""
        return {
            "id": self.id,
            "title": self.title,
            "mode": self.mode,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Dialog":
        """Десериализует диалог из JSON-словаря."""
        return cls(
            id=str(data["id"]),
            title=str(data.get("title", "Диалог")),
            mode=str(data.get("mode", "assistant")),
            created_at=str(data.get("created_at", current_iso_timestamp())),
            updated_at=str(data.get("updated_at", current_iso_timestamp())),
        )


@dataclass
class UserSettings:
    """Настройки пользователя и накопительная статистика расхода токенов."""

    model: str = "gpt-4o-mini"
    default_mode: str = "assistant"
    temperature: float = 0.7
    show_token_usage: bool = True
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    total_tokens_used: int = 0
    total_requests: int = 0

    def register_usage(self, usage: "TokenUsage") -> None:
        """Обновляет счётчики использованных токенов пользователя."""
        self.total_prompt_tokens += usage.prompt_tokens
        self.total_completion_tokens += usage.completion_tokens
        self.total_tokens_used += usage.total_tokens
        self.total_requests += 1

    def to_dict(self) -> Dict[str, Any]:
        """Сериализует настройки пользователя."""
        return {
            "model": self.model,
            "default_mode": self.default_mode,
            "temperature": self.temperature,
            "show_token_usage": self.show_token_usage,
            "total_prompt_tokens": self.total_prompt_tokens,
            "total_completion_tokens": self.total_completion_tokens,
            "total_tokens_used": self.total_tokens_used,
            "total_requests": self.total_requests,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "UserSettings":
        """Десериализует настройки пользователя."""
        return cls(
            model=str(data.get("model", "gpt-4o-mini")),
            default_mode=str(data.get("default_mode", "assistant")),
            temperature=float(data.get("temperature", 0.7)),
            show_token_usage=bool(data.get("show_token_usage", True)),
            total_prompt_tokens=int(data.get("total_prompt_tokens", 0)),
            total_completion_tokens=int(data.get("total_completion_tokens", 0)),
            total_tokens_used=int(data.get("total_tokens_used", 0)),
            total_requests=int(data.get("total_requests", 0)),
        )


@dataclass
class UserProfile:
    """
    Корневая структура JSON-файла пользователя (`users/{user_id}.json`).

    Поля соответствуют требованиям:
    - user_id: ID пользователя ВКонтакте
    - dialogs: список диалогов (id, название, режим общения)
    - active_dialog_id: ID активного диалога
    - settings: настройки пользователя
    - history: словарь историй сообщений по dialog_id (до 100 сообщений на диалог)
    """

    user_id: int
    dialogs: List[Dialog] = field(default_factory=list)
    active_dialog_id: str = ""
    settings: UserSettings = field(default_factory=UserSettings)
    history: Dict[str, List[ChatMessage]] = field(default_factory=dict)

    def get_active_dialog(self) -> Optional[Dialog]:
        """Возвращает объект текущего активного диалога."""
        for dialog in self.dialogs:
            if dialog.id == self.active_dialog_id:
                return dialog
        return self.dialogs[0] if self.dialogs else None

    def get_dialog_by_id(self, dialog_id: str) -> Optional[Dialog]:
        """Ищет диалог по его идентификатору."""
        for dialog in self.dialogs:
            if dialog.id == dialog_id:
                return dialog
        return None

    def to_dict(self) -> Dict[str, Any]:
        """Преобразует профиль пользователя в JSON-совместимый словарь."""
        return {
            "user_id": self.user_id,
            "active_dialog": self.active_dialog_id,
            "settings": self.settings.to_dict(),
            "dialogs": [d.to_dict() for d in self.dialogs],
            "history": {
                dialog_id: [m.to_dict() for m in messages]
                for dialog_id, messages in self.history.items()
            },
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "UserProfile":
        """Восстанавливает профиль пользователя из словаря JSON."""
        user_id = int(data["user_id"])
        dialogs = [Dialog.from_dict(d) for d in data.get("dialogs", [])]
        active_dialog_id = str(data.get("active_dialog", ""))
        if not active_dialog_id and dialogs:
            active_dialog_id = dialogs[0].id

        user_settings = UserSettings.from_dict(data.get("settings", {}))

        raw_history = data.get("history", {})
        history: Dict[str, List[ChatMessage]] = {}
        if isinstance(raw_history, dict):
            for d_id, msgs in raw_history.items():
                if isinstance(msgs, list):
                    history[str(d_id)] = [ChatMessage.from_dict(m) for m in msgs]

        return cls(
            user_id=user_id,
            dialogs=dialogs,
            active_dialog_id=active_dialog_id,
            settings=user_settings,
            history=history,
        )


@dataclass
class TokenUsage:
    """Статистика расхода токенов за один запрос к LLM."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


@dataclass
class AIResponse:
    """Унифицированный ответ от AIService."""

    content: str
    model: str
    usage: TokenUsage
    used_fallback: bool = False
    provider: str = "openai"
