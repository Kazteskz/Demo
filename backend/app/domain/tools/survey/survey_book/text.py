"""Очистка «битой» кириллицы EPLAN 5: латинские двойники в русских словах и кириллица в кодах шкафов."""

import re

# Латинская буква → кириллический двойник (по ТЗ, плюс «k», которым EPLAN пишет «кВ»)
_TO_CYRILLIC = str.maketrans("ABCEHKMOPTXYacekopxy", "АВСЕНКМОРТХУасекорху")
_TO_LATIN = str.maketrans("АВСЕНКМОРТХУасекорху", "ABCEHKMOPTXYacekopxy")
_CYRILLIC_RE = re.compile(r"[А-Яа-яЁё]")
_LETTER_RE = re.compile(r"[A-Za-zА-Яа-яЁё]")
_HOMOGLYPH_ONLY_RE = re.compile(r"[ABCEHKMOPTXYacekopxy]")
_SPACES_RE = re.compile(r"\s+")
# Слова-марки, которые и в подписях не переводятся, хотя состоят из букв-двойников
_PROTECTED = frozenset({"COM", "MCP", "TCP", "EMC", "OK"})


def _is_code(word: str) -> bool:
    """Код или обозначение EPLAN: «=D02+U1», «+COM», «-F610» — не переводятся."""
    return word[:1] in {"=", "+", "-"} and len(word) > 1 and word[1:2] not in {" ", ""}


def normalize_word(word: str, full: bool = False) -> str:
    """Слово, где латинские двойники внутри русского слова заменены кириллицей («BЛ-220кB» → «ВЛ-220кВ»).

    Коды («=D02+U1», «-F610») и латинские марки («7UT613», «PROFIBUS») не трогаются. full — заменять и слова
    целиком из двойников, если в них больше одной буквы («CB-220» → «СВ-220», «A8000» — как есть): только
    для подписей шкафов, не для марок приборов.
    """
    if _is_code(word):
        return word
    if _CYRILLIC_RE.search(word):
        return word.translate(_TO_CYRILLIC)
    letters = _LETTER_RE.findall(word)
    if (
        full
        and len(letters) > 1
        and word not in _PROTECTED
        and all(_HOMOGLYPH_ONLY_RE.match(ch) for ch in letters)
    ):
        return word.translate(_TO_CYRILLIC)
    return word


def normalize_text(text: str, full: bool = False) -> str:
    """Фраза: каждое слово через normalize_word, пробелы схлопнуты."""
    return " ".join(normalize_word(word, full) for word in _SPACES_RE.split(text.strip()) if word)


def clean_code(code: str) -> str:
    """Код шкафа или прибора латиницей: кириллические двойники («=D01а+U1» с русской «а») → латиница."""
    return code.strip().translate(_TO_LATIN)


def code_key(code: str) -> str:
    """Ключ сравнения кодов: латиница, верхний регистр («=D01a+U1» и «=D01A+U1» — один шкаф)."""
    return clean_code(code).upper()
