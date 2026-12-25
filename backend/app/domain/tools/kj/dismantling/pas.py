"""Перечень кабелей нового проекта PAS (PDF или Excel): какие кабели новые, а какие остаются в работе."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from app.core.issues import Issue, Severity
from app.domain.kj.table import HEADER_SCAN_ROWS, Rows, cell, locate_columns
from app.domain.kj.text import clean
from app.domain.tools.kj.dismantling.address import cable_key, cable_tail
from app.domain.tools.kj.sks_scheme.journal import PageTables, cable_number, header_text, read_cables
from app.domain.tools.kj.sks_scheme.links import is_dismantled

_NEW_RE = re.compile(r"\bвновь\b", re.IGNORECASE)
_EXISTING_RE = re.compile(r"существующ", re.IGNORECASE)
_NUMBER_TITLES = ("номер кабеля", "№ кабеля", "обозначение кабеля")
_COLUMNS: dict[str, tuple[str, ...]] = {
    "number": _NUMBER_TITLES,
    "from": ("откуда", "от куда"),
    "to": ("куда",),
}
_OPTIONAL = {
    "brand": ("тип", "тип кабеля", "марка"),
    "cores": ("сечение", "жильность", "жильность х сечение"),
    "note": ("примечание",),
}
_TITLES = {"number": "Номер кабеля", "from": "Откуда", "to": "Куда"}
_HINT = "Нужен лист «Перечень кабелей» нового проекта (=KAB)."


@dataclass(frozen=True)
class PasCable:
    """Кабель нового проекта: номер как в файле, марка, сечение, концы, примечание."""

    number: str
    brand: str
    cores: str
    source: str
    target: str
    note: str


@dataclass
class PasList:
    """Кабели нового проекта по ключу номера: новые (со «*» или «вновь») и остающиеся."""

    new: dict[str, PasCable] = field(default_factory=dict)
    keep: dict[str, PasCable] = field(default_factory=dict)

    def replacement(self, line: str) -> PasCable | None:
        """Новый кабель линии («W1R» → «=D00-W1R01*») или None."""
        prefix = line.upper()
        return next((c for key, c in self.new.items() if prefix and cable_tail(key).startswith(prefix)), None)


def is_cable_page(text: str) -> bool:
    """Страница PDF с перечнем кабелей: по тексту без пробелов, латинские двойники букв не мешают."""
    plain = header_text(text).replace(" ", "")
    return all(mark in plain for mark in ("номер", "откуда", "куда", "длина(м)"))


def _split(cables: Sequence[PasCable]) -> tuple[PasList | None, list[Issue]]:
    """Делит кабели на новые и остающиеся. «*» у «существующего» и повтор номера — предупреждения."""
    result = PasList()
    issues: list[Issue] = []

    def warn(code: str, message: str, value: str) -> None:
        issues.append(Issue(severity=Severity.WARNING, code=code, message=message, value=value))

    for cable in cables:
        if is_dismantled(cable.note):
            warn(
                "pas.dismantled",
                "Кабель в новом проекте помечен как демонтируемый: в сверке не участвует.",
                cable.number,
            )
            continue
        star = cable.number.rstrip(")").endswith("*")
        existing = bool(_EXISTING_RE.search(cable.note))
        if star and existing:
            warn(
                "pas.contradiction",
                "Номер со «*», а в примечании «существующий»: кабель считается новым.",
                cable.number,
            )
        new = star or (bool(_NEW_RE.search(cable.note)) and not existing)
        target, other = (result.new, result.keep) if new else (result.keep, result.new)
        key = cable_key(cable.number)
        if key in other:
            warn(
                "pas.both",
                "В новом проекте кабель есть и как новый, и как существующий: старый остаётся.",
                cable.number,
            )
        target.setdefault(key, cable)
    if not result.new and not result.keep:
        message = (
            "В новом проекте не найдено ни одного кабеля. Проверьте, что загружен проект с перечнем кабелей."
        )
        return None, [*issues, Issue(severity=Severity.ERROR, code="pas.empty", message=message)]
    return result, issues


def from_pages(pages: Sequence[PageTables]) -> tuple[PasList | None, list[Issue]]:
    """Перечень из таблиц PDF (только страницы is_cable_page)."""
    cables, issues = read_cables(pages)
    if any(i.severity is Severity.ERROR for i in issues):
        return None, issues
    # Длина на сверку не влияет
    issues = [i for i in issues if i.code != "pdf.length"]
    result, split_issues = _split(
        [PasCable(c.number, c.brand, c.cores, c.source, c.target, c.note) for c in cables]
    )
    return result, issues + split_issues


def _sheet_cables(rows: Rows, name: str) -> tuple[list[PasCable] | None, list[Issue]]:
    """Кабели листа Excel; None — на листе нет таблицы кабелей. «Марка кабеля» — номер, если номера нет."""
    header = [[header_text(clean(value)) for value in row] for row in rows[:HEADER_SCAN_ROWS]]
    layout, issues = locate_columns(header, name, _COLUMNS, _TITLES, _HINT)
    if layout is None:
        columns = _COLUMNS | {"number": ("марка кабеля", "кабель")}
        layout, _ = locate_columns(header, name, columns, _TITLES, _HINT)
    if layout is None:
        return None, issues
    columns = dict(layout.columns)
    for key, titles in _OPTIONAL.items():
        found = next(
            (c for row in header for c, v in enumerate(row) if v in titles and c not in columns.values()),
            None,
        )
        if found is not None:
            columns[key] = found

    def value(row: Sequence[object], key: str) -> str:
        return clean(cell(row, columns[key])) if key in columns else ""

    cables = [
        PasCable(number, *(value(row, key) for key in ("brand", "cores", "from", "to", "note")))
        for row in rows[layout.data_start :]
        if (number := cable_number(value(row, "number"))).lstrip("(").startswith(("=", "W"))
    ]
    return cables, []


def from_sheets(sheets: Mapping[str, Rows]) -> tuple[PasList | None, list[Issue]]:
    """Перечень из книги Excel: со всех листов, где есть таблица кабелей; нет ни одного — ошибка."""
    cables: list[PasCable] = []
    problems: list[Issue] = []
    found = False
    for name, rows in sheets.items():
        got, issues = _sheet_cables(rows, name)
        if got is None:
            problems += issues
        else:
            found = True
            cables += got
    return _split(cables) if found else (None, problems)
