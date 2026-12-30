"""Кабели КЖ из листа Excel: результат этапа 1, КЖ из Eplan или PDF, переведённый в Excel.

Столбцы ищутся по заголовкам (латинские двойники букв в них не мешают); длины, кол-во жил, примечание и
монтажная единица необязательны.
"""

from collections.abc import Sequence

from app.core.issues import Issue, Severity
from app.domain.kj.table import HEADER_SCAN_ROWS, Rows, cable_rows, cell, locate_columns
from app.domain.kj.text import clean, normalize, upper_patch
from app.domain.tools.kj.sks_scheme.groups import MountGroups
from app.domain.tools.kj.sks_scheme.journal import (
    Continuations,
    Journal,
    JournalCable,
    cable_number,
    clean_cores,
    duplicate_issues,
    group_by_units,
    header_text,
    parse_length,
    unnumbered_issue,
)
from app.domain.tools.kj.sks_scheme.links import Cable, is_dismantled

# Заголовки — после header_text: буквы кириллицы, строчные
_COLUMNS: dict[str, tuple[str, ...]] = {
    "number": ("№ кабеля", "номер кабеля"),
    "brand": ("тип кабеля", "марка кабеля"),
    "cores": ("жильность х сечение", "жильность"),
    "from": ("откуда", "от куда"),
    "to": ("куда",),
}
# Необязательные: начало заголовка; «проект» важнее общей «Длина (м)» над ним
_OPTIONAL: dict[str, tuple[str, ...]] = {
    "unit": ("монт",),
    "used": ("кол-во",),
    "length": ("проект", "длина"),
    "fact": ("факт", "действ"),
    "note": ("примечание",),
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
    """Кабель журнала в виде для схем; Patch в адресах — заглавными."""
    source, target = upper_patch(cable.source), upper_patch(cable.target)
    return Cable(cable.number, cable.brand, cable.cores, source, target, cable.note)


def _optional_columns(header: Rows) -> dict[str, int]:
    """Необязательные столбцы, найденные в строках шапки (без строк-названий над ней: «Проект ПС …»)."""
    columns: dict[str, int] = {}
    for key, starts in _OPTIONAL.items():
        for start in starts:
            found = next(
                (col for row in header for col, value in enumerate(row) if str(value).startswith(start)),
                None,
            )
            if found is not None:
                columns[key] = found
                break
    return columns


def read_sheet(rows: Rows, sheet: str, rules: MountGroups) -> tuple[Journal | None, list[Issue]]:
    """Журнал листа: все кабели с номером по монтажным единицам. Ошибка — нет столбцов или выводить на схемы
    нечего (нет кабелей или все демонтируемые); длина не числом и повтор номера — предупреждения."""
    header = [[header_text(clean(value)) for value in row] for row in rows[:HEADER_SCAN_ROWS]]
    layout, issues = locate_columns(header, sheet, _COLUMNS, _TITLES, _HINT)
    if layout is None:
        return None, issues
    # Шапка бывает в две строки («проект» и «факт» под «Длина (м)»): смотрим до первой строки с кабелем
    first = next((index for index, _ in cable_rows(rows, layout)), len(rows))
    number = layout.columns["number"]
    top = next((i for i, row in enumerate(header) if cell(row, number) in _COLUMNS["number"]), 0)
    columns = layout.columns | _optional_columns(header[top:first])

    def value(row: Sequence[object], key: str) -> str:
        """Текст ячейки столбца key; столбца нет — пусто."""
        return clean(cell(row, columns[key])) if key in columns else ""

    cables: list[tuple[str, JournalCable]] = []
    numbered: list[JournalCable] = []
    rest: Continuations | None = None
    unit = ""
    for index in range(first, len(rows)):
        row = rows[index]
        unit = normalize(value(row, "unit")) or unit  # объединённая ячейка: значение — в первой строке
        number = cable_number(value(row, "number"))
        if not number and rest:
            link, link_issues = rest.add(value(row, "from"), value(row, "to"))
            cables += [(unit, link)] if link else []
            issues += link_issues
        if not number and (value(row, "from") or value(row, "to")):
            issues += unnumbered_issue(
                *(value(row, key) for key in ("brand", "length", "from", "to")), row=index + 1
            )
        if not number or not (value(row, "from") or value(row, "to") or value(row, "brand")):
            continue  # строка-продолжение или заголовок группы в столбце номера
        cable = JournalCable(
            number=number,
            brand=value(row, "brand"),
            cores=clean_cores(value(row, "cores")),
            used=value(row, "used"),
            source=value(row, "from"),
            target=value(row, "to"),
            length=parse_length(value(row, "length")),
            fact=parse_length(value(row, "fact")),
            note=value(row, "note"),
        )
        issues += [
            Issue(
                severity=Severity.WARNING,
                code="sks.length",
                message="Длина — не число: в КЖ она попадёт текстом. Исправьте её.",
                sheet=sheet,
                row=index + 1,
                value=length,
            )
            for length in (cable.length, cable.fact)
            if isinstance(length, str)
        ]
        cables.append((unit, cable))
        numbered.append(cable)
        rest = Continuations(cable)
    if all(is_dismantled(c.note) for _, c in cables):
        issues.append(
            Issue(
                severity=Severity.ERROR,
                code="sks.no_cables",
                message=f"На листе «{sheet}» нет новых и существующих кабелей (только демонтируемые "
                "или пусто): строить нечего.",
                sheet=sheet,
            )
        )
        return None, issues
    groups, group_issues = group_by_units(cables, rules)
    return Journal(groups), issues + duplicate_issues(numbered) + group_issues
