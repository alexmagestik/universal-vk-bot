"""Централизованная конфигурация приложения через переменные окружения (.env)."""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    """Настройки бота, AI-провайдеров и хранилища."""

    vk_token: str
    openai_api_key: str
    openai_model: str = "gpt-4o-mini"
    openai_base_url: Optional[str] = None

    # Fallback / Gemini через ProxyAPI
    gemini_api_key: Optional[str] = None
    gemini_model: str = "gemini-1.5-flash"
    gemini_base_url: str = "https://api.proxyapi.ru/google/v1beta/openai/"

    # Хранилище и лимиты
    users_storage_dir: Path = BASE_DIR / "users"
    max_history_messages: int = 100
    max_user_input_length: int = 3500
    vk_max_message_length: int = 3800
    ai_temperature: float = 0.7
    ai_max_tokens: int = 1500
    ai_timeout_seconds: float = 45.0
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> "Settings":
        """Загружает и валидирует настройки из переменных окружения."""
        vk_token = os.getenv("VK_TOKEN", "").strip()
        openai_api_key = os.getenv("OPENAI_API_KEY", "").strip()
        openai_model = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"
        openai_base_url = os.getenv("OPENAI_BASE_URL", "").strip() or None

        gemini_api_key = os.getenv("GEMINI_API_KEY", "").strip() or None
        gemini_model = (
            os.getenv("GEMINI_MODEL", "gemini-1.5-flash").strip() or "gemini-1.5-flash"
        )
        gemini_base_url = (
            os.getenv(
                "GEMINI_BASE_URL",
                "https://api.proxyapi.ru/google/v1beta/openai/",
            ).strip()
            or "https://api.proxyapi.ru/google/v1beta/openai/"
        )

        storage_dir_raw = os.getenv("USERS_STORAGE_DIR", "users").strip() or "users"
        users_dir = BASE_DIR / storage_dir_raw

        max_history = int(os.getenv("MAX_HISTORY_MESSAGES", "100"))
        max_input_len = int(os.getenv("MAX_MESSAGE_LENGTH", "3500"))
        log_level = os.getenv("LOG_LEVEL", "INFO").upper()

        return cls(
            vk_token=vk_token,
            openai_api_key=openai_api_key,
            openai_model=openai_model,
            openai_base_url=openai_base_url,
            gemini_api_key=gemini_api_key,
            gemini_model=gemini_model,
            gemini_base_url=gemini_base_url,
            users_storage_dir=users_dir,
            max_history_messages=max_history,
            max_user_input_length=max_input_len,
            log_level=log_level,
        )

    def validate(self) -> None:
        """Проверяет наличие обязательных ключей перед запуском."""
        if not self.vk_token:
            raise ValueError("Переменная окружения VK_TOKEN не задана в .env")
        if not self.openai_api_key:
            raise ValueError("Переменная окружения OPENAI_API_KEY не задана в .env")


settings = Settings.from_env()
