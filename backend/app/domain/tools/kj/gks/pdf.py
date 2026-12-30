"""Кабели для спецификации из КЖ в PDF (экспорт EPLAN): таблицы читает «Создание КЖ и СКС схем»."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import replace

from app.core.issues import Issue, Severity
from app.domain.tools.kj.gks.logic import COLUMN_TITLES, SpecCable, default_groups, note_group
from app.domain.tools.kj.sks_scheme.journal import JournalCable, PageTables
from app.domain.tools.kj.sks_scheme.journal import read_cables as read_journal


def _issue(severity: Severity, code: str, column: str, message: str, value: str) -> Issue:
    """Проблема кабеля; строк и листов в PDF нет — номер кабеля в value."""
    return Issue(severity=severity, code=code, message=message, column=COLUMN_TITLES[column], value=value)


def read_pdf(pages: Sequence[PageTables]) -> tuple[list[SpecCable] | None, list[Issue]]:
    """Кабели всех страниц, каждый — один раз; None — таблицу не прочитать.

    Из предупреждений чтения остаются только ошибки: остальные говорят о схемах и Excel, свои — в _checked.
    """
    cables, issues = read_journal(pages)
    errors = [i for i in issues if i.severity is Severity.ERROR]
    if errors:
        return None, errors
    return _checked(cables)


def _spec_cable(cable: JournalCable) -> SpecCable:
    """Кабель журнала для спецификации; длина не числом — None (о ней скажет _problems)."""
    length = None if isinstance(cable.length, str) else cable.length
    return SpecCable(cable.number, cable.brand, cable.cores, length, cable.note)


def _problems(cable: JournalCable, seconds: Sequence[JournalCable], severity: Severity) -> list[Issue]:
    """Длина не числом, нет марки (severity) и другие соединения под тем же номером (предупреждения)."""
    issues: list[Issue] = []
    for second in seconds:
        message = (
            "Под одним номером в КЖ ещё одно соединение, между другими шкафами: в спецификации кабель "
            "посчитан один раз. Если это другой кабель, дайте ему свой номер."
        )
        value = f"{cable.number} ({second.source or '?'} → {second.target or '?'})"
        issues.append(_issue(Severity.WARNING, "kj.second_link", "number", message, value))
    if isinstance(cable.length, str):
        message = "Длина кабеля — не число. Исправьте её или оставьте пустой, если она неизвестна."
        value = f"{cable.number}: {cable.length}"
        issues.append(_issue(severity, "length.not_number", "length", message, value))
    if not cable.brand:
        message = "Не указана марка кабеля: по ней кабель попадает в строку спецификации."
        issues.append(_issue(severity, "gks.no_brand", "brand", message, cable.number))
    return issues


def _checked(cables: Sequence[JournalCable]) -> tuple[list[SpecCable], list[Issue]]:
    """Все кабели журнала, каждый один раз, и проблемы тех, что входят в спецификацию по умолчанию.

    Проблемы остальных — в SpecCable.doubts: они важны, только если инженер включит эти кабели.
    """
    seconds: dict[str, list[JournalCable]] = {}
    for cable in cables:
        if cable.second:
            seconds.setdefault(cable.number, []).append(cable)
    firsts = [(cable, _spec_cable(cable)) for cable in cables if not cable.second]
    defaults = default_groups([spec for _, spec in firsts])

    issues: list[Issue] = []
    result: list[SpecCable] = []
    numbers: Counter[str] = Counter()
    for cable, spec in firsts:
        others = seconds.pop(cable.number, [])
        if note_group(spec) in defaults:
            numbers[cable.number] += 1
            issues += _problems(cable, others, Severity.ERROR)
            result.append(spec)
        else:
            result.append(replace(spec, doubts=tuple(_problems(cable, others, Severity.WARNING))))
    message = (
        "Номер кабеля встречается в журнале несколько раз: в спецификацию вошли все строки, проверьте их."
    )
    issues += [
        _issue(Severity.WARNING, "kj.duplicate", "number", message, number)
        for number, count in numbers.items()
        if count > 1
    ]
    return result, issues
