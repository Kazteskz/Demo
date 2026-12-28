"""Листы дискретных входов макросом страниц EPLAN (.emp) по раскладке «Мастера сигналов».

Файл .emp — XML. Листы собираются из листов-образцов того же проекта: модуль, клеммы -X300 и шина питания
остаются, полевая часть (подписи, провода, клеммы, отводы питания, рамки) ставится заново копиями элементов.
Кабель рисуется линией поперёк проводов, жилы записаны у номеров проводов. Соединения EPLAN
строит сам по положению символов.
"""

import copy
import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from itertools import count, groupby
from xml.etree import ElementTree as ET

from app.core.issues import Issue, Severity
from app.domain.tools.signals.signal_master.cables import BRAND, Cable
from app.domain.tools.signals.signal_master.plan import SLOTS, Slot, SlotType, parse_page

POWER_WIRE = "W1.3+"
RESERVE_TEXT = "РЕЗЕРВ"
UNKNOWN_PIN = "?"  # так инженер обозначает неизвестную клемму

# Виды элементов в .emp
_PAGE, _TEXT, _NODE, _DEVICE, _WIRE, _FRAME, _BREAK = "O4", "O30", "O42", "O17", "O59", "O88", "O70"
_TERMINAL = "30"  # A1262 — номер символа: проходная клемма
_CABLE = "4"  # символ линии кабеля
_CROSSING, _BRANCH = "382", "64"  # сигнальный провод пересекает шину; отвод от шины вниз

# Высоты листа-образца, мм
_MODULE_Y = 200.0  # выше — модуль и клеммы -X300
_X300_Y, _BUS_Y, _TAP_Y, _WIRE_Y, _FRAME_Y, _FIELD_Y = 230.0, 86.0, 82.0, 70.5, 69.5, 56.5
_TEXT_Y, _TEXT_DX = 93.0, 3.5
_STRIP_Y = 20.0  # ниже — определения рядов зажимов
# Рамка шкафа: от левого края листа или на _FRAME_LEFT левее первого входа шкафа
_SHEET_LEFT, _FRAME_LEFT, _FRAME_RIGHT, _FRAME_LAST = 40.0, 23.0, 7.0, 40.0
_TAP_FIRST, _TAP_NEXT = 16.0, 14.0  # отвод питания левее входа: у первого места листа и у остальных
_NAME_CHAR = 1.6  # ширина знака в названии шкафа
# Подпись рамки: смещение от её левого верхнего угла, а не от середины, — от ширины рамки не зависит
_LABEL_X, _LABEL_Y, _LABEL_CORNER = 0.83, -35.0, "0"
_NAME_LINE = 3.3  # высота строки названия: лишние строки EPLAN пишет ниже закреплённой точки
_LABEL_PROPERTY = "20024"  # с этого свойства начинается столбик подписей рамки снизу вверх
_SLOT_STEP = 32.0
_STRIP_RE = re.compile(r"([A-Za-z]+)(\d+)?(?:\.(\d+))?")
_MODULE_RE = re.compile(r"-?([A-Z]+)(\d+)\.(\d+)")


class SampleError(ValueError):
    """Файл-образец не подходит; текст — для пользователя."""


def _xy(element: ET.Element) -> tuple[float, float] | None:
    """Точка вставки символа или текста; у линий её нет."""
    place = element.find("S40x1201")
    text = place.get("A762") if place is not None else element.get("A501")
    if not text:
        return None
    x, y = text.split("/")
    return float(x), float(y)


def _near(value: float, expected: float, tolerance: float = 3.0) -> bool:
    """Элемент стоит на нужной высоте."""
    return abs(value - expected) <= tolerance


def _number(value: float) -> str:
    """Координата, как её пишет EPLAN: «97», «310.5»."""
    return f"{value:g}"


def _phrase(text: str) -> str:
    """Многоязычная строка EPLAN; «;» отделяет в ней языки, поэтому внутри текста заменяется запятой."""
    return f"??_??@{text.replace(';', ',')};"


@dataclass(frozen=True)
class _Template:
    """Лист-образец: координаты x восьми входов, номер байта и есть ли на листе ввод питания."""

    page: ET.Element
    columns: tuple[float, ...]
    byte: int
    feed: bool


@dataclass(frozen=True)
class _Parts:
    """Элементы образца, которые копируются на места листа."""

    text: ET.Element
    crossing: ET.Element
    branch: ET.Element
    terminal: ET.Element
    tap: ET.Element
    wire: ET.Element
    cable: ET.Element
    frame: ET.Element


@dataclass(frozen=True)
class Sample:
    """Прочитанный файл-образец."""

    root: ET.Element
    templates: tuple[_Template, ...]
    parts: _Parts


def _read_template(page: ET.Element) -> _Template | None:
    """Лист с восемью клеммами -X300 в ряд; другой лист — None."""
    columns: list[float] = []
    for device in page.findall(_DEVICE):
        place = _xy(device)
        if place and _near(place[1], _X300_Y) and device.get("A1262") == _TERMINAL:
            columns.append(place[0])
    texts = [t.get("A511", "") for t in page.findall(_TEXT)]
    byte = 2 if any("IN D10" in t for t in texts) else 1
    feed = any(_xy(b) and not _near((_xy(b) or (0, 0))[1], _BUS_Y) for b in page.findall(_BREAK) if _own(b))
    return _Template(page, tuple(sorted(columns)), byte, feed) if len(columns) == SLOTS else None


def _own(element: ET.Element) -> bool:
    """Разрыв шины питания шкафа СМиУ, а не полевого шкафа: стоит не ниже шины."""
    place = _xy(element)
    return place is not None and place[1] > _BUS_Y - 3


def _find(
    pages: Iterable[ET.Element], tag: str, y: float, symbol: str = "", named: bool = False
) -> ET.Element:
    """Первый элемент вида tag на высоте y; named — с собственным обозначением (P144). Нет — SampleError."""
    for page in pages:
        for element in page.findall(tag):
            place = _xy(element)
            if place is None or not _near(place[1], y) or (symbol and element.get("A1262") != symbol):
                continue
            if named and element.find("P144") is None:
                continue
            return element
    raise SampleError(
        "В образце листов EPLAN не хватает элементов: нужны листы дискретных входов модуля DI-8113, на "
        "которых есть сигналы, клеммы, отвод питания W1.3+, кабель и рамка полевого шкафа."
    )


def _find_frame(pages: Sequence[ET.Element]) -> ET.Element:
    """Рамка шкафа с подписями снизу вверх: у рамок другого вида подпись не встанет на место."""
    for page in pages:
        for frame in page.findall(_FRAME):
            anchors = [s.get("A771") for s in frame.findall("S53x5") if s.get("A501")]
            if anchors == [_LABEL_PROPERTY] and frame.find("P144") is not None:
                return frame
    return _find(pages, _FRAME, _FRAME_Y, named=True)


def read_sample(content: bytes) -> Sample:
    """Разбирает .emp с листами дискретных входов; не макрос страниц или нет нужных листов — SampleError."""
    try:
        root = ET.fromstring(content)
    except ET.ParseError as exc:
        raise SampleError(
            "Файл не читается как макрос EPLAN. Сохраните листы заново как макрос страниц."
        ) from exc
    if root.tag != "EplanPxfRoot" or root.get("Type") != "PageMacro":
        raise SampleError("Это не макрос страниц EPLAN (.emp). Создайте его из листов дискретных входов.")
    templates = [t for page in root.iter(_PAGE) if (t := _read_template(page))]
    if not templates:
        raise SampleError("В макросе нет листов дискретных входов с восемью клеммами -X300 в ряд.")
    pages = [t.page for t in templates]
    parts = _Parts(
        text=_find(pages, _TEXT, _TEXT_Y),
        crossing=_find(pages, _NODE, _BUS_Y, _CROSSING),
        branch=_find(pages, _NODE, _BUS_Y, _BRANCH),
        terminal=_find(pages, _DEVICE, _FIELD_Y, _TERMINAL, named=True),
        tap=_find(pages, _DEVICE, _TAP_Y, _TERMINAL, named=True),
        wire=_find(pages, _WIRE, _WIRE_Y),
        cable=_find(pages, _DEVICE, _WIRE_Y, _CABLE, named=True),
        frame=_find_frame(pages),
    )
    return Sample(root, tuple(templates), parts)


def _placed(element: ET.Element, x: float, y: float) -> ET.Element:
    """Копия элемента образца в новой точке."""
    result = copy.deepcopy(element)
    place = result.find("S40x1201")
    if place is None:
        result.set("A501", f"{_number(x)}/{_number(y)}")
    else:
        place.set("A762", f"{_number(x)}/{_number(y)}")
    return result


def _child(element: ET.Element, tag: str) -> ET.Element:
    """Блок свойств элемента: у выбранных образцов он есть всегда."""
    child = element.find(tag)
    assert child is not None
    return child


def _location(code: str) -> dict[str, str]:
    """«=W00+N1» → установка и место в свойствах EPLAN; пустой код — без них."""
    plant, _, place = code.lstrip("=").partition("+")
    return {key: value for key, value in (("P1100", plant), ("P1200", place)) if value}


def _strip(name: str) -> dict[str, str]:
    """«-X41» → буквы и номер ряда; необычное имя («1AB») — целиком в буквенной части."""
    name = name.lstrip("-")
    if (match := _STRIP_RE.fullmatch(name)) is None:
        return {"P20013": name} if name else {}
    keys = ("P20013", "P20014", "P20015")
    return {key: value for key, value in zip(keys, match.groups(), strict=True) if value}


def _terminal(
    proto: ET.Element, x: float, y: float, cabinet: str, strip: str, pin: str, named: bool
) -> ET.Element:
    """Клемма; named — первая в своём ряду: только у неё подписан ряд."""
    result = _placed(proto, x, y)
    _child(result, "P11").set("P20030", pin or UNKNOWN_PIN)
    own, full = _child(result, "P144"), _child(result, "P150")
    own.attrib.clear()
    own.attrib.update(_strip(strip))
    full.attrib.clear()
    full.attrib.update(_location(cabinet) | _strip(strip))
    if not named or not strip:
        result.remove(own)
        result.set("A145", "")  # шаблон имени: без ряда от него остался бы лишний «-» перед номером
    return result


def _cable(proto: ET.Element, left: float, right: float, cable: Cable) -> ET.Element:
    """Линия кабеля поперёк его проводов. Длина не указывается: в раскладке её нет."""
    result = _placed(proto, left, _WIRE_Y)
    size = f"{_number(right - left)}/0"
    result.set("A191", size)
    _child(result, "S31x5").set("A532", size)
    data = _child(result, "P11")
    data.attrib.update(
        {"P20040": BRAND, "P20042": str(cable.cores), "P20043": cable.section, "P20100_1": cable.type}
    )
    for length in ("P20046", "P31010_1", "P31012_1"):
        data.attrib.pop(length, None)
    for tag in ("P144", "P150"):
        _child(result, tag).attrib.clear()
        _child(result, tag).set("P20014", f"({cable.number})")
    return result


def _wire(
    proto: ET.Element, x: float, number: str, cable: Cable | None, core: int | None, line: ET.Element | None
) -> ET.Element:
    """Номер провода и его жила в кабеле; line — линия этого кабеля на листе. Без кабеля — просто провод."""
    result = _placed(proto, x, _WIRE_Y)
    result.attrib.pop("R1031", None)
    result.set("A1383", "1")  # обычное соединение, а не жила кабеля
    _child(result, "P11").attrib.pop("P31004", None)
    if number:
        _child(result, "P11").set("P31011", number)
    else:  # номер неизвестен: свойства нет вовсе, как на листах из EPLAN
        _child(result, "P11").attrib.pop("P31011", None)
    if (owner := result.find("P150")) is not None:
        result.remove(owner)
    if cable and core and line is not None:
        result.attrib.update({"R1031": line.attrib["A1"], "A1383": "4"})
        _child(result, "P11").set("P31004", str(core))
        result.insert(
            list(result).index(_child(result, "P11")) + 1, ET.Element("P150", P20014=f"({cable.number})")
        )
    return result


def _frame(proto: ET.Element, left: float, right: float, code: str, name: str) -> ET.Element:
    """Рамка шкафа с кодом и названием; название переносится по ширине рамки, подпись поднимается на
    высоту лишних строк, чтобы не лечь на нижнюю линию."""
    result = _placed(proto, left, _FRAME_Y)
    size = f"{_number(right - left)}/0"
    result.set("A1632", size)
    _child(result, "S89x5").set("A1652", size)
    lines = _wrap(name, int((right - left) / _NAME_CHAR))
    _child(result, "P11").set("P20011", _phrase("\n".join(lines)))
    for tag in ("P144", "P150"):
        _child(result, tag).attrib.clear()
        _child(result, tag).attrib.update(_location(code))
    corner = f"{_number(_LABEL_X)}/{_number(_LABEL_Y + _NAME_LINE * (len(lines) - 1))}"
    for label in result.findall("S53x5"):
        if label.get("A501"):  # нижняя подпись, остальные стоят над ней
            label.attrib.update({"A501": corner, "A954": _LABEL_CORNER})
    return result


def _wrap(text: str, width: int) -> list[str]:
    """Строки по словам не длиннее width; длинное слово не режется."""
    lines = [""]
    for word in text.split():
        joined = f"{lines[-1]} {word}".strip()
        if lines[-1] and len(joined) > width:
            lines.append(word)
        else:
            lines[-1] = joined
    return lines


def _cable_lines(
    proto: ET.Element, columns: Sequence[float], slots: Sequence[Slot], numbers: Iterator[int]
) -> dict[int, ET.Element]:
    """Линия кабеля для каждого места листа: одна на непрерывный ряд входов одного кабеля."""
    lines: dict[int, ET.Element] = {}
    for cable, group in groupby(range(len(slots)), lambda i: slots[i].cable):
        places = list(group)
        if cable is None:
            continue
        left, right = _span(columns, places)
        line = _cable(proto, left + 0.5, right, cable)
        _renumber(line, numbers)
        lines.update(dict.fromkeys(places, line))
    return lines


def _span(columns: Sequence[float], places: Sequence[int]) -> tuple[float, float]:
    """Левый и правый край рамки над местами шкафа."""
    left = columns[places[0]] - _FRAME_LEFT if places[0] else _SHEET_LEFT
    return left, columns[places[-1]] + (_FRAME_LAST if places[-1] == SLOTS - 1 else _FRAME_RIGHT)


def _field(
    parts: _Parts, columns: Sequence[float], slots: Sequence[Slot], lines: Mapping[int, ET.Element]
) -> Iterator[ET.Element]:
    """Полевая часть листа: подписи, провода, клеммы, отводы питания и рамки."""
    strip: tuple[str, str] | None = None
    tapped = False
    for position, (x, slot) in enumerate(zip(columns, slots, strict=True)):
        signal = slot.signal
        text = _placed(parts.text, x + _TEXT_DX, _TEXT_Y)
        text.set("A511", _phrase(signal.text if signal else RESERVE_TEXT))
        yield text
        if signal is None:
            strip = None
            continue
        code = slot.cabinet.code if slot.cabinet else ""
        if slot.type is SlotType.NEW_CABINET:
            tap = x - (_TAP_NEXT if position else _TAP_FIRST)
            yield _placed(parts.branch, tap, _BUS_Y)
            own = _terminal(
                parts.tap, tap, _TAP_Y, parse_page(slot.page)[0], "-X1", str(slot.power_terminal), not tapped
            )
            _child(own, "P11").set("P20808", str(slot.power_terminal))
            yield own
            yield _wire(parts.wire, tap, POWER_WIRE, slot.cable, slot.power_core, lines.get(position))
            yield _terminal(parts.terminal, tap, _FIELD_Y, code, *slot.field_power, named=True)
            strip, tapped = (code, slot.field_power[0]), True
        yield _placed(parts.crossing, x, _BUS_Y)
        yield _wire(parts.wire, x, signal.wire, slot.cable, slot.core, lines.get(position))
        yield _terminal(
            parts.terminal, x, _FIELD_Y, code, signal.strip, signal.pin, strip != (code, signal.strip)
        )
        strip = (code, signal.strip)
    yield from _frames(parts.frame, columns, slots)


def _frames(proto: ET.Element, columns: Sequence[float], slots: Sequence[Slot]) -> Iterator[ET.Element]:
    """Рамка на каждый непрерывный ряд входов одного шкафа."""
    for code, group in groupby(range(len(slots)), lambda i: c.code if (c := slots[i].cabinet) else ""):
        places = list(group)
        cabinet = slots[places[0]].cabinet
        if not code or cabinet is None:
            continue
        left, right = _span(columns, places)
        yield _frame(proto, left, right, code, cabinet.name)


def _kept(element: ET.Element, columns: Sequence[float]) -> bool:
    """Остаётся ли элемент образца на новом листе: всё, кроме полевой части."""
    place = _xy(element)
    if place is None or element.tag not in (_TEXT, _NODE, _DEVICE, _WIRE, _FRAME, _BREAK):
        return True
    x, y = place
    if element.tag == _FRAME:
        return False
    if element.tag == _DEVICE:
        return y > _MODULE_Y or y < _STRIP_Y
    if element.tag == _NODE:  # концы шины и ввод питания — вне мест сигналов
        first, last = columns[0] - _TAP_FIRST - 1, columns[-1] + _SLOT_STEP / 2 + 15
        return y > _BUS_Y + 3 or (_near(y, _BUS_Y) and not first <= x <= last)
    return y > _BUS_Y + 15 if element.tag != _BREAK else _own(element)


def _set_module(page: ET.Element, module: str) -> None:
    """Обозначение модуля на листе и в его названии."""
    match = _MODULE_RE.fullmatch(module)
    assert match is not None
    olds: set[str] = set()
    for block in page.iter():
        if block.tag in ("P144", "P150") and block.get("P20013") == "A" and "P20015" in block.attrib:
            olds.add(f"-A{block.get('P20014')}.{block.get('P20015')}")
            block.attrib.update(zip(("P20013", "P20014", "P20015"), match.groups(), strict=True))
    title = _child(page, "P11")
    for old in olds:
        title.set("P11011", re.sub(rf"{re.escape(old)}(?!\d)", module, title.get("P11011", "")))


def _renumber(page: ET.Element, numbers: Iterator[int]) -> None:
    """Новые номера всех элементов листа и ссылок на них: один образец идёт на несколько листов."""
    fresh = {
        e.attrib["A1"]: ""
        for e in page.iter()
        if re.fullmatch(r"\d+/\d+", e.get("A1", "")) and e.tag[0] == "O"
    }
    for old in fresh:
        fresh[old] = f"{old.split('/')[0]}/{next(numbers)}"
    for element in page.iter():
        for key in ("A1", "R7", "R1031", "A502"):
            head = "/".join(element.get(key, "").split("/")[:2])
            if head in fresh:
                element.set(key, fresh[head] + element.attrib[key][len(head) :])


def _build_page(
    sample: Sample, template: _Template, slots: Sequence[Slot], numbers: Iterator[int]
) -> ET.Element:
    """Один лист: 8 мест раскладки на листе-образце."""
    page = copy.deepcopy(template.page)
    for element in list(page):
        if not _kept(element, template.columns):
            page.remove(element)
    cabinet, number = parse_page(slots[0].page)
    page.set("A1101", str(number))
    _child(page, "P49").attrib.update(_location(cabinet) | {"P11012": str(number)})
    _set_module(page, slots[0].module)
    terminals = dict(zip(template.columns, (s.terminal for s in slots), strict=True))
    for device in page.findall(_DEVICE):
        place = _xy(device)
        if place and _near(place[1], _X300_Y) and device.get("A1262") == _TERMINAL:
            _child(device, "P11").set("P20030", terminals[place[0]])
    for wire in page.findall(_WIRE):  # скрытый номер провода от модуля до -X300: «<вход>/<лист>»
        if (place := _xy(wire)) and place[0] in template.columns:
            _child(wire, "P11").set("P31011", f"{template.columns.index(place[0]) + 1}/{number}")
    lines = _cable_lines(sample.parts.cable, template.columns, slots, numbers)
    page.extend({id(line): line for line in lines.values()}.values())
    for element in _field(sample.parts, template.columns, slots, lines):
        # У копий одного образца номера совпадают: сразу даём каждой свой
        _renumber(element, numbers)
        page.append(element)
    _renumber(page, numbers)
    return page


def _choose(templates: Sequence[_Template], byte: int, first: bool) -> _Template:
    """Образец с тем же байтом; ввод питания — только на первом листе. Нет байта — SampleError."""
    same = [t for t in templates if t.byte == byte]
    if not same:
        raise SampleError(
            f"В образце листов EPLAN нет листа байта {byte} модуля DI-8113: добавьте его в макрос."
        )
    return next((t for t in same if t.feed == first), same[0])


def _add_structure(root: ET.Element, codes: Iterable[str], numbers: Iterator[int]) -> None:
    """Установки и места новых шкафов в списке структуры: без них EPLAN не знает код."""
    parent = next((e for e in root.iter() if e.find("O6") is not None), None)
    if parent is None:
        return
    known = {(e.get("A81"), e.get("A82")) for e in parent.findall("O6")}
    for code in codes:
        for key, value in _location(code).items():
            kind = key[1:]
            if (kind, value) in known:
                continue
            known.add((kind, value))
            proto = next(e for e in parent.findall("O6") if e.get("A81") == kind)
            entry = copy.deepcopy(proto)
            for child in list(entry):
                entry.remove(child)
            number = next(numbers)
            entry.attrib.update({"A1": f"6/{number}", "A82": value, "A83": str(number)})
            parent.insert(list(parent).index(parent.findall("O6")[-1]) + 1, entry)


def _issues(sample: Sample, slots: Sequence[Slot]) -> list[Issue]:
    """О чём предупредить: занятые номера кабелей, приборы, нарисованные клеммой, и заменённые знаки."""
    known = {e.get("P20014", "").strip("()") for e in sample.root.iter("P150")}
    message = (
        "Кабель с таким номером уже есть на листах образца. Если эти листы остаются в проекте, укажите в "
        "форме другой первый номер кабеля."
    )
    result = [
        Issue(severity=Severity.WARNING, code="signal_master.emp_cable", message=message, value=number)
        for number in dict.fromkeys(s.cable.number for s in slots if s.cable)
        if number in known
    ]
    for slot in slots:
        if (signal := slot.signal) is None:
            continue
        if signal.strip and not signal.strip.lstrip("-").upper().startswith("X"):
            message = (
                "Ряд зажимов назван не «-X…»: возможно, это прибор. В листах EPLAN он нарисован клеммой; "
                "если это реле, замените символ вручную."
            )
            value = f"{slot.page}: {signal.strip}:{signal.pin}"
            result.append(
                Issue(
                    severity=Severity.WARNING, code="signal_master.emp_device", message=message, value=value
                )
            )
        if ";" in signal.text:
            message = "В названии сигнала точка с запятой: в листах EPLAN она заменена запятой."
            result.append(
                Issue(
                    severity=Severity.WARNING,
                    code="signal_master.emp_text",
                    message=message,
                    value=signal.text,
                )
            )
    return result


def build_macro(sample: Sample, slots: Sequence[Slot], name: str) -> tuple[bytes, list[Issue]]:
    """Макрос страниц со всеми листами раскладки (по 8 мест) и предупреждения; образец не меняется."""
    root = copy.deepcopy(sample.root)
    used = [int(m[1]) for e in root.iter() if (m := re.fullmatch(r"\d+/(\d+)", e.get("A1", "")))]
    numbers = count(max(used) + 1)
    parent = next(e for e in root.iter() if e.find(_PAGE) is not None)
    for page in parent.findall(_PAGE):
        parent.remove(page)
    sheets = [slots[i : i + SLOTS] for i in range(0, len(slots), SLOTS)]
    for index, sheet in enumerate(sheets):
        parent.append(
            _build_page(sample, _choose(sample.templates, sheet[0].byte, index == 0), sheet, numbers)
        )
    _add_structure(root, dict.fromkeys(s.cabinet.code for s in slots if s.cabinet), numbers)
    root.attrib.update(
        {"Name": name, "NumMainObjects": str(len(sheets)), "NumProjectSteps": str(len(sheets))}
    )
    root.set("SourceProject", "")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True), _issues(sample, slots)
