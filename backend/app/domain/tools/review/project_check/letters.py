"""Латинские двойники букв кириллицы: EPLAN пишет «OБЗOP» и «Kaбeль» вперемешку."""

import re

_LATIN = "ABCEHKMOPTXYaceopxy"
_CYRILLIC = "АВСЕНКМОРТХУасеорху"
_TO_CYRILLIC = str.maketrans(_LATIN, _CYRILLIC)
_TO_LATIN = str.maketrans(_CYRILLIC, _LATIN)
CYRILLIC_RE = re.compile(r"[А-Яа-яЁё]")
LATIN_RE = re.compile(r"[A-Za-z]")
_WORD_RE = re.compile(r"[A-Za-zА-Яа-яЁё]+")


def to_cyrillic(text: str) -> str:
    """Русские слова текста без латинских двойников; слова только из латинских букв не меняются.
    Длина текста сохраняется: места совпадений остаются верными."""
    return _WORD_RE.sub(
        lambda m: m[0].translate(_TO_CYRILLIC) if CYRILLIC_RE.search(m[0]) else m[0],
        text,
    )


def as_cyrillic(text: str) -> str:
    """Все латинские двойники — буквами кириллицы, даже в словах целиком из них («CH PK» → «СН РК»)."""
    return text.translate(_TO_CYRILLIC)


def to_latin(text: str) -> str:
    """Код латиницей: двойники кириллицы заменены («-А1» → «-A1»), остальные буквы кириллицы остаются."""
    return text.translate(_TO_LATIN)


def compare_key(text: str) -> str:
    """Ключ сравнения надписей: только буквы и цифры, все двойники — буквами кириллицы, без регистра."""
    return re.sub(r"[\W_]+", "", text.translate(_TO_CYRILLIC)).lower()
