"""Абстрактный интерфейс хранилища профилей пользователей (Dependency Inversion Principle)."""

from abc import ABC, abstractmethod

from models.schemas import UserProfile


class AbstractUserStorage(ABC):
    """Абстрактный базовый класс хранилища состояния пользователей."""

    @abstractmethod
    async def load_user(self, user_id: int) -> UserProfile:
        """Загружает профиль пользователя или инициализирует новый при первом обращении."""

    @abstractmethod
    async def save_user(self, profile: UserProfile) -> None:
        """Атомарно сохраняет профиль пользователя."""

    @abstractmethod
    async def user_exists(self, user_id: int) -> bool:
        """Проверяет, существует ли сохранённый профиль пользователя."""
