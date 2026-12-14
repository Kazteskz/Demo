"""Отчёт в оформлении сметных таблиц заказчика: Times New Roman, рамки, объединённое наименование, формулы."""

import math
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from pathlib import Path

import xlsxwriter

FONT = "Times New Roman"
_TITLE_HEIGHT = 56.25  # высоты строк как в раскладке заказчика
_HEADER_HEIGHT = 50.25
_LINE_HEIGHT = 15.75
_ROW_PADDING = 12  # запас высоты строки данных над текстом


@dataclass(frozen=True)
class Formula:
    """Формула Excel («=SUM(E3:E8)») и её значение — его покажут программы, которые не пересчитывают книгу."""

    expr: str
    value: float


type ReportCell = str | int | float | Formula | None


def _height(text: str, width: float) -> float:
    """Высота строки под текст с переносом в столбце шириной width символов."""
    lines = max(1, math.ceil(len(text) * 1.1 / max(width, 1)))
    return max(lines * _LINE_HEIGHT + (_ROW_PADDING if lines > 1 else 0), _LINE_HEIGHT * 1.5)


def write_report(
    path: Path,
    sheet: str,
    title: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[ReportCell]],
    widths: Sequence[float],
    label_columns: tuple[int, int],
    plain_columns: Collection[int] = (0,),
    number_format: str = "#,##0",
) -> None:
    """Один лист: заголовок над таблицей, шапка и строки; все ячейки в рамках, жирные.

    headers и строки — по физическим столбцам. label_columns (первый, последний) — столбцы наименования,
    в каждой строке объединяются; значение берётся из первого, остальные ячейки строк в них игнорируются.
    plain_columns — обычным шрифтом по центру (номер п/п). Числа и формулы — number_format. None — пустая
    ячейка с рамкой. Высота строки подбирается по длине наименования.
    """
    first, last = label_columns
    label_width = sum(widths[first : last + 1])
    workbook = xlsxwriter.Workbook(str(path))
    try:
        worksheet = workbook.add_worksheet(sheet[:31])

        def style(**props: object):
            return workbook.add_format({"font_name": FONT, "font_size": 12, "valign": "vcenter"} | props)

        title_format = style(bold=True, font_size=14, align="center", text_wrap=True)
        header_format = style(bold=True, align="center", text_wrap=True, border=1)
        plain_format = style(align="center", text_wrap=True, border=1)
        label_format = style(bold=True, align="left", text_wrap=True, border=1)
        number = style(bold=True, align="center", border=1, num_format=number_format)

        for col, width in enumerate(widths):
            worksheet.set_column(col, col, width)
        worksheet.merge_range(0, 0, 0, len(headers) - 1, title, title_format)
        worksheet.set_row(0, _TITLE_HEIGHT)
        worksheet.set_row(1, _HEADER_HEIGHT)
        for col, header in enumerate(headers):
            if first < col <= last:
                continue
            if col == first:
                worksheet.merge_range(1, first, 1, last, header, header_format)
            else:
                worksheet.write_string(1, col, header, header_format)

        for index, row in enumerate(rows, start=2):
            label = row[first] if isinstance(row[first], str) else ""
            worksheet.merge_range(index, first, index, last, label, label_format)
            worksheet.set_row(index, _height(str(label), label_width))
            for col, value in enumerate(row):
                if first <= col <= last:
                    continue
                cell_format = plain_format if col in plain_columns else number
                if isinstance(value, Formula):
                    # В типах xlsxwriter значение формулы — int, на деле подходит любое число
                    worksheet.write_formula(index, col, value.expr, cell_format, value.value)  # pyright: ignore[reportArgumentType]
                elif isinstance(value, str):
                    worksheet.write_string(index, col, value, cell_format)
                elif value is None:
                    worksheet.write_blank(index, col, None, cell_format)
                else:
                    worksheet.write_number(index, col, value, cell_format)
    finally:
        workbook.close()
