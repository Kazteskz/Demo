"""Групповая кабельная спецификация (ГСИКБ) по листу КЖ.

Правила восстановлены по эталонам в docs/04 (оба листа совпадают построчно):
- кабель с примечанием «Существующий кабель» в спецификацию не входит (его не закупают);
- оптические патч-корды (жильность «…xFO») считаются поштучно по длинам: «<марка> <длина> м», кол-во — число
  кабелей этой длины; производитель SIEMENS у марок 6XV;
- остальные кабели группируются по «<марка> <жильность>», длины суммируются, кол-во — 1;
- пустая длина — 0 м; в жильности десятичная точка заменяется запятой («10x1.5» → «10x1,5»);
- сначала патч-корды (по марке и длине), затем остальные по алфавиту.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.core.filenames import safe_name
from app.core.issues import Issue, Severity
from app.domain.kj.checks import CellRef, check_length, parse_length
from app.domain.kj.table import (
    Rows,
    TableLayout,
    cable_rows,
    cell,
    header_width,
    locate_columns,
    normalize_header,
)
from app.domain.kj.text import clean

DEFAULT_SHEET = "Вновь прокладываемый кабель"
OUTPUT_SUFFIX = "ГСИКБ"
OUTPUT_HEADERS = ("№", "Тип кабеля", "Код заказа", "Завод-изготовитель", "Длина, м", "Кол-во, шт")
SIEMENS_PREFIX = "6XV"

GKS_COLUMNS: dict[str, tuple[str, ...]] = {
    "number": ("№ кабеля", "номер кабеля"),
    "brand": ("марка кабеля",),
    "cores": ("жильность x сечение", "жильность х сечение", "жильность"),
    "length": ("проект",),
}
COLUMN_TITLES = {
    "number": "№ кабеля",
    "brand": "Марка кабеля",
    "cores": "Жильность x сечение",
    "length": "Длина (м), проект",
    "fact": "Длина (м), факт",
}
_OPTIONAL_COLUMNS: dict[str, tuple[str, ...]] = {"fact": ("факт",), "note": ("примечание",)}
_HEADER_HINT = "Нужен шаблонный КЖ: столбцы A–J, шапка в первых двух строках."
_EXISTING_RE = re.compile(r"существующ", re.IGNORECASE)
_FIBER_RE = re.compile(r"FO\b", re.IGNORECASE)


@dataclass(frozen=True)
class SpecRow:
    """Строка спецификации; manufacturer и order_code пустые, если неизвестны."""

    cable_type: str
    order_code: str
    manufacturer: str
    length: float
    quantity: int


@dataclass(frozen=True)
class GksLayout:
    """Разметка листа: обязательные столбцы и необязательные («факт», «Примечание»), если найдены."""

    table: TableLayout
    fact: int | None
    note: int | None


def output_name(sheet: str) -> str:
    """Имя результата по ТЗ: «<лист> ГСИКБ.xlsx»."""
    return safe_name(f"{sheet} {OUTPUT_SUFFIX}.xlsx")


def _optional_column(rows: Rows, data_start: int, variants: tuple[str, ...]) -> int | None:
    """Индекс столбца с одним из заголовков в шапке или None."""
    for row in rows[:data_start]:
        for index, value in enumerate(row):
            if normalize_header(value) in variants:
                return index
    return None


def is_existing(row: Sequence[object], layout: GksLayout) -> bool:
    """Существующий кабель (по «Примечанию»): в спецификацию не входит."""
    return layout.note is not None and bool(_EXISTING_RE.search(clean(cell(row, layout.note))))


def validate(rows: Rows, sheet: str) -> tuple[GksLayout | None, list[Issue]]:
    """Шапка, длины числом (без «-») и марка у каждого кабеля; данные правее шапки — предупреждение.

    Столбцы ищутся по заголовкам, поэтому их порядок не важен.
    """
    table, issues = locate_columns(rows, sheet, GKS_COLUMNS, COLUMN_TITLES, _HEADER_HINT)
    if table is None:
        return None, issues
    layout = GksLayout(
        table=table,
        fact=_optional_column(rows, table.data_start, _OPTIONAL_COLUMNS["fact"]),
        note=_optional_column(rows, table.data_start, _OPTIONAL_COLUMNS["note"]),
    )

    width = header_width(rows, table)
    outside: list[int] = []
    for index, row in cable_rows(rows, table):
        excel_row = index + 1
        for key, col in (("length", table.columns["length"]), ("fact", layout.fact)):
            if col is not None:
                issues += check_length(cell(row, col), CellRef(sheet, excel_row, COLUMN_TITLES[key]))
        if not is_existing(row, layout) and not clean(cell(row, table.columns["brand"])):
            issues.append(
                Issue(
                    severity=Severity.ERROR,
                    code="gks.no_brand",
                    message="Не указана марка кабеля: без неё кабель не попадёт в спецификацию.",
                    sheet=sheet,
                    row=excel_row,
                    column=COLUMN_TITLES["brand"],
                )
            )
        if any(clean(v) for v in row[width:]):
            outside.append(excel_row)

    for excel_row in outside:
        issues.append(
            Issue(
                severity=Severity.WARNING,
                code="gks.outside_table",
                message="Заполнены ячейки правее последнего столбца шапки. В спецификацию они не попадают; "
                "по ТЗ данных вне таблицы быть не должно.",
                sheet=sheet,
                row=excel_row,
            )
        )
    return layout, issues


def _format_number(value: float) -> str:
    """1.5 → «1.5», 7.0 → «7» (как в эталоне)."""
    return str(int(value)) if value.is_integer() else str(value)


def build(rows: Rows, layout: GksLayout) -> list[SpecRow]:
    """Строки спецификации; вызывается только после validate без ошибок."""
    table = layout.table
    pieces: dict[tuple[str, float], int] = {}
    totals: dict[str, float] = {}
    for _, row in cable_rows(rows, table):
        if is_existing(row, layout):
            continue
        brand = clean(cell(row, table.columns["brand"]))
        cores = clean(cell(row, table.columns["cores"])).replace(".", ",")
        length = parse_length(cell(row, table.columns["length"])) or 0.0
        if _FIBER_RE.search(cores):
            pieces[(brand, length)] = pieces.get((brand, length), 0) + 1
        else:
            key = f"{brand} {cores}".strip()
            totals[key] = totals.get(key, 0.0) + length

    result = [
        SpecRow(
            cable_type=f"{brand} {_format_number(length)} м",
            order_code="",
            manufacturer="SIEMENS" if brand.upper().startswith(SIEMENS_PREFIX) else "",
            length=length,
            quantity=count,
        )
        for (brand, length), count in sorted(pieces.items())
    ]
    result += [
        SpecRow(cable_type=t, order_code="", manufacturer="", length=round(total, 3), quantity=1)
        for t, total in sorted(totals.items())
    ]
    return result
