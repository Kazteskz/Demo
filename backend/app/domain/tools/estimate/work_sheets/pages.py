"""Листы А3 ведомости работ: рамка, штамп и построение — как у «Оформления СВС», графы таблицы — свои."""

from collections.abc import Sequence

from app.core.print_grid import GridSheet, Measure
from app.domain.tools.estimate.smeta_sheets.listing import Entry
from app.domain.tools.estimate.smeta_sheets.pages import SHEET_RIGHT, TableLayout
from app.domain.tools.estimate.smeta_sheets.pages import build as build_sheets
from app.domain.tools.estimate.work_sheets.listing import NAME
from app.domain.tools.kj.a3_format.pages import Stamp

FIRST_PAGE_LINES = 28
NEXT_PAGE_LINES = 34
LAYOUT = TableLayout(
    edges=(51, 123, 923, 1009, 1095, SHEET_RIGHT),
    header=("Поз.", "Наименование работ", "Ед. изм.", "Кол-во", "Примечание"),
    header_rows=8,
    text_column=NAME,
    lines_on=(FIRST_PAGE_LINES, NEXT_PAGE_LINES),
    italic=False,
    spaced=False,
)
GRID = LAYOUT.grid


def build(entries: Sequence[Entry], stamp: Stamp, measure: Measure) -> list[GridSheet]:
    """Все листы ведомости: на первом — большой штамп, на остальных — малый."""
    return build_sheets(entries, stamp, measure, LAYOUT)
