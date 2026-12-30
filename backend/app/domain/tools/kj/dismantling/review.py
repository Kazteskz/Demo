"""Книга «Демонтаж_проверка»: построение после сверки и чтение после проверки инженером.

Листы — по ТЗ, 4.2: «01_Демонтаж», «02_Исключенные», «03_Лог_сверки»; «04_Группы» — номера групп с числом
кабелей, которые идут в КЖ.1 (формулы: меняются вместе с «ДА»/«НЕТ»).
"""

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from app.core.form_book import Fill, FormCell, FormColumn, FormSheet, Formula
from app.core.issues import Issue, Severity
from app.domain.kj.checks import CellRef, check_length, parse_length
from app.domain.kj.table import Rows, cell, locate_columns
from app.domain.kj.text import add_brackets, clean, normalize, upper_patch
from app.domain.tools.kj.a3_format.journal import CableRow, JournalRow, UnitRow
from app.domain.tools.kj.dismantling.address import cable_key
from app.domain.tools.kj.dismantling.diff import Decision, Diff, Status
from app.domain.tools.kj.dismantling.found import Event
from app.domain.tools.kj.dismantling.merge import UNCERTAIN

REMOVED_SHEET = "01_Демонтаж"
KEPT_SHEET = "02_Исключенные"
LOG_SHEET = "03_Лог_сверки"
GROUPS_SHEET = "04_Группы"
OUTPUT_NAME = "Демонтаж_проверка.xlsx"
YES, NO = "ДА", "НЕТ"
NOTE = "Демонтируемый кабель"
_MARK_RE = re.compile(r"\s*\(\s*уточн\.?\s*\)", re.IGNORECASE)  # UNCERTAIN, в том числе набранная вручную

type Describe = Callable[[str], str]


def _text(
    title: str, width: float, fill: Fill = Fill.AUTO, choices: Sequence[str] | None = None
) -> FormColumn:
    """Текстовый столбец («@»: «=D00-W270» не станет формулой)."""
    return FormColumn(title, width, fill, text=True, choices=choices)


_YES_NO = (YES, NO)
_REMOVED_COLUMNS = (
    _text("В_КЖ1", 9, Fill.MANUAL, choices=_YES_NO),
    FormColumn("Группа_№", 10, Fill.MANUAL),
    _text("Марка_кабеля", 18),
    _text("Тип", 24, Fill.MANUAL),
    _text("Сечение", 18, Fill.MANUAL),
    FormColumn("Кол_исп_жил", 10, Fill.MANUAL),
    _text("Откуда_ОУ", 44, Fill.MANUAL),
    _text("Куда_ОУ", 44, Fill.MANUAL),
    _text("Откуда_текст", 38, Fill.MANUAL),
    _text("Куда_текст", 38, Fill.MANUAL),
    _text("Источник_SAS", 40),
    _text("Причина_Diff", 60),
    _text("Примечание_КЖ1", 26, Fill.MANUAL),
    _text("Статус", 15),
    FormColumn("Длина_м", 10, Fill.MANUAL),
)
_KEPT_COLUMNS = (
    _text("Марка_кабеля", 20),
    _text("Тип", 24),
    _text("Сечение", 18),
    _text("Откуда_ОУ", 44),
    _text("Куда_ОУ", 44),
    _text("Совпадение_в_PAS", 20),
    _text("Причина_исключения", 52),
    _text("Вернуть_в_КЖ1", 12, Fill.MANUAL, choices=_YES_NO),
    # Дальше — то, что нужно журналу, если кабель вернут
    FormColumn("Группа_№", 10, Fill.MANUAL),
    FormColumn("Кол_исп_жил", 10, Fill.AUTO),
    _text("Откуда_текст", 38),
    _text("Куда_текст", 38),
)
_ROW_FILL = {Status.REMOVE: Fill.QUESTION, Status.REVIEW: Fill.MANUAL}


def _removed_row(decision: Decision, describe: Describe) -> list[FormCell]:
    """Строка листа «01_Демонтаж»."""
    cable = decision.cable
    return [
        YES if decision.included else NO,
        decision.group,
        cable.number,
        cable.brand,
        cable.cores,
        cable.used,
        cable.source,
        cable.target,
        describe(cable.source),
        describe(cable.target),
        "; ".join(cable.places),
        decision.reason,
        NOTE,
        decision.status.value,
        cable.length,
    ]


def _kept_rows(diff: Diff, describe: Describe, group: Callable[[str], int]) -> list[list[FormCell]]:
    """Строки «02_Исключенные»: остающиеся кабели SAS, затем существующие из PAS, которых в SAS нет."""
    rows: list[list[FormCell]] = []
    for decision in diff.kept:
        c = decision.cable
        rows.append(
            [
                c.number,
                c.brand,
                c.cores,
                c.source,
                c.target,
                decision.pas,
                decision.reason,
                NO,
                decision.group,
                c.used,
                describe(c.source),
                describe(c.target),
            ]
        )
    for cable in diff.pas_only:
        reason = "Правило 1: есть в PAS без «*», на листах SAS не найден"
        rows.append(
            [
                cable.number,
                cable.brand,
                cable.cores,
                cable.source,
                cable.target,
                cable.number,
                reason,
                NO,
                group(cable.number),
                None,
                describe(cable.source),
                describe(cable.target),
            ]
        )
    return rows


def _log_rows(events: Sequence[Event], totals: Sequence[str]) -> list[list[FormCell]]:
    """Строки лога: сначала требующие внимания, затем сведения и итоги."""
    ordered = sorted(events, key=lambda e: not e.warning)
    rows: list[list[FormCell]] = [
        ["WARN" if e.warning else "INFO", e.number, e.label, f"{e.message} {e.detail}".strip()]
        for e in ordered
    ]
    return rows + [["INFO", "", "", text] for text in totals]


def build_book(
    diff: Diff,
    events: Sequence[Event],
    titles: Mapping[int, str],
    describe: Describe,
    group: Callable[[str], int],
) -> list[FormSheet]:
    """Листы книги проверки. describe — название шкафов по адресу, group — номер группы по номеру кабеля."""
    counts = {n: sum(d.included and d.group == n for d in diff.removed) for n in titles}
    included = sum(counts.values())
    totals = [f"Группа {n} «{title}»: {counts[n]}" for n, title in titles.items() if counts[n]] + [
        f"Всего в КЖ.1: {included}; на проверке с «НЕТ»: {len(diff.removed) - included}; "
        f"остаются: {len(diff.kept) + len(diff.pas_only)}"
    ]
    kept = _kept_rows(diff, describe, group)
    log = _log_rows(events, totals)
    ranges = (f"'{REMOVED_SHEET}'!$B:$B", f"'{REMOVED_SHEET}'!$A:$A")
    back = (f"'{KEPT_SHEET}'!$I:$I", f"'{KEPT_SHEET}'!$H:$H")
    group_rows: list[list[FormCell]] = [
        [
            n,
            title,
            Formula(
                f'=COUNTIFS({ranges[0]},A{row},{ranges[1]},"{YES}")+COUNTIFS({back[0]},A{row},{back[1]},"{YES}")',
                counts[n],
            ),
        ]
        for row, (n, title) in enumerate(titles.items(), 2)
    ]
    return [
        FormSheet(
            REMOVED_SHEET,
            _REMOVED_COLUMNS,
            [_removed_row(d, describe) for d in diff.removed],
            row_fills=[_ROW_FILL[d.status] for d in diff.removed],
        ),
        FormSheet(KEPT_SHEET, _KEPT_COLUMNS, kept, reserve=0, row_fills=[Fill.FORMULA] * len(kept)),
        FormSheet(
            LOG_SHEET,
            (
                _text("Уровень", 10),
                _text("Код_кабеля", 20),
                _text("Страница_PDF", 26),
                _text("Сообщение", 130),
            ),
            log,
            reserve=0,
            row_fills=[Fill.MANUAL if row[0] == "WARN" else None for row in log],
        ),
        FormSheet(
            GROUPS_SHEET,
            (
                FormColumn("Группа_№", 10, Fill.AUTO),
                _text("Заголовок в КЖ.1", 90),
                FormColumn("Кабелей в КЖ.1", 12, Fill.FORMULA),
            ),
            group_rows,
            reserve=0,
        ),
    ]


# Чтение проверенной книги

_HINT = "Нужна книга «Демонтаж_проверка» из инструмента «Демонтаж кабелей»."


@dataclass(frozen=True)
class _Row:
    """Строка проверенной книги, отмеченная «ДА»: группа (None — пустая или не число) и кабель.

    uncertain — у типа или сечения стояла пометка «(уточн.)»; в самом кабеле её уже нет.
    """

    group: int | None
    cable: CableRow
    sheet: str
    row: int
    uncertain: bool


def _header(title: str) -> tuple[str]:
    """Заголовок столбца в виде для поиска."""
    return (title.lower(),)


def _cell_text(address: object, name: object) -> str:
    """«Откуда»/«Куда» журнала: название шкафа и под ним адрес."""
    return upper_patch("\n".join(part for part in (normalize(name), normalize(address)) if part))


def _without_mark(value: object) -> str:
    """Тип или сечение без пометки «(уточн.)»: она для проверки, в журнал не идёт (решение пользователя)."""
    return _MARK_RE.sub("", normalize(value)).strip()


def _read(rows: Rows, sheet: str, flag: str, columns: Sequence[FormColumn]) -> tuple[list[_Row], list[Issue]]:
    """Строки листа с «ДА» в столбце flag. Ошибки: нет столбца, в flag не «ДА»/«НЕТ», длина не числом;
    строка с «ДА» без номера — предупреждение."""
    titles = {c.title: c.title for c in columns}
    layout, issues = locate_columns(rows, sheet, {t: _header(t) for t in titles}, titles, _HINT)
    if layout is None:
        return [], issues
    result: list[_Row] = []

    def add(severity: Severity, code: str, message: str, column: str, value: str | None) -> None:
        issues.append(
            Issue(
                severity=severity,
                code=code,
                message=message,
                sheet=sheet,
                row=index + 1,
                column=column,
                value=value,
            )
        )

    for index in range(layout.data_start, len(rows)):
        values = {title: cell(rows[index], column) for title, column in layout.columns.items()}
        number = normalize(values["Марка_кабеля"])
        answer = normalize(values[flag]).upper()
        if not number:
            if answer == YES or any(clean(values[t]) for t in ("Откуда_ОУ", "Куда_ОУ")):
                message = "В строке нет номера кабеля: в журнал она не попадёт."
                add(Severity.WARNING, "kjd.no_number", message, "Марка_кабеля", None)
            continue
        if answer not in _YES_NO:
            message = (
                f"В столбце «{flag}» нужно «{YES}» или «{NO}»: без ответа не понять, демонтируется ли кабель."
            )
            add(Severity.ERROR, "kjd.answer", message, flag, number)
            continue
        if answer == NO:
            continue
        length = values.get("Длина_м")
        wrong = check_length(length, CellRef(sheet, index + 1, "Длина_м"))
        if wrong:
            issues += wrong
            continue
        group = clean(values["Группа_№"])
        cable = CableRow(
            number=add_brackets(number) if number.startswith("=") else number,
            brand=_without_mark(values["Тип"]),
            cores=_without_mark(values["Сечение"]),
            used=normalize(values["Кол_исп_жил"]),
            source=_cell_text(values["Откуда_ОУ"], values["Откуда_текст"]),
            target=_cell_text(values["Куда_ОУ"], values["Куда_текст"]),
            length=parse_length(length),
            fact=None,
            note=normalize(values.get("Примечание_КЖ1")) or NOTE,
        )
        uncertain = any(_MARK_RE.search(normalize(values[t])) for t in ("Тип", "Сечение"))
        result.append(_Row(int(group) if group.isdecimal() else None, cable, sheet, index + 1, uncertain))
    return result, issues


def _row_issues(rows: Sequence[_Row], titles: Mapping[int, str]) -> list[Issue]:
    """Предупреждения о строках журнала: группа, повтор номера, незаполненные поля и «(уточн.)»."""
    issues: list[Issue] = []
    seen: set[str] = set()

    def warn(row: _Row, code: str, message: str, column: str) -> None:
        issues.append(
            Issue(
                severity=Severity.WARNING,
                code=code,
                message=message,
                sheet=row.sheet,
                row=row.row,
                column=column,
                value=row.cable.number,
            )
        )

    for row in rows:
        cable = row.cable
        if row.group not in titles:
            message = f"Такой группы нет на листе «{GROUPS_SHEET}»: кабель попадёт в «{titles[max(titles)]}»."
            warn(row, "kjd.group", message, "Группа_№")
        key = cable_key(cable.number)
        if key in seen:
            warn(
                row, "kjd.duplicate", "Номер кабеля повторяется: в журнал попадут все строки.", "Марка_кабеля"
            )
        seen.add(key)
        if row.uncertain:
            message = (
                f"Тип и сечение не подтверждены («{UNCERTAIN}»): в журнал попадут без пометки, проверьте их."
                if cable.brand and cable.cores
                else f"Вместо типа или сечения стоит «{UNCERTAIN}» или пусто: в журнале ячейка будет пустой, "
                "впишите их в таблицу проверки."
            )
            warn(row, "kjd.uncertain", message, "Тип")
        if not cable.source or not cable.target:
            warn(
                row,
                "kjd.no_end",
                "Не заполнено «Откуда» или «Куда»: в журнале ячейка будет пустой.",
                "Откуда_ОУ",
            )
    return issues


def read_book(
    sheets: Mapping[str, Rows], titles: Mapping[int, str]
) -> tuple[list[JournalRow] | None, list[Issue]]:
    """Строки КЖ.1 из проверенной книги: заголовки групп и кабели — «ДА» на «01_Демонтаж» и возвращённые с
    «02_Исключенные». titles — заголовки групп по номерам (последняя — «Прочие кабели»)."""
    if REMOVED_SHEET not in sheets:
        found = ", ".join(f"«{name}»" for name in sheets)
        message = f"В книге нет листа «{REMOVED_SHEET}». {_HINT} В файле есть листы: {found}."
        return None, [Issue(severity=Severity.ERROR, code="kjd.no_sheet", message=message)]
    rows, issues = _read(sheets[REMOVED_SHEET], REMOVED_SHEET, "В_КЖ1", _REMOVED_COLUMNS)
    if KEPT_SHEET in sheets:
        back, back_issues = _read(sheets[KEPT_SHEET], KEPT_SHEET, "Вернуть_в_КЖ1", _KEPT_COLUMNS)
        rows, issues = rows + back, issues + back_issues
    else:
        message = f"В книге нет листа «{KEPT_SHEET}»: возвращённые в журнал кабели не учтены."
        issues.append(Issue(severity=Severity.WARNING, code="kjd.no_kept", message=message))
    if any(i.severity is Severity.ERROR for i in issues):
        return None, issues
    if not rows:
        message = f"Ни у одного кабеля нет «{YES}»: оформлять нечего."
        return None, [*issues, Issue(severity=Severity.ERROR, code="kjd.empty", message=message)]
    issues += _row_issues(rows, titles)
    result: list[JournalRow] = []
    other = max(titles)
    for number, title in titles.items():
        cables = [r.cable for r in rows if (r.group if r.group in titles else other) == number]
        if cables:
            result += [UnitRow(title), *cables]
    return result, issues
