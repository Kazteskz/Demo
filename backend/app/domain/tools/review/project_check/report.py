"""Отчёт о проверке: книга «Замечания / Принятые / Сводка» и чтение прошлого отчёта с отметками «Игнор»."""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.core.form_book import Fill, FormColumn, FormSheet
from app.core.issues import Issue, Severity
from app.domain.kj.text import normalize
from app.domain.tools.review.project_check.model import LEVELS, Finding, Level

FINDINGS, ACCEPTED, SUMMARY = "Замечания", "Принятые", "Сводка"
_ID, _IGNORE, _COMMENT = "ID", "Игнор", "Комментарий"
_YES, _NO = "ДА", "НЕТ"
_FILLS = {Level.CRITICAL: Fill.QUESTION, Level.MAJOR: Fill.MANUAL}


@dataclass(frozen=True)
class Checked:
    """Итог проверки: замечания для работы и принятые инженером раньше (замечание → его комментарий)."""

    findings: list[Finding]
    accepted: list[tuple[Finding, str]]


def _columns() -> list[FormColumn]:
    """Столбцы листов «Замечания» и «Принятые»."""
    return [
        FormColumn("№", 6, Fill.AUTO),
        FormColumn("Уровень", 14, Fill.AUTO),
        FormColumn("Лист", 17, Fill.AUTO, text=True),
        FormColumn("Стр. PDF", 8, Fill.AUTO),
        FormColumn("Проблема", 42, Fill.AUTO, text=True, wrap=True),
        FormColumn("Что именно", 42, Fill.AUTO, text=True, wrap=True),
        FormColumn("Как исправить", 42, Fill.AUTO, text=True, wrap=True),
        FormColumn("Правило", 24, Fill.AUTO, text=True),
        FormColumn(_IGNORE, 9, Fill.MANUAL, choices=(_NO, _YES)),
        FormColumn(_COMMENT, 36, Fill.MANUAL, text=True, wrap=True),
        FormColumn(_ID, 15, Fill.AUTO, text=True),
    ]


def _row(number: int | None, item: Finding, ignore: str, comment: str) -> list[str | int | None]:
    """Строка замечания; номер — как на рамке в PDF, у принятых рамок нет."""
    return [
        number,
        item.level.value,
        item.sheet,
        item.page,
        item.message,
        item.value,
        item.advice,
        item.rule,
        ignore,
        comment,
        item.key,
    ]


def _sheet(name: str, items: Sequence[tuple[Finding, str]], ignore: str) -> FormSheet:
    """Лист замечаний; строки важных уровней — цветом."""
    return FormSheet(
        name,
        _columns(),
        [
            _row(number if name == FINDINGS else None, item, ignore, comment)
            for number, (item, comment) in enumerate(items, start=1)
        ],
        reserve=0,
        row_fills=[_FILLS.get(item.level) for item, _ in items],
        colored=False,
    )


def build_book(checked: Checked) -> list[FormSheet]:
    """Листы отчёта. Сводка — числами, а не формулами: правка в приложении теряет значения формул."""
    counts = Counter((item.rule, item.level) for item in checked.findings)
    rules = sorted({rule for rule, _ in counts})
    rows = [[rule, *(counts[rule, level] for level in LEVELS)] for rule in rules]
    rows.append(["Всего", *(sum(counts[rule, level] for rule in rules) for level in LEVELS)])
    return [
        _sheet(FINDINGS, [(item, "") for item in checked.findings], _NO),
        _sheet(ACCEPTED, checked.accepted, _YES),
        FormSheet(
            SUMMARY,
            [FormColumn("Правило", 30, Fill.AUTO), *(FormColumn(level, 15, Fill.AUTO) for level in LEVELS)],
            rows,
            reserve=0,
            colored=False,
        ),
    ]


def read_accepted(sheets: Mapping[str, Sequence[Sequence[object]]]) -> dict[str, str] | None:
    """Принятые замечания прошлого отчёта: ID → комментарий (строки с «ДА» в «Игнор», с обоих листов).

    None — это не отчёт о проверке: нужных столбцов нет.
    """
    result: dict[str, str] = {}
    found = False
    for name in (FINDINGS, ACCEPTED):
        rows = sheets.get(name) or []
        titles = [normalize(cell) for cell in rows[0]] if rows else []
        if not {_ID, _IGNORE, _COMMENT} <= set(titles):
            continue
        found = True
        key, ignore, comment = (titles.index(title) for title in (_ID, _IGNORE, _COMMENT))
        for row in rows[1:]:
            cells = [normalize(cell) for cell in row] + [""] * len(titles)
            if cells[key] and cells[ignore].upper() == _YES:
                result[cells[key]] = cells[comment]
    return result if found else None


def split_accepted(findings: Sequence[Finding], accepted: Mapping[str, str]) -> Checked:
    """Делит замечания на новые и принятые раньше."""
    return Checked(
        [item for item in findings if item.key not in accepted],
        [(item, accepted[item.key]) for item in findings if item.key in accepted],
    )


def issues(checked: Checked) -> list[Issue]:
    """Замечания для страницы задания: одинаковые сводятся в одну запись, место — в значении."""
    result = []
    for item in checked.findings:
        place = ", ".join(part for part in (item.sheet, f"стр. {item.page}" if item.page else "") if part)
        value = f"{item.value} ({place})" if place and item.value not in place else place or item.value
        result.append(
            Issue(
                severity=Severity.WARNING,
                code=f"review.{item.rule}",
                message=f"{item.level.value}. {item.message}.",
                value=value,
            )
        )
    return result


def notes(checked: Checked) -> list[str]:
    """Итог одной фразой. Вердикта «допущен» нет: программа видит только то, на что есть правила."""
    counts = Counter(item.level for item in checked.findings)
    line = ", ".join(f"{level.value.lower()} — {counts[level]}" for level in LEVELS)
    result = [f"Замечаний: {len(checked.findings)} ({line})"]
    if checked.accepted:
        result.append(f"Принято раньше и не показано: {len(checked.accepted)}")
    return result
