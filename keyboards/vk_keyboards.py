"""
Генераторы клавиатур ВКонтакте с использованием VKBottle (`Keyboard`, `Text`, `KeyboardButtonColor`).

Соблюдены все ограничения VK API:
- длина label кнопки <= 40 символов;
- удобная цветовая иерархия (`PRIMARY`, `POSITIVE`, `SECONDARY`, `NEGATIVE`);
- поддержка JSON payload для точной маршрутизации действий (переключение/удаление диалогов, выбор роли).
"""

from typing import List

from vkbottle import Keyboard, KeyboardButtonColor, Text

from config.prompts import ROLE_PROMPTS, get_role_info
from models.schemas import Dialog
from utils.text import truncate_title

# Константы кнопок Главного меню
BTN_NEW_DIALOG = "➕ Новый диалог"
BTN_DIALOGS_LIST = "📂 Список диалогов"
BTN_CHANGE_MODE = "🎭 Сменить режим"
BTN_SETTINGS = "⚙️ Настройки"
BTN_HELP = "❓ Помощь"

# Константы дополнительных действий
BTN_RENAME_DIALOG = "✏️ Переименовать диалог"
BTN_MODEL_INFO = "🧠 Информация о модели"
BTN_CLEAR_HISTORY = "🧹 Очистка истории"
BTN_BACK_TO_MAIN = "⬅️ В главное меню"
BTN_CANCEL_INPUT = "❌ Отмена"


def build_main_menu_keyboard() -> str:
    """
    Строит основную постоянную клавиатуру ВКонтакте (Главное меню):
    - Новый диалог
    - Список диалогов
    - Сменить режим
    - Настройки
    - Помощь
    """
    kb = Keyboard(one_time=False, inline=False)

    kb.add(
        Text(BTN_NEW_DIALOG, payload={"cmd": "new_dialog"}),
        color=KeyboardButtonColor.POSITIVE,
    )
    kb.add(
        Text(BTN_DIALOGS_LIST, payload={"cmd": "list_dialogs"}),
        color=KeyboardButtonColor.PRIMARY,
    )
    kb.row()

    kb.add(
        Text(BTN_CHANGE_MODE, payload={"cmd": "change_mode"}),
        color=KeyboardButtonColor.PRIMARY,
    )
    kb.add(
        Text(BTN_SETTINGS, payload={"cmd": "settings"}),
        color=KeyboardButtonColor.SECONDARY,
    )
    kb.row()

    kb.add(
        Text(BTN_HELP, payload={"cmd": "help"}),
        color=KeyboardButtonColor.SECONDARY,
    )
    return kb.get_json()


def build_dialogs_list_keyboard(
    dialogs: List[Dialog],
    active_dialog_id: str,
) -> str:
    """
    Клавиатура раздела «Список диалогов»:
    - Отображает диалоги пользователя (до 6 последних на клавиатуре с учётом лимита рядов VK);
    - Для каждого диалога есть кнопка переключения и кнопка удаления;
    - Кнопка переименования текущего диалога, создания нового и возврата в главное меню.
    """
    kb = Keyboard(one_time=False, inline=False)

    # В стандартной клавиатуре VK максимум 10 рядов: отводим до 7 рядов под диалоги
    visible_dialogs = dialogs[-7:]

    for idx, dlg in enumerate(visible_dialogs, start=1):
        is_active = dlg.id == active_dialog_id
        role = get_role_info(dlg.mode)
        prefix = "✅" if is_active else f"{idx}."
        short_name = truncate_title(dlg.title, max_len=20)
        switch_label = f"{prefix} {role.emoji} {short_name}"

        kb.add(
            Text(
                switch_label,
                payload={"cmd": "switch_dialog", "dialog_id": dlg.id},
            ),
            color=(
                KeyboardButtonColor.POSITIVE
                if is_active
                else KeyboardButtonColor.PRIMARY
            ),
        )
        kb.add(
            Text(
                f"🗑 Удалить #{idx}",
                payload={"cmd": "delete_dialog", "dialog_id": dlg.id},
            ),
            color=KeyboardButtonColor.NEGATIVE,
        )
        kb.row()

    kb.add(
        Text(BTN_RENAME_DIALOG, payload={"cmd": "rename_dialog"}),
        color=KeyboardButtonColor.SECONDARY,
    )
    kb.add(
        Text(BTN_NEW_DIALOG, payload={"cmd": "new_dialog"}),
        color=KeyboardButtonColor.POSITIVE,
    )
    kb.row()

    kb.add(
        Text(BTN_BACK_TO_MAIN, payload={"cmd": "main_menu"}),
        color=KeyboardButtonColor.SECONDARY,
    )
    return kb.get_json()


def build_roles_keyboard(current_role_key: str) -> str:
    """
    Клавиатура выбора одного из 5 режимов общения (ролей).
    Текущая активная роль выделяется зелёным цветом (`POSITIVE`).
    """
    kb = Keyboard(one_time=False, inline=False)

    roles_list = list(ROLE_PROMPTS.values())
    for index, role in enumerate(roles_list):
        is_selected = role.key == current_role_key
        mark = "✅ " if is_selected else ""
        label = truncate_title(f"{mark}{role.emoji} {role.title}", max_len=38)

        kb.add(
            Text(
                label,
                payload={"cmd": "select_role", "role": role.key},
            ),
            color=(
                KeyboardButtonColor.POSITIVE
                if is_selected
                else KeyboardButtonColor.PRIMARY
            ),
        )
        # Размещаем по 1 или 2 кнопки в ряду для аккуратной сетки
        if index % 2 == 1 or index == len(roles_list) - 1:
            kb.row()

    kb.add(
        Text(BTN_BACK_TO_MAIN, payload={"cmd": "main_menu"}),
        color=KeyboardButtonColor.SECONDARY,
    )
    return kb.get_json()


def build_settings_keyboard() -> str:
    """
    Клавиатура раздела «Настройки»:
    - Выбор режима общения;
    - Информация о текущей модели (и статистика токенов);
    - Переименование текущего диалога;
    - Очистка истории;
    - Возврат в главное меню.
    """
    kb = Keyboard(one_time=False, inline=False)

    kb.add(
        Text(BTN_CHANGE_MODE, payload={"cmd": "change_mode"}),
        color=KeyboardButtonColor.PRIMARY,
    )
    kb.add(
        Text(BTN_MODEL_INFO, payload={"cmd": "model_info"}),
        color=KeyboardButtonColor.PRIMARY,
    )
    kb.row()

    kb.add(
        Text(BTN_RENAME_DIALOG, payload={"cmd": "rename_dialog"}),
        color=KeyboardButtonColor.SECONDARY,
    )
    kb.add(
        Text(BTN_CLEAR_HISTORY, payload={"cmd": "clear_history"}),
        color=KeyboardButtonColor.NEGATIVE,
    )
    kb.row()

    kb.add(
        Text(BTN_BACK_TO_MAIN, payload={"cmd": "main_menu"}),
        color=KeyboardButtonColor.SECONDARY,
    )
    return kb.get_json()


def build_cancel_input_keyboard() -> str:
    """Клавиатура с кнопкой «Отмена» во время ввода нового названия диалога."""
    kb = Keyboard(one_time=False, inline=False)
    kb.add(
        Text(BTN_CANCEL_INPUT, payload={"cmd": "cancel_input"}),
        color=KeyboardButtonColor.NEGATIVE,
    )
    return kb.get_json()
