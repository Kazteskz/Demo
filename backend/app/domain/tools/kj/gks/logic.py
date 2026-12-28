"""Групповая кабельная спецификация (ГСИКБ) по КЖ: листу Excel или PDF из EPLAN (чтение PDF — pdf.py).

Правила восстановлены по эталонам в docs/04 (оба листа совпадают построчно):
- кабель с примечанием «Существующий кабель» в спецификацию не входит (его не закупают);
- оптические патч-корды (жильность «…xFO») считаются поштучно по длинам: «<марка> <длина> м», кол-во — число
  кабелей этой длины; производитель SIEMENS у марок 6XV;
- остальные кабели группируются по «<марка> <жильность>», длины суммируются, кол-во — 1;
- одноволоконный кабель («1Г») — вдвое: для линии связи нужно два волокна (решение пользователя);
- кабель другого проекта («Новый каб.по проекту реконструкции КРУ-10кВ») не входит (решение пользователя);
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
    HEADER_SCAN_ROWS,
    Rows,
    TableLayout,
    cable_rows,
    cell,
    header_width,
    locate_columns,
)
from app.domain.kj.text import clean, strip_brackets
from app.domain.tools.kj.sks_scheme.journal import header_text

DEFAULT_SHEET = "Вновь прокладываемый кабель"
OUTPUT_SUFFIX = "ГСИКБ"
OUTPUT_HEADERS = ("№", "Тип кабеля", "Код заказа", "Завод-изготовитель", "Длина, м", "Кол-во, шт")
SIEMENS_PREFIX = "6XV"

GKS_COLUMNS: dict[str, tuple[str, ...]] = {
    "number": ("№ кабеля", "номер кабеля"),
    "brand": ("марка кабеля", "тип кабеля"),
    "cores": ("жильность х сечение", "жильность"),  # «х» — буква кириллицы, см. _plain_header
    "length": ("проект", "проектная"),
}
COLUMN_TITLES = {
    "number": "№ кабеля",
    "brand": "Марка кабеля",
    "cores": "Жильность x сечение",
    "length": "Длина (м), проект",
    "fact": "Длина (м), факт",
}
_OPTIONAL_COLUMNS: dict[str, tuple[str, ...]] = {"fact": ("факт", "действит."), "note": ("примечание",)}
_HEADER_HINT = "Нужен шаблонный КЖ: столбцы A–J, шапка в первых двух строках."
_EXISTING_RE = re.compile(r"существующ", re.IGNORECASE)
# Одноволоконный кабель: «ОВК-Б-нг(А)-HF-1Г LC-LC»
_SINGLE_FIBER_RE = re.compile(r"[-–—]\s*1Г\b", re.IGNORECASE)
# «Новый каб.по проекту реконструкции КРУ-10кВ»: кабель закупают по другому проекту
_OTHER_PROJECT_RE = re.compile(r"\bпо\s+(?:\w+\s+)?проекту\b", re.IGNORECASE)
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
class SpecCable:
    """Кабель КЖ для спецификации; row — строка Excel, None — кабель из PDF."""

    number: str
    brand: str
    cores: str
    length: float | None
    note: str
    row: int | None = None


@dataclass(frozen=True)
class GksLayout:
    """Разметка листа: обязательные столбцы и необязательные («факт», «Примечание»), если найдены."""

    table: TableLayout
    fact: int | None
    note: int | None


def output_name(source: str) -> str:
    """Имя результата по ТЗ: «<лист> ГСИКБ.xlsx»; для PDF вместо листа — имя файла."""
    return safe_name(f"{source} {OUTPUT_SUFFIX}.xlsx")


def _plain_header(value: object) -> str:
    """Заголовок для сравнения: без регистра, латинские двойники заменены («Tип кaбeля» из EPLAN)."""
    return header_text(clean(value))


def _optional_column(rows: Rows, data_start: int, variants: tuple[str, ...]) -> int | None:
    """Индекс столбца с одним из заголовков в шапке или None."""
    for row in rows[:data_start]:
        for index, value in enumerate(row):
            if _plain_header(value) in variants:
                return index
    return None


def is_existing(row: Sequence[object], layout: GksLayout) -> bool:
    """Существующий кабель (по «Примечанию»): в спецификацию не входит."""
    return layout.note is not None and is_existing_note(clean(cell(row, layout.note)))


def is_existing_note(note: str) -> bool:
    """Примечание существующего кабеля."""
    return bool(_EXISTING_RE.search(note))


def is_other_project_note(note: str) -> bool:
    """Примечание кабеля другого проекта; «Вновь прокладываемый…» — всегда свой."""
    return "вновь" not in note.lower() and bool(_OTHER_PROJECT_RE.search(note))


def is_included(cable: SpecCable) -> bool:
    """Входит ли кабель в спецификацию: не существующий и не из другого проекта."""
    return not is_existing_note(cable.note) and not is_other_project_note(cable.note)


def validate(rows: Rows, sheet: str) -> tuple[GksLayout | None, list[Issue]]:
    """Шапка, длины числом (без «-») и марка у каждого кабеля; данные правее шапки — предупреждение.

    Столбцы ищутся по заголовкам, поэтому их порядок не важен.
    """
    header = [[_plain_header(value) for value in row] for row in rows[:HEADER_SCAN_ROWS]]
    table, issues = locate_columns(header, sheet, GKS_COLUMNS, COLUMN_TITLES, _HEADER_HINT)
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


def read_cables(rows: Rows, layout: GksLayout) -> list[SpecCable]:
    """Кабели листа; вызывается только после validate без ошибок."""
    columns = layout.table.columns
    return [
        SpecCable(
            number=strip_brackets(clean(cell(row, columns["number"]))),
            brand=clean(cell(row, columns["brand"])),
            cores=clean(cell(row, columns["cores"])),
            length=parse_length(cell(row, columns["length"])),
            note="" if layout.note is None else clean(cell(row, layout.note)),
            row=index + 1,
        )
        for index, row in cable_rows(rows, layout.table)
    ]


def check_cables(cables: Sequence[SpecCable], sheet: str | None = None) -> list[Issue]:
    """Что в спецификации проверить инженеру. Ошибка — ни один кабель не входит (строить нечего).

    Предупреждения: кабель другого проекта (не входит); пустая длина; кабель без «*» и без «Существующий»
    в примечании, если новые в журнале отмечены «*».
    """
    included = [c for c in cables if is_included(c)]
    if not included:
        return [
            Issue(
                severity=Severity.ERROR,
                code="gks.no_cables",
                message="В кабельном журнале нет кабелей для спецификации (только существующие, "
                "из другого проекта или пусто): строить нечего.",
                sheet=sheet,
            )
        ]
    marked = any(c.number.endswith("*") for c in included)
    issues: list[Issue] = []

    def warn(cable: SpecCable, code: str, column: str, message: str, value: str) -> None:
        """Предупреждение о кабеле."""
        issues.append(
            Issue(
                severity=Severity.WARNING,
                code=code,
                message=message,
                sheet=sheet,
                row=cable.row,
                column=column,
                value=value,
            )
        )

    for cable in cables:
        if is_other_project_note(cable.note) and not is_existing_note(cable.note):
            warn(
                cable,
                "gks.other_project",
                COLUMN_TITLES["number"],
                "Кабель другого проекта (по примечанию): в спецификацию не входит.",
                f"{cable.number} ({cable.note})",
            )
    for cable in included:
        if cable.length is None:
            warn(
                cable,
                "gks.no_length",
                COLUMN_TITLES["length"],
                "Не указана проектная длина кабеля: в спецификации она посчитана как 0 м. "
                "Впишите длину в КЖ.",
                cable.number,
            )
        if marked and not cable.number.endswith("*") and "вновь" not in cable.note.lower():
            warn(
                cable,
                "gks.unmarked",
                COLUMN_TITLES["number"],
                "Номер кабеля без «*», но в примечании не указано «Существующий кабель»: кабель вошёл в "
                "спецификацию. Если закупать его не нужно, отметьте его в КЖ как существующий.",
                f"{cable.number} ({cable.note or 'без примечания'})",
            )
    return issues


def build(cables: Sequence[SpecCable]) -> list[SpecRow]:
    """Строки спецификации по кабелям; не входящие пропускаются, одноволоконные — вдвое."""
    pieces: dict[tuple[str, float], int] = {}
    totals: dict[str, float] = {}
    for cable in cables:
        if not is_included(cable):
            continue
        factor = 2 if _SINGLE_FIBER_RE.search(cable.brand) else 1
        cores = cable.cores.replace(".", ",")
        length = cable.length or 0.0
        if _FIBER_RE.search(cores):
            pieces[(cable.brand, length)] = pieces.get((cable.brand, length), 0) + factor
        else:
            key = f"{cable.brand} {cores}".strip()
            totals[key] = totals.get(key, 0.0) + length * factor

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
