"""Текст листов: известные опечатки, слова не из словаря, латинские буквы в русских словах и буквы кириллицы
в обозначениях, разная запись одного артикула."""

import re
from collections import Counter, defaultdict
from collections.abc import Iterator, Sequence
from itertools import accumulate

from app.domain.tools.review.project_check.letters import (
    CYRILLIC_RE,
    LATIN_RE,
    to_cyrillic,
    to_latin,
)
from app.domain.tools.review.project_check.model import CheckRules, Finding, KnownWord, Level
from app.domain.tools.review.project_check.page import Page, Text

_ALPHABET = "абвгдежзийклмнопрстуфхцчшщъыьэюя"
_KAZAKH_RE = re.compile(r"[ІіҢңҒғҮүҰұҚқӨөҺһӘә]")
# Слово целиком: рядом нет цифр, кодов и частей обозначения
_WORD_RE = re.compile(r"(?<![\w=+/\\])[A-Za-zА-Яа-яЁё]+(?![\w/\\])")
_PERSON_RE = re.compile(r"([А-ЯЁ][а-яё]+)\s+[А-ЯЁ]\.\s?[А-ЯЁ]\.")
_INITIALS_RE = re.compile(r"[А-ЯЁ]\.\s?[А-ЯЁ]\.\s*([А-ЯЁ][а-яё]+)")
# Графы подписей в штампе и на титуле; рядом с ними — фамилия, часто без инициалов
_ROLE_RE = re.compile(
    r"(?:разраб|провер|утверд|соглас|исполн|рук|гип\b|гл\.|главный инженер|нач\.|н\.\s?контр|т\.\s?контр)",
    re.I,
)
_SURNAME_RE = re.compile(r"/?([А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)?)(?:\s+[А-ЯЁ]\.?){0,2}/?")
_QUOTED_RE = re.compile(r"[\"«]([А-ЯЁ][а-яё-]+)[\"»]")
_CODE_RE = re.compile(r"(?<![\w.)])[=+-][A-ZА-ЯЁ]{1,4}\d[\w.+=-]*")
_ARTICLE_RE = re.compile(r"[A-Z0-9][A-Z0-9 .-]{6,}[A-Z0-9]")
_MIN_WORD = 4  # короче — почти всегда сокращения
_MIN_TYPO = 6  # у коротких слов «похожее» находится всегда
_MAX_HINTS = 3


def _find(page: Page, pattern: re.Pattern[str]) -> Iterator[tuple[str, tuple[Text, ...]]]:
    """Совпадения на листе и надписи, в которых они стоят: фраза бывает разбита на соседние строки."""
    parts = [to_cyrillic(text.text) for text in page.texts]
    starts = list(accumulate((len(part) + 1 for part in parts), initial=0))
    for match in pattern.finditer(" ".join(parts)):
        yield (
            match[0],
            tuple(
                text
                for text, start, part in zip(page.texts, starts, parts, strict=False)
                if start < match.end() and start + len(part) > match.start()
            ),
        )


def _known_typos(pages: Sequence[Page], rules: CheckRules) -> list[Finding]:
    """Ошибки из списка правил."""
    return [
        Finding(
            "Текст/опечатка",
            Level.MINOR,
            "Ошибка в тексте",
            found,
            f"Правильно: {typo.right}",
            page.ref,
            page.number,
            tuple(text.box for text in texts),
        )
        for typo in rules.typos
        for page in pages
        for found, texts in _find(page, typo.pattern)
    ]


def similar_words(word: str, known: KnownWord) -> list[str]:
    """Слова из словаря, которые отличаются от word одной буквой или перестановкой соседних."""
    splits = [(word[:i], word[i:]) for i in range(len(word) + 1)]
    swaps = [a + b[1] + b[0] + b[2:] for a, b in splits if len(b) > 1]
    inserts = [a + c + b for a, b in splits for c in _ALPHABET]
    deletes = [a + b[1:] for a, b in splits if b]
    changes = [a + c + b[1:] for a, b in splits if b for c in _ALPHABET]
    options = dict.fromkeys([*swaps, *inserts, *deletes, *changes])
    return [option for option in options if option != word and known(option)]


def _signers(page: Page) -> Iterator[str]:
    """Фамилии из граф подписей: первая надпись справа от «Разраб», «Провер», «Утверд», «ГИП»."""
    for role in page.texts:
        if role.vertical or not _ROLE_RE.match(to_cyrillic(role.text)):
            continue
        height = role.bottom - role.top
        right = [t for t in page.texts if t.x0 >= role.x1 - 1 and abs(t.cy - role.cy) < height * 0.7]
        nearest = min(right, key=lambda t: t.x0, default=None)
        if nearest and (name := _SURNAME_RE.fullmatch(to_cyrillic(nearest.text).strip())):
            yield from name[1].split("-")


def _names(pages: Sequence[Page]) -> set[str]:
    """Фамилии («Иванов И.И.», графы подписей) и названия в кавычках («Боран»): в словаре их нет, но это не
    ошибки. Собираются по всему тому: фамилия из штампа встречается и в тексте."""
    names = {
        name
        for page in pages
        for text in page.texts
        for pattern in (_PERSON_RE, _INITIALS_RE, _QUOTED_RE)
        for name in pattern.findall(to_cyrillic(text.text))
    }
    return {name.lower() for name in names.union(*(_signers(page) for page in pages))}


def _unknown_words(pages: Sequence[Page], rules: CheckRules, known: KnownWord) -> list[Finding]:
    """Слова не из словаря: с похожим словом — ошибка на каждом листе, без него — к сведению, один раз.
    Слово с заглавной буквы не в начале надписи — скорее название («ПС Кенгир»): только к сведению."""
    skip = rules.words | _names(pages)
    checked: dict[str, bool] = {}
    hints: dict[str, list[str]] = {}
    result: list[Finding] = []
    for page in pages:
        for text in page.texts:
            if _KAZAKH_RE.search(text.text):
                continue
            line = to_cyrillic(text.text)
            for match in _WORD_RE.finditer(line):
                word = match[0].lower()
                if len(word) < _MIN_WORD or not CYRILLIC_RE.search(word) or LATIN_RE.search(word):
                    continue
                if word not in checked:
                    checked[word] = word in skip or known(word)
                if checked[word] or any(typo.pattern.search(line) for typo in rules.typos):
                    continue
                first = word not in hints
                if first:
                    # Сокращение («перем.») и часть слова через дефис похожи на что угодно
                    whole = line[match.end() : match.end() + 1] not in (".", "-")
                    whole = whole and not (match.start() and match[0].istitle())
                    hints[word] = similar_words(word, known) if len(word) >= _MIN_TYPO and whole else []
                near = hints[word]
                if near or first:
                    result.append(
                        Finding(
                            "Текст/слово" if near else "Текст/нет в словаре",
                            Level.MINOR if near else Level.INFO,
                            "Похоже на опечатку" if near else "Слова нет в словаре",
                            match[0],
                            f"Возможно: {', '.join(near[:_MAX_HINTS])}"
                            if near
                            else "Проверьте; указано первое место",
                            page.ref,
                            page.number,
                            (text.box,),
                        )
                    )
    return result


def _mixed_words(pages: Sequence[Page]) -> list[Finding]:
    """Латинские буквы в русских словах — одной записью на том: так выгружает EPLAN, их тысячи."""
    words: Counter[str] = Counter()
    sheets = set()
    for page in pages:
        for text in page.texts:
            for word in _WORD_RE.findall(text.text):
                if len(word) > 2 and CYRILLIC_RE.search(word) and to_cyrillic(word) != word:
                    words[word] += 1
                    sheets.add(page.number)
    if not words:
        return []
    examples = ", ".join(f"«{word}»" for word, _ in words.most_common(3))
    return [
        Finding(
            "Текст/латинские буквы",
            Level.INFO,
            "В русских словах есть латинские буквы: поиск по PDF такие слова не найдёт",
            f"слов: {words.total()}, листов: {len(sheets)}, например {examples}",
            "Так выгружает EPLAN; на чтение и печать не влияет",
        )
    ]


def _cyrillic_codes(pages: Sequence[Page]) -> list[Finding]:
    """Обозначения, где вместо латинских букв их двойники из кириллицы («-А1»)."""
    result = []
    for page in pages:
        for text in page.texts:
            for code in _CODE_RE.findall(text.text):
                latin = to_latin(code)
                if latin != code and not CYRILLIC_RE.search(latin):
                    result.append(
                        Finding(
                            "Обозначение/кириллица",
                            Level.MINOR,
                            "В обозначении буквы кириллицы вместо латинских",
                            code,
                            f"Наберите латиницей: {latin}",
                            page.ref,
                            page.number,
                            (text.box,),
                        )
                    )
    return result


def _articles(pages: Sequence[Page]) -> list[Finding]:
    """Один артикул, записанный по-разному («6MF28113AA00» и «6MF2811-3AA00»): замечание — на редкой."""
    places: dict[str, dict[str, list[tuple[Page, Text]]]] = defaultdict(lambda: defaultdict(list))
    for page in pages:
        for text in page.texts:
            value = text.text.strip()
            letters = sum(ch.isalpha() for ch in value)
            digits = sum(ch.isdecimal() for ch in value)
            if _ARTICLE_RE.fullmatch(value) and letters >= 2 and digits >= 4:
                places[re.sub(r"[ .-]", "", value)][value].append((page, text))
    result = []
    for forms in places.values():
        usual = max(forms, key=lambda form: len(forms[form]))
        for form, found in forms.items():
            if form != usual:
                result += [
                    Finding(
                        "Артикул/запись",
                        Level.MINOR,
                        "Один артикул записан в томе по-разному",
                        form,
                        f"Чаще записан так: {usual}",
                        page.ref,
                        page.number,
                        (text.box,),
                    )
                    for page, text in found
                ]
    return result


def check_text(pages: Sequence[Page], rules: CheckRules, known: KnownWord) -> list[Finding]:
    """Все проверки текста; листы с испорченным шрифтом пропускаются (о них говорит layout.check_readable)."""
    readable = [page for page in pages if not page.broken]
    return (
        _known_typos(readable, rules)
        + _unknown_words(readable, rules, known)
        + _mixed_words(readable)
        + _cyrillic_codes(readable)
        + _articles(readable)
    )
