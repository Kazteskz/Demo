"""Кабели для спецификации из КЖ в PDF (экспорт EPLAN): таблицы читает «Создание КЖ и СКС схем»."""

from collections import Counter
from collections.abc import Sequence

from app.core.issues import Issue, Severity
from app.domain.tools.kj.gks.logic import (
    COLUMN_TITLES,
    SpecCable,
    is_existing_note,
    is_other_project_note,
)
from app.domain.tools.kj.sks_scheme.journal import JournalCable, PageTables
from app.domain.tools.kj.sks_scheme.journal import read_cables as read_journal
from app.domain.tools.kj.sks_scheme.links import is_dismantled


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


def _checked(cables: Sequence[JournalCable]) -> tuple[list[SpecCable], list[Issue]]:
    """Кабели спецификации и проблемы.

    Ошибки: нет марки, длина не числом (у существующих не важны). Предупреждения: второе соединение под тем же
    номером, повтор номера, демонтируемый кабель среди прочих (не входит; журнал только из демонтируемых
    считается целиком, как лист «Демонтируемый кабель»).
    """
    issues: list[Issue] = []
    found = [c for c in cables if not is_existing_note(c.note)]
    mixed = any(not is_dismantled(c.note) for c in found)
    result: list[SpecCable] = []
    numbers: Counter[str] = Counter()
    for cable in found:
        if mixed and is_dismantled(cable.note):
            if not cable.second:
                message = "Демонтируемый кабель (по примечанию) в спецификацию не входит."
                issues.append(_issue(Severity.WARNING, "gks.dismantled", "number", message, cable.number))
            continue
        if is_other_project_note(cable.note):  # не входит: ошибки в нём не важны, см. check_cables
            if not cable.second:
                result.append(SpecCable(cable.number, cable.brand, cable.cores, None, cable.note))
            continue
        if cable.second:
            message = (
                "Под одним номером в КЖ ещё одно соединение, между другими шкафами: в спецификации кабель "
                "посчитан один раз. Если это другой кабель, дайте ему свой номер."
            )
            value = f"{cable.number} ({cable.source or '?'} → {cable.target or '?'})"
            issues.append(_issue(Severity.WARNING, "kj.second_link", "number", message, value))
            continue
        numbers[cable.number] += 1
        length = cable.length
        if isinstance(length, str):
            message = "Длина кабеля — не число. Исправьте её или оставьте пустой, если она неизвестна."
            value = f"{cable.number}: {length}"
            issues.append(_issue(Severity.ERROR, "length.not_number", "length", message, value))
            length = None
        if not cable.brand:
            message = "Не указана марка кабеля: без неё кабель не попадёт в спецификацию."
            issues.append(_issue(Severity.ERROR, "gks.no_brand", "brand", message, cable.number))
        result.append(SpecCable(cable.number, cable.brand, cable.cores, length, cable.note))
    message = (
        "Номер кабеля встречается в журнале несколько раз: в спецификацию вошли все строки, проверьте их."
    )
    issues += [
        _issue(Severity.WARNING, "kj.duplicate", "number", message, number)
        for number, count in numbers.items()
        if count > 1
    ]
    return result, issues
