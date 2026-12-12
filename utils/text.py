"""Утилиты валидации, очистки и разбиения длинных текстовых сообщений для ВКонтакте."""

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
