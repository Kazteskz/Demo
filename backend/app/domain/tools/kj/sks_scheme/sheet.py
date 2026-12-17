"""Кабели для схем из листа КЖ в Excel (результат этапа 1 или КЖ из Eplan): новые (номера со «*»)
и существующие.
Длина — из столбца «проект» (вторая строка шапки «Длина (м)»), если он есть."""

from app.core.issues import Issue, Severity
from app.domain.kj.table import Rows, cable_rows, cell, locate_columns
from app.domain.kj.text import clean
from app.domain.tools.kj.sks_scheme.journal import JournalCable, cable_number, parse_length
from app.domain.tools.kj.sks_scheme.links import Cable, is_dismantled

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
    return Cable(
        cable.number, cable.brand, cable.cores, cable.source, cable.target, cable.note, _number(cable.length)
    )


def _number(value: float | str | None) -> float | None:
    """Длина числом; текст и пусто — None."""
    return float(value) if isinstance(value, int | float) else None


def _header_col(rows: Rows, data_start: int, title: str) -> int | None:
    """Столбец, в шапке которого (над данными) есть ячейка с текстом title; None — нет."""
    return next(
        (
            index
            for row in rows[:data_start]
            for index, value in enumerate(row)
            if clean(value).lower() == title
        ),
        None,
    )


def read_sheet(rows: Rows, sheet: str) -> tuple[list[Cable], list[Issue]]:
    """Все кабели листа с номером; ошибка, если нет столбцов или выводить на схемы нечего (нет кабелей или
    все демонтируемые)."""
    layout, issues = locate_columns(rows, sheet, _COLUMNS, _TITLES, _HINT)
    if layout is None:
        return [], issues
    note_col = _header_col(rows, layout.data_start, "примечание")
    length_col = _header_col(rows, layout.data_start, "проект")
    cables: list[Cable] = []
    for _, row in cable_rows(rows, layout):
        number = cable_number(clean(cell(row, layout.columns["number"])))
        source = clean(cell(row, layout.columns["from"]))
        target = clean(cell(row, layout.columns["to"]))
        if not number or not (source or target or clean(cell(row, layout.columns["brand"]))):
            continue  # пустая строка или заголовок группы в столбце номера
        cables.append(
            Cable(
                number=number,
                brand=clean(cell(row, layout.columns["brand"])),
                cores=clean(cell(row, layout.columns["cores"])),
                source=source,
                target=target,
                note=clean(cell(row, note_col)) if note_col is not None else "",
                length=_number(parse_length(clean(cell(row, length_col))))
                if length_col is not None
                else None,
            )
        )
    if all(is_dismantled(c.note) for c in cables):
        issues.append(
            Issue(
                severity=Severity.ERROR,
                code="sks.no_cables",
                message=f"На листе «{sheet}» нет новых и существующих кабелей (только демонтируемые "
                "или пусто): строить нечего.",
                sheet=sheet,
            )
        )
    return cables, issues
