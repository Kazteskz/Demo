"""Быстрое чтение значений книги Excel через python-calamine (без форматирования) и таблиц CSV.

Лист, «размеченный» на сотни тысяч строк при нескольких десятках заполненных (случайное значение в строке
1 048 521), calamine развернул бы в плотную таблицу на сотни МБ; такие листы читаются потоком (openpyxl
в режиме только чтения), пустые строки памяти не занимают.
"""

import csv
import io
import warnings
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import overload
from zipfile import BadZipFile

from openpyxl import load_workbook
from python_calamine import CalamineError, CalamineSheet, CalamineWorkbook

type Rows = Sequence[Sequence[object]]
# Объединённая область: (строка1, столбец1, строка2, столбец2), с 0, границы включительно
type CellRange = tuple[int, int, int, int]


# Лист больше стольких ячеек (по размерам из файла) читается потоком, а не через calamine
_STREAM_CELLS = 1_000_000
_STREAM_FORMATS = (".xlsx", ".xlsm")


class WorkbookReadError(Exception):
    """Файл не удалось открыть как книгу Excel (повреждён, не xlsx, защищён паролем)."""


class _SparseRows(Sequence[Sequence[object]]):
    """Строки листа, где хранятся только непустые: остальные отдаются как пустой список.

    Ведёт себя как обычный список строк (длина — до последней непустой строки, индекс + 1 — номер строки
    Excel), но миллион пустых строк не занимает памяти.
    """

    def __init__(self, rows: dict[int, list[object]], length: int) -> None:
        """rows — непустые строки по индексу с 0; length — число строк листа."""
        self._rows = rows
        self._length = length

    def __len__(self) -> int:
        return self._length

    @overload
    def __getitem__(self, index: int) -> Sequence[object]: ...
    @overload
    def __getitem__(self, index: slice) -> Sequence[Sequence[object]]: ...
    def __getitem__(self, index: int | slice) -> Sequence[object] | Sequence[Sequence[object]]:
        """Строка по индексу (пустая — []); срез — обычный список строк."""
        if isinstance(index, slice):
            return [self[i] for i in range(*index.indices(self._length))]
        if index < 0:
            index += self._length
        if not 0 <= index < self._length:
            raise IndexError(index)
        return self._rows.get(index, [])

    def __iter__(self) -> Iterator[Sequence[object]]:
        for index in range(self._length):
            yield self._rows.get(index, [])


def _value(value: object) -> object:
    """Значение ячейки openpyxl в виде, как его отдаёт calamine: пусто — «», целое число — float."""
    if value is None:
        return ""
    if isinstance(value, int) and not isinstance(value, bool):
        return float(value)
    return value


def _stream_sheets(path: Path) -> dict[str, Rows]:
    """Огромные по размерам листы книги, прочитанные потоком; остальные (и не xlsx) — не трогаются.

    Значения формул — сохранённые Excel, как у calamine. Не удалось открыть — пусто: тогда читает calamine.
    """
    if path.suffix.lower() not in _STREAM_FORMATS:
        return {}
    try:
        with warnings.catch_warnings():  # openpyxl предупреждает о непонятных ему областях печати и т. п.
            warnings.simplefilter("ignore")
            workbook = load_workbook(path, read_only=True, data_only=True)
    except (OSError, ValueError, KeyError, BadZipFile):
        return {}
    try:
        result: dict[str, Rows] = {}
        for sheet in workbook.worksheets:
            height, width = sheet.max_row or 0, sheet.max_column or 0
            if height * width <= _STREAM_CELLS:
                continue
            rows: dict[int, list[object]] = {}
            for index, row in enumerate(sheet.iter_rows(values_only=True)):
                if any(v is not None and v != "" for v in row):
                    rows[index] = [_value(v) for v in row]
            result[sheet.title] = _SparseRows(rows, max(rows, default=-1) + 1)
        return result
    finally:
        workbook.close()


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
    """Все листы книги: {имя листа: строки значений с A1}. Для правки с сохранением формата — не подходит.

    Огромный по размерам лист с редкими данными читается потоком: его строки — до последней непустой.
    """
    try:
        workbook = CalamineWorkbook.from_path(str(path))
        streamed = _stream_sheets(path)
        return {
            name: streamed[name] if name in streamed else _sheet_rows(workbook.get_sheet_by_name(name))
            for name in workbook.sheet_names
        }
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
    return [list(row) for row in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)]
