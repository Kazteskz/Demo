"""Кабели задания сметчику: отбор новых из =KAB, сверка с групповой спецификацией и КЖ, демонтаж."""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.core.issues import Issue, Severity
from app.domain.tools.estimate.smeta_task.rules import Rules
from app.domain.tools.estimate.smeta_task.sheets import FormCable, Project
from app.domain.tools.kj.gks.logic import is_existing_note, is_other_project_note
from app.domain.tools.kj.ks_materials.dictionary import DELETE_CODE, CableEntry, Dictionary, match_key
from app.domain.tools.kj.ks_materials.logic import KjCable, make_cable
from app.domain.tools.kj.sks_scheme.journal import JournalCable
from app.domain.tools.kj.sks_scheme.links import is_dismantled

_NEW_RE = re.compile(r"вновь", re.IGNORECASE)
_BARE_CORES_RE = re.compile(r"^\d+\s*[xх]$", re.IGNORECASE)  # «8x» без сечения
_SH_RE = re.compile(r"\+SH", re.IGNORECASE)


@dataclass(frozen=True)
class Item:
    """Строка задания сметчику. origin — как записано в проекте, source — откуда, comment — для проверки;
    attention — выделить жёлтым; tn — шкаф ТН; quantity None — пустая ячейка."""

    name: str
    mark: str
    code: str
    maker: str
    unit: str
    quantity: float | None
    source: str
    origin: str = ""
    comment: str = ""
    attention: bool = False
    cabinet: bool = False
    tn: bool = False


@dataclass(frozen=True)
class CompareRow:
    """Кабель в =KAB и в групповой спецификации +COM; None — там его нет."""

    title: str
    journal: float | None
    group_spec: float | None


def warning(code: str, message: str, value: str | None = None) -> Issue:
    """Предупреждение: строк и листов у PDF нет, что именно не так — в value."""
    return Issue(severity=Severity.WARNING, code=code, message=message, value=value)


def _dotted(key: str) -> str:
    """Ключ с точкой в сечении: «509427 8X0,25» → «509427 8X0.25»."""
    return key.replace(",", ".")


def is_deleted(cable: KjCable, dictionary: Dictionary) -> bool:
    """Код «удалить» у любого написания марки: в Словаре «509427» есть и с точкой, и с запятой."""
    entries = (dictionary.cables.get(key) for key in (cable.key, _dotted(cable.key)))
    return any(entry and match_key(entry.code) == match_key(DELETE_CODE) for entry in entries)


def select_new(
    cables: Sequence[JournalCable], dictionary: Dictionary
) -> tuple[list[JournalCable], list[KjCable], list[Issue]]:
    """Новые кабели перечня («*» в номере или «вновь» в примечании): как в журнале и для расчёта.

    Кабель с кодом «удалить» (в комплекте с оборудованием) не входит ни в продукцию, ни в расходники.
    """
    selected: list[JournalCable] = []
    result: list[KjCable] = []
    issues: list[Issue] = []
    for cable in cables:
        if cable.second or is_existing_note(cable.note) or is_dismantled(cable.note):
            continue
        if is_other_project_note(cable.note):
            message = "Кабель другого проекта (по примечанию) в задание не входит."
            issues.append(warning("smeta.other_project", message, cable.number))
            continue
        if "*" not in cable.number and not _NEW_RE.search(cable.note):
            message = (
                "У кабеля нет ни «*» в номере, ни примечания: в задание он не вошёл. Если он новый, "
                "исправьте журнал."
            )
            issues.append(warning("smeta.unmarked", message, cable.number))
            continue
        if not isinstance(cable.length, int | float):
            message = "У нового кабеля нет длины: он посчитан с длиной 0 м. Укажите длину в журнале."
            issues.append(warning("smeta.no_length", message, cable.number))
        length = float(cable.length) if isinstance(cable.length, int | float) else 0.0
        item = make_cable(cable.brand, cable.cores, length)
        selected.append(cable)
        if is_deleted(item, dictionary):
            message = "Кабель помечен в Словаре кодом «удалить» (идёт в комплекте с оборудованием): не вошёл."
            issues.append(warning("smeta.deleted", message, f"{cable.number} ({item.label})"))
            continue
        result.append(item)
    return selected, result, issues


def _title_key(title: str) -> str:
    """Название кабеля для сверки: одинаковые тире, запятая в числах, без «+SH»."""
    return match_key(_SH_RE.sub("", title).replace(".", ","))


def compare(
    totals: Sequence[tuple[str, float]], deleted: Sequence[str], project: Project
) -> tuple[list[CompareRow], list[Issue]]:
    """Сверка =KAB (название, количество) с групповой спецификацией. deleted — исключённые нарочно."""
    if not project.group_spec:
        message = (
            "В проекте нет «Групповой спецификации изделий кабельной продукции»: сверить кабели не с чем."
        )
        return [], [warning("smeta.no_group_spec", message)]
    journal = {_title_key(title): (title, value) for title, value in totals}
    spec = {_title_key(title): (title, value) for title, value in project.group_spec.items()}
    for title in deleted:
        spec.pop(_title_key(title), None)
    rows: list[CompareRow] = []
    issues: list[Issue] = []
    for key in dict.fromkeys([*journal, *spec]):
        title = (journal.get(key) or spec[key])[0]
        left, right = journal.get(key, (None, None))[1], spec.get(key, (None, None))[1]
        rows.append(CompareRow(title, left, right))
        if left is None or right is None or abs(left - right) > 0.01:
            message = (
                "Количество кабеля в перечне =KAB и в групповой спецификации +COM не совпадает. "
                "В задание взято из =KAB."
            )
            value = f"{title}: =KAB — {left or 0:g}, +COM — {right or 0:g}"
            issues.append(warning("smeta.group_spec", message, value))
    return rows, issues


def compare_form(selected: Sequence[JournalCable], project: Project) -> list[Issue]:
    """Новые кабели =KAB, которых нет в кабельном журнале по форме ГОСТ (КЖ.2), и наоборот."""
    if not project.form_cables:
        return []
    ours = {cable.number for cable in selected}
    theirs = {cable.number for cable in project.form_cables if "*" in cable.number}
    lacking = "Новый кабель есть в перечне =KAB, но его нет в кабельном журнале (КЖ). В задание он вошёл."
    extra = "Новый кабель есть в кабельном журнале (КЖ), но его нет в перечне =KAB: в задание он не вошёл."
    return [warning("smeta.not_in_form", lacking, n) for n in sorted(ours - theirs)] + [
        warning("smeta.not_in_kab", extra, n) for n in sorted(theirs - ours)
    ]


def _entry(cable: FormCable, dictionary: Dictionary) -> CableEntry | None:
    """Запись Словаря о кабеле в метрах; патч-корды (штуки) не подходят."""
    entry = dictionary.cables.get(make_cable(cable.brand, cable.cores, 0).key)
    return entry if entry and entry.unit.startswith("м") else None


def dismantled_items(
    cables: Sequence[FormCable], dictionary: Dictionary, rules: Rules
) -> tuple[list[Item], list[Issue]]:
    """Демонтируемые кабели: метры по маркам. Кабель без длины в сумму не входит — предупреждение."""
    groups: dict[str, list[FormCable]] = {}
    issues: list[Issue] = []
    for cable in cables:
        groups.setdefault(match_key(f"{cable.brand} {cable.cores}"), []).append(cable)
        if not isinstance(cable.length, int | float):
            message = (
                "У демонтируемого кабеля в журнале нет длины: в метраж он не вошёл. Впишите длину и "
                "поправьте сумму в разделе «Демонтаж»."
            )
            value = f"{cable.number} ({cable.brand} {cable.cores})"
            issues.append(warning("smeta.dismantled_length", message, value))
    items: list[Item] = []
    for _, group in sorted(groups.items()):
        first = group[0]
        cores = "" if _BARE_CORES_RE.match(first.cores) else first.cores
        mark = f"{first.brand} {cores}".strip()
        entry = _entry(first, dictionary)
        rule = next((r for r in rules.dismantled if r.match.search(first.brand)), None)
        if rule:
            name, code, maker = rule.name, rule.code, rule.maker
        elif entry:
            name, code, maker = entry.name, entry.code, ""
        else:
            name, code, maker = mark, "", ""
            message = "Демонтируемого кабеля нет в Словаре: в задании он без наименования и кода."
            issues.append(warning("smeta.dismantled_unknown", message, mark))
        lengths = [c.length for c in group if isinstance(c.length, int | float)]
        lacking = len(group) - len(lengths)
        pages = sorted({c.page for c in group})
        items.append(
            Item(
                name=name,
                mark=mark,
                code=code,
                maker=maker,
                unit="м",
                quantity=round(sum(lengths), 3) if lengths else None,
                source=f"Журнал демонтируемых, стр. {pages[0]}–{pages[-1]}",
                comment=f"Кабелей: {len(group)}" + (f", без длины: {lacking}" if lacking else ""),
                attention=bool(lacking) or not (rule or entry),
            )
        )
    return items, issues
