"""Словарь русского языка: pymorphy3, словари внутри пакета, интернет не нужен."""

from functools import lru_cache

import pymorphy3


@lru_cache(maxsize=1)
def _analyzer() -> pymorphy3.MorphAnalyzer:
    """Словарь загружается один раз, при первой проверке."""
    return pymorphy3.MorphAnalyzer()


def is_russian_word(word: str) -> bool:
    """Есть ли слово в словаре в любой форме («шкафами»); регистр не важен."""
    return _analyzer().word_is_known(word.lower())
