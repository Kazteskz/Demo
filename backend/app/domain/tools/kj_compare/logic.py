"""Сравнение старой и новой редакции КЖ: какие ячейки нового КЖ выделить и какие кабели удалены или добавлены.

Правила восстановлены по ТЗ и эталону в docs/02 (Ред 17 = сравнение Ред 15 с Ред 16):
- сравнивается выбранный лист старого КЖ с выбранным листом нового, кабели сопоставляются по номеру;
- у найденного кабеля выделяется каждая изменившаяся ячейка, «Откуда»/«Куда» сравниваются только по номерам
  шкафов и приборов (наименование шкафа не участвует);
- у нового кабеля выделяется только номер; удалённые и новые кабели попадают в файл ошибок.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.core.issues import Issue, Severity
from app.domain.kj.checks import CellRef, check_endpoint
from app.domain.kj.endpoint import parse_endpoint
from app.domain.kj.table import COLUMN_TITLES, Rows, TableLayout, cell, locate_columns

DEFAULT_SHEET = "Вновь прокладываемый кабель"
OLD_LABEL = "Старый КЖ"
NEW_LABEL = "Новый КЖ"
KJ_TITLE = "Кабельный журнал"
ERRORS_TITLE = "Шкафы. Ошибки"
ERRORS_HEADERS = ("Строка", "№ кабеля", "Ошибка")
REMOVED = "Кабель удален"
ADDED = "Новый кабель"

# Объединённая область: (строка1, столбец1, строка2, столбец2), с 0, границы включительно
type CellRange = tuple[int, int, int, int]

_INVISIBLE_RE = re.compile(r"[\u200b-\u200f\u2060\ufeff]")
_SPACES_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class KjSheet:
    """Лист КЖ: имя, строки значений с A1 и объединённые ячейки."""

    name: str
    rows: Rows
    merged: Sequence[CellRange] = ()


@dataclass(frozen=True)
class SheetPlan:
    """Разметка таблицы в обоих листах и ширина сравниваемой области (число столбцов)."""

    old: TableLayout
    new: TableLayout
    width: int


@dataclass(frozen=True)
class CableChange:
    """Строка файла ошибок: кабель есть только в одной редакции. row — строка Excel в своём файле."""

    row: int
    number: str
    error: str


@dataclass(frozen=True)
class Comparison:
    """Итог сравнения: ячейки листа нового КЖ для заливки (строка, столбец; с 0) и список изменений."""

    highlights: set[tuple[int, int]]
    changes: list[CableChange]


def normalize_text(value: object) -> str:
    """Значение для сравнения: без невидимых символов и лишних пробелов; 9, 9.0 и «9» равны."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return _SPACES_RE.sub(" ", _INVISIBLE_RE.sub("", str(value))).strip()


def output_suffix(sheet: str) -> str:
    """Добавка к имени файла ошибок для не основного листа, чтобы результаты по разным листам не путались."""
    return "" if sheet == DEFAULT_SHEET else f" ({sheet})"


def _endpoint_key(value: object) -> str:
    """«Откуда»/«Куда» без наименования шкафа; если номер не найден — весь текст."""
    endpoint = parse_endpoint(value)
    return endpoint.designation if endpoint else normalize_text(value)


def _header_width(rows: Rows, layout: TableLayout) -> int:
    """Ширина таблицы: до последнего непустого заголовка в шапке (данные правее не сравниваются)."""
    width = 0
    for row in rows[: layout.data_start]:
        for index, value in enumerate(row):
            if normalize_text(value):
                width = max(width, index + 1)
    return width


def _header(rows: Rows, layout: TableLayout, width: int) -> list[list[str]]:
    """Шапка таблицы в нормализованном виде — чтобы убедиться, что столбцы в двух КЖ совпадают."""
    return [[normalize_text(cell(row, i)).lower() for i in range(width)] for row in rows[: layout.data_start]]


def _tag(issues: list[Issue], label: str) -> list[Issue]:
    """Помечает проблемы именем входного файла."""
    return [issue.model_copy(update={"file": label}) for issue in issues]


def _check_cables(rows: Rows, layout: TableLayout, sheet: str) -> list[Issue]:
    """Номера шкафов в «Откуда»/«Куда» и повторы номеров кабелей на листе."""
    issues: list[Issue] = []
    seen: dict[str, int] = {}
    for index in range(layout.data_start, len(rows)):
        row = rows[index]
        number = normalize_text(cell(row, layout.columns["number"]))
        if not number:
            continue
        for key in ("from", "to"):
            ref = CellRef(sheet=sheet, row=index + 1, column=COLUMN_TITLES[key])
            issues += check_endpoint(cell(row, layout.columns[key]), ref)
        if number in seen:
            issues.append(
                Issue(
                    severity=Severity.WARNING,
                    code="kj.duplicate_cable",
                    message=f"Кабель «{number}» уже встречался в строке {seen[number]}. Повторы сравниваются "
                    "по порядку: первый с первым, второй со вторым.",
                    sheet=sheet,
                    row=index + 1,
                    column=COLUMN_TITLES["number"],
                    value=number,
                )
            )
        else:
            seen[number] = index + 1
    return issues


def plan(old: KjSheet, new: KjSheet) -> tuple[SheetPlan | None, list[Issue]]:
    """Проверяет оба листа и готовит сравнение; None, если сравнивать нельзя.

    Ошибки: нет таблицы (№ кабеля, Откуда, Куда), шапки различаются (столбцы сравниваются по порядку),
    номера шкафов не по правилам. Проблемы помечены файлом («Старый КЖ» / «Новый КЖ»).
    """
    old_layout, old_issues = locate_columns(old.rows, old.name)
    new_layout, new_issues = locate_columns(new.rows, new.name)
    if old_layout is None or new_layout is None:
        return None, _tag(old_issues, OLD_LABEL) + _tag(new_issues, NEW_LABEL)

    width = _header_width(new.rows, new_layout)
    if _header(new.rows, new_layout, width) != _header(old.rows, old_layout, width):
        return None, [
            Issue(
                severity=Severity.ERROR,
                code="compare.header_mismatch",
                message=f"Шапка таблицы на листе «{old.name}» старого КЖ и на листе «{new.name}» нового "
                "различается. Столбцы сравниваются по порядку, поэтому шапка (первые строки до данных) "
                "должна совпадать. Проверьте, что выбраны нужные листы.",
            )
        ]
    issues = _tag(_check_cables(old.rows, old_layout, old.name), OLD_LABEL)
    issues += _tag(_check_cables(new.rows, new_layout, new.name), NEW_LABEL)
    return SheetPlan(old=old_layout, new=new_layout, width=width), issues


class _Grid:
    """Значения листа с учётом объединённых ячеек: любая ячейка области читается как её левая верхняя."""

    def __init__(self, sheet: KjSheet) -> None:
        self.rows = sheet.rows
        self.anchor: dict[tuple[int, int], tuple[int, int]] = {}
        for r1, c1, r2, c2 in sheet.merged:
            for r in range(r1, r2 + 1):
                for c in range(c1, c2 + 1):
                    self.anchor[(r, c)] = (r1, c1)

    def position(self, row: int, col: int) -> tuple[int, int]:
        """Видимая ячейка: левая верхняя ячейка объединения или сама ячейка."""
        return self.anchor.get((row, col), (row, col))

    def value(self, row: int, col: int) -> object:
        """Значение ячейки, как его видит инженер в Excel."""
        r, c = self.position(row, col)
        return cell(self.rows[r], c) if r < len(self.rows) else None


def _cable_rows(rows: Rows, layout: TableLayout) -> dict[str, list[int]]:
    """Номер кабеля → индексы строк с ним по порядку (пустые номера пропускаются)."""
    index: dict[str, list[int]] = {}
    for i in range(layout.data_start, len(rows)):
        number = normalize_text(cell(rows[i], layout.columns["number"]))
        if number:
            index.setdefault(number, []).append(i)
    return index


def compare(sheet: SheetPlan, old: KjSheet, new: KjSheet) -> Comparison:
    """Сравнивает листы по плану из plan(). Повторяющиеся номера сопоставляются по порядку появления.

    В изменениях сначала удалённые кабели, затем новые (как в эталоне), внутри — по строкам.
    """
    old_grid, new_grid = _Grid(old), _Grid(new)
    old_index = _cable_rows(old.rows, sheet.old)
    new_index = _cable_rows(new.rows, sheet.new)
    endpoint_cols = {sheet.new.columns["from"], sheet.new.columns["to"]}
    marks: set[tuple[int, int]] = set()
    removed: list[CableChange] = []
    added: list[CableChange] = []

    for number, new_rows in new_index.items():
        old_rows = old_index.get(number, [])
        for k, new_row in enumerate(new_rows):
            if k >= len(old_rows):
                added.append(CableChange(new_row + 1, number, ADDED))
                marks.add(new_grid.position(new_row, sheet.new.columns["number"]))
                continue
            for col in range(sheet.width):
                key = _endpoint_key if col in endpoint_cols else normalize_text
                if key(new_grid.value(new_row, col)) != key(old_grid.value(old_rows[k], col)):
                    marks.add(new_grid.position(new_row, col))

    for number, old_rows in old_index.items():
        for old_row in old_rows[len(new_index.get(number, [])) :]:
            removed.append(CableChange(old_row + 1, number, REMOVED))

    def by_row(change: CableChange) -> int:
        """Порядок строк в своём файле."""
        return change.row

    return Comparison(highlights=marks, changes=sorted(removed, key=by_row) + sorted(added, key=by_row))
