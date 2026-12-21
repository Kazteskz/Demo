"""Запись новых отчётов: xlsx через XlsxWriter и CSV. Правка готовых книг — отдельно, через openpyxl."""

import csv
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from pathlib import Path

import xlsxwriter
from xlsxwriter.workbook import Workbook

from app.infra.excel.editor import YELLOW


@dataclass(frozen=True)
class TableSheet:
    """Лист отчёта: имя, шапка, строки и оформление (как параметры write_table)."""

    sheet: str
    headers: Sequence[str]
    rows: Sequence[Sequence[str | int | float]]
    widths: Sequence[int] | None = None
    bold_rows: Collection[int] = ()
    highlight_rows: Collection[int] = ()
    wrap: bool = False


def _add_sheet(workbook: Workbook, table: TableSheet) -> None:
    """Один лист: жирная шапка с автофильтром и закреплением."""
    worksheet = workbook.add_worksheet(table.sheet[:31])  # Excel ограничивает имя листа 31 символом
    header_format = workbook.add_format({"bold": True, "bg_color": "#D9E1F2", "border": 1})
    formats = {
        (bold, yellow): workbook.add_format(
            {"border": 1, "bold": bold}
            | ({"text_wrap": True, "valign": "vcenter"} if table.wrap else {})
            | ({"bg_color": f"#{YELLOW}"} if yellow else {})
        )
        for bold in (False, True)
        for yellow in (False, True)
    }
    for col, title in enumerate(table.headers):
        worksheet.write_string(0, col, title, header_format)
    for row_index, row in enumerate(table.rows, start=1):
        cell_format = formats[(row_index - 1 in table.bold_rows, row_index - 1 in table.highlight_rows)]
        for col, value in enumerate(row):
            if isinstance(value, str):
                worksheet.write_string(row_index, col, value, cell_format)
            else:
                worksheet.write_number(row_index, col, value, cell_format)
    for col, width in enumerate(table.widths or [20] * len(table.headers)):
        worksheet.set_column(col, col, width)
    worksheet.freeze_panes(1, 0)
    worksheet.autofilter(0, 0, max(len(table.rows), 1), len(table.headers) - 1)


def write_tables(path: Path, tables: Sequence[TableSheet]) -> None:
    """Книга из нескольких листов-таблиц в заданном порядке (каждый — как в write_table)."""
    workbook = xlsxwriter.Workbook(str(path))
    try:
        for table in tables:
            _add_sheet(workbook, table)
    finally:
        workbook.close()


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
    write_tables(path, [TableSheet(sheet, headers, rows, widths, bold_rows, highlight_rows, wrap)])


def write_csv(path: Path, rows: Sequence[Sequence[object]]) -> None:
    """Таблица CSV для Excel с русскими настройками: UTF-8 с BOM, разделитель «;», дробные — с запятой.
    Целые числа без «.0», пусто (None) — пустая ячейка."""

    def text(value: object) -> str:
        if value is None:
            return ""
        if isinstance(value, float):
            return str(int(value)) if value.is_integer() else str(value).replace(".", ",")
        return str(value)

    with path.open("w", encoding="utf-8-sig", newline="") as file:
        csv.writer(file, delimiter=";").writerows([[text(v) for v in row] for row in rows])
