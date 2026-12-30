"""Приборы тома: строки «Ведомости оборудования», групповая спецификация и обозначения на схемах."""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import pairwise

from app.domain.tools.review.project_check.letters import compare_key, to_latin
from app.domain.tools.review.project_check.page import Page, Text
from app.domain.tools.review.project_check.tables import cell_text, read_tables

TAG_RE = re.compile(r"-[A-Z]{1,3}\d+(?:\.\d+)?")
_REF_RE = re.compile(r"(?:=\w+)?(?:\+\w+)?-[A-Z]{1,4}\d+(?:\.\d+)?|=\w+\+\w+")
_RANGE_RE = re.compile(r"(-[A-Z]+)(\d+)\s*(?:\.{2,3}|…)\s*-?[A-Z]*(\d+)")
_LINK_RE = re.compile(r"[+\w]*/\d")  # ссылка на лист: «/71.6», «+W1/59.6»
# Модель в тексте: «DI-8113», «AS-7108ULG», «BExS120D»
MODEL_RE = re.compile(r"\b[A-Z][A-Za-z]{1,5}-?\d{3,5}[A-Z]{0,4}\b")
_ARTICLE_RE = re.compile(r"(?=(?:.*\d){4})(?=.*[A-Z])[A-Z0-9][A-Z0-9 .#-]{5,}[A-Z0-9]")
_BELOW = 45.0  # артикул стоит под обозначением не дальше, пт


def article_key(text: str) -> str:
    """Ключ артикула: латиница, без дефисов и пробелов («6MF2811-3AA00» = «6MF28113AA00»)."""
    return re.sub(r"[^A-Z0-9]", "", to_latin(text).upper())


def is_article(text: str) -> bool:
    """Похоже ли на номер заказа: латиница и не меньше четырёх цифр."""
    return bool(_ARTICLE_RE.fullmatch(to_latin(text.strip())))


@dataclass(frozen=True)
class SpecRow:
    """Строка ведомости: прибор (один или несколько), наименование, номер заказа, количество."""

    page: Page
    cabinet: str
    tags: tuple[str, ...]
    name: str
    order: str
    quantity: int | None
    texts: tuple[Text, ...]


def cabinet_of(page: Page) -> str:
    """Шкаф листа: «=X00+W1» из «=X00+W1/81»."""
    return page.ref.rpartition("/")[0]


def split_refs(text: str) -> tuple[str, ...]:
    """Обозначения ячейки: «-A55;-A72», «-F601...-F603» (диапазон раскрывается); ссылки на листы — нет."""
    parts = [part for part in re.split(r"[;,\s]+(?!\.)", re.sub(r"\s*(\.{3}|…)\s*", "...", text)) if part]
    result: list[str] = []
    for part in parts:
        if span := _RANGE_RE.fullmatch(part):
            first, last = int(span[2]), int(span[3])
            if first <= last < first + 100:
                result += [f"{span[1]}{number}" for number in range(first, last + 1)]
                continue
        if not _LINK_RE.match(part) and _REF_RE.fullmatch(part):
            result.append(part)
    return tuple(dict.fromkeys(result))


def _count(text: str) -> int | None:
    """Количество числом; None — пусто или не число."""
    return int(text) if text.isdecimal() else None


def read_spec(pages: Sequence[Page]) -> list[SpecRow]:
    """Строки «Ведомости оборудования» всех шкафов."""
    result = []
    for page in pages:
        for table in read_tables(page):
            heads = [compare_key(cell_text(cell)) for cell in table[0]]
            if "обозначениепосхеме" not in heads or "кво" not in heads or "номерзаказа" not in heads:
                continue
            ref_at, count_at = heads.index("обозначениепосхеме"), heads.index("кво")
            name_at, order_at = heads.index("наименование"), heads.index("номерзаказа")
            for row in table[1:]:
                texts = tuple(text for cell in row for text in cell)
                if texts:
                    # У наружных приборов место — в самом обозначении: «+EXT2-A41»
                    marks = " ".join(to_latin(t.text) for t in row[ref_at])
                    tags = re.findall(r"(?<![\w/])(?:\+\w+)?(-[A-Z]{1,4}\d+(?:\.\d+)?)", marks)
                    result.append(
                        SpecRow(
                            page,
                            cabinet_of(page),
                            tuple(dict.fromkeys(tags)),
                            cell_text(row[name_at]),
                            cell_text(row[order_at]),
                            _count(cell_text(row[count_at])),
                            texts,
                        )
                    )
    return result


def read_group_spec(pages: Sequence[Page]) -> list[SpecRow]:
    """Строки групповой спецификации («Перечень аппаратуры» с графой «Кол-во»). Линий между строками на
    листе нет: строка собирается вокруг числа в графе «Кол-во»."""
    result = []
    for page in pages:
        body = [t for t in page.texts if not page.in_stamp(t) and not t.vertical]
        heads = {compare_key(t.text): t for t in body}
        count, ref, name = heads.get("колво"), heads.get("обозначениепосхеме"), heads.get("наименование")
        if not (count and ref and name) or "переченьаппаратуры" not in heads:
            continue
        numbers = sorted(
            (t for t in body if t.text.isdecimal() and abs(t.cx - count.cx) < 15 and t.top > count.bottom),
            key=lambda t: t.cy,
        )
        middles = [(a.cy + b.cy) / 2 for a, b in pairwise(numbers)]
        for number, low, high in zip(
            numbers, [count.bottom + 5, *middles], [*middles, page.height], strict=True
        ):
            band = tuple(t for t in body if low <= t.cy < high)
            marks = [t for t in band if abs(t.cx - ref.cx) < 60 and to_latin(t.text)[:1] in "-=+"]
            title = " ".join(t.text for t in band if abs(t.cx - name.cx) < 100 and t not in marks)
            refs = split_refs(" ".join(to_latin(t.text) for t in marks))
            result.append(SpecRow(page, "", refs, title, "", int(number.text), (*marks, number)))
    return result


@dataclass(frozen=True)
class SchemeMark:
    """Прибор на схеме с подписанным под ним артикулом или моделью."""

    page: Page
    cabinet: str
    tag: str
    text: str  # артикул или модель
    order: bool  # True — номер заказа, False — модель
    texts: tuple[Text, Text]


def _is_scheme(page: Page) -> bool:
    """Лист схемы или перечня: на нём нет ведомости, оглавления и рядов зажимов."""
    titles = {compare_key(t.text) for t in page.texts}
    return bool(page.ref) and not titles & {"ведомостьоборудования", "рядызажимов", "содержание"}


def scheme_marks(pages: Sequence[Page]) -> Iterator[SchemeMark]:
    """Обозначения приборов и то, что подписано прямо под ними."""
    for page in filter(_is_scheme, pages):
        tags = [t for t in page.texts if TAG_RE.fullmatch(to_latin(t.text)) and not page.in_stamp(t)]
        models = [t for t in page.texts if MODEL_RE.fullmatch(t.text)]
        for tag in tags:
            name = to_latin(tag.text)
            if tag.vertical:
                # Перечень аппаратуры: обозначение модуля — вдоль корпуса, модель — внизу корпуса
                under = [m for m in models if abs(m.cx - tag.cx) < 20 and 0 < m.top - tag.bottom < 140]
                if under:
                    model = min(under, key=lambda m: m.top)
                    yield SchemeMark(page, cabinet_of(page), name, model.text, False, (tag, model))
                continue
            for text in page.texts:
                near = 0 < text.top - tag.top < _BELOW and abs(text.x0 - tag.x0) < 40
                if near and (is_article(text.text) or text in models):
                    owner = min(
                        (t for t in tags if 0 < text.top - t.top < _BELOW),
                        key=lambda t: abs(t.x0 - text.x0) + abs(t.top - text.top),
                    )
                    if owner is tag:
                        yield SchemeMark(
                            page, cabinet_of(page), name, text.text.strip(), text not in models, (tag, text)
                        )
