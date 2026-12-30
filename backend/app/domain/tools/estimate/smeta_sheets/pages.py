"""Листы А3 спецификации по образцу Specificator 005: таблица — своя, рамка и штампы — из «Оформления А3».

Тот же лист у «Оформления ВР и ВДР»: графы таблицы — в TableLayout. Длинный текст делится на строки таблицы:
первый лист спецификации — 26 строк, следующие — 32. Штамп «Оформления А3»
накладывается на сетку, где строк вдвое больше, а границы столбцов — его и таблицы вместе.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from functools import cached_property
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
    NAME,
    Entry,
    Position,
    Section,
    Value,
)
from app.domain.tools.kj.a3_format import pages as a3

FIRST_PAGE_LINES = 26
NEXT_PAGE_LINES = 32
_LINE_ROWS = 3
_FACTOR = 2  # строк этой сетки на строку сетки «Оформления А3»
_SIZE = 14
_LINE: Line = "thin"
_PT_PER_PX = 0.75
_WRAP_RESERVE = 0.98  # запас ширины: строка — отдельная ячейка, лишний знак в ней обрезался бы

_STAMP_LEFT = 787  # левый край штампа
SHEET_RIGHT = sum(a3.GRID.columns)
_A3_EDGES = [sum(a3.GRID.columns[:i]) for i in range(len(a3.GRID.columns) + 1)]


@dataclass(frozen=True)
class TableLayout:
    """Графы таблицы: границы (пиксели от левого края листа, последняя — правый край), шапка и её высота в
    строках сетки, графа с текстом слева, строк на первом листе и на следующих, курсив, пустые строки у
    заголовков разделов."""

    edges: tuple[int, ...]
    header: tuple[str, ...]
    header_rows: int
    text_column: int
    lines_on: tuple[int, int]
    italic: bool = True
    spaced: bool = True

    @cached_property
    def lines(self) -> list[int]:
        """Все вертикали сетки: таблицы и штампа; границы, которые нужны только таблице КЖ, пропущены."""
        return sorted({*self.edges, *_A3_EDGES[:4], *(edge for edge in _A3_EDGES if edge >= _STAMP_LEFT)})

    @cached_property
    def grid(self) -> GridFormat:
        """Сетка листа. Строка — ровно 9 пикселей: Excel округляет высоту, и росписи сместились бы."""
        columns = tuple(right - left for left, right in pairwise(self.lines))
        return GridFormat(columns, rows=a3.GRID.rows * _FACTOR, row_height=6.75)

    @cached_property
    def spans(self) -> list[tuple[int, int]]:
        """Первый и последний столбец сетки каждой графы."""
        return [(self.lines.index(a), self.lines.index(b) - 1) for a, b in pairwise(self.edges)]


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
SPECIFICATION = TableLayout(
    edges=(51, 123, 587, 787, 923, 1095, 1163, 1230, 1304, SHEET_RIGHT),
    header=_HEADER,
    header_rows=14,
    text_column=NAME,
    lines_on=(FIRST_PAGE_LINES, NEXT_PAGE_LINES),
)
GRID = SPECIFICATION.grid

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


def text_widths(layout: TableLayout = SPECIFICATION) -> list[float]:
    """Ширина текста в графах таблицы, пт."""
    pixels = (right - left for left, right in pairwise(layout.edges))
    return [text_area(width * _PT_PER_PX * _WRAP_RESERVE, styled=True) for width in pixels]


def _boxed(row: int, col: int, last_row: int, last_col: int, text: Value) -> GridCell:
    """Ячейка таблицы в рамке."""
    return GridCell(
        row, col, last_row, last_col, text, _SIZE, left=_LINE, right=_LINE, top=_LINE, bottom=_LINE
    )  # fmt: skip


def _header(layout: TableLayout) -> list[GridCell]:
    """Шапка таблицы."""
    return [
        replace(_boxed(0, col, layout.header_rows - 1, last, text), size=12, wrap=True)
        for (col, last), text in zip(layout.spans, layout.header, strict=True)
    ]


def decimals(value: Value) -> int:
    """Знаков после запятой у числа: 6,9 → 1, 100 → 0; не больше трёх."""
    if value is None or isinstance(value, str):
        return 0
    exponent = Decimal(str(round(value, 3))).normalize().as_tuple().exponent
    return max(0, -exponent) if isinstance(exponent, int) else 0


def _table_line(layout: TableLayout, index: int, line: TableLine) -> list[GridCell]:
    """Строка таблицы index (с 0) листа; None — пустая разлинованная."""
    top = layout.header_rows + index * _LINE_ROWS
    bottom = top + _LINE_ROWS - 1
    spans = layout.spans
    if isinstance(line, Section):
        return [replace(_boxed(top, spans[0][0], bottom, spans[-1][1], line.title), italic=layout.italic)]
    values = line or (None,) * len(spans)
    return [
        replace(
            _boxed(top, col, bottom, last, None if value == "" else value),
            italic=layout.italic,
            align="left" if column == layout.text_column else "center",
            decimals=decimals(value),
        )
        for column, ((col, last), value) in enumerate(zip(spans, values, strict=True))
    ]


def _on_grid(layout: TableLayout, cell: GridCell) -> GridCell:
    """Ячейка штампа «Оформления А3» на этой сетке."""
    return replace(
        cell,
        row=cell.row * _FACTOR,
        last_row=(cell.last_row + 1) * _FACTOR - 1,
        col=layout.lines.index(_A3_EDGES[cell.col]),
        last_col=layout.lines.index(_A3_EDGES[cell.last_col + 1]) - 1,
    )


def _image_on_grid(image: GridImage) -> GridImage:
    """Роспись на этой сетке: высота строк немного другая."""
    scale = GRID.row_height * _FACTOR / a3.GRID.row_height
    return replace(image, y=image.y * scale, height=image.height * scale)


def build(
    entries: Sequence[Entry], stamp: a3.Stamp, measure: Measure, layout: TableLayout = SPECIFICATION
) -> list[GridSheet]:
    """Все листы: на первом — большой штамп с числом листов, на остальных — малый с номером листа.

    measure — ширина текста шрифтом чертежа: по ней делятся строки и уменьшается то, что не помещается.
    """
    pages = paginate(entries, text_widths(layout), measure, layout.lines_on, spaced=layout.spaced)
    sheets: list[GridSheet] = []
    for number, lines in enumerate(pages, start=1):
        capacity = layout.lines_on[0 if number == 1 else 1]
        cells = _header(layout)
        for index, line in enumerate([*lines, *[None] * (capacity - len(lines))]):
            cells += _table_line(layout, index, line)
        table_end = (layout.header_rows + capacity * _LINE_ROWS) // _FACTOR
        cells += [_on_grid(layout, cell) for cell in a3.stamp_cells(stamp, number, len(pages), table_end)]
        images = [_image_on_grid(image) for image in a3.signatures(stamp)] if number == 1 else []
        fitted = [a3.fitted(cell, measure, layout.grid) for cell in cells]
        sheets.append(GridSheet(f"Лист {number}", fitted, images))
    return sheets
