"""Очистка текста ячеек КЖ: невидимые символы из Eplan и старых программ, неразрывные пробелы, числа."""

import re

# Невидимые символы: ​ старые программы ставили перед «=», чтобы Excel не принял значение за формулу
INVISIBLE_RE = re.compile(r"[​-‏⁠﻿]")
_SPACES_RE = re.compile(r"\s+")
# Код оптического бокса: «+A_Patch», «A_patch», «+B Patch»; марка «Patch Cord» и прибор «-PATCH» — не код
_PATCH_RE = re.compile(r"([+_][^\s-]*?)patch", re.IGNORECASE)
_PATCH_SPACE_RE = re.compile(r"(\+[^\W\d_]\d*) patch\b(?! ?cord)", re.IGNORECASE)


def clean(value: object) -> str:
    """Текст ячейки без невидимых символов и пробелов по краям; переносы строк сохраняются.

    None — пустая строка; целое число из Excel (7.0) — «7»; неразрывный пробел — обычный.
    """
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return INVISIBLE_RE.sub("", str(value)).replace("\xa0", " ").strip()


def normalize(value: object) -> str:
    """Значение для сравнения: как clean, но любые пробелы и переносы схлопнуты в один пробел."""
    return _SPACES_RE.sub(" ", clean(value))


def upper_patch(text: str) -> str:
    """Коды оптических боксов в тексте — всегда «_PATCH» заглавными: «Оптический бокс +A_Patch» →
    «Оптический бокс +A_PATCH». Для всего, что инструменты пишут в результат (решение пользователя)."""
    return _PATCH_RE.sub(r"\1PATCH", _PATCH_SPACE_RE.sub(r"\1_PATCH", text))


def strip_brackets(text: str) -> str:
    """Номер кабеля без внешних скобок: «(=D00-W1R01*)» → «=D00-W1R01*»."""
    return text[1:-1].strip() if text.startswith("(") and text.endswith(")") else text


def add_brackets(number: str) -> str:
    """Номер кабеля в скобках, как в КЖ: «=D00-W1R01*» → «(=D00-W1R01*)»; пустой — пустой."""
    return f"({strip_brackets(number)})" if number else ""
