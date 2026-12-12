"""
Менеджер диалогов и режимов общения (DialogManager).

Обеспечивает многодиалоговый режим:
- Создание новых независимых диалогов;
- Переключение активного диалога (с автоматической сменой контекста, истории и system prompt);
- Переименование диалогов;
- Удаление диалогов (с защитой последнего оставшегося диалога);
- Переключение роли (режима общения) только для текущего активного диалога;
- Управление пользовательскими настройками модели.
"""

import uuid
from typing import List, Optional, Tuple

from config.prompts import DEFAULT_ROLE_KEY, ROLE_PROMPTS, RoleInfo, get_role_info
from models.schemas import Dialog, UserProfile, current_iso_timestamp
from storage.base import AbstractUserStorage
from utils.logger import get_logger
from utils.text import truncate_title

logger = get_logger(__name__)


class DialogManager:
    """Управляет жизненным циклом диалогов, переключением контекста и ролями общения."""

    MAX_DIALOGS_PER_USER: int = 10

    def __init__(self, storage: AbstractUserStorage) -> None:
        self.storage = storage

    async def get_profile(self, user_id: int) -> UserProfile:
        """Загружает полный профиль пользователя."""
        return await self.storage.load_user(user_id)

    async def get_active_dialog_and_role(self, user_id: int) -> Tuple[UserProfile, Dialog, RoleInfo]:
        """
        Возвращает профиль пользователя, активный диалог и объект его текущей роли (включая system_prompt).
        """
        profile = await self.storage.load_user(user_id)
        active_dialog = profile.get_active_dialog()
        if active_dialog is None:
            # На случай если список диалогов пуст
            active_dialog = await self.create_dialog(user_id, title="Основной диалог")
            profile = await self.storage.load_user(user_id)

        role_info = get_role_info(active_dialog.mode)
        return profile, active_dialog, role_info

    async def list_dialogs(self, user_id: int) -> Tuple[List[Dialog], str]:
        """Возвращает список всех диалогов пользователя и ID активного диалога."""
        profile = await self.storage.load_user(user_id)
        return profile.dialogs, profile.active_dialog_id

    async def create_dialog(
        self,
        user_id: int,
        title: Optional[str] = None,
        mode: Optional[str] = None,
    ) -> Dialog:
        """
        Создаёт новый независимый диалог, делает его активным и инициализирует пустую историю.
        """
        profile = await self.storage.load_user(user_id)

        if len(profile.dialogs) >= self.MAX_DIALOGS_PER_USER:
            raise ValueError(
                f"Достигнут лимит диалогов ({self.MAX_DIALOGS_PER_USER}). "
                "Удалите один из старых диалогов перед созданием нового."
            )

        dialog_number = len(profile.dialogs) + 1
        clean_title = truncate_title(title or f"Диалог #{dialog_number}", max_len=36)
        chosen_mode = mode if (mode and mode in ROLE_PROMPTS) else profile.settings.default_mode

        new_dialog_id = f"dlg_{uuid.uuid4().hex[:8]}"
        new_dialog = Dialog(
            id=new_dialog_id,
            title=clean_title,
            mode=chosen_mode,
        )

        profile.dialogs.append(new_dialog)
        profile.active_dialog_id = new_dialog_id
        profile.history[new_dialog_id] = []

        await self.storage.save_user(profile)
        logger.info(
            "Создан новый диалог '%s' (%s, роль=%s) для user_id=%s",
            new_dialog.title,
            new_dialog.id,
            new_dialog.mode,
            user_id,
        )
        return new_dialog

    async def switch_dialog(self, user_id: int, dialog_id: str) -> Optional[Dialog]:
        """
        Переключает активный диалог пользователя.
        При этом автоматически меняется:
        - активный контекст;
        - история сообщений;
        - system prompt текущего диалога (определяется полем `dialog.mode`).
        """
        profile = await self.storage.load_user(user_id)
        target = profile.get_dialog_by_id(dialog_id)
        if not target:
            return None

        profile.active_dialog_id = target.id
        profile.history.setdefault(target.id, [])
        await self.storage.save_user(profile)

        logger.info(
            "Пользователь user_id=%s переключился на диалог '%s' (%s, режим=%s)",
            user_id,
            target.title,
            target.id,
            target.mode,
        )
        return target

    async def rename_dialog(
        self,
        user_id: int,
        new_title: str,
        dialog_id: Optional[str] = None,
    ) -> Optional[Dialog]:
        """Переименовывает указанный (или текущий активный) диалог."""
        profile = await self.storage.load_user(user_id)
        target_id = dialog_id or profile.active_dialog_id
        target = profile.get_dialog_by_id(target_id)
        if not target:
            return None

        target.title = truncate_title(new_title, max_len=36)
        target.updated_at = current_iso_timestamp()
        await self.storage.save_user(profile)

        logger.info(
            "Диалог %s пользователя user_id=%s переименован в '%s'",
            target.id,
            user_id,
            target.title,
        )
        return target

    async def delete_dialog(
        self,
        user_id: int,
        dialog_id: str,
    ) -> Tuple[bool, str, Dialog]:
        """
        Удаляет диалог и его историю сообщений.
        Если у пользователя был всего один диалог, создаёт новый чистый диалог взамен.
        Возвращает `(успех, название_удалённого, текущий_активный_диалог)`.
        """
        profile = await self.storage.load_user(user_id)
        target = profile.get_dialog_by_id(dialog_id)
        if not target:
            active = profile.get_active_dialog()
            assert active is not None
            return False, "", active

        deleted_title = target.title
        profile.dialogs = [d for d in profile.dialogs if d.id != dialog_id]
        profile.history.pop(dialog_id, None)

        if not profile.dialogs:
            replacement_id = f"dlg_{uuid.uuid4().hex[:8]}"
            replacement = Dialog(
                id=replacement_id,
                title="Основной диалог",
                mode=DEFAULT_ROLE_KEY,
            )
            profile.dialogs.append(replacement)
            profile.active_dialog_id = replacement_id
            profile.history[replacement_id] = []
        elif profile.active_dialog_id == dialog_id:
            profile.active_dialog_id = profile.dialogs[-1].id

        await self.storage.save_user(profile)
        new_active = profile.get_active_dialog()
        assert new_active is not None

        logger.info(
            "Удалён диалог '%s' (%s) у user_id=%s. Новый активный: '%s' (%s)",
            deleted_title,
            dialog_id,
            user_id,
            new_active.title,
            new_active.id,
        )
        return True, deleted_title, new_active

    async def set_active_dialog_role(
        self,
        user_id: int,
        role_key: str,
    ) -> Tuple[Dialog, RoleInfo]:
        """
        Меняет режим общения (роль и соответствующий system prompt)
        ТОЛЬКО для текущего активного диалога пользователя.
        """
        if role_key not in ROLE_PROMPTS:
            raise ValueError(f"Неизвестный режим общения: {role_key}")

        profile = await self.storage.load_user(user_id)
        active_dialog = profile.get_active_dialog()
        if active_dialog is None:
            active_dialog = await self.create_dialog(user_id, mode=role_key)
        else:
            active_dialog.mode = role_key
            active_dialog.updated_at = current_iso_timestamp()
            await self.storage.save_user(profile)

        role_info = get_role_info(role_key)
        logger.info(
            "Смена роли в диалоге '%s' (%s) пользователя user_id=%s -> '%s' (%s)",
            active_dialog.title,
            active_dialog.id,
            user_id,
            role_info.title,
            role_key,
        )
        return active_dialog, role_info

    async def set_user_model(self, user_id: int, model_name: str) -> str:
        """Обновляет выбранную пользователем LLM-модель в настройках."""
        profile = await self.storage.load_user(user_id)
        profile.settings.model = model_name
        await self.storage.save_user(profile)
        return profile.settings.model
