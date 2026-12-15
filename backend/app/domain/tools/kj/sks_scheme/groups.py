"""Монтажные единицы КЖ («Кабель питания», «Сеть DIGSI. Шина №1» …): группа кабеля по его номеру.

Правила хранятся во внешнем файле (по умолчанию — tools/kj/sks_scheme_rules.json), инженер дополняет
их сам. Группа — название и список регулярных выражений для номера кабеля без скобок («=D00-W1R01*»).

- «{1}» в названии заменяется первой скобкой шаблона: одно правило на кольца №1…№10
  («Двойное оптоволоконное кольцо МЭК 61850 №{1}» и «^=D00-W([1-9]|10)R\\d»).
- «fallback»: true — запасная группа: проверяется после всех остальных (например, «все W с тремя цифрами»),
  но в КЖ стоит на своём месте по порядку.
"""

import re
from dataclasses import dataclass

from pydantic import BaseModel, ValidationError

# Группа для номеров, не подошедших ни под одно правило; всегда последняя
OTHER_GROUP = "Прочие кабели"
_SLOT = "{1}"


class GroupRuleModel(BaseModel):
    """Правило из файла: название монтажной единицы, шаблоны номеров кабелей, запасная ли группа."""

    name: str
    patterns: list[str]
    fallback: bool = False


class RulesModel(BaseModel):
    """Файл правил целиком; groups — в порядке вывода в КЖ."""

    groups: list[GroupRuleModel]


@dataclass(frozen=True)
class GroupRule:
    """Разобранное правило группы."""

    name: str
    patterns: tuple[re.Pattern[str], ...]
    fallback: bool = False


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

    def classify(self, number: str) -> GroupMatch | None:
        """Первая подошедшая группа (сначала обычные, затем запасные); None — ни одна не подошла.

        Индекс шаблона нужен для порядка внутри группы: «=DC-W…» раньше «=AC-W…», как в эталонном КЖ.
        """
        for fallback in (False, True):
            for index, rule in enumerate(self.rules):
                if rule.fallback != fallback:
                    continue
                for pattern_index, pattern in enumerate(rule.patterns):
                    match = pattern.search(number)
                    if match:
                        value = match.group(1) if match.re.groups else ""
                        return GroupMatch(index, pattern_index, rule.name.replace(_SLOT, value or ""))
        return None


class RulesError(ValueError):
    """Файл правил не по формату; текст — для инженера."""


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
        compiled: list[re.Pattern[str]] = []
        for pattern in group.patterns:
            try:
                regex = re.compile(pattern, re.IGNORECASE)
            except re.error as exc:
                raise RulesError(
                    f"В правилах группы «{group.name}» шаблон «{pattern}» записан с ошибкой: {exc}."
                ) from exc
            if _SLOT in group.name and not regex.groups:
                raise RulesError(
                    f"В названии группы «{group.name}» есть «{_SLOT}», а в шаблоне «{pattern}» нет скобок "
                    "с номером, например «^=D00-W([1-9]|10)R\\d»."
                )
            compiled.append(regex)
        rules.append(GroupRule(group.name, tuple(compiled), group.fallback))
    return MountGroups(tuple(rules))
