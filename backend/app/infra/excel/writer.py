"""Запись новых отчётов-таблиц в xlsx через XlsxWriter. Правка готовых книг — отдельно, через openpyxl."""

from collections.abc import Collection, Sequence
from pathlib import Path

import xlsxwriter

from app.infra.excel.editor import YELLOW


def write_table(
    path: Path,
    sheet: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[str | int | float]],
    widths: Sequence[int] | None = None,
    bold_rows: Collection[int] = (),
    highlight_rows: Collection[int] = (),
    wrap: bool = False,
) -> None:
    """Один лист: жирная шапка с автофильтром и закреплением.

    Строки пишутся через write_string, поэтому «=D00+W1» не превращается в формулу; числа — числами.
    bold_rows — строки (индексы в rows) жирным, например заголовки разделов; highlight_rows — залить жёлтым.
    wrap — переносить длинный текст по словам внутри ячейки (высота строки подстраивается в Excel).
    """
    workbook = xlsxwriter.Workbook(str(path))
    try:
        worksheet = workbook.add_worksheet(sheet[:31])  # Excel ограничивает имя листа 31 символом
        header_format = workbook.add_format({"bold": True, "bg_color": "#D9E1F2", "border": 1})
        formats = {
            (bold, yellow): workbook.add_format(
                {"border": 1, "bold": bold}
                | ({"text_wrap": True, "valign": "vcenter"} if wrap else {})
                | ({"bg_color": f"#{YELLOW}"} if yellow else {})
            )
            for bold in (False, True)
            for yellow in (False, True)
        }
        for col, title in enumerate(headers):
            worksheet.write_string(0, col, title, header_format)
        for row_index, row in enumerate(rows, start=1):
            cell_format = formats[(row_index - 1 in bold_rows, row_index - 1 in highlight_rows)]
            for col, value in enumerate(row):
                if isinstance(value, str):
                    worksheet.write_string(row_index, col, value, cell_format)
                else:
                    worksheet.write_number(row_index, col, value, cell_format)
        for col, width in enumerate(widths or [20] * len(headers)):
            worksheet.set_column(col, col, width)
        worksheet.freeze_panes(1, 0)
        worksheet.autofilter(0, 0, max(len(rows), 1), len(headers) - 1)
    finally:
        workbook.close()
