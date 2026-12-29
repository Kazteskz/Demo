"""Правка отдельных ячеек готовой книги по просьбе пользователя: остальное в файле не меняется."""

import re
from collections.abc import Sequence
from pathlib import Path

from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE, Cell, MergedCell
from openpyxl.utils import get_column_letter

from app.core.sheet_preview import CellEdit
from app.infra.excel.display import cell_text
from app.infra.excel.preview import load_book

_TEXT_FORMAT = "@"
_NUMBER_RE = re.compile(r"-?(0|[1-9]\d{0,14})([.,]\d+)?")  # «007» и длинные коды — не числа, а текст


class CellEditError(Exception):
    """Правку нельзя записать; сообщение — для пользователя."""


def _value(text: str, number_format: str) -> str | int | float | None:
    """Значение для ячейки: число, если формат не текстовый и введено число, иначе текст; пусто — None."""
    if not text:
        return None
    if number_format == _TEXT_FORMAT or not _NUMBER_RE.fullmatch(text.strip()):
        return text
    number = float(text.strip().replace(",", "."))
    return int(number) if number.is_integer() else number


def _apply(cell: Cell | MergedCell, edit: CellEdit) -> None:
    """Записывает правку в ячейку; формула, внутренность объединения или чужое изменение — CellEditError."""
    place = f"{get_column_letter(edit.col)}{edit.row} на листе «{edit.sheet}»"
    if isinstance(cell, MergedCell) or cell.data_type == "f":
        raise CellEditError(f"Ячейку {place} изменить нельзя: в ней формула или часть объединённой ячейки.")
    text = ILLEGAL_CHARACTERS_RE.sub("", edit.text)
    current = cell_text(cell.value, cell.number_format)
    if current == text:
        return
    if current != edit.old:
        raise CellEditError(
            f"Ячейка {place} изменилась, пока вы правили: было «{edit.old}», стало «{current}». Ничего не "
            "сохранено. Закройте окно, откройте файл заново и повторите правки."
        )
    cell.value = _value(text, cell.number_format)
    if isinstance(cell.value, str):
        cell.data_type = "s"  # иначе «=D00+W1» стало бы формулой


def edit_cells(src: Path, dst: Path, edits: Sequence[CellEdit]) -> None:
    """Книга src с правками edits — в dst (можно тот же файл): либо записаны все, либо ни одной.

    Оформление, списки и фильтры сохраняются. У формул пропадают посчитанные значения: их пересчитает
    Excel при открытии. Правку записать нельзя — CellEditError, книга не читается — WorkbookReadError.
    """
    workbook = load_book(src, data_only=False)
    draft = dst.with_name(f"~{dst.name}")
    try:
        for edit in edits:
            if edit.sheet not in workbook.sheetnames:
                raise CellEditError(f"В книге нет листа «{edit.sheet}».")
            _apply(workbook[edit.sheet].cell(row=edit.row, column=edit.col), edit)
        workbook.save(draft)
        draft.replace(dst)
    except PermissionError:
        raise CellEditError("Файл сейчас занят: его скачивают. Сохраните ещё раз.") from None
    finally:
        workbook.close()
        draft.unlink(missing_ok=True)
