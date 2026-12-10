"""Очистка текста ячеек КЖ: невидимые символы из Eplan и старых программ, неразрывные пробелы, числа."""

import re

# Невидимые символы: ​ старые программы ставили перед «=», чтобы Excel не принял значение за формулу
INVISIBLE_RE = re.compile(r"[​-‏⁠﻿]")
_SPACES_RE = re.compile(r"\s+")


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
