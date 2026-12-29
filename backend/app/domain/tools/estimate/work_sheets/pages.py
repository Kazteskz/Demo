"""Листы А4 ведомости работ по шаблону «Ведомость работ» (листы Boq 01 и Boq 02).

Таблица своя, боковые графы и штамп — из «Оформления А3»: в шаблонах они одинаковые, сдвинуты на строку и
столбец. Первый лист — 22 строки таблицы, следующие — 26; длинное наименование занимает несколько строк.
"""

from collections.abc import Sequence
from dataclasses import replace

from app.core.print_grid import GridCell, GridFormat, GridImage, GridSheet, Line, Measure, text_area
from app.domain.tools.estimate.smeta_sheets.listing import Entry, Section
from app.domain.tools.estimate.smeta_sheets.pages import TableLine, decimals, paginate
from app.domain.tools.estimate.work_sheets.listing import NAME
from app.domain.tools.kj.a3_format import pages as a3

FIRST_PAGE_LINES = 22
NEXT_PAGE_LINES = 26
# Столбцы A–S и строки 1–60 шаблона; ширины — по напечатанному эталону
GRID = GridFormat(
    columns=(21, 18, 18, 18, 36, 36, 36, 36, 56, 36, 36, 56, 75, 75, 18, 56, 56, 75, 18),
    rows=60,
    row_height=13.5,
    paper="A4",
)
_LAST_COL, _LAST_ROW = len(GRID.columns) - 1, GRID.rows - 1
_LEFT, _RIGHT = 4, 17  # столбцы внутренней рамки
_SPANS = ((4, 4), (5, 12), (13, 13), (14, 15), (16, 17))  # графы таблицы
_HEADER = ("Поз", "Наименование работ", "Ед. изм.", "Кол-во", "Примечание")
_HEADER_ROW, _TABLE_ROW, _LINE_ROWS = 1, 3, 2
_STAMP_ROW = (48, 56)  # верх штампа: первый лист, следующие
_SIZE = 12
_LINE: Line = "thin"
_PT_PER_PX = 0.75
_WRAP_RESERVE = 0.98  # запас ширины: строка — отдельная ячейка, лишний знак в ней обрезался бы
# Столбец «Оформления А3» → первый и последний столбец здесь (боковые графы и штамп)
_COLUMNS = {
    0: (1, 1), 1: (2, 2), 2: (3, 3), 8: (4, 4), 9: (5, 5), 10: (6, 6), 11: (7, 7), 12: (8, 8), 13: (9, 9),
    14: (10, 11), 15: (12, 12), 16: (13, 13), 17: (14, 14), 18: (15, 15), 19: (16, 16), 20: (17, 17),
}  # fmt: skip
_A3_SIGNATURE, _SIGNATURE = 12, 8  # столбец «Подпись» там и здесь


def text_widths() -> list[float]:
    """Ширина текста в графах таблицы, пт."""
    pixels = (sum(GRID.columns[first : last + 1]) for first, last in _SPANS)
    return [text_area(width * _PT_PER_PX * _WRAP_RESERVE) for width in pixels]


def _boxed(row: int, col: int, last_col: int, text: str | float | None) -> GridCell:
    """Ячейка таблицы в рамке, высотой в строку таблицы."""
    last_row = row + _LINE_ROWS - 1
    return GridCell(
        row, col, last_row, last_col, text, _SIZE, left=_LINE, right=_LINE, top=_LINE, bottom=_LINE
    )


def _table_line(index: int, line: TableLine) -> list[GridCell]:
    """Строка таблицы index (с 0); None — пустая разлинованная."""
    top = _TABLE_ROW + index * _LINE_ROWS
    if isinstance(line, Section):
        return [_boxed(top, _LEFT, _RIGHT, line.title)]
    values = line or (None,) * len(_SPANS)
    return [
        replace(
            _boxed(top, first, last, None if value == "" else value),
            align="left" if column == NAME else "center",
            decimals=decimals(value),
        )
        for column, ((first, last), value) in enumerate(zip(_SPANS, values, strict=True))
    ]


def _frame(table_end: int, stamp_row: int) -> list[GridCell]:
    """Внешняя рамка листа, просвет между таблицей и штампом, «Формат А4»."""
    bottom = _LAST_ROW
    return [
        GridCell(0, 0, 0, _LAST_COL, left=_LINE, right=_LINE, top=_LINE),
        GridCell(1, 0, bottom - 1, 0, left=_LINE),
        GridCell(1, _LAST_COL, bottom - 1, _LAST_COL, right=_LINE),
        GridCell(bottom, 0, bottom, 14, left=_LINE, bottom=_LINE),
        GridCell(bottom, 15, bottom, _RIGHT, "Формат А4", 10, bottom=_LINE),
        GridCell(bottom, _LAST_COL, bottom, _LAST_COL, right=_LINE, bottom=_LINE),
        GridCell(table_end, _LEFT, stamp_row - 1, _RIGHT, left=_LINE, right=_LINE),
    ]


def _on_grid(cell: GridCell) -> GridCell:
    """Ячейка штампа или боковой графы «Оформления А3» на этом листе."""
    first, last = _COLUMNS[cell.col][0], _COLUMNS[cell.last_col][1]
    return replace(cell, row=cell.row + 1, last_row=cell.last_row + 1, col=first, last_col=last)


def _image_on_grid(image: GridImage) -> GridImage:
    """Роспись — в графе «Подпись» этого листа."""
    scale = GRID.row_height / a3.GRID.row_height
    shift = sum(GRID.columns[:_SIGNATURE]) - sum(a3.GRID.columns[:_A3_SIGNATURE])
    row_px = GRID.row_height / _PT_PER_PX
    return replace(image, x=image.x + shift, y=image.y * scale + row_px, height=image.height * scale)


def build(entries: Sequence[Entry], stamp: a3.Stamp, measure: Measure) -> list[GridSheet]:
    """Все листы: на первом — большой штамп с числом листов, на остальных — малый с номером листа."""
    lines_on = (FIRST_PAGE_LINES, NEXT_PAGE_LINES)
    pages = paginate(entries, text_widths(), measure, lines_on, _SIZE, spaced=False)
    sheets: list[GridSheet] = []
    for number, lines in enumerate(pages, start=1):
        first = number == 1
        capacity = lines_on[0 if first else 1]
        cells = [
            replace(_boxed(_HEADER_ROW, col, last, text), bold=True)
            for (col, last), text in zip(_SPANS, _HEADER, strict=True)
        ]
        for index, line in enumerate([*lines, *[None] * (capacity - len(lines))]):
            cells += _table_line(index, line)
        cells += _frame(_TABLE_ROW + capacity * _LINE_ROWS, _STAMP_ROW[0 if first else 1])
        cells += [_on_grid(cell) for cell in a3.title_block(stamp, number, len(pages))]
        images = [_image_on_grid(image) for image in a3.signatures(stamp)] if first else []
        fitted = [a3.fitted(cell, measure, GRID, _PT_PER_PX) for cell in cells]
        sheets.append(GridSheet(f"Лист {number}", fitted, images))
    return sheets
