"""Таблицы SAS: кабельный журнал, «Информация о кабеле», ряды зажимов, ведомости оборудования.

Ячейки узнаются по линиям сетки и заголовкам. Строка относится к столбцу, где она начинается: длинный адрес
заходит на соседние столбцы, но начинается в своём.
"""

import re
from bisect import bisect_right
from collections import defaultdict
from collections.abc import Sequence

from app.domain.tools.kj.dismantling.address import cabinet_key, full_address
from app.domain.tools.kj.dismantling.drawing import Devices
from app.domain.tools.kj.dismantling.found import Event, Found, cores_text, split_type
from app.domain.tools.kj.dismantling.page import Kind, Line, Page, Text

# Кабель в ведомости или в ряду зажимов: «=D00-W270», «=AC-(N-1)», «-WB101»; не прибор «=D00+W1-A100»
# Подзаголовок, набранный вплотную к номеру; буквы в нём бывают латинские: «=B00-W4R00Taблицaпoдkлючeний»
_SUBTITLE_RE = re.compile(r"[TТ][aа][бb][лl]иц.*$", re.IGNORECASE)
_NUMBER_RE = re.compile(r"=[A-Z0-9]+-\S+|=[A-Z0-9]+\+\w+-W\S+|-W\S*\d\S*")
_BOM_CABLE_RE = re.compile(r"=[A-Z0-9]+-W[A-Z]*\d\S*")
_CABLE_END_RE = re.compile(r"(?:=[^+-]*)?-W[A-Z]*\d")  # экран: в адресе — сам кабель, а не прибор
_LENGTH_RE = re.compile(r"ДЛИНА\s*([\d.,]+)\s*[МM]", re.IGNORECASE)
_REF_RE = re.compile(r"(=[^+]*)(\+[^/]+)/(\d+)\.?(\d*)")
_LONG = 100.0  # линия сетки таблицы не короче, пт
_ROW = 3.5  # строки одной строки таблицы расходятся по высоте не больше, пт
_COLUMN = 6.0  # крестик и адрес клеммы — в одном столбце, пт


def turned(page: Page) -> tuple[list[Text], list[Line]]:
    """Повёрнутый лист в обычном положении: строки снизу вверх становятся горизонтальными."""
    height = page.height
    texts = [Text(t.text, height - t.bottom, height - t.top, t.x0, t.x1) for t in page.texts if t.vertical]
    lines = [Line(height - n.bottom, height - n.top, n.x0, n.x1, n.dashed) for n in page.lines]
    return texts, lines


def _bounds(lines: Sequence[Line]) -> list[float]:
    """Границы столбцов: x длинных вертикалей по возрастанию."""
    xs = sorted(n.x0 for n in lines if abs(n.x0 - n.x1) < 1 and n.bottom - n.top > _LONG)
    return [x for i, x in enumerate(xs) if i == 0 or x - xs[i - 1] > 2]


def _find(texts: Sequence[Text], title: str) -> Text | None:
    """Первая сверху надпись с таким текстом (без учёта регистра)."""
    same = [t for t in texts if t.text.upper() == title.upper()]
    return min(same, key=lambda t: t.top) if same else None


def _rows(texts: Sequence[Text], top: float) -> list[list[Text]]:
    """Строки таблицы ниже top: надписи на одной высоте, слева направо."""
    rows: list[list[Text]] = []
    for text in sorted((t for t in texts if t.top > top), key=lambda t: t.cy):
        if rows and text.cy - rows[-1][0].cy <= _ROW:
            rows[-1].append(text)
        else:
            rows.append([text])
    return [sorted(row, key=lambda t: t.x0) for row in rows]


def _addresses(cell: str, page: Page) -> tuple[str, ...]:
    """Адреса ячейки «+W2-X10;+W2-K24.01» полностью; не адреса («PE-bar») пропускаются."""
    parts = (full_address(part, page.function, page.location) for part in cell.split(";"))
    return tuple(part for part in parts if part)


def _count(text: str) -> int | None:
    """Число жил или None, если в ячейке не число."""
    return int(text) if text.isdecimal() else None


def read_journal(page: Page) -> tuple[list[Found], list[Event]]:
    """Строки листа «Кабельный журнал». Наложенный на соседний столбец текст — запись в лог."""
    texts = [t for t in page.texts if not t.vertical]
    bounds = _bounds(page.lines)
    heads = {
        "number": _find(texts, "Обозначение кабеля"),
        "brand": _find(texts, "Тип кабеля"),
        "cores": _find(texts, "Число"),
        "used": next((t for t in texts if t.text.lower().startswith("кол")), None),
        "section": _find(texts, "Сечение"),
        "from": _find(texts, "Откуда"),
        "to": _find(texts, "Куда"),
        "page": _find(texts, "Страница"),
    }
    number = heads["number"]
    if number is None or len(bounds) < 3:
        return [], [Event("", page.label, "Таблица кабельного журнала не распознана: лист не прочитан.")]
    columns = {bisect_right(bounds, head.cx): key for key, head in heads.items() if head}
    found: list[Found] = []
    events: list[Event] = []
    for row in _rows(texts, number.bottom + 1):
        cells: dict[str, str] = defaultdict(str)
        overlap = False
        for text in row:
            key = columns.get(bisect_right(bounds, text.x0 + 1))
            if key is None:
                continue
            cells[key] = f"{cells[key]} {text.text}".strip()
            index = bisect_right(bounds, text.x0 + 1)
            overlap |= index < len(bounds) and text.x1 > bounds[index] + 2 and key != "page"
        name = cells["number"]
        if not name.startswith("="):
            if cells["from"] or cells["to"]:
                events.append(
                    Event(
                        "",
                        page.label,
                        "В кабельном журнале SAS строка без номера кабеля: пропущена.",
                        detail=f"{cells['from']} → {cells['to']}",
                    )
                )
            continue
        if overlap:
            events.append(
                Event(
                    name,
                    page.label,
                    "Текст строки наложен на соседний столбец; прочитан по исходным строкам PDF.",
                    warning=False,
                )
            )
        found.append(
            Found(
                name,
                Kind.JOURNAL,
                page.number,
                page.label,
                cells["brand"],
                cores_text(cells["cores"], cells["section"]),
                _count(cells["used"]),
                _addresses(cells["from"], page),
                _addresses(cells["to"], page),
            )
        )
    return found, events


def _value_under(texts: Sequence[Text], head: Text | None, heads: Sequence[Text]) -> str:
    """Значение под заголовком карточки: прижато к левому краю, поэтому заголовок — ближайший справа."""
    if head is None:
        return ""
    for text in texts:
        if not 10 < text.top - head.top < 45 or text in heads:
            continue
        right = [h for h in heads if h.cx >= text.x0]
        if right and min(right, key=lambda h: h.cx) == head:
            return text.text
    return ""


def read_spec(page: Page) -> tuple[list[Found], list[Event]]:
    """Лист «Информация о кабеле»: тип, жильность и адреса каждой жилы. Лист бывает целиком повёрнут."""
    texts, lines = turned(page)
    if _find(texts, "Информация о кабеле") is None:
        texts, lines = [t for t in page.texts if not t.vertical], list(page.lines)
    title = _find(texts, "Обозначение кабеля")
    source, target = _find(texts, "Откуда"), _find(texts, "Куда")
    if title is None or source is None or target is None:
        return [], [Event("", page.label, "Лист «Информация о кабеле» не распознан.")]
    card = [t for t in texts if title.top < t.top < source.top]
    numbers = [t for t in card if t.text.startswith("=")]
    if not numbers:
        return [], [Event("", page.label, "На листе «Информация о кабеле» нет обозначения кабеля.")]
    number = numbers[0]
    name = _SUBTITLE_RE.sub("", number.text)
    brand = next((t.text for t in card if t is not number and abs(t.top - number.top) < 3), "")
    names = {key: _find(card, key) for key in ("Примечание", "Жильность", "Сечение", "Длина кабеля")}
    heads = [head for head in names.values() if head]
    bounds = _bounds(lines)
    from_col, to_col = (bisect_right(bounds, head.cx) for head in (source, target))
    left: list[str] = []
    right: list[str] = []
    used = 0
    for row in _rows(texts, source.bottom + 1):
        ends = {bisect_right(bounds, t.cx): t.text for t in row if t.text[0] in "=+-"}
        a, b = (_addresses(ends.get(column, ""), page) for column in (from_col, to_col))
        left += a
        right += b
        used += bool(a and b)
    return [
        Found(
            name,
            Kind.SPEC,
            page.number,
            page.label,
            brand,
            cores_text(
                _value_under(card, names["Жильность"], heads), _value_under(card, names["Сечение"], heads)
            ),
            used or None,
            tuple(left),
            tuple(right),
        )
    ], []


def _strip_name(page: Page) -> str:
    """Ряд зажимов листа: «=D00+W1-X17» — из штампа или крупной надписи сбоку."""
    for text in (*page.stamp, *(t for t in page.texts if t.vertical)):
        match = re.fullmatch(r"=[^+]+\+[^-]+-X\S*", text.text)
        if match:
            return match[0]
    return ""


def read_strip(page: Page) -> tuple[list[Found], list[Event]]:
    """Лист «Ряды зажимов»: строка кабеля → крестик → адрес клеммы. Сверху — концы «От», снизу — «К».

    Экран («SH») в использованные жилы не входит. Строки без номера («1.5mm²») — монтаж внутри шкафа.
    """
    marks = sorted((t for t in page.texts if t.text.upper().startswith("КАБЕЛЬ NO")), key=lambda t: t.top)
    types = [t for t in page.texts if t.text.upper() == "ТИП КАБЕЛЯ"]
    strip = _strip_name(page)
    if not marks or not types or not strip:
        return [], [Event("", page.label, "Лист рядов зажимов не распознан: лист не прочитан.")]
    middle = (marks[0].top + marks[-1].bottom) / 2 if len(marks) > 1 else page.height / 2
    type_x = min(t.x0 for t in types)
    horizontal = [t for t in page.texts if not t.vertical]
    vertical = [t for t in page.texts if t.vertical]
    crosses = [t for t in horizontal if t.text.upper() in {"X", "Х"} and t.x0 > type_x]
    found: list[Found] = []
    events: list[Event] = []
    function, _, rest = strip.partition("+")
    location = "+" + rest.split("-")[0]
    for text in horizontal:
        if text.x1 > type_x + 5 or not _NUMBER_RE.fullmatch(text.text):
            continue
        lower = text.top > middle
        columns = [c for c in crosses if abs(c.cy - text.cy) < _ROW]
        addresses: list[str] = []
        shields = 0
        for cross in columns:
            near = [
                t
                for t in vertical
                if abs(t.cx - cross.cx) < _COLUMN
                and marks[0].top < t.cy < marks[-1].bottom
                and (t.cy > middle) == lower
            ]
            shields += any(t.text.upper() == "SH" for t in near)
            addresses += [
                full_address(t.text, function, location)
                for t in near
                if t.text[0] in "=+-" and not _CABLE_END_RE.match(t.text) and t.text[1:2].isalpha()
            ]
        kind = next(
            (t.text for t in horizontal if abs(t.cy - text.cy) < _ROW and type_x - 12 < t.x0 < type_x + 60),
            "",
        )
        brand, cores = split_type(kind)
        number = text.text if text.text.startswith("=") else function + text.text
        if columns and not addresses and not shields:
            events.append(Event(number, page.label, "В ряду зажимов не найден адрес, куда уходит кабель."))
        found.append(
            Found(
                number,
                Kind.STRIP,
                page.number,
                page.label,
                brand,
                cores,
                (len(columns) - shields) or None,
                (strip,),
                tuple(a for a in dict.fromkeys(addresses) if a),
                strip=cabinet_key(strip),
            )
        )
    return found, events


def read_bom(page: Page, devices: Devices) -> tuple[list[Found], list[Event]]:
    """Кабели из ведомости оборудования: марка, длина из наименования, концы — по ссылке на лист схемы."""
    texts = [t for t in page.texts if not t.vertical]
    kinds, maker = _find(texts, "Тип оборудования"), _find(texts, "Завод-изготовитель")
    found: list[Found] = []
    events: list[Event] = []
    taken: set[tuple[str, ...]] = set()  # пара приборов соединена одним кабелем
    for text in texts:
        if not _BOM_CABLE_RE.fullmatch(text.text):
            continue
        row = [t for t in texts if abs(t.cy - text.cy) < 6]
        brand = next(
            (
                t.text
                for t in row
                if kinds and maker and kinds.x0 - 5 <= t.x0 < maker.x0 - 5 and not t.text.startswith("=")
            ),
            "",
        )
        near = " ".join(t.text for t in texts if abs(t.cy - text.cy) < 14 and t.x1 < text.x0)
        length = _LENGTH_RE.search(near)
        after = "".join(t.text for t in sorted(row, key=lambda t: t.x0) if t.x0 > text.x1)
        ref = _REF_RE.match(after)
        stacks = devices.at(ref[1], ref[2], ref[3], ref[4][:1]) if ref else []
        ends = next((s for s in stacks if len(s) == 2 and s not in taken), ())
        taken.add(ends)
        if not ends:
            events.append(
                Event(
                    text.text,
                    page.label,
                    "Концы кабеля не найдены по ссылке из ведомости: указан только шкаф, проверьте адреса.",
                )
            )
            ends = (page.function + page.location,) * 2
        found.append(
            Found(
                text.text,
                Kind.BOM,
                page.number,
                page.label,
                brand,
                left=(ends[0],),
                right=(ends[1],),
                length=float(length[1].replace(",", ".")) if length else None,
            )
        )
    return found, events
