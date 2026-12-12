"""Утилиты валидации, очистки Markdown-разметки и разбиения длинных текстовых сообщений для ВКонтакте."""

import re
from typing import List


def sanitize_user_text(text: str | None) -> str:
    """Очищает входящий текст от лишних пробелов по краям."""
    if not text:
        return ""
    return text.strip()


def truncate_title(title: str, max_len: int = 32) -> str:
    """Безопасно обрезает название диалога для отображения на кнопках VK (лимит VK — 40 символов)."""
    cleaned = " ".join(title.strip().split())
    if not cleaned:
        return "Без названия"
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 1] + "…"


def format_markdown_for_vk(text: str) -> str:
    """
    Преобразует Markdown-разметку из ответа LLM в чистый, легко читаемый текст для ВКонтакте,
    так как стандартные сообщения VK не рендерят Markdown (`**жирный**`, `### заголовки`, `[ссылки](url)` и т.д.).

    Что обрабатывается:
    - Блоки кода ```python ... ``` аккуратно обрамляются визуальными разделителями без потери символов кода;
    - Заголовки `# Заголовок` -> `📌 Заголовок`;
    - Маркированные списки `* Пункт` / `- Пункт` -> `• Пункт`;
    - Жирный/курсивный текст `**текст**`, `__текст__`, `*текст*`, `~~текст~~` -> чистый `текст`;
    - Ссылки `[Название](https://...)` -> `Название (https://...)`;
    - Инлайн-код `` `код` `` -> `код`.
    """
    if not text:
        return ""

    code_blocks: List[str] = []

    def _stash_code_block(match: re.Match[str]) -> str:
        lang = (match.group(1) or "").strip()
        code = (match.group(2) or "").strip("\n")
        header = f"💻 Код ({lang}):\n" if lang else "💻 Код:\n"
        formatted_block = f"\n{header}──────────────\n{code}\n──────────────\n"
        idx = len(code_blocks)
        code_blocks.append(formatted_block)
        return f"\x00CODEBLOCK_{idx}\x00"

    # 1. Временно прячем многострочные блоки кода ```lang ... ```, чтобы не повредить *, _ и # внутри кода
    processed = re.sub(
        r"```([a-zA-Z0-9_+-]*)\n?(.*?)```",
        _stash_code_block,
        text,
        flags=re.DOTALL,
    )

    # 2. Преобразуем Markdown-ссылки [текст](url) -> текст (url)
    processed = re.sub(r"\[([^\]]+)\]\((https?://[^\s)]+)\)", r"\1 (\2)", processed)

    # 3. Преобразуем заголовки Markdown (#, ##, ### ...) в читаемые строки с маркером
    processed = re.sub(
        r"^[ \t]*#{1,6}[ \t]+(.+?)[ \t]*#*$",
        r"📌 \1",
        processed,
        flags=re.MULTILINE,
    )

    # 4. Преобразуем списки, начинающиеся с * или -, в аккуратные буллиты •
    processed = re.sub(r"^([ \t]*)[*-][ \t]+", r"\1• ", processed, flags=re.MULTILINE)

    # 5. Преобразуем горизонтальные разделители --- или ***
    processed = re.sub(r"^[ \t]*(?:---|\*\*\*|___)[ \t]*$", "──────────────", processed, flags=re.MULTILINE)

    # 6. Убираем парные маркеры жирного шрифта и зачёркивания: ***текст***, **текст**, __текст__, ~~текст~~
    processed = re.sub(r"\*\*\*(.+?)\*\*\*", r"\1", processed, flags=re.DOTALL)
    processed = re.sub(r"\*\*(.+?)\*\*", r"\1", processed, flags=re.DOTALL)
    processed = re.sub(r"__(.+?)__", r"\1", processed, flags=re.DOTALL)
    processed = re.sub(r"~~(.+?)~~", r"\1", processed, flags=re.DOTALL)

    # 7. Убираем одиночный курсив *текст* (не затрагивая знаки умножения 2 * 2)
    processed = re.sub(r"(?<!\w)\*([^\s*][^*]*?[^\s*])\*(?!\w)", r"\1", processed)
    processed = re.sub(r"(?<!\w)\*([^\s*])\*(?!\w)", r"\1", processed)

    # 8. Убираем обратные кавычки инлайн-кода `code` -> code
    processed = re.sub(r"`([^`\n]+)`", r"\1", processed)

    # 9. На случай незакрытых/остаточных двойных звёздочек "**"
    processed = processed.replace("**", "")

    # 10. Возвращаем блоки кода на место
    for idx, block in enumerate(code_blocks):
        processed = processed.replace(f"\x00CODEBLOCK_{idx}\x00", block)

    # Схлопываем избыточные пустые строки (более 2 подряд)
    processed = re.sub(r"\n{3,}", "\n\n", processed)

    return processed.strip()


def split_long_message(text: str, max_length: int = 3800) -> List[str]:
    """
    Разбивает длинный ответ AI на части, не превышающие лимит VK API (4096 символов),
    стараясь делить по переносам строк или пробелам.
    """
    cleaned = text.strip()
    if not cleaned:
        return ["(Пустой ответ от модели)"]

    if len(cleaned) <= max_length:
        return [cleaned]

    chunks: List[str] = []
    remaining = cleaned

    while len(remaining) > max_length:
        split_idx = remaining.rfind("\n", 0, max_length)
        if split_idx == -1 or split_idx < max_length // 2:
            split_idx = remaining.rfind(" ", 0, max_length)
        if split_idx == -1 or split_idx < max_length // 2:
            split_idx = max_length

        chunks.append(remaining[:split_idx].strip())
        remaining = remaining[split_idx:].strip()

    if remaining:
        chunks.append(remaining)

    return chunks
