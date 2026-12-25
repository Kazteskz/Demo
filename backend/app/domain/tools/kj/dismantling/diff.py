"""Сверка SAS − PAS: судьба каждого кабеля старого проекта. Правила — сверху вниз, первое подошедшее (ТЗ, 4).

1. Есть в PAS без «*» — остаётся. 2. Концы вне сносимых шкафов и линия не заменена — остаётся.
3. Спорный признак — на проверку. 4. Остальные — демонтаж.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.domain.tools.kj.dismantling.address import cabinet_key
from app.domain.tools.kj.dismantling.merge import SasCable, SasProject
from app.domain.tools.kj.dismantling.pas import PasCable, PasList
from app.domain.tools.kj.dismantling.rules import Rules
from app.domain.tools.kj.sks_scheme.links import natural_key

_LIST_RE = re.compile(r"[;,\s]+")


class Status(StrEnum):
    """Судьба кабеля."""

    KEEP = "ОСТАЁТСЯ"
    REVIEW = "НА ПРОВЕРКУ"
    REMOVE = "ДЕМОНТАЖ"


@dataclass(frozen=True)
class Decision:
    """Решение по кабелю: судьба, идёт ли в КЖ.1, группа, причина, совпадение в PAS («» — нет).

    disputed — спорный номер, unknown_group — ни один шаблон групп не подошёл."""

    cable: SasCable
    status: Status
    included: bool
    group: int
    reason: str
    pas: str = ""
    disputed: bool = False
    unknown_group: bool = False
    marks: tuple[str, ...] = ()  # признаки «на проверку» из адреса


@dataclass(frozen=True)
class Diff:
    """Итог: в демонтаж (по группам), остающиеся и кабели PAS, которых в SAS нет, но они остаются в работе."""

    removed: list[Decision]
    kept: list[Decision]
    pas_only: list[PasCable]
    missing_cabinets: list[str]


def parse_cabinets(text: str) -> list[str]:
    """Коды сносимых шкафов из поля формы: через запятую, точку с запятой, пробел или с новой строки."""
    return list(dict.fromkeys(part for part in _LIST_RE.split(text.strip()) if part))


def _doubts(cable: SasCable, project: SasProject, rules: Rules) -> list[str]:
    """Признаки, с которыми кабель идёт на проверку (правило 3)."""
    ends = f"{cable.source} {cable.target}"
    doubts = [f"«{mark}» в адресе" for mark in rules.review if mark.lower() in ends.lower()]
    if project.mothballed & set(cable.cabinets):
        doubts.append("коробка в консервации")
    if cable.uncertain:
        doubts.append("в SAS нет типа или сечения")
    if not cable.source or not cable.target:
        doubts.append("известен не весь адрес")
    return doubts


def _decide(
    cable: SasCable, project: SasProject, pas: PasList, demolished: set[str], rules: Rules, known: set[str]
) -> Decision:
    """Решение по одному кабелю."""
    group = rules.group_of(cable.number)
    number = group or rules.other
    keep = pas.keep.get(cable.key)
    if keep is not None:
        return Decision(cable, Status.KEEP, False, number, "Правило 1: есть в PAS без «*»", keep.number)
    touched = [key for key in cable.cabinets if key in demolished]
    same = pas.new.get(cable.key)
    line = rules.replaced_line(cable.number)
    replaced = same or pas.replacement(line)
    match = replaced.number if replaced else ""
    if not touched and replaced is None:
        reason = "Правило 2: концы вне сносимых шкафов, замены в PAS нет"
        return Decision(cable, Status.KEEP, False, number, reason)
    why = [f"конец на сносимом {', '.join(touched)}"] if touched else []
    if replaced is not None:
        why.append(f"в PAS заменён на {replaced.number}" if same else f"линия {line} в PAS заменена")
    base = "; ".join(why)
    dispute = rules.dispute(cable.number, known)
    if dispute is not None:
        rule, twin = dispute
        reason = f"Правило 3: {rule.reason} {twin}; {base}"
        return Decision(cable, Status.REVIEW, False, group or rule.group, reason, match, disputed=True)
    doubts = _doubts(cable, project, rules)
    if group is None:
        doubts.append("номер не подходит ни под одну группу")
    marks = tuple(d for d in doubts if "адрес" in d or "консервации" in d)
    status = Status.REVIEW if doubts else Status.REMOVE
    reason = f"Правило 3: {', '.join(doubts)}; {base}" if doubts else f"Правило 4: {base}"
    return Decision(cable, status, True, number, reason, match, unknown_group=group is None, marks=marks)


def compare(project: SasProject, pas: PasList, cabinets: Sequence[str], rules: Rules) -> Diff:
    """Сверяет старый проект с новым; cabinets — сносимые шкафы."""
    demolished = {cabinet_key(code) for code in cabinets}
    known = {cable.key for cable in project.cables}
    decisions = [_decide(c, project, pas, demolished, rules, known) for c in project.cables]
    removed = [d for d in decisions if d.status is not Status.KEEP]
    removed.sort(key=lambda d: (d.group, natural_key(d.cable.key)))
    seen = {key for cable in project.cables for key in cable.cabinets}
    return Diff(
        removed,
        [d for d in decisions if d.status is Status.KEEP],
        [cable for key, cable in pas.keep.items() if key not in known],
        [code for code in cabinets if cabinet_key(code) not in seen],
    )
