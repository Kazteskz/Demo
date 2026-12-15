"""Кабели для схем из листа КЖ в Excel (результат этапа 1 или КЖ из Eplan): только номера со «*»."""

from app.core.issues import Issue, Severity
from app.domain.kj.table import Rows, cable_rows, cell, locate_columns
from app.domain.kj.text import clean
from app.domain.tools.kj.sks_scheme.journal import JournalCable, cable_number
from app.domain.tools.kj.sks_scheme.links import Cable

_COLUMNS: dict[str, tuple[str, ...]] = {
    "number": ("№ кабеля", "номер кабеля"),
    "brand": ("тип кабеля", "марка кабеля"),
    "cores": ("жильность x сечение", "жильность х сечение", "жильность"),
    "from": ("откуда", "от куда"),
    "to": ("куда",),
}
_TITLES = {
    "number": "Номер кабеля",
    "brand": "Тип кабеля",
    "cores": "Жильность X Сечение",
    "from": "Откуда",
    "to": "Куда",
}
_HINT = "Проверьте шапку таблицы: заголовки должны быть в первых строках листа."


def from_journal(cable: JournalCable) -> Cable:
    """Кабель этапа 1 (из PDF) в виде для схем."""
    return Cable(cable.number, cable.brand, cable.cores, cable.source, cable.target, cable.note)


def read_sheet(rows: Rows, sheet: str) -> tuple[list[Cable], list[Issue]]:
    """Кабели со «*» в номере (существующие пропускаются); ошибка, если нет столбцов или нет ни одного «*»."""
    layout, issues = locate_columns(rows, sheet, _COLUMNS, _TITLES, _HINT)
    if layout is None:
        return [], issues
    note_col = next(
        (
            index
            for row in rows[: layout.data_start]
            for index, value in enumerate(row)
            if clean(value).lower() == "примечание"
        ),
        None,
    )
    cables: list[Cable] = []
    for _, row in cable_rows(rows, layout):
        number = cable_number(clean(cell(row, layout.columns["number"])))
        if not number.endswith("*"):
            continue
        cables.append(
            Cable(
                number=number,
                brand=clean(cell(row, layout.columns["brand"])),
                cores=clean(cell(row, layout.columns["cores"])),
                source=clean(cell(row, layout.columns["from"])),
                target=clean(cell(row, layout.columns["to"])),
                note=clean(cell(row, note_col)) if note_col is not None else "",
            )
        )
    if not cables:
        issues.append(
            Issue(
                severity=Severity.ERROR,
                code="sks.no_new_cables",
                message=f"На листе «{sheet}» нет вновь прокладываемых кабелей (номеров со «*»): "
                "строить нечего.",
                sheet=sheet,
            )
        )
    return cables, issues
