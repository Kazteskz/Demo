"""Правила демонтажа из JSON: группы КЖ.1, заменённые линии, признаки «на проверку», спорные номера.

Файл правит инженер, формат описан в tools/kj/dismantling_rules.json.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.domain.tools.kj.dismantling.address import cable_key, cable_tail

OTHER_TITLE = "Прочие кабели"


class RulesError(ValueError):
    """Файл правил не по формату; текст — для инженера."""


@dataclass(frozen=True)
class Group:
    """Группа КЖ.1: номер (порядок вывода), заголовок, шаблон номера и очередь проверки."""

    number: int
    title: str
    pattern: re.Pattern[str]
    priority: int


@dataclass(frozen=True)
class Disputed:
    """Спорный номер: в SAS есть и сам кабель, и его двойник twin. group — группа, если номер не подходит
    ни под один шаблон."""

    pattern: re.Pattern[str]
    twin: str
    group: int
    reason: str


@dataclass(frozen=True)
class Rules:
    """Правила целиком; groups — в порядке вывода."""

    groups: Sequence[Group]
    replaced: Sequence[str]
    review: Sequence[str]
    disputed: Sequence[Disputed]

    @property
    def other(self) -> int:
        """Номер группы «Прочие кабели» — после всех."""
        return max(g.number for g in self.groups) + 1

    def titles(self) -> dict[int, str]:
        """Номер группы → заголовок, с «Прочими» в конце."""
        return {g.number: g.title for g in self.groups} | {self.other: OTHER_TITLE}

    def group_of(self, number: str) -> int | None:
        """Группа по номеру кабеля: первый подходящий шаблон по очереди; None — не подошёл ни один."""
        key = cable_key(number)
        ordered = sorted(self.groups, key=lambda g: g.priority)
        return next((g.number for g in ordered if g.pattern.search(key)), None)

    def replaced_line(self, number: str) -> str:
        """Начало номера заменяемой линии («W1R» у «=D00-W1R04»); пусто — номер не из такой линии."""
        tail = cable_tail(number)
        return next((p for p in self.replaced if tail.startswith(p.upper())), "")

    def dispute(self, number: str, known: set[str]) -> tuple[Disputed, str] | None:
        """Правило спорного номера и ключ двойника, если двойник есть среди known."""
        key = cable_key(number)
        for rule in self.disputed:
            match = rule.pattern.search(key)
            if match and (twin := cable_key(match.expand(rule.twin))) in known:
                return rule, twin
        return None


def parse_rules(data: Mapping[str, object]) -> Rules:
    """Правила из содержимого JSON; RulesError — раздела нет или шаблон не читается."""
    try:
        groups = [
            Group(
                int(g["number"]), str(g["title"]), re.compile(g["pattern"], re.IGNORECASE), int(g["priority"])
            )
            for g in data["groups"]  # type: ignore[attr-defined]
        ]
        disputed = [
            Disputed(
                re.compile(d["pattern"], re.IGNORECASE), str(d["twin"]), int(d["group"]), str(d["reason"])
            )
            for d in data["disputed"]  # type: ignore[attr-defined]
        ]
        replaced = [str(p) for p in data["replaced_lines"]]  # type: ignore[attr-defined]
        review = [str(p) for p in data["review_marks"]]  # type: ignore[attr-defined]
    except (KeyError, TypeError, ValueError, re.error) as exc:
        raise RulesError(f"Файл правил демонтажа не по формату: {exc}.") from exc
    if not groups:
        raise RulesError("В файле правил демонтажа нет ни одной группы.")
    return Rules(sorted(groups, key=lambda g: g.number), replaced, review, disputed)
