"""Монтажные единицы КЖ («Кабель питания», «Сеть DIGSI. Шина №1» …): группа кабеля по его номеру и шкафам.

Правила хранятся во внешнем файле (по умолчанию — tools/kj/sks_scheme_rules.json), инженер дополняет
их сам. Группа — название и список регулярных выражений для номера кабеля без скобок («=D00-W1R01*»).

- «{1}» в названии заменяется первой скобкой шаблона: одно правило на кольца №1…№10
  («Двойное оптоволоконное кольцо МЭК 61850 №{1}» и «^=D00-W([1-9]|10)R\\d»).
- Вместо строки шаблон может быть записью {"number": …, "address": …}: address ищется в кодах шкафов
  «Откуда» и «Куда» («=X00+A_PATCH»). Указаны оба — должны совпасть оба, такой шаблон проверяется
  раньше остальных; только address — после всех номеров, но до запасных групп.
- «room»: шаблон помещения. Такая группа называется помещением из справочника шкафов («КРУН-10кВ»), см.
  journal.name_by_room; name — если помещение не нашлось.
- «fallback»: true — запасная группа: проверяется после всех остальных (например, «все W с тремя цифрами»),
  но в КЖ стоит на своём месте по порядку.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel, ValidationError, model_validator

# Группа для номеров, не подошедших ни под одно правило; всегда последняя
OTHER_GROUP = "Прочие кабели"
_SLOT = "{1}"


class PatternModel(BaseModel):
    """Шаблон по номеру кабеля и (или) по коду шкафа на любом его конце."""

    number: str | None = None
    address: str | None = None

    @model_validator(mode="after")
    def _not_empty(self) -> "PatternModel":
        """Пустой шаблон подошёл бы любому кабелю."""
        if not self.number and not self.address:
            raise ValueError("нужен number или address")
        return self


class GroupRuleModel(BaseModel):
    """Правило из файла: название монтажной единицы, шаблоны кабелей, запасная ли группа."""

    name: str
    patterns: list[str | PatternModel]
    fallback: bool = False
    room: str | None = None


class RulesModel(BaseModel):
    """Файл правил целиком; groups — в порядке вывода в КЖ."""

    groups: list[GroupRuleModel]


@dataclass(frozen=True)
class Pattern:
    """Разобранный шаблон; None — этот признак не проверяется."""

    number: re.Pattern[str] | None
    address: re.Pattern[str] | None

    def priority(self, fallback: bool) -> int:
        """Очередь проверки: номер вместе со шкафом, номер, только шкаф, запасная группа."""
        if fallback:
            return 3
        if self.number is None:
            return 2
        return 1 if self.address is None else 0

    def search(self, number: str, cabinets: Sequence[str]) -> str | None:
        """Первая скобка шаблона номера («», если скобок нет); None — кабель не подходит."""
        if self.address is not None and not any(self.address.search(c) for c in cabinets):
            return None
        if self.number is None:
            return ""
        match = self.number.search(number)
        if match is None:
            return None
        return (match.group(1) or "") if match.re.groups else ""


@dataclass(frozen=True)
class GroupRule:
    """Разобранное правило группы."""

    name: str
    patterns: tuple[Pattern, ...]
    fallback: bool = False
    room: re.Pattern[str] | None = None


@dataclass(frozen=True)
class GroupMatch:
    """Найденная группа: её индекс в правилах, индекс шаблона (порядок внутри группы) и название с номером."""

    index: int
    pattern: int
    name: str


@dataclass(frozen=True)
class MountGroups:
    """Разобранные правила в порядке вывода."""

    rules: tuple[GroupRule, ...]

    def classify(self, number: str, cabinets: Sequence[str] = ()) -> GroupMatch | None:
        """Группа кабеля по номеру и кодам шкафов на его концах (латиницей, см. directory.code_key).

        Очередь шаблонов — Pattern.priority, внутри неё — порядок файла; None — ни один не подошёл.
        Индекс шаблона нужен для порядка внутри группы: «=DC-W…» раньше «=AC-W…», как в эталонном КЖ.
        """
        found: list[tuple[int, GroupMatch]] = []
        for index, rule in enumerate(self.rules):
            for pattern_index, pattern in enumerate(rule.patterns):
                slot = pattern.search(number, cabinets)
                if slot is not None:
                    match = GroupMatch(index, pattern_index, rule.name.replace(_SLOT, slot))
                    found.append((pattern.priority(rule.fallback), match))
        return min(found, key=lambda item: item[0])[1] if found else None


class RulesError(ValueError):
    """Файл правил не по формату; текст — для инженера."""


def _compile(group: str, pattern: str | None) -> re.Pattern[str] | None:
    """Регулярное выражение без учёта регистра; RulesError, если записано с ошибкой."""
    if not pattern:
        return None
    try:
        return re.compile(pattern, re.IGNORECASE)
    except re.error as exc:
        raise RulesError(f"В правилах группы «{group}» шаблон «{pattern}» записан с ошибкой: {exc}.") from exc


def parse_groups(data: object) -> MountGroups:
    """Правила из JSON-данных {"groups": [{"name", "patterns", "fallback"}]}; шаблоны — без учёта регистра.

    RulesError, если структура не та, шаблон записан с ошибкой или «{1}» в названии, а скобки в шаблоне нет.
    """
    try:
        model = RulesModel.model_validate(data)
    except ValidationError as exc:
        raise RulesError(
            "Файл правил не по формату: нужен список «groups» из записей с «name» и «patterns»."
        ) from exc
    rules: list[GroupRule] = []
    for group in model.groups:
        compiled: list[Pattern] = []
        for item in group.patterns:
            source = PatternModel(number=item) if isinstance(item, str) else item
            pattern = Pattern(_compile(group.name, source.number), _compile(group.name, source.address))
            if _SLOT in group.name and not (pattern.number and pattern.number.groups):
                raise RulesError(
                    f"В названии группы «{group.name}» есть «{_SLOT}», а в шаблоне "
                    f"«{source.number or source.address}» нет скобок "
                    "с номером, например «^=D00-W([1-9]|10)R\\d»."
                )
            compiled.append(pattern)
        rules.append(GroupRule(group.name, tuple(compiled), group.fallback, _compile(group.name, group.room)))
    return MountGroups(tuple(rules))
