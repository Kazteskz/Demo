"""Сравнение старой и новой редакции КЖ: какие ячейки нового КЖ выделить и какие кабели удалены или добавлены.

Правила восстановлены по ТЗ и эталону в docs/02 (Ред 17 = сравнение Ред 15 с Ред 16):
- сравнивается выбранный лист старого КЖ с выбранным листом нового, кабели сопоставляются по номеру;
- у найденного кабеля выделяется каждая изменившаяся ячейка, «Откуда»/«Куда» сравниваются только по номерам
  шкафов и приборов (наименование шкафа не участвует);
- скобки вокруг номера кабеля не учитываются: «(=D00-W1*)» и «=D00-W1*» — один кабель;
- у нового кабеля выделяется только номер; удалённые и новые кабели попадают в файл ошибок.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from app.core.issues import Issue, Severity, tag_file
from app.domain.kj.checks import check_duplicates, check_endpoints
from app.domain.kj.endpoint import parse_endpoint
from app.domain.kj.table import Rows, TableLayout, cable_rows, cell, header_width, locate_columns
from app.domain.kj.text import normalize, strip_brackets

DEFAULT_SHEET = "Вновь прокладываемый кабель"
OLD_LABEL = "Старый КЖ"
NEW_LABEL = "Новый КЖ"
ERRORS_TITLE = "Шкафы. Ошибки"
ERRORS_HEADERS = ("Строка", "№ кабеля", "Ошибка")
REMOVED = "Кабель удален"
ADDED = "Новый кабель"

# Объединённая область: (строка1, столбец1, строка2, столбец2), с 0, границы включительно
type CellRange = tuple[int, int, int, int]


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


def output_suffix(sheet: str) -> str:
    """Добавка к имени файла ошибок для не основного листа, чтобы результаты по разным листам не путались."""
    return "" if sheet == DEFAULT_SHEET else f" ({sheet})"


def _endpoint_key(value: object) -> str:
    """«Откуда»/«Куда» без наименования шкафа; если номер не найден — весь текст."""
    endpoint = parse_endpoint(value)
    return endpoint.designation if endpoint else normalize(value)


def _number_key(value: object) -> str:
    """Номер кабеля для сравнения: без внешних скобок."""
    return strip_brackets(normalize(value))


def _header(rows: Rows, layout: TableLayout, width: int) -> list[list[str]]:
    """Шапка таблицы в нормализованном виде — чтобы убедиться, что столбцы в двух КЖ совпадают."""
    return [[normalize(cell(row, i)).lower() for i in range(width)] for row in rows[: layout.data_start]]


def _check_cables(rows: Rows, layout: TableLayout, sheet: str, label: str) -> list[Issue]:
    """Номера шкафов и повторы номеров кабелей на листе; проблемы помечены файлом label."""
    issues = check_endpoints(rows, layout, sheet)
    issues += check_duplicates(
        rows,
        layout,
        sheet,
        "Повторы сравниваются по порядку: первый с первым, второй со вторым.",
        key=_number_key,
    )
    return tag_file(issues, label)


def plan(old: KjSheet, new: KjSheet) -> tuple[SheetPlan | None, list[Issue]]:
    """Проверяет оба листа и готовит сравнение; None, если сравнивать нельзя.

    Ошибки: нет таблицы (№ кабеля, Откуда, Куда), шапки различаются (столбцы сравниваются по порядку),
    номера шкафов не по правилам. Проблемы помечены файлом («Старый КЖ» / «Новый КЖ»).
    """
    old_layout, old_issues = locate_columns(old.rows, old.name)
    new_layout, new_issues = locate_columns(new.rows, new.name)
    if old_layout is None or new_layout is None:
        return None, tag_file(old_issues, OLD_LABEL) + tag_file(new_issues, NEW_LABEL)

    width = header_width(new.rows, new_layout)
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
    issues = _check_cables(old.rows, old_layout, old.name, OLD_LABEL)
    issues += _check_cables(new.rows, new_layout, new.name, NEW_LABEL)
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


def _cable_index(rows: Rows, layout: TableLayout) -> dict[str, list[int]]:
    """Номер кабеля → индексы строк с ним по порядку."""
    index: dict[str, list[int]] = {}
    for i, row in cable_rows(rows, layout):
        index.setdefault(_number_key(cell(row, layout.columns["number"])), []).append(i)
    return index


def _shown_number(rows: Rows, layout: TableLayout, row: int) -> str:
    """Номер кабеля для файла ошибок — как в своём КЖ."""
    return normalize(cell(rows[row], layout.columns["number"]))


def compare(sheet: SheetPlan, old: KjSheet, new: KjSheet) -> Comparison:
    """Сравнивает листы по плану из plan(). Повторяющиеся номера сопоставляются по порядку появления.

    В изменениях сначала удалённые кабели, затем новые (как в эталоне), внутри — по строкам.
    """
    old_grid, new_grid = _Grid(old), _Grid(new)
    old_index = _cable_index(old.rows, sheet.old)
    new_index = _cable_index(new.rows, sheet.new)
    endpoint_cols = {sheet.new.columns["from"], sheet.new.columns["to"]}
    keys = {sheet.new.columns["number"]: _number_key} | dict.fromkeys(endpoint_cols, _endpoint_key)
    marks: set[tuple[int, int]] = set()
    removed: list[CableChange] = []
    added: list[CableChange] = []

    for number, new_rows in new_index.items():
        old_rows = old_index.get(number, [])
        for k, new_row in enumerate(new_rows):
            if k >= len(old_rows):
                added.append(CableChange(new_row + 1, _shown_number(new.rows, sheet.new, new_row), ADDED))
                marks.add(new_grid.position(new_row, sheet.new.columns["number"]))
                continue
            for col in range(sheet.width):
                key = keys.get(col, normalize)
                if key(new_grid.value(new_row, col)) != key(old_grid.value(old_rows[k], col)):
                    marks.add(new_grid.position(new_row, col))

    for number, old_rows in old_index.items():
        for old_row in old_rows[len(new_index.get(number, [])) :]:
            removed.append(CableChange(old_row + 1, _shown_number(old.rows, sheet.old, old_row), REMOVED))

    def by_row(change: CableChange) -> int:
        """Порядок строк в своём файле."""
        return change.row

    return Comparison(highlights=marks, changes=sorted(removed, key=by_row) + sorted(added, key=by_row))
