"""Листы А3 спецификации по образцу Specificator 005: таблица — своя, рамка и штампы — из «Оформления А3».

Длинный текст делится на строки таблицы: первый лист — 26 строк, следующие — 32. Штамп «Оформления А3»
накладывается на сетку, где строк вдвое больше, а границы столбцов — его и таблицы вместе.
"""

from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal
from itertools import pairwise, zip_longest

from app.core.print_grid import (
    GridCell,
    GridFormat,
    GridImage,
    GridSheet,
    Line,
    Measure,
    text_area,
    wrap_text,
)
from app.domain.tools.estimate.smeta_sheets.listing import (
    COLUMNS,
    NAME,
    Entry,
    Position,
    Section,
    Value,
)
from app.domain.tools.kj.a3_format import pages as a3

FIRST_PAGE_LINES = 26
NEXT_PAGE_LINES = 32
_HEADER_ROWS = 14  # строк сетки
_LINE_ROWS = 3
_FACTOR = 2  # строк этой сетки на строку сетки «Оформления А3»
_SIZE = 14
_LINE: Line = "thin"
_PT_PER_PX = 0.75
_WRAP_RESERVE = 0.98  # запас ширины: строка — отдельная ячейка, лишний знак в ней обрезался бы

_A3_EDGES = [sum(a3.GRID.columns[:i]) for i in range(len(a3.GRID.columns) + 1)]
# Границы граф таблицы, пиксели от левого края листа
_TABLE_EDGES = (51, 123, 587, 787, 923, 1095, 1163, 1230, 1304, _A3_EDGES[-1])
# Границы A3, которые заняты только под таблицей КЖ, здесь не нужны
_EDGES = sorted({*_TABLE_EDGES, *_A3_EDGES[:4], *(edge for edge in _A3_EDGES if edge >= 787)})
GRID = GridFormat(
    columns=tuple(right - left for left, right in pairwise(_EDGES)),
    rows=a3.GRID.rows * _FACTOR,
    row_height=6.75,  # ровно 9 пикселей: Excel округляет высоту строк до пикселя, и росписи сместились бы
)
_SPANS = [(_EDGES.index(left), _EDGES.index(right) - 1) for left, right in pairwise(_TABLE_EDGES)]
_HEADER = (
    "Позиция",
    "Наименование и техническая характеристика",
    "Тип, марка, обозначение документа, опросного листа",
    "Код обору-\nдования, изделия, материала",
    "Завод-изготовитель",
    "Еди-\nница\nизмере-\nния",
    "Коли-\nчество",
    "Масса единицы, кг",
    "Примечание",
)

type TableLine = Section | tuple[Value, ...] | None


def split_lines(
    position: Position, widths: Sequence[float], measure: Measure, size: float = _SIZE
) -> list[TableLine]:
    """Строки таблицы для позиции: тексты всех граф переносятся по ширине widths, числа — в первой строке."""
    columns: list[list[Value]] = []
    for value, width in zip(position.values, widths, strict=True):
        columns.append([*wrap_text(value, width, size, measure)] if isinstance(value, str) else [value])
    return list(zip_longest(*columns))


def paginate(
    entries: Sequence[Entry],
    widths: Sequence[float],
    measure: Measure,
    lines_on: tuple[int, int] = (FIRST_PAGE_LINES, NEXT_PAGE_LINES),
    size: float = _SIZE,
    spaced: bool = True,
) -> list[list[TableLine]]:
    """Делит спецификацию по листам.

    Позиция не разрывается между листами (кроме той, что длиннее листа), заголовок раздела — вместе со своей
    первой позицией. Вокруг заголовка — пустые строки, как в образце; вверху листа (кроме первого) — без неё;
    spaced=False — пустых строк нет нигде. lines_on — строк на первом листе и на следующих.
    """
    pages: list[list[TableLine]] = [[]]
    waiting: list[Section] = []

    def capacity() -> int:
        return lines_on[0] if len(pages) == 1 else lines_on[1]

    def headings() -> list[TableLine]:
        if not spaced:
            return list(waiting)
        lines: list[TableLine] = []
        for section in waiting:
            lines += [None, section]
        if lines:
            lines.append(None)
        return lines[1:] if lines and len(pages) > 1 and not pages[-1] else lines

    def put(body: list[TableLine]) -> None:
        if pages[-1] and len(pages[-1]) + len(headings()) + len(body) > capacity():
            pages.append([])
        rest = [*headings(), *body]
        while rest:  # позиция длиннее листа переходит на следующий
            if len(pages[-1]) == capacity():
                pages.append([])
            free = capacity() - len(pages[-1])
            pages[-1] += rest[:free]
            rest = rest[free:]
        waiting.clear()

    for entry in entries:
        if isinstance(entry, Section):
            waiting.append(entry)
        else:
            put(split_lines(entry, widths, measure, size))
    if waiting:  # раздел без позиций
        put([])
    return pages


def text_widths() -> list[float]:
    """Ширина текста в графах таблицы, пт."""
    pixels = (right - left for left, right in pairwise(_TABLE_EDGES))
    return [text_area(width * _PT_PER_PX * _WRAP_RESERVE, styled=True) for width in pixels]


def _boxed(row: int, col: int, last_row: int, last_col: int, text: Value) -> GridCell:
    """Ячейка таблицы в рамке."""
    return GridCell(
        row, col, last_row, last_col, text, _SIZE, left=_LINE, right=_LINE, top=_LINE, bottom=_LINE
    )  # fmt: skip


def _header() -> list[GridCell]:
    """Шапка таблицы."""
    return [
        replace(_boxed(0, col, _HEADER_ROWS - 1, last, text), size=12, wrap=True)
        for (col, last), text in zip(_SPANS, _HEADER, strict=True)
    ]


def decimals(value: Value) -> int:
    """Знаков после запятой у числа: 6,9 → 1, 100 → 0; не больше трёх."""
    if value is None or isinstance(value, str):
        return 0
    exponent = Decimal(str(round(value, 3))).normalize().as_tuple().exponent
    return max(0, -exponent) if isinstance(exponent, int) else 0


def _table_line(index: int, line: TableLine) -> list[GridCell]:
    """Строка таблицы index (с 0) листа; None — пустая разлинованная."""
    top = _HEADER_ROWS + index * _LINE_ROWS
    bottom = top + _LINE_ROWS - 1
    if isinstance(line, Section):
        return [replace(_boxed(top, _SPANS[0][0], bottom, _SPANS[-1][1], line.title), italic=True)]
    values = line or (None,) * len(COLUMNS)
    return [
        replace(
            _boxed(top, col, bottom, last, None if value == "" else value),
            italic=True,
            align="left" if column == NAME else "center",
            decimals=decimals(value),
        )
        for column, ((col, last), value) in enumerate(zip(_SPANS, values, strict=True))
    ]


def _on_grid(cell: GridCell) -> GridCell:
    """Ячейка штампа «Оформления А3» на этой сетке."""
    return replace(
        cell,
        row=cell.row * _FACTOR,
        last_row=(cell.last_row + 1) * _FACTOR - 1,
        col=_EDGES.index(_A3_EDGES[cell.col]),
        last_col=_EDGES.index(_A3_EDGES[cell.last_col + 1]) - 1,
    )


def _image_on_grid(image: GridImage) -> GridImage:
    """Роспись на этой сетке: высота строк немного другая."""
    scale = GRID.row_height * _FACTOR / a3.GRID.row_height
    return replace(image, y=image.y * scale, height=image.height * scale)


def build(entries: Sequence[Entry], stamp: a3.Stamp, measure: Measure) -> list[GridSheet]:
    """Все листы: на первом — большой штамп с числом листов, на остальных — малый с номером листа.

    measure — ширина текста шрифтом чертежа: по ней делятся строки и уменьшается то, что не помещается.
    """
    pages = paginate(entries, text_widths(), measure)
    sheets: list[GridSheet] = []
    for number, lines in enumerate(pages, start=1):
        capacity = FIRST_PAGE_LINES if number == 1 else NEXT_PAGE_LINES
        cells = _header()
        for index, line in enumerate([*lines, *[None] * (capacity - len(lines))]):
            cells += _table_line(index, line)
        table_end = (_HEADER_ROWS + capacity * _LINE_ROWS) // _FACTOR
        cells += [_on_grid(cell) for cell in a3.stamp_cells(stamp, number, len(pages), table_end)]
        images = [_image_on_grid(image) for image in a3.signatures(stamp)] if number == 1 else []
        sheets.append(GridSheet(f"Лист {number}", [a3.fitted(cell, measure, GRID) for cell in cells], images))
    return sheets
