"""Асинхронное JSON-хранилище профилей пользователей (по одному файлу на пользователя в папке users/)."""

import asyncio
import json
import uuid
from pathlib import Path
from typing import Dict

import aiofiles

from config.prompts import DEFAULT_ROLE_KEY
from config.settings import settings
from models.schemas import Dialog, UserProfile, UserSettings
from storage.base import AbstractUserStorage
from utils.logger import get_logger

logger = get_logger(__name__)


class JSONUserStorage(AbstractUserStorage):
    """
    Хранит данные каждого пользователя в отдельном JSON-файле `users/{user_id}.json`.
    Обеспечивает:
    - автоматическое создание папки `users/` и JSON-файла при первом обращении;
    - потокобезопасную асинхронную запись с `asyncio.Lock` на каждого пользователя;
    - атомарную перезапись через временный `.tmp` файл во избежание повреждения JSON.
    """

    def __init__(self, storage_dir: Path | None = None) -> None:
        self.storage_dir: Path = storage_dir or settings.users_storage_dir
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self._locks: Dict[int, asyncio.Lock] = {}

    def _get_lock(self, user_id: int) -> asyncio.Lock:
        """Возвращает персональный asyncio.Lock для конкретного user_id."""
        if user_id not in self._locks:
            self._locks[user_id] = asyncio.Lock()
        return self._locks[user_id]

    def _get_user_file_path(self, user_id: int) -> Path:
        """Формирует путь к JSON-файлу пользователя: `users/{user_id}.json`."""
        return self.storage_dir / f"{user_id}.json"

    def _create_default_profile(self, user_id: int) -> UserProfile:
        """Создаёт начальный профиль пользователя с первым диалогом по умолчанию."""
        initial_dialog_id = f"dlg_{uuid.uuid4().hex[:8]}"
        initial_dialog = Dialog(
            id=initial_dialog_id,
            title="Основной диалог",
            mode=DEFAULT_ROLE_KEY,
        )
        user_settings = UserSettings(
            model=settings.openai_model,
            default_mode=DEFAULT_ROLE_KEY,
            temperature=settings.ai_temperature,
        )
        return UserProfile(
            user_id=user_id,
            dialogs=[initial_dialog],
            active_dialog_id=initial_dialog_id,
            settings=user_settings,
            history={initial_dialog_id: []},
        )

    async def user_exists(self, user_id: int) -> bool:
        """Проверяет наличие JSON-файла пользователя."""
        return self._get_user_file_path(user_id).exists()

    async def load_user(self, user_id: int) -> UserProfile:
        """
        Асинхронно читает JSON-файл пользователя.
        Если файла ещё нет или он повреждён, автоматически создаёт новый профиль.
        """
        file_path = self._get_user_file_path(user_id)
        lock = self._get_lock(user_id)

        async with lock:
            if not file_path.exists():
                logger.info("Создание нового JSON-профиля для пользователя user_id=%s", user_id)
                profile = self._create_default_profile(user_id)
                await self._write_profile_unlocked(profile)
                return profile

            try:
                async with aiofiles.open(file_path, mode="r", encoding="utf-8") as f:
                    raw_content = await f.read()
                data = json.loads(raw_content)
                profile = UserProfile.from_dict(data)

                # Гарантируем, что у пользователя всегда есть хотя бы один диалог
                if not profile.dialogs:
                    default_profile = self._create_default_profile(user_id)
                    profile.dialogs = default_profile.dialogs
                    profile.active_dialog_id = default_profile.active_dialog_id
                    profile.history[profile.active_dialog_id] = []
                    await self._write_profile_unlocked(profile)

                return profile
            except (json.JSONDecodeError, KeyError, ValueError) as exc:
                logger.error(
                    "Ошибка чтения JSON для user_id=%s (%s). Пересоздаём профиль.",
                    user_id,
                    exc,
                )
                profile = self._create_default_profile(user_id)
                await self._write_profile_unlocked(profile)
                return profile

    async def save_user(self, profile: UserProfile) -> None:
        """Асинхронно и безопасно сохраняет состояние пользователя в JSON."""
        lock = self._get_lock(profile.user_id)
        async with lock:
            await self._write_profile_unlocked(profile)

    async def _write_profile_unlocked(self, profile: UserProfile) -> None:
        """Внутренняя атомарная запись через временный файл (вызывается внутри lock)."""
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        file_path = self._get_user_file_path(profile.user_id)
        temp_path = file_path.with_suffix(".json.tmp")

        payload = json.dumps(
            profile.to_dict(),
            ensure_ascii=False,
            indent=2,
        )
        async with aiofiles.open(temp_path, mode="w", encoding="utf-8") as f:
            await f.write(payload)

        temp_path.replace(file_path)
