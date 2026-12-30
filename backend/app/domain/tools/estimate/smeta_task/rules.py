"""Правила «Задания сметчику» из JSON: какой строке проекта какой материал Словаря соответствует."""

import re
from collections.abc import Mapping
from dataclasses import dataclass


class RulesError(Exception):
    """Файл правил не по формату; текст — для пользователя."""


@dataclass(frozen=True)
class EquipmentRule:
    """Строка проекта (regex по «наименование | тип | номер заказа») → «Марка» листа «Словарь».

    Нужно, только если марка в проекте записана не так, как в Словаре: одинаковые находятся без правила.

    hide_mark — марка служебная («Мышь»), в «Тип, марка» не пишется. expect — что должно быть в строке
    проекта, чтобы изделие из Словаря считалось тем же; нет — предупреждение. given — expect проверяется,
    только если наименование в Словаре подходит под это выражение (Словарь правят без нас).
    """

    match: re.Pattern[str]
    mark: str
    hide_mark: bool
    expect: re.Pattern[str] | None
    given: re.Pattern[str] | None


@dataclass(frozen=True)
class CableRule:
    """Демонтируемый кабель (regex по марке) → наименование, код и завод, если его нет в Словаре."""

    match: re.Pattern[str]
    name: str
    code: str
    maker: str


@dataclass(frozen=True)
class Rules:
    """Все правила. cabinets — {код шкафа СМиУ: марка Словаря}; tn — коды шкафов ТН, tn_name — их название
    без «Перечня панелей», voltage — {буква кода: кВ}."""

    cabinets: Mapping[str, str]
    tn: re.Pattern[str]
    tn_name: str
    voltage: Mapping[str, str]
    equipment: tuple[EquipmentRule, ...]
    dismantled: tuple[CableRule, ...]


def _regex(value: str) -> re.Pattern[str]:
    """Регулярное выражение без учёта регистра."""
    return re.compile(value, re.IGNORECASE)


def parse_rules(data: Mapping[str, object]) -> Rules:
    """Правила из разобранного JSON; RulesError, если чего-то не хватает или выражение неверное."""
    try:
        raw: dict = dict(data)
        return Rules(
            cabinets=dict(raw["cabinets"]),
            tn=re.compile(raw["tn"]["code"]),
            tn_name=raw["tn"]["name"],
            voltage=dict(raw["tn"]["voltage"]),
            equipment=tuple(
                EquipmentRule(
                    _regex(item["match"]),
                    item["mark"],
                    item.get("hide_mark", False),
                    _regex(item["expect"]) if "expect" in item else None,
                    _regex(item["given"]) if "given" in item else None,
                )
                for item in raw["equipment"]
            ),
            dismantled=tuple(
                CableRule(_regex(item["match"]), item["name"], item.get("code", ""), item.get("maker", ""))
                for item in raw["dismantled"]
            ),
        )
    except (KeyError, TypeError, ValueError, AttributeError, re.error) as exc:
        raise RulesError(f"Файл правил «Задания сметчику» не по формату: {exc!r}.") from exc
