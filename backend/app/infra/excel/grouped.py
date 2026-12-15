"""Таблица по группам в оформлении шаблонного КЖ: шапка с объединениями, название группы — одной ячейкой
в первом столбце на все её строки. Arial 10, тонкие рамки, всё по центру — как в КЖ из Eplan."""

import math
from collections.abc import Sequence
from pathlib import Path

import xlsxwriter

from app.infra.excel.reader import CellRange

FONT = "Arial"

type GroupCell = str | int | float | None


_LINE_HEIGHT = 13.0  # высота строки текста Arial 10, пт


def _lines(value: GroupCell, width: float) -> int:
    """Оценка числа строк в ячейке шириной width знаков: высоту строки с переносом Excel сам не ставит."""
    if not isinstance(value, str):
        return 1
    return sum(max(1, math.ceil(len(line) * 1.1 / max(width, 1))) for line in value.split("\n"))


def write_grouped_table(
    path: Path,
    sheet: str,
    header: Sequence[Sequence[str]],
    header_merges: Sequence[CellRange],
    groups: Sequence[tuple[str, Sequence[Sequence[GroupCell]]]],
    widths: Sequence[float],
) -> None:
    """Один лист: строки шапки header (объединения header_merges), затем группы.

    Группа — (название, строки без первого столбца): название пишется в первый столбец, объединённый на все
    строки группы (жирным, с переносом). Текст — write_string, поэтому «=D00+W1» не станет формулой;
    None — пустая ячейка с рамкой.
    """
    workbook = xlsxwriter.Workbook(str(path))
    try:
        worksheet = workbook.add_worksheet(sheet[:31])  # Excel ограничивает имя листа 31 символом
        base = {"font_name": FONT, "font_size": 10, "align": "center", "valign": "vcenter", "border": 1}
        header_format = workbook.add_format(base | {"text_wrap": True})
        cell_format = workbook.add_format(base | {"text_wrap": True})
        group_format = workbook.add_format(base | {"bold": True, "text_wrap": True})

        for col, width in enumerate(widths):
            worksheet.set_column(col, col, width)
        merged_cells = {
            (r, c) for r1, c1, r2, c2 in header_merges for r in range(r1, r2 + 1) for c in range(c1, c2 + 1)
        }
        for r1, c1, r2, c2 in header_merges:
            worksheet.merge_range(r1, c1, r2, c2, header[r1][c1], header_format)
        for r, row in enumerate(header):
            for c, value in enumerate(row):
                if (r, c) not in merged_cells:
                    worksheet.write_string(r, c, value, header_format)

        row_index = len(header)
        for name, rows in groups:
            if not rows:
                continue
            last = row_index + len(rows) - 1
            if last > row_index:
                worksheet.merge_range(row_index, 0, last, 0, name, group_format)
            else:
                worksheet.write_string(row_index, 0, name, group_format)
            for row in rows:
                lines = max(
                    (
                        _lines(value, widths[col])
                        for col, value in enumerate(row, start=1)
                        if col < len(widths)
                    ),
                    default=1,
                )
                if lines > 1:
                    worksheet.set_row(row_index, _LINE_HEIGHT * lines + 2)
                for col, value in enumerate(row, start=1):
                    if isinstance(value, str):
                        worksheet.write_string(row_index, col, value, cell_format)
                    elif value is None:
                        worksheet.write_blank(row_index, col, None, cell_format)
                    else:
                        worksheet.write_number(row_index, col, value, cell_format)
                row_index += 1
        worksheet.freeze_panes(len(header), 0)
    finally:
        workbook.close()
