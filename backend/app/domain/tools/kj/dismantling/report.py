"""Лог сверки и предупреждения на странице задания: всё, что нужно проверить инженеру."""

from collections.abc import Callable, Sequence

from app.core.issues import Issue, Severity
from app.domain.tools.kj.dismantling.address import cable_key
from app.domain.tools.kj.dismantling.diff import Diff
from app.domain.tools.kj.dismantling.found import Event
from app.domain.tools.kj.dismantling.merge import SasProject
from app.domain.tools.kj.dismantling.page import Kind
from app.domain.tools.kj.sks_scheme.links import node_code

# Без этих листов таблица проверки будет неполной
_EXPECTED = (Kind.JOURNAL, Kind.SPEC, Kind.STRIP, Kind.SCHEME, Kind.BOM)


def cabinets_of(ends: str) -> list[str]:
    """Коды шкафов адреса из таблицы: «=E40+S0_VT1-X2; -X4; =E40+S12-XT1» → оба шкафа."""
    codes = (node_code(part.strip()) for part in ends.split(";") if part.strip().startswith("="))
    return list(dict.fromkeys(codes))


def sas_issues(project: SasProject) -> list[Issue]:
    """Проблемы SAS до запуска: нет ни одного кабеля — ошибка, нет листов какого-то вида — предупреждение."""
    if not project.cables:
        message = (
            "В проекте SAS не найдено ни одного кабеля: нет листов журнала, «Информация о кабеле», "
            "рядов зажимов и схем кабельных связей. Проверьте, что загружен PDF из EPLAN, а не скан."
        )
        return [Issue(severity=Severity.ERROR, code="kjd.no_cables", message=message)]
    message = (
        "В проекте SAS не найдены листы этого вида: кабели, которые есть только на них, в таблицу не попадут."
    )
    return [
        Issue(severity=Severity.WARNING, code="kjd.no_pages", message=message, value=kind.value)
        for kind in _EXPECTED
        if not project.pages.get(kind)
    ]


def build_events(project: SasProject, diff: Diff, named: Callable[[str], bool]) -> list[Event]:
    """Полный лог: разбор SAS и решения сверки. named — есть ли шкаф в справочнике.

    У остающихся кабелей всё, что касается разбора, — только сведения: в журнал они не идут.
    """
    kept = {d.cable.key for d in diff.kept}
    events = [
        Event(e.number, e.label, e.message, e.warning and cable_key(e.number) not in kept, e.detail)
        for e in project.events
    ]
    for decision in diff.removed:
        number, detail = decision.cable.number, decision.reason
        if decision.disputed:
            message = (
                "Спорный номер: кабель похож на двойника. В таблице он с «НЕТ», решите, демонтируется ли он."
            )
            events.append(Event(number, "", message, detail=detail))
        if decision.marks:
            message = "Кабель на проверку (в таблице — «ДА»): уточните адрес и решите, демонтируется ли он."
            events.append(Event(number, "", message, detail=", ".join(decision.marks)))
        if decision.unknown_group:
            message = "Номер не подходит ни под одну группу КЖ.1: кабель в «Прочих», исправьте «Группа_№»."
            events.append(Event(number, "", message))
    codes = [c for d in diff.removed for end in (d.cable.source, d.cable.target) for c in cabinets_of(end)]
    message = "Шкафа нет в справочнике: название взято со схем SAS, а если его нет и там — только адрес."
    events += [Event("", "", message, detail=code) for code in dict.fromkeys(codes) if not named(code)]
    message = "Сносимый шкаф из формы не найден ни у одного кабеля SAS: проверьте код."
    events += [Event("", "", message, detail=code) for code in diff.missing_cabinets]
    return events


def event_issues(events: Sequence[Event]) -> list[Issue]:
    """Предупреждения для страницы задания: все записи лога, требующие внимания."""
    return [
        Issue(
            severity=Severity.WARNING,
            code="kjd.event",
            message=e.message,
            value=": ".join(p for p in (e.number, e.detail) if p) + (f" ({e.label})" if e.label else ""),
        )
        for e in events
        if e.warning
    ]
