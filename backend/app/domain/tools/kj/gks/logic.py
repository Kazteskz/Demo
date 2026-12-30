"""Групповая кабельная спецификация (ГКС): чтение листа КЖ в Excel и отбор кабелей по «Примечанию».

Чтение PDF — pdf.py, строки спецификации — spec.py, чертёж — drawing.py. Правила отбора (инженер меняет его
галочками перед запуском): по умолчанию не входят существующие кабели, кабели другого проекта («Новый каб.по
проекту реконструкции КРУ-10кВ», номер с «**») и демонтируемые среди прочих; журнал только из демонтируемых
входит целиком.
"""

import re
from collections import Counter
from collections.abc import Collection, Sequence
from dataclasses import dataclass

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
from app.domain.tools.kj.sks_scheme.links import is_dismantled

DEFAULT_SHEET = "Вновь прокладываемый кабель"
NO_NOTE = "Без примечания"
STARS_NOTE = " (номер с «**»)"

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
# «Новый каб.по проекту реконструкции КРУ-10кВ»: кабель закупают по другому проекту
_OTHER_PROJECT_RE = re.compile(r"\bпо\s+(?:\w+\s+)?проекту\b", re.IGNORECASE)
# Другие приметы чужого проекта из ТЗ
_FOREIGN_RE = re.compile(r"сторонн|КРУ-10\s*кВ", re.IGNORECASE)


@dataclass(frozen=True)
class SpecCable:
    """Кабель КЖ для спецификации; row — строка Excel, None — кабель из PDF."""

    number: str
    brand: str
    cores: str
    length: float | None
    note: str
    row: int | None = None
    # Проблемы чтения кабеля, который по умолчанию не входит: важны, только если инженер его включит
    doubts: tuple[Issue, ...] = ()


@dataclass(frozen=True)
class GksLayout:
    """Разметка листа: обязательные столбцы и необязательные («факт», «Примечание»), если найдены."""

    table: TableLayout
    fact: int | None
    note: int | None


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


def note_group(cable: SpecCable) -> str:
    """Группа кабеля в форме — его примечание. Номер с «**» — отдельной группой: это кабель другого проекта,
    даже если примечание говорит иначе."""
    note = " ".join(cable.note.split()) or NO_NOTE
    foreign = is_existing_note(note) or _is_other_project(note)
    return f"{note}{STARS_NOTE}" if cable.number.endswith("**") and not foreign else note


def _is_other_project(group: str) -> bool:
    """Примечание (группа) кабеля другого проекта."""
    if group.endswith(STARS_NOTE):
        return True
    return is_other_project_note(group) or ("вновь" not in group.lower() and bool(_FOREIGN_RE.search(group)))


@dataclass(frozen=True)
class NoteGroup:
    """Кабели с одним примечанием; default — входят в спецификацию, если инженер не решил иначе."""

    name: str
    count: int
    default: bool


def note_groups(cables: Sequence[SpecCable]) -> list[NoteGroup]:
    """Все группы журнала: сначала входящие по умолчанию, внутри — по числу кабелей."""
    present = [c for c in cables if not is_existing_note(c.note)]
    mixed = any(not is_dismantled(c.note) for c in present)
    counts = Counter(note_group(c) for c in cables)
    groups = [
        NoteGroup(
            name,
            count,
            not is_existing_note(name)
            and not _is_other_project(name)
            and not (mixed and is_dismantled(name)),
        )
        for name, count in counts.items()
    ]
    return sorted(groups, key=lambda g: (not g.default, -g.count, g.name))


def default_groups(cables: Sequence[SpecCable]) -> list[str]:
    """Имена групп, входящих по умолчанию."""
    return [g.name for g in note_groups(cables) if g.default]


def select(cables: Sequence[SpecCable], groups: Collection[str]) -> list[SpecCable]:
    """Кабели отмеченных групп."""
    return [c for c in cables if note_group(c) in groups]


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


def _warning(cable: SpecCable, code: str, column: str, message: str, value: str, sheet: str | None) -> Issue:
    """Предупреждение о кабеле."""
    return Issue(
        severity=Severity.WARNING,
        code=code,
        message=message,
        sheet=sheet,
        row=cable.row,
        column=COLUMN_TITLES[column],
        value=value,
    )


def _check_included(cables: Sequence[SpecCable], marked: bool, sheet: str | None) -> list[Issue]:
    """Сомнения о входящих кабелях: пустая длина; нет ни «*», ни пояснения, хотя новые отмечены «*»."""
    issues: list[Issue] = []
    for cable in cables:
        issues += cable.doubts
        if cable.length is None and not any(i.code == "length.not_number" for i in cable.doubts):
            message = (
                "Не указана проектная длина кабеля: в спецификации она посчитана как 0 м. Впишите длину в КЖ."
            )
            issues.append(_warning(cable, "gks.no_length", "length", message, cable.number, sheet))
        note = cable.note.lower()
        plain = "вновь" not in note and not is_existing_note(note)
        if marked and plain and not cable.number.endswith("*"):
            message = (
                "Номер кабеля без «*», но в примечании не указано «Существующий кабель»: кабель вошёл в "
                "спецификацию. Если закупать его не нужно, отметьте его в КЖ как существующий."
            )
            value = f"{cable.number} ({cable.note or 'без примечания'})"
            issues.append(_warning(cable, "gks.unmarked", "number", message, value, sheet))
    return issues


def check_cables(cables: Sequence[SpecCable], sheet: str | None = None) -> list[Issue]:
    """Проверка до запуска: сомнения о кабелях, входящих по умолчанию. Ошибка — кабелей в журнале нет."""
    if not cables:
        message = "В кабельном журнале нет кабелей: спецификацию строить не из чего."
        return [Issue(severity=Severity.ERROR, code="gks.no_cables", message=message, sheet=sheet)]
    included = select(cables, default_groups(cables))
    if not included:
        message = (
            "В журнале только кабели, которые обычно не закупают (существующие или из другого проекта). "
            "Отметьте в параметрах, какие из них нужны в спецификации."
        )
        return [Issue(severity=Severity.WARNING, code="gks.no_new", message=message, sheet=sheet)]
    return _check_included(included, any(c.number.endswith("*") for c in included), sheet)


def selection_issues(
    cables: Sequence[SpecCable], groups: Collection[str], sheet: str | None = None
) -> list[Issue]:
    """Предупреждения о выборе инженера, рядом с результатом: что не вошло (кроме существующих кабелей и того,
    что инженер снял сам) и сомнения о кабелях, которые он добавил к входящим по умолчанию."""
    defaults = default_groups(cables)
    issues: list[Issue] = []
    for cable in cables:
        group = note_group(cable)
        if group in groups or group in defaults or is_existing_note(cable.note):
            continue
        value = f"{cable.number} ({cable.note})" if cable.note else cable.number
        if _is_other_project(group):
            message = "Кабель другого проекта: в спецификацию не вошёл."
            issues.append(_warning(cable, "gks.other_project", "number", message, value, sheet))
        else:
            message = "Демонтируемый кабель (по примечанию) в спецификацию не вошёл."
            issues.append(_warning(cable, "gks.dismantled", "number", message, value, sheet))
    added = [c for c in select(cables, groups) if note_group(c) not in defaults]
    return issues + _check_included(added, False, sheet)  # без «*» — так и задумано: включил инженер
