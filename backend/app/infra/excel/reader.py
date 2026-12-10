"""Быстрое чтение значений книги Excel через python-calamine (без форматирования)."""

from collections.abc import Sequence
from pathlib import Path

from python_calamine import CalamineError, CalamineWorkbook

type Rows = Sequence[Sequence[object]]


class WorkbookReadError(Exception):
    """Файл не удалось открыть как книгу Excel (повреждён, не xlsx, защищён паролем)."""


def read_workbook(path: Path) -> dict[str, Rows]:
    """Все листы книги: {имя листа: строки значений}. Для правки с сохранением формата — не подходит."""
    try:
        workbook = CalamineWorkbook.from_path(str(path))
        return {name: workbook.get_sheet_by_name(name).to_python() for name in workbook.sheet_names}
    except (CalamineError, OSError, ValueError) as exc:
        raise WorkbookReadError(str(exc)) from exc


def sheet_names(path: Path) -> list[str]:
    """Имена листов в порядке книги, без чтения данных."""
    try:
        return list(CalamineWorkbook.from_path(str(path)).sheet_names)
    except (CalamineError, OSError, ValueError) as exc:
        raise WorkbookReadError(str(exc)) from exc
