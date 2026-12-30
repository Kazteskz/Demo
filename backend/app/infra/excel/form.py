"""Запись книги-формы (core/form_book) через XlsxWriter: цвет столбцов по происхождению данных, формулы,
выпадающие списки, красная подсветка. Оформлены только строки таблицы и резерв: столбцы целиком не трогаются.
"""

from collections.abc import Sequence
from pathlib import Path

import xlsxwriter
from xlsxwriter.format import Format
from xlsxwriter.workbook import Workbook
from xlsxwriter.worksheet import Worksheet

from app.core.form_book import (
    FIRST_ROW,
    Fill,
    FormCell,
    FormSheet,
    Formula,
    PlainSheet,
    Summary,
    column_letter,
)

COLORS = {Fill.AUTO: "#E2E8F0", Fill.MANUAL: "#FFF9DB", Fill.FORMULA: "#E6F4EA", Fill.QUESTION: "#F8D7DA"}
_ALERT = {"bg_color": COLORS[Fill.QUESTION], "font_color": "#9C0006"}
_ALERT_TAB = "#C00000"
_PAPER_A3 = 8  # код формата бумаги в Excel
_HEADER_HEIGHT = 45


class _Formats:
    """Форматы книги: шапка и ячейки каждого цвета, текстовые («@») и обычные."""

    def __init__(self, workbook: Workbook) -> None:
        base = {"border": 1, "valign": "vcenter", "font_name": "Calibri", "font_size": 11}
        self.header = {
            fill: workbook.add_format(
                base | {"bold": True, "text_wrap": True, "align": "center", "bg_color": color}
            )
            for fill, color in COLORS.items()
        }
        self.cell = {
            (fill, text, wrap): workbook.add_format(
                base
                | ({"bg_color": COLORS[fill]} if fill else {})
                | ({"num_format": "@"} if text else {})
                | ({"text_wrap": True} if wrap else {})
            )
            for fill in (*COLORS, None)
            for text in (False, True)
            for wrap in (False, True)
        }
        self.plain = workbook.add_format(base)
        self.plain_header = workbook.add_format(
            base | {"bold": True, "text_wrap": True, "align": "center", "bg_color": "#D9E1F2"}
        )
        self.bold = workbook.add_format(base | {"bold": True})
        self.alert = workbook.add_format(_ALERT)
        # Первая строка группы: те же ячейки с толстой линией сверху (ключ — цвет, None — без цвета; текст)
        self.group = {
            (fill, text): workbook.add_format(
                base
                | {"top": 5}
                | ({"bg_color": COLORS[fill]} if fill else {})
                | ({"num_format": "@"} if text else {})
            )
            for fill in (*COLORS, None)
            for text in (False, True)
        }


def _write(sheet: Worksheet, row: int, col: int, value: FormCell, fmt: Format) -> None:
    """Значение ячейки (строка и столбец с 0): строка — текстом (даже «=D02+U1»), формула — со значением."""
    if isinstance(value, Formula):
        # В типах xlsxwriter значение формулы — int, на деле подходит и строка, и число
        sheet.write_formula(row, col, value.expr, fmt, value.value)  # pyright: ignore[reportArgumentType]
    elif isinstance(value, str):
        sheet.write_string(row, col, value, fmt)
    elif value is None:
        sheet.write_blank(row, col, None, fmt)
    else:
        sheet.write_number(row, col, value, fmt)


def _summary(sheet: Worksheet, start: int, summary: Summary, formats: _Formats) -> int:
    """Сводка под таблицей со строки start (с 0); возвращает строку сразу под ней."""
    for col, title in enumerate(summary.headers):
        if title:
            sheet.write_string(start, col, title, formats.bold)
    for index, row in enumerate(summary.rows, start=start + 1):
        for col, value in enumerate(row):
            if value is not None and value != "":
                _write(sheet, index, col, value, formats.plain)
    if summary.limit_check and summary.rows:
        value_col, limit_col = summary.limit_check
        first, last = start + 1, start + len(summary.rows)
        limit = f"${column_letter(limit_col)}{first + 1}"
        sheet.conditional_format(
            first,
            value_col,
            last,
            value_col,
            {
                "type": "formula",
                "criteria": f"=AND(ISNUMBER({limit}),{column_letter(value_col)}{first + 1}>{limit})",
                "format": formats.alert,
            },
        )
    return start + len(summary.rows) + 1


def _form_sheet(workbook: Workbook, form: FormSheet, formats: _Formats) -> None:
    """Лист-таблица: шапка, данные, резерв с формулами, списки, подсветка, сводки."""
    sheet = workbook.add_worksheet(form.name[:31])
    top, last = FIRST_ROW - 1, form.last_row - 1  # строки с 0
    sheet.set_row(0, _HEADER_HEIGHT)
    if form.print_a3:
        sheet.set_paper(_PAPER_A3)
        sheet.set_landscape()
        sheet.fit_to_pages(1, 0)
        sheet.repeat_rows(0)
    for col, column in enumerate(form.columns):
        options = {"hidden": True} if column.hidden else {}
        sheet.set_column(col, col, column.width, None, options)
        if form.colored:
            sheet.write_string(0, col, column.title, formats.header[column.fill])
            fmt = formats.cell[(column.fill, column.text, column.wrap)]
        else:
            sheet.write_string(0, col, column.title, formats.plain_header)
            fmt = formats.cell[(None, column.text, column.wrap)]
        for row in range(top, last + 1):
            index = row - top
            value = form.rows[index][col] if index < len(form.rows) and col < len(form.rows[index]) else None
            if value is None and column.formula:
                value = Formula(column.formula.format(r=row + 1))
            row_fill = form.row_fills[index] if index < len(form.row_fills) else None
            row_fmt = formats.cell[(row_fill, column.text, column.wrap)] if row_fill is not None else fmt
            group = formats.group[(row_fill or (column.fill if form.colored else None), column.text)]
            _write(sheet, row, col, value, group if index in form.breaks else row_fmt)
        if column.choices is not None:
            source = column.choices if isinstance(column.choices, str) else list(column.choices)
            sheet.data_validation(
                top,
                col,
                last,
                col,
                {"validate": "list", "source": source, "error_type": "warning", "ignore_blank": True},
            )
        if column.alert_row:
            cell = f"${column_letter(col)}{top + 1}"
            checks = ",".join(f'{cell}="{value}"' for value in column.alert)
            rule = {"type": "formula", "criteria": f"=OR({checks})", "format": formats.alert}
            sheet.conditional_format(top, 0, last, len(form.columns) - 1, rule)
            if any(col < len(row) and row[col] in column.alert for row in form.rows):
                sheet.set_tab_color(_ALERT_TAB)
        for value in () if column.alert_row else column.alert:
            sheet.conditional_format(
                top,
                col,
                last,
                col,
                {"type": "cell", "criteria": "==", "value": f'"{value}"', "format": formats.alert},
            )
        if column.alert_text:
            rule = {"type": "text", "criteria": "containing", "value": column.alert_text}
            sheet.conditional_format(top, col, last, col, rule | {"format": formats.alert})
    sheet.freeze_panes(1, 0)
    sheet.autofilter(0, 0, last, len(form.columns) - 1)
    row = form.summary_row - 1
    for summary in form.summaries:
        row = _summary(sheet, row, summary, formats) + 1


def _plain_sheet(workbook: Workbook, plain: PlainSheet, formats: _Formats) -> None:
    """Лист-пояснение: ячейки как заданы, с объединением и цветом."""
    sheet = workbook.add_worksheet(plain.name[:31])
    for col, width in enumerate(plain.widths):
        sheet.set_column(col, col, width)
    cache: dict[tuple[bool, float, str | None, bool], Format] = {}
    for cell in plain.cells:
        key = (cell.bold, cell.size, cell.fill, cell.wrap)
        if key not in cache:
            props: dict[str, object] = {"bold": cell.bold, "font_size": cell.size, "valign": "vcenter"}
            if cell.fill is not None:
                props |= {"bg_color": COLORS[cell.fill], "border": 1}
            if cell.wrap:
                props["text_wrap"] = True
            if cell.last_col is not None:
                props["align"] = "center"
            cache[key] = workbook.add_format(props)
        if cell.last_col is not None and cell.last_col > cell.col:
            sheet.merge_range(cell.row, cell.col, cell.row, cell.last_col, cell.text, cache[key])
        else:
            sheet.write_string(cell.row, cell.col, cell.text, cache[key])


def write_form_book(path: Path, sheets: Sequence[FormSheet | PlainSheet]) -> None:
    """Книга из листов в заданном порядке. Excel пересчитает формулы при открытии."""
    workbook = xlsxwriter.Workbook(str(path))
    try:
        formats = _Formats(workbook)
        for item in sheets:
            if isinstance(item, FormSheet):
                _form_sheet(workbook, item, formats)
            else:
                _plain_sheet(workbook, item, formats)
    finally:
        workbook.close()
