"""
Обработчики входящих сообщений и кнопок ВКонтакте (VKBottle).

Полностью отделяют транспортный уровень VK от бизнес-логики (DialogManager, MemoryManager, AIService).
"""

import json
from typing import Any, Dict, Optional

from vkbottle.bot import BotLabeler, Message

from bot.dependencies import (
    ai_service,
    api,
    dialog_manager,
    memory_manager,
    state_dispenser,
)
from bot.states import DialogStates
from config.prompts import ROLE_PROMPTS, get_role_info
from config.settings import settings
from keyboards.vk_keyboards import (
    BTN_BACK_TO_MAIN,
    BTN_CANCEL_INPUT,
    BTN_CHANGE_MODE,
    BTN_CLEAR_HISTORY,
    BTN_DIALOGS_LIST,
    BTN_HELP,
    BTN_MODEL_INFO,
    BTN_NEW_DIALOG,
    BTN_RENAME_DIALOG,
    BTN_SETTINGS,
    build_cancel_input_keyboard,
    build_dialogs_list_keyboard,
    build_main_menu_keyboard,
    build_roles_keyboard,
    build_settings_keyboard,
)
from utils.logger import get_logger
from utils.text import format_markdown_for_vk, sanitize_user_text, split_long_message
from utils.vk_helpers import TypingIndicator, send_thinking_status

logger = get_logger(__name__)


def _parse_payload(message: Message) -> Dict[str, Any]:
    """Безопасно извлекает словарь payload из нажатой кнопки VK."""
    if not message.payload:
        return {}
    if isinstance(message.payload, dict):
        return message.payload
    try:
        data = json.loads(message.payload)
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, TypeError):
        return {}


async def _format_active_header(user_id: int) -> str:
    """Формирует информативную шапку о текущем активном диалоге и режиме общения."""
    profile, active_dialog, role_info = await dialog_manager.get_active_dialog_and_role(user_id)
    msg_count = len(profile.history.get(active_dialog.id, []))
    return (
        f"💬 Активный диалог: «{active_dialog.title}»\n"
        f"🎭 Режим: {role_info.emoji} {role_info.title}\n"
        f"🧠 Память диалога: {msg_count}/{settings.max_history_messages} сообщ."
    )


async def handle_start_or_main_menu(message: Message) -> None:
    """Отображает главное меню бота и статус текущего диалога."""
    user_id = message.from_id
    header = await _format_active_header(user_id)
    welcome_text = (
        "👋 Привет! Я интеллектуальный AI-помощник ВКонтакте на базе модели gpt-4o-mini.\n\n"
        f"{header}\n\n"
        "✍️ Просто напишите мне любой вопрос или воспользуйтесь кнопками меню ниже:"
    )
    await message.answer(
        welcome_text,
        keyboard=build_main_menu_keyboard(),
    )


async def handle_new_dialog(message: Message) -> None:
    """Создаёт новый независимый диалог и сразу переключает контекст на него."""
    user_id = message.from_id
    try:
        new_dialog = await dialog_manager.create_dialog(user_id=user_id)
        role_info = get_role_info(new_dialog.mode)
        await message.answer(
            f"✅ Создан и активирован новый диалог: «{new_dialog.title}»\n"
            f"🎭 Режим общения: {role_info.emoji} {role_info.title}\n"
            "🧠 История чиста — можем начинать новую тему!\n\n"
            "💡 Подсказка: вы можете переименовать диалог в разделе «📂 Список диалогов» или «⚙️ Настройки».",
            keyboard=build_main_menu_keyboard(),
        )
    except ValueError as err:
        await message.answer(
            f"⚠️ {err}",
            keyboard=build_main_menu_keyboard(),
        )


async def handle_list_dialogs(message: Message) -> None:
    """Отображает список всех диалогов пользователя с кнопками переключения и удаления."""
    user_id = message.from_id
    profile = await dialog_manager.get_profile(user_id)
    dialogs = profile.dialogs
    active_id = profile.active_dialog_id

    lines = ["📂 Ваши диалоги:\n"]
    for idx, dlg in enumerate(dialogs, start=1):
        is_active = dlg.id == active_id
        role_info = get_role_info(dlg.mode)
        history_len = len(profile.history.get(dlg.id, []))
        status_icon = "✅ [АКТИВЕН]" if is_active else f"#{idx}"
        lines.append(
            f"{status_icon} «{dlg.title}»\n"
            f"   └ Роль: {role_info.emoji} {role_info.title} | Сообщений: {history_len}"
        )

    lines.append(
        "\n👇 Нажмите на кнопку с названием диалога, чтобы переключиться на него, "
        "или на «🗑 Удалить», чтобы удалить диалог:"
    )

    await message.answer(
        "\n".join(lines),
        keyboard=build_dialogs_list_keyboard(dialogs, active_id),
    )


async def handle_switch_dialog(message: Message, dialog_id: str) -> None:
    """Переключает активный диалог, его историю сообщений и system prompt."""
    user_id = message.from_id
    switched = await dialog_manager.switch_dialog(user_id, dialog_id)
    if not switched:
        await message.answer(
            "⚠️ Диалог не найден. Возможно, он уже был удалён.",
            keyboard=build_main_menu_keyboard(),
        )
        return

    profile = await dialog_manager.get_profile(user_id)
    role_info = get_role_info(switched.mode)
    history_count = len(profile.history.get(switched.id, []))

    await message.answer(
        f"🔄 Контекст переключён на диалог: «{switched.title}»\n"
        f"🎭 Активная роль: {role_info.emoji} {role_info.title}\n"
        f"📜 Загружена история: {history_count} сообщ.\n\n"
        "Можете продолжать общение с того места, где остановились!",
        keyboard=build_main_menu_keyboard(),
    )


async def handle_delete_dialog(message: Message, dialog_id: str) -> None:
    """Удаляет выбранный диалог и обновляет список диалогов."""
    user_id = message.from_id
    deleted, deleted_title, new_active = await dialog_manager.delete_dialog(user_id, dialog_id)
    if not deleted:
        await message.answer(
            "⚠️ Не удалось найти указанный диалог для удаления.",
            keyboard=build_main_menu_keyboard(),
        )
        return

    profile = await dialog_manager.get_profile(user_id)
    role_info = get_role_info(new_active.mode)

    await message.answer(
        f"🗑 Диалог «{deleted_title}» и его история удалены.\n"
        f"💬 Текущий активный диалог: «{new_active.title}» ({role_info.emoji} {role_info.title}).",
        keyboard=build_dialogs_list_keyboard(profile.dialogs, profile.active_dialog_id),
    )


async def handle_start_rename_dialog(message: Message) -> None:
    """Переводит пользователя в состояние ввода нового названия для текущего диалога."""
    user_id = message.from_id
    _, active_dialog, _ = await dialog_manager.get_active_dialog_and_role(user_id)
    await state_dispenser.set(message.peer_id, DialogStates.WAITING_FOR_RENAME)
    await message.answer(
        f"✏️ Текущее название диалога: «{active_dialog.title}»\n"
        "Отправьте новое название диалога (до 36 символов) или нажмите «❌ Отмена»:",
        keyboard=build_cancel_input_keyboard(),
    )


async def handle_change_mode_menu(message: Message) -> None:
    """Открывает меню выбора одного из 5 режимов общения (ролей)."""
    user_id = message.from_id
    _, active_dialog, current_role = await dialog_manager.get_active_dialog_and_role(user_id)

    roles_description = ["🎭 Выберите режим общения (роль) для диалога «" + active_dialog.title + "»:\n"]
    for role in ROLE_PROMPTS.values():
        active_badge = " ✅ (Текущий)" if role.key == current_role.key else ""
        roles_description.append(
            f"{role.emoji} {role.title}{active_badge}\n"
            f"   └ {role.description}"
        )

    roles_description.append(
        "\nℹ️ При смене режима обновляется system prompt. "
        "Новый стиль применяется только к текущему активному диалогу."
    )

    await message.answer(
        "\n".join(roles_description),
        keyboard=build_roles_keyboard(current_role.key),
    )


async def handle_select_role(message: Message, role_key: str) -> None:
    """Применяет выбранную роль к текущему активному диалогу."""
    user_id = message.from_id
    try:
        updated_dialog, role_info = await dialog_manager.set_active_dialog_role(
            user_id=user_id,
            role_key=role_key,
        )
        await message.answer(
            f"✅ Режим общения для диалога «{updated_dialog.title}» успешно изменён!\n\n"
            f"🎭 Новая роль: {role_info.emoji} {role_info.title}\n"
            f"📋 Описание: {role_info.description}\n\n"
            "Напишите сообщение, чтобы продолжить диалог в новом стиле!",
            keyboard=build_main_menu_keyboard(),
        )
    except ValueError as err:
        await message.answer(
            f"⚠️ {err}",
            keyboard=build_main_menu_keyboard(),
        )


async def handle_settings_menu(message: Message) -> None:
    """Открывает меню настроек пользователя."""
    user_id = message.from_id
    profile, active_dialog, role_info = await dialog_manager.get_active_dialog_and_role(user_id)
    history_count = len(profile.history.get(active_dialog.id, []))

    text = (
        "⚙️ Настройки AI-ассистента\n\n"
        f"💬 Активный диалог: «{active_dialog.title}»\n"
        f"🎭 Режим диалога: {role_info.emoji} {role_info.title}\n"
        f"🤖 Текущая модель: {profile.settings.model}\n"
        f"📜 Сообщений в текущем диалоге: {history_count}/{settings.max_history_messages}\n"
        f"📊 Всего запросов к AI: {profile.settings.total_requests}\n"
        f"🔢 Израсходовано токенов: {profile.settings.total_tokens_used} "
        f"(prompt: {profile.settings.total_prompt_tokens}, completion: {profile.settings.total_completion_tokens})\n\n"
        "Выберите нужное действие на клавиатуре:"
    )
    await message.answer(
        text,
        keyboard=build_settings_keyboard(),
    )


async def handle_model_info(message: Message) -> None:
    """Показывает подробную информацию о текущей модели и статистику токенов."""
    user_id = message.from_id
    profile, active_dialog, role_info = await dialog_manager.get_active_dialog_and_role(user_id)
    fallback_status = (
        f"Активен ({settings.gemini_model} через ProxyAPI)"
        if settings.gemini_api_key
        else "Локальный безопасный fallback + OpenAI"
    )

    info_text = (
        "🧠 Информация о языковой модели и системе памяти:\n\n"
        f"• Основная модель: {profile.settings.model} (OpenAI API)\n"
        f"• Резервный механизм (Fallback): {fallback_status}\n"
        f"• Температура генерации: {profile.settings.temperature}\n"
        f"• Окно контекста (память): последние {settings.max_history_messages} сообщений\n"
        f"• Текущий диалог: «{active_dialog.title}» ({role_info.emoji} {role_info.title})\n\n"
        "📈 Ваша статистика токенов:\n"
        f"• Всего запросов: {profile.settings.total_requests}\n"
        f"• Токены контекста (Prompt): {profile.settings.total_prompt_tokens}\n"
        f"• Токены ответов (Completion): {profile.settings.total_completion_tokens}\n"
        f"• Суммарный расход: {profile.settings.total_tokens_used} токенов"
    )
    await message.answer(
        info_text,
        keyboard=build_settings_keyboard(),
    )


async def handle_clear_history(message: Message) -> None:
    """Очищает историю сообщений активного диалога."""
    user_id = message.from_id
    _, active_dialog, _ = await dialog_manager.get_active_dialog_and_role(user_id)
    removed = await memory_manager.clear_active_history(user_id)

    await message.answer(
        f"🧹 История диалога «{active_dialog.title}» успешно очищена (удалено сообщений: {removed}).\n"
        "Контекст сброшен — можете начинать обсуждение с чистого листа!",
        keyboard=build_main_menu_keyboard(),
    )


async def handle_help(message: Message) -> None:
    """Отправляет подробную справку по функциям бота."""
    help_text = (
        "❓ Справка по AI-ассистенту ВКонтакте\n\n"
        "1️⃣ Многодиалоговый режим:\n"
        "• Вы можете вести до 10 независимых диалогов одновременно.\n"
        "• Нажмите «➕ Новый диалог», чтобы создать отдельную ветку обсуждения.\n"
        "• В разделе «📂 Список диалогов» можно переключаться между диалогами, переименовывать или удалять их.\n\n"
        "2️⃣ 5 режимов общения (ролей):\n"
        "• 🤖 Обычный помощник — универсальный ассистент.\n"
        "• 💻 Программист — пишет код, помогает с архитектурой и багами.\n"
        "• 🎓 Преподаватель — объясняет сложные темы простым языком.\n"
        "• 💼 Бизнес-консультант — стратегия, маркетинг, финансы.\n"
        "• 😊 Дружелюбный собеседник — душевное общение и поддержка.\n"
        "При смене роли стиль меняется только для текущего диалога!\n\n"
        "3️⃣ Краткосрочная память:\n"
        f"• Бот помнит последние {settings.max_history_messages} сообщений в каждом диалоге отдельно.\n"
        "• Очистить память текущего диалога можно в «⚙️ Настройки» → «🧹 Очистка истории».\n\n"
        "4️⃣ Команды текстом:\n"
        "• /start или Меню — открыть главное меню\n"
        "• /rename Новое имя — быстро переименовать текущий диалог\n"
        "• /clear — очистить историю текущего диалога"
    )
    await message.answer(
        help_text,
        keyboard=build_main_menu_keyboard(),
    )


async def handle_ai_chat_message(message: Message) -> None:
    """
    Основной обработчик пользовательского сообщения к AI:
    1. Проверяет сообщение на пустоту и максимальную длину;
    2. Загружает активный диалог, его system prompt и последние 100 сообщений истории;
    3. Включает статус «Бот думает...» и индикатор набора текста (`typing`);
    4. Отправляет запрос в AIService (`gpt-4o-mini`);
    5. Сохраняет ход диалога и статистику токенов в JSON пользователя;
    6. Разбивает длинный ответ при необходимости и отправляет пользователю.
    """
    user_id = message.from_id
    user_text = sanitize_user_text(message.text)

    # Защита от пустых сообщений (например, только стикер или пустая строка)
    if not user_text:
        await message.answer(
            "✍️ Пожалуйста, отправьте текстовое сообщение. "
            "Я работаю с текстовыми запросами и кнопками меню.",
            keyboard=build_main_menu_keyboard(),
        )
        return

    # Ограничение длины входящего сообщения
    if len(user_text) > settings.max_user_input_length:
        await message.answer(
            f"⚠️ Ваше сообщение слишком длинное ({len(user_text)} символов).\n"
            f"Максимально допустимая длина одного запроса — {settings.max_user_input_length} символов. "
            "Пожалуйста, сократите текст или разбейте его на части.",
            keyboard=build_main_menu_keyboard(),
        )
        return

    # Быстрая команда переименования через /rename <название>
    if user_text.lower().startswith("/rename "):
        new_name = user_text[8:].strip()
        if new_name:
            renamed = await dialog_manager.rename_dialog(user_id, new_name)
            if renamed:
                await message.answer(
                    f"✅ Диалог переименован в «{renamed.title}».",
                    keyboard=build_main_menu_keyboard(),
                )
                return

    profile, active_dialog, role_info = await dialog_manager.get_active_dialog_and_role(user_id)
    history = await memory_manager.get_active_history(user_id)

    # Статус "бот думает..." и асинхронная имитация печати (typing)
    await send_thinking_status(message)

    async with TypingIndicator(api=api, peer_id=message.peer_id):
        ai_response = await ai_service.generate_response(
            system_prompt=role_info.system_prompt,
            history=history,
            user_prompt=user_text,
            model=profile.settings.model,
            temperature=profile.settings.temperature,
        )

    # Очищаем ответ от Markdown-символов (**жирный**, ### заголовки и т.д.), которые VK не рендерит
    clean_answer = format_markdown_for_vk(ai_response.content)

    # Сохраняем запрос и отформатированный ответ в JSON-историю активного диалога (если это не техническая ошибка)
    if ai_response.provider != "fallback_local":
        await memory_manager.save_turn(
            user_id=user_id,
            user_text=user_text,
            assistant_text=clean_answer,
            usage=ai_response.usage,
        )

    # Формируем финальный текст ответа с компактной подписью роли и расхода токенов
    footer_parts = [f"{role_info.emoji} {role_info.title} • «{active_dialog.title}»"]
    if profile.settings.show_token_usage and ai_response.usage.total_tokens > 0:
        footer_parts.append(f"⚡️ {ai_response.usage.total_tokens} ток. ({ai_response.model})")

    footer = "\n\n──────────────\n" + " | ".join(footer_parts)
    full_reply = f"{clean_answer}{footer}"

    chunks = split_long_message(full_reply, max_length=settings.vk_max_message_length)
    for idx, chunk in enumerate(chunks):
        is_last = idx == len(chunks) - 1
        await message.answer(
            chunk,
            keyboard=build_main_menu_keyboard() if is_last else None,
        )


def register_handlers(target_labeler: BotLabeler) -> None:
    """Регистрирует все обработчики состояний, кнопок и текстовых сообщений в BotLabeler."""

    @target_labeler.message(state=DialogStates.WAITING_FOR_RENAME)
    async def rename_state_handler(message: Message) -> None:
        """Обрабатывает ввод нового названия диалога в состоянии WAITING_FOR_RENAME."""
        payload = _parse_payload(message)
        text = sanitize_user_text(message.text)

        if payload.get("cmd") == "cancel_input" or text in (BTN_CANCEL_INPUT, "Отмена", "отмена"):
            await state_dispenser.delete(message.peer_id)
            await message.answer(
                "↩️ Переименование диалога отменено.",
                keyboard=build_main_menu_keyboard(),
            )
            return

        if not text:
            await message.answer(
                "⚠️ Название не может быть пустым. Введите новое название или нажмите «❌ Отмена»:",
                keyboard=build_cancel_input_keyboard(),
            )
            return

        renamed = await dialog_manager.rename_dialog(message.from_id, text)
        await state_dispenser.delete(message.peer_id)

        if renamed:
            await message.answer(
                f"✅ Диалог успешно переименован в «{renamed.title}»!",
                keyboard=build_main_menu_keyboard(),
            )
        else:
            await message.answer(
                "⚠️ Не удалось переименовать диалог.",
                keyboard=build_main_menu_keyboard(),
            )

    @target_labeler.message()
    async def main_router_handler(message: Message) -> None:
        """
        Единый маршрутизатор входящих сообщений:
        1. Сначала проверяет JSON payload кнопок ВКонтакте;
        2. Затем проверяет текстовые названия кнопок и слэш-команды;
        3. Все остальные сообщения направляет в AI-ассистент с контекстом активного диалога.
        """
        payload = _parse_payload(message)
        cmd: Optional[str] = payload.get("cmd")
        text = sanitize_user_text(message.text)
        text_lower = text.lower()

        # 1. Маршрутизация по payload кнопок VK
        if cmd == "main_menu":
            await handle_start_or_main_menu(message)
            return
        if cmd == "new_dialog":
            await handle_new_dialog(message)
            return
        if cmd == "list_dialogs":
            await handle_list_dialogs(message)
            return
        if cmd == "switch_dialog" and payload.get("dialog_id"):
            await handle_switch_dialog(message, str(payload["dialog_id"]))
            return
        if cmd == "delete_dialog" and payload.get("dialog_id"):
            await handle_delete_dialog(message, str(payload["dialog_id"]))
            return
        if cmd == "rename_dialog":
            await handle_start_rename_dialog(message)
            return
        if cmd == "change_mode":
            await handle_change_mode_menu(message)
            return
        if cmd == "select_role" and payload.get("role"):
            await handle_select_role(message, str(payload["role"]))
            return
        if cmd == "settings":
            await handle_settings_menu(message)
            return
        if cmd == "model_info":
            await handle_model_info(message)
            return
        if cmd == "clear_history":
            await handle_clear_history(message)
            return
        if cmd == "help":
            await handle_help(message)
            return

        # 2. Маршрутизация по тексту кнопок и стандартным командам
        if text_lower in ("/start", "начать", "старт", "меню", "главное меню") or text == BTN_BACK_TO_MAIN:
            await handle_start_or_main_menu(message)
            return
        if text in (BTN_NEW_DIALOG, "Новый диалог") or text_lower == "/new":
            await handle_new_dialog(message)
            return
        if text in (BTN_DIALOGS_LIST, "Список диалогов") or text_lower == "/dialogs":
            await handle_list_dialogs(message)
            return
        if text in (BTN_CHANGE_MODE, "Сменить режим") or text_lower == "/mode":
            await handle_change_mode_menu(message)
            return
        if text in (BTN_SETTINGS, "Настройки") or text_lower == "/settings":
            await handle_settings_menu(message)
            return
        if text in (BTN_RENAME_DIALOG, "Переименовать диалог"):
            await handle_start_rename_dialog(message)
            return
        if text in (BTN_MODEL_INFO, "Информация о модели"):
            await handle_model_info(message)
            return
        if text in (BTN_CLEAR_HISTORY, "Очистка истории") or text_lower == "/clear":
            await handle_clear_history(message)
            return
        if text in (BTN_HELP, "Помощь") or text_lower in ("/help", "помощь"):
            await handle_help(message)
            return

        # 3. Обычное сообщение пользователя -> запрос к AI в контексте активного диалога
        await handle_ai_chat_message(message)
