"""Сверка спецификаций со схемами: артикул, модель, характеристики, количество, ток блоков питания."""

import re
from collections import defaultdict
from collections.abc import Sequence

from app.domain.tools.review.project_check.devices import (
    MODEL_RE,
    TAG_RE,
    SpecRow,
    article_key,
    cabinet_of,
    is_article,
    read_group_spec,
    read_spec,
    scheme_marks,
)
from app.domain.tools.review.project_check.letters import compare_key, to_latin
from app.domain.tools.review.project_check.model import Box, Finding, Level
from app.domain.tools.review.project_check.page import Page, Text

type Devices = dict[tuple[str, str], list[SpecRow]]  # (шкаф, прибор) → строки ведомости

_SOUND_RE = re.compile(r"(\d{2,3})\s*(?:дБ|dB)")
_HEAT_RE = re.compile(r"(-?\d+)\s*(?:до|\.{2,3}|…|÷)\s*\+?\s*(-?\d+)\s*°")
_AMPERE_RE = re.compile(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*[AА]\b")
_LABEL_RE = re.compile(r"[TТ][OО][KК][AА]\s*/\s*(\d+(?:[.,]\d+)?)\s*[AА]", re.IGNORECASE)
_FULL_TAG_RE = re.compile(r"(=\w+\+\w+)(-[A-Z]+\d+(?:\.\d+)?)")
_SUPPLY = "SITOP"


def by_device(rows: Sequence[SpecRow]) -> Devices:
    """Строки ведомости по приборам."""
    result: Devices = defaultdict(list)
    for row in rows:
        for tag in row.tags:
            result[row.cabinet, tag].append(row)
    return result


def _box(texts: Sequence[Text]) -> Box:
    """Общая рамка надписей."""
    return (
        min(t.x0 for t in texts),
        min(t.top for t in texts),
        max(t.x1 for t in texts),
        max(t.bottom for t in texts),
    )


def _finding(rule: str, level: Level, message: str, value: str, advice: str, row: SpecRow) -> Finding:
    """Замечание на строке ведомости."""
    return Finding(rule, level, message, value, advice, row.page.ref, row.page.number, (_box(row.texts),))


def check_types(pages: Sequence[Page], devices: Devices) -> list[Finding]:
    """Артикул или модель прибора на схеме другие, чем в ведомости. Прибор повторяется на многих листах:
    одно и то же расхождение — одно замечание со списком листов."""
    found: dict[tuple[str, str], tuple[SpecRow, list[str], list[str], list[str]]] = {}
    for mark in scheme_marks(pages):
        rows = devices.get((mark.cabinet, mark.tag), [])
        if mark.order:
            known = {article_key(row.order): row for row in rows if is_article(row.order)}
        else:
            known = {article_key(m): row for row in rows for m in MODEL_RE.findall(to_latin(row.name))}
        key = article_key(mark.text)
        # Подпись бывает короче артикула в ведомости («BExS120» и «BExS120D») — это не конфликт
        if not known or any(key in other or other in key for other in known):
            continue
        row = next(iter(known.values()))
        spec = row.order if mark.order else ", ".join(MODEL_RE.findall(to_latin(row.name)))
        _, *lists = found.setdefault((mark.cabinet, mark.tag), (row, [], [], []))
        for items, value in zip(lists, (spec, mark.text, mark.page.ref), strict=True):
            if value not in items:
                items.append(value)
    return [
        _finding(
            "Спецификация/тип",
            Level.CRITICAL,
            "Тип прибора на схеме и в ведомости оборудования разный",
            f"{tag}: в ведомости {', '.join(spec)}, на схеме {', '.join(shown)}",
            f"Сверьте с листами: {', '.join(sheets)}",
            row,
        )
        for (_, tag), (row, spec, shown, sheets) in found.items()
    ]


def _differ_slightly(one: str, two: str) -> bool:
    """Отличаются ли артикулы одной–двумя последними буквами («AS7108ULG» и «AS7108ULS»)."""
    if len(one) != len(two) or one == two or len(one) < 7:
        return False
    return one[:-2] == two[:-2] and one[-2:].isalpha() and two[-2:].isalpha()


def _card(page: Page, tag: Text) -> list[Text]:
    """Надписи столбца «Перечня аппаратуры», в котором стоит прибор: столбцы разделены вертикалями листа."""
    tall = [ln.x0 for ln in page.lines if abs(ln.x0 - ln.x1) < 0.5 and ln.bottom - ln.top > page.height / 3]
    left = max((x for x in tall if x <= tag.cx), default=0)
    right = min((x for x in tall if x > tag.cx), default=page.width)
    return [t for t in page.texts if left <= t.x0 < right and not page.in_stamp(t) and t.top > 16]


def _heat(text: str) -> set[tuple[str, str]]:
    """Диапазоны температур: «от -50 до +55°C» → (-50, 55)."""
    return set(_HEAT_RE.findall(text))


def check_cards(pages: Sequence[Page], devices: Devices) -> list[Finding]:
    """Модель и характеристики в «Перечне аппаратуры» (карточка с рисунком) против ведомости."""
    result = []
    for page in pages:
        if "имяифункция" not in {compare_key(t.text) for t in page.texts}:
            continue
        for tag in page.texts:
            rows = devices.get((cabinet_of(page), to_latin(tag.text)), [])
            if not rows or not TAG_RE.fullmatch(to_latin(tag.text)):
                continue
            card = " ".join(t.text for t in _card(page, tag))
            spec = " ".join(f"{row.name} {row.order}" for row in rows)
            pairs = [
                (f"{a} дБ", f"{b} дБ")
                for a in set(_SOUND_RE.findall(card))
                for b in set(_SOUND_RE.findall(spec))
                if a != b
            ]
            pairs += [
                (f"{'…'.join(a)} °C", f"{'…'.join(b)} °C") for a in _heat(card) for b in _heat(spec) if a != b
            ]
            if pairs:
                left, right = (", ".join(side) for side in zip(*pairs, strict=True))
                result.append(
                    _finding(
                        "Спецификация/характеристики",
                        Level.MAJOR,
                        "Характеристики прибора в перечне и в ведомости разные",
                        f"{to_latin(tag.text)}: в ведомости {right}, в перечне {left}",
                        f"Сверьте с листом {page.ref}",
                        rows[0],
                    )
                )
            words = {article_key(m): m for m in MODEL_RE.findall(to_latin(card))}
            known = {article_key(row.order): row for row in rows if row.order}
            result += [
                _finding(
                    "Спецификация/модель",
                    Level.MINOR,
                    "Модель прибора в перечне и в ведомости отличается одной-двумя буквами",
                    f"{to_latin(tag.text)}: в ведомости {row.order}, в перечне {words[a]}",
                    f"Сверьте с листом {page.ref}",
                    row,
                )
                for a in words
                for b, row in known.items()
                if _differ_slightly(a, b)
            ]
    return result


def check_supplies(pages: Sequence[Page], rows: Sequence[SpecRow]) -> list[Finding]:
    """Ток блока питания из ведомости против подписи «24В ПОСТ.ТОКА/4А» у него на схеме."""
    current: dict[tuple[str, str], str] = {}
    for row in rows:
        amperes = _AMPERE_RE.search(row.name)
        if amperes and _SUPPLY in to_latin(row.name).upper():
            current |= {(row.cabinet, tag): amperes[1].replace(",", ".") for tag in row.tags}
    result = []
    for page in pages:
        tags = [t for t in page.texts if (cabinet_of(page), to_latin(t.text)) in current]
        for text in page.texts if tags else ():
            if label := _LABEL_RE.search(text.text):
                tag = min(tags, key=lambda t: abs(t.x0 - text.x0) + abs(t.top - text.top))
                rated = current[cabinet_of(page), to_latin(tag.text)]
                if float(label[1].replace(",", ".")) != float(rated):
                    result.append(
                        Finding(
                            "Питание/ток",
                            Level.MAJOR,
                            "Ток в подписи на схеме не такой, как у блока питания в ведомости",
                            f"{to_latin(tag.text)}: в ведомости {rated} А, в подписи {label[1]} А",
                            "Исправьте подпись или блок питания",
                            page.ref,
                            page.number,
                            (tag.box, text.box),
                        )
                    )
    return result


def check_quantities(pages: Sequence[Page], rows: Sequence[SpecRow]) -> list[Finding]:
    """Количество в спецификациях против числа обозначений в строке. Обозначение без шкафа («-F601») бывает
    в нескольких шкафах, поэтому считаются и все его полные записи в томе («=D02+U1-F601»)."""
    places: dict[str, set[str]] = defaultdict(set)
    for page in pages:
        for text in page.texts:
            for cabinet, tag in _FULL_TAG_RE.findall(to_latin(text.text)):
                places[tag].add(cabinet)
    for row in rows:
        for tag in row.tags:
            places[tag].add(row.cabinet)
    result = []
    for row in read_group_spec(pages):
        if not row.tags or row.quantity is None or not all("-" in tag for tag in row.tags):
            continue  # строка на весь шкаф («=X00+W1», 35 патч-кордов): число приборов не видно
        if any("xx" in t.text.lower() for t in row.texts):
            continue
        most = sum(max(1, len(places[tag])) for tag in row.tags)
        if len(row.tags) <= row.quantity <= most:
            continue
        result.append(
            _finding(
                "Спецификация/количество",
                Level.MAJOR,
                "Количество не равно числу приборов в строке спецификации",
                f"{'; '.join(row.tags)}: приборов {len(row.tags)}, количество {row.quantity}",
                "Проверьте количество и список обозначений",
                row,
            )
        )
    return result


def check_equipment(pages: Sequence[Page]) -> list[Finding]:
    """Все сверки ведомостей оборудования со схемами."""
    rows = read_spec(pages)
    if not rows:
        return [
            Finding(
                "Спецификация/нет",
                Level.INFO,
                "«Ведомость оборудования» не найдена: приборы и блоки питания со схемами не сверены",
                "«Ведомость оборудования»",
            ),
            *check_quantities(pages, rows),
        ]
    devices = by_device(rows)
    return [
        *check_types(pages, devices),
        *check_cards(pages, devices),
        *check_supplies(pages, rows),
        *check_quantities(pages, rows),
    ]
