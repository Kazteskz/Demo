"""Быстрое чтение значений книги Excel через python-calamine (без форматирования) и таблиц CSV."""

import csv
from collections.abc import Sequence
from pathlib import Path

from python_calamine import CalamineError, CalamineSheet, CalamineWorkbook

type Rows = Sequence[Sequence[object]]
# Объединённая область: (строка1, столбец1, строка2, столбец2), с 0, границы включительно
type CellRange = tuple[int, int, int, int]


class WorkbookReadError(Exception):
    """Файл не удалось открыть как книгу Excel (повреждён, не xlsx, защищён паролем)."""


def _sheet_rows(sheet: CalamineSheet) -> Rows:
    """Строки листа с начала (A1): calamine отдаёт данные с первой непустой ячейки, здесь добавляется отступ,
    чтобы индекс строки + 1 всегда был номером строки Excel."""
    rows = sheet.to_python()
    start = sheet.start
    if start is None or start == (0, 0):
        return rows
    first_row, first_col = start
    return [[] for _ in range(first_row)] + [[""] * first_col + list(row) for row in rows]


def read_workbook(path: Path) -> dict[str, Rows]:
    """Все листы книги: {имя листа: строки значений с A1}. Для правки с сохранением формата — не подходит."""
    try:
        workbook = CalamineWorkbook.from_path(str(path))
        return {name: _sheet_rows(workbook.get_sheet_by_name(name)) for name in workbook.sheet_names}
    except (CalamineError, OSError, ValueError) as exc:
        raise WorkbookReadError(str(exc)) from exc


def merged_ranges(path: Path) -> dict[str, list[CellRange]]:
    """Объединённые ячейки каждого листа; значение области хранится только в её левой верхней ячейке."""
    try:
        workbook = CalamineWorkbook.from_path(str(path))
        result: dict[str, list[CellRange]] = {}
        for name in workbook.sheet_names:
            ranges = workbook.get_sheet_by_name(name).merged_cell_ranges or []
            result[name] = [(r1, c1, r2, c2) for (r1, c1), (r2, c2) in ranges]
        return result
    except (CalamineError, OSError, ValueError) as exc:
        raise WorkbookReadError(str(exc)) from exc


def sheet_names(path: Path) -> list[str]:
    """Имена листов в порядке книги, без чтения данных."""
    try:
        return list(CalamineWorkbook.from_path(str(path)).sheet_names)
    except (CalamineError, OSError, ValueError) as exc:
        raise WorkbookReadError(str(exc)) from exc


def read_csv(path: Path) -> Rows:
    """Таблица CSV как строки текстовых значений. Кодировка — UTF-8 (с BOM или без) или Windows-1251,
    разделитель — «;», «,» или табуляция (по первой строке). Не читается — WorkbookReadError."""
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise WorkbookReadError(str(exc)) from exc
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise WorkbookReadError("неизвестная кодировка")
    first = text.split("\n", 1)[0]
    delimiter = max(";,\t", key=first.count)
    return [list(row) for row in csv.reader(text.splitlines(), delimiter=delimiter)]
