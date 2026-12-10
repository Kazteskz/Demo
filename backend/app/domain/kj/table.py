"""Поиск нужных столбцов листа КЖ по заголовкам (а не по буквам), чтобы не зависеть от сдвигов шаблона."""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from app.core.issues import Issue, Severity
from app.domain.kj.text import clean

type Rows = Sequence[Sequence[object]]

# Сколько верхних строк просматривать в поисках шапки
HEADER_SCAN_ROWS = 5

# Ключ столбца → допустимые варианты заголовка (после нормализации)
KJ_COLUMNS: dict[str, tuple[str, ...]] = {
    "number": ("№ кабеля", "номер кабеля"),
    "from": ("откуда", "от куда"),
    "to": ("куда",),
}
COLUMN_TITLES = {"number": "№ кабеля", "from": "Откуда", "to": "Куда"}
HEADER_HINT = "Проверьте шапку таблицы: заголовок должен быть в одной из первых строк."


@dataclass(frozen=True)
class TableLayout:
    """Найденная разметка листа: индексы столбцов (с 0) и индекс первой строки данных."""

    columns: dict[str, int]
    data_start: int


def normalize_header(value: object) -> str:
    """Заголовок без регистра, переносов и лишних пробелов: «№  кабеля» → «№ кабеля»."""
    return re.sub(r"\s+", " ", str(value or "")).strip().lower()


def locate_columns(
    rows: Rows,
    sheet: str,
    wanted: dict[str, tuple[str, ...]] = KJ_COLUMNS,
    titles: dict[str, str] = COLUMN_TITLES,
    hint: str = HEADER_HINT,
) -> tuple[TableLayout | None, list[Issue]]:
    """Ищет столбцы в первых HEADER_SCAN_ROWS строках (шапка бывает в две строки); порядок столбцов не важен.

    Возвращает разметку или None и ошибку на каждый ненайденный столбец: «не найден столбец «X». <hint>».
    """
    columns: dict[str, int] = {}
    last_header_row = -1
    for row_index, row in enumerate(rows[:HEADER_SCAN_ROWS]):
        for col_index, cell in enumerate(row):
            header = normalize_header(cell)
            for key, variants in wanted.items():
                if key not in columns and header in variants:
                    columns[key] = col_index
                    last_header_row = max(last_header_row, row_index)

    missing = [key for key in wanted if key not in columns]
    issues = [
        Issue(
            severity=Severity.ERROR,
            code="table.missing_column",
            message=f"На листе «{sheet}» не найден столбец «{titles.get(key, key)}». {hint}",
            sheet=sheet,
        )
        for key in missing
    ]
    if missing:
        return None, issues
    return TableLayout(columns=columns, data_start=last_header_row + 1), []


def cell(row: Sequence[object], index: int) -> object:
    """Значение ячейки или None, если строка короче (calamine обрезает пустые хвосты)."""
    return row[index] if index < len(row) else None


def cable_rows(rows: Rows, layout: TableLayout) -> Iterator[tuple[int, Sequence[object]]]:
    """Строки данных с заполненным номером кабеля: (индекс с 0, строка); пустые строки пропускаются."""
    for index in range(layout.data_start, len(rows)):
        row = rows[index]
        if clean(cell(row, layout.columns["number"])):
            yield index, row


def header_width(rows: Rows, layout: TableLayout) -> int:
    """Ширина таблицы: до последнего непустого заголовка в шапке, где бы ни стояли нужные столбцы."""
    width = 0
    for row in rows[: layout.data_start]:
        for index, value in enumerate(row):
            if clean(value):
                width = max(width, index + 1)
    return width
