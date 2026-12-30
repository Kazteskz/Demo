"""Замечание к проекту и правила проверки (опечатки, известные слова) — общие для всех проверок тома."""

import hashlib
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from enum import StrEnum

# Рамка на странице: x0, верх, x1, низ в пунктах от левого верхнего угла
type Box = tuple[float, float, float, float]
# Есть ли слово (строчными буквами кириллицы) в словаре русского языка
type KnownWord = Callable[[str], bool]


class Level(StrEnum):
    """Уровень замечания; порядок — от важного к справочному."""

    CRITICAL = "Критическое"
    MAJOR = "Серьёзное"
    MINOR = "Мелкое"
    INFO = "К сведению"


LEVELS = tuple(Level)


@dataclass(frozen=True)
class Finding:
    """Одно замечание.

    message — что не так, без подробностей (одинаковые сводятся в одну запись); value — что именно: слово,
    шифр, лист; advice — как исправить. sheet — обозначение листа («=X00+W1/81»), page — страница PDF (с 1),
    boxes — места на странице для рамок.
    """

    rule: str
    level: Level
    message: str
    value: str
    advice: str = ""
    sheet: str = ""
    page: int | None = None
    boxes: tuple[Box, ...] = ()

    @property
    def key(self) -> str:
        """Устойчивый код замечания: не зависит от номера страницы, поэтому переживает вставку листов."""
        return hashlib.sha256(f"{self.rule}|{self.sheet}|{self.value}".encode()).hexdigest()[:12]


def merge(findings: Iterable[Finding]) -> list[Finding]:
    """Замечания без повторов (одинаковые на листе — одно с несколькими рамками), по уровню и странице."""
    merged: dict[str, Finding] = {}
    for item in findings:
        same = merged.get(item.key)
        merged[item.key] = replace(same, boxes=(*same.boxes, *item.boxes)) if same else item
    return sorted(merged.values(), key=lambda f: (LEVELS.index(f.level), f.rule, f.page or 0))


@dataclass(frozen=True)
class Typo:
    """Известная ошибка: шаблон (буквами кириллицы, без регистра) и правильное написание."""

    pattern: re.Pattern[str]
    right: str


@dataclass(frozen=True)
class CheckRules:
    """Правила из project_check_rules.json: известные ошибки и слова, которых нет в словаре, но они верны."""

    typos: tuple[Typo, ...]
    words: frozenset[str]


def parse_rules(data: Mapping[str, object]) -> CheckRules:
    """Правила из JSON; ValueError — файл не по формату."""
    typos, words = data.get("typos"), data.get("words")
    if not isinstance(typos, list) or not isinstance(words, list):
        raise ValueError("нужны списки «typos» и «words»")
    try:
        parsed = tuple(Typo(re.compile(t["pattern"], re.IGNORECASE), t["right"]) for t in typos)
    except (KeyError, TypeError, re.error) as exc:
        raise ValueError(f"запись «typos» не по формату: {exc}") from exc
    return CheckRules(parsed, frozenset(str(word).lower() for word in words))
