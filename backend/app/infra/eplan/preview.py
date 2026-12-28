"""Макрос страниц EPLAN (.emp) картинкой SVG: листы друг под другом, упрощённо — без рамки листа и символов.

Соединения в файле не хранятся, EPLAN строит их сам; здесь они показаны прямыми между клеммами одного столбца.
"""

from collections import defaultdict
from collections.abc import Iterator
from itertools import pairwise
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

_WIDTH, _HEIGHT = 420.0, 297.0  # лист А3, мм
_BLUE, _RED = "#00007f", "#b00000"
_TERMINAL = "30"  # символ проходной клеммы
_LINE = 1.25  # высота строки в долях кегля
_STRIP = ("P20013", "P20014", "P20015")


class EmpReadError(Exception):
    """Файл не удалось прочитать как макрос страниц EPLAN."""


def _point(text: str | None) -> tuple[float, float]:
    """«97/56.5» → координаты; пусто — начало листа."""
    x, _, y = (text or "0/0").partition("/")
    return float(x or 0), float(y or 0)


def _size(element: ET.Element, default: float) -> float:
    """Кегль текста; «L» — по слою, тогда default."""
    value = _prop(element, "S54x505", "A961") or "L"
    return default if value == "L" else float(value)


def _plain(text: str) -> str:
    """Текст без кода языка: «??_??@РЕЗЕРВ;» → «РЕЗЕРВ»."""
    return text.partition("@")[2].partition(";")[0] if "@" in text else text


def _prop(element: ET.Element, block: str, name: str) -> str:
    """Свойство из блока элемента или пустая строка."""
    found = element.find(block)
    return "" if found is None else found.get(name, "")


def _device(element: ET.Element, block: str) -> str:
    """Обозначение «-X13» или «W1.3+» из блока свойств."""
    letters, number, part = (_prop(element, block, key) for key in _STRIP)
    return f"{letters}{number}{'.' if part else ''}{part}"


def _text(x: float, y: float, text: str, size: float, color: str = _BLUE, vertical: bool = False) -> str:
    """Надпись от левого нижнего угла; несколько строк — вверх от точки."""
    lines = text.strip().split("\n")
    turn = f' transform="rotate(-90 {x:g} {y:g})"' if vertical else ""
    start = y - (len(lines) - 1) * size * _LINE
    rows = "".join(
        f'<tspan x="{x:g}" y="{start + i * size * _LINE:g}">{escape(line)}</tspan>'
        for i, line in enumerate(lines)
    )
    return f'<text font-size="{size:g}" fill="{color}"{turn}>{rows}</text>'


def _line(x1: float, y1: float, x2: float, y2: float, color: str) -> str:
    """Отрезок."""
    return f'<line x1="{x1:g}" y1="{y1:g}" x2="{x2:g}" y2="{y2:g}" stroke="{color}"/>'


def _box(x: float, y: float, width: float, height: float, dash: str = "") -> str:
    """Прямоугольник от левого верхнего угла."""
    style = f' stroke-dasharray="{dash}"' if dash else ""
    size = f'width="{width:g}" height="{height:g}"'
    return f'<rect x="{x:g}" y="{y:g}" {size} fill="none" stroke="{_BLUE}"{style}/>'


def _wires(page: ET.Element) -> Iterator[str]:
    """Провода между клеммами одного столбца и шины через узлы на одной высоте."""
    columns: dict[float, list[float]] = defaultdict(list)
    buses: dict[float, list[float]] = defaultdict(list)
    for element in page:
        x, y = _point(_prop(element, "S40x1201", "A762"))
        if element.tag == "O17" and element.get("A1262") == _TERMINAL:
            columns[x].append(y)
        elif element.tag in ("O42", "O70"):
            buses[y].append(x)
    for x, heights in columns.items():
        for low, high in pairwise(sorted(heights)):
            yield _line(x, _HEIGHT - low, x, _HEIGHT - high, _RED)
    for y, places in buses.items():
        yield _line(min(places), _HEIGHT - y, max(places), _HEIGHT - y, _RED)


def _symbol(element: ET.Element) -> Iterator[str]:
    """Клемма, кабель, номер провода и жила, разрыв питания или рамка шкафа."""
    place = element.find("S40x1201")
    if place is None:
        return
    x, up = _point(place.get("A762"))
    y = _HEIGHT - up
    if element.tag == "O17" and element.get("A1262") == _TERMINAL:
        yield f'<circle cx="{x:g}" cy="{y:g}" r="0.7" fill="white" stroke="{_BLUE}"/>'
        yield _text(x + 1.3, y + 0.7, _prop(element, "P11", "P20030"), 2)
        if strip := _device(element, "P144"):
            yield _text(x - 2.5 - 1.3 * len(strip), y + 0.7, f"-{strip}", 2)
    elif element.tag == "O17" and _prop(element, "P11", "P20040"):  # кабель: марка есть только у него
        yield _line(x, y, x + _point(element.get("A191"))[0], y, _BLUE)
        label = f"{_prop(element, 'P150', 'P20014')} {_prop(element, 'P11', 'P20100_1')}"
        yield _text(x + 1, y - 0.8, label, 2)
    elif element.tag == "O59" and up < _HEIGHT * 2 / 3:  # выше — скрытые номера у модуля
        yield _text(x - 0.9, y - 1, _prop(element, "P11", "P31011"), 2, _RED, vertical=True)
        if element.get("R1031"):  # жила кабеля
            yield _text(x + 0.7, y + 2.5, _prop(element, "P11", "P31004"), 2)
    elif element.tag == "O70":
        yield _text(x - 4, y - 1, _device(element, "P150"), 2.5)
    elif element.tag == "O88":
        width, height = _point(element.get("A1632"))[0], -_point(element.get("A1631"))[1]
        name = _plain(_prop(element, "P11", "P20011"))
        yield _box(x, y, width, height, "4 1 1 1")
        yield _text(x + 1, y + height - 1.5, name, 2)
        code = f"={_prop(element, 'P150', 'P1100')}+{_prop(element, 'P150', 'P1200')}"
        yield _text(x + 1, y + height - 4.5 - 2.5 * name.count("\n"), code, 2.5)


def _sheet(page: ET.Element) -> Iterator[str]:
    """Содержимое одного листа."""
    yield _box(0.5, 0.5, _WIDTH - 1, _HEIGHT - 1)
    code = f"={_prop(page, 'P49', 'P1100')}+{_prop(page, 'P49', 'P1200')}/{_prop(page, 'P49', 'P11012')}"
    yield _text(150, 15, f"{code}  {_plain(_prop(page, 'P11', 'P11011'))}", 5)
    for line in page.iter("O31"):
        if line.get("A531") and line.get("A532"):
            (x1, y1), (x2, y2) = _point(line.get("A531")), _point(line.get("A532"))
            if max(x1, x2) < _WIDTH and min(x1, x2) > 0 and min(y1, y2) > _HEIGHT * 2 / 3:
                yield _line(x1, _HEIGHT - y1, x2, _HEIGHT - y2, _BLUE)
    yield from _wires(page)
    for text in page.findall("O30"):
        x, y = _point(text.get("A501"))
        style = text.find("S54x505")
        vertical = style is not None and style.get("A962", "").startswith("1.57")
        yield _text(x, _HEIGHT - y, _plain(text.get("A511", "")), _size(text, 2), vertical=vertical)
    for element in page:
        yield from _symbol(element)


def emp_to_svg(path: Path) -> str:
    """Все листы макроса; не читается или листов нет — EmpReadError."""
    try:
        pages = list(ET.parse(path).getroot().iter("O4"))
        if not pages:
            raise EmpReadError("В файле нет листов.")
        sheets = [
            f'<g transform="translate(0 {index * _HEIGHT:g})">{"".join(_sheet(page))}</g>'
            for index, page in enumerate(pages)
        ]
    except (OSError, ET.ParseError, ValueError) as exc:
        raise EmpReadError(str(exc)) from exc
    height = _HEIGHT * len(pages)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{_WIDTH:g}mm" height="{height:g}mm" '
        f'viewBox="0 0 {_WIDTH:g} {height:g}" font-family="Arial, sans-serif" stroke-width="0.25">'
        f'<rect width="100%" height="100%" fill="white"/>{"".join(sheets)}</svg>'
    )
