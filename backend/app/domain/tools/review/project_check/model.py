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
    others: tuple[tuple[int, Box], ...] = ()  # то же самое на других страницах: (страница, место)

    @property
    def places(self) -> tuple[tuple[int, Box], ...]:
        """Все места замечания: (страница, рамка)."""
        return (*((self.page, box) for box in self.boxes if self.page), *self.others)

    @property
    def key(self) -> str:
        """Устойчивый код замечания: не зависит от номера страницы, поэтому переживает вставку листов."""
        return hashlib.sha256(f"{self.rule}|{self.sheet}|{self.value}".encode()).hexdigest()[:12]


def merge(findings: Iterable[Finding]) -> list[Finding]:
    """Замечания без повторов: одинаковые — одно со всеми рамками, по уровню и странице. У листов без
    прочитанного штампа ключ один на все, поэтому рамка помнит свою страницу."""
    merged: dict[str, Finding] = {}
    for item in findings:
        same = merged.get(item.key)
        if same is None:
            merged[item.key] = item
        elif same.page == item.page:
            merged[item.key] = replace(same, boxes=(*same.boxes, *item.boxes))
        else:
            merged[item.key] = replace(same, others=(*same.others, *item.places))
    return sorted(merged.values(), key=lambda f: (LEVELS.index(f.level), f.rule, f.page or 0))


@dataclass(frozen=True)
class Typo:
    """Известная ошибка: шаблон (буквами кириллицы, без регистра) и правильное написание."""

    pattern: re.Pattern[str]
    right: str


@dataclass(frozen=True)
class Standards:
    """Нормативы: обязательные в каждом томе, отменённые и проверенные инженером («ГОСТ 31996-2012»)."""

    required: tuple[str, ...] = ()
    deprecated: tuple[str, ...] = ()
    known: tuple[str, ...] = ()


@dataclass(frozen=True)
class CheckRules:
    """Правила из project_check_rules.json: известные ошибки, слова, которых нет в словаре, но они верны,
    и нормативы."""

    typos: tuple[Typo, ...]
    words: frozenset[str]
    standards: Standards = Standards()


def parse_rules(data: Mapping[str, object]) -> CheckRules:
    """Правила из JSON; ValueError — файл не по формату."""
    typos, words = data.get("typos"), data.get("words")
    if not isinstance(typos, list) or not isinstance(words, list):
        raise ValueError("нужны списки «typos» и «words»")
    try:
        parsed = tuple(Typo(re.compile(t["pattern"], re.IGNORECASE), t["right"]) for t in typos)
    except (KeyError, TypeError, re.error) as exc:
        raise ValueError(f"запись «typos» не по формату: {exc}") from exc
    return CheckRules(parsed, frozenset(str(w).lower() for w in words), _parse_standards(data))


def _parse_standards(data: Mapping[str, object]) -> Standards:
    """Списки нормативов; раздела или списка нет — пусто, ValueError — записано не списком строк."""
    section = data.get("standards", {})
    if not isinstance(section, Mapping):
        raise ValueError("раздел «standards» не по формату")
    lists = []
    for key in ("required", "deprecated", "known"):
        names = section.get(key, [])
        if not isinstance(names, list) or not all(isinstance(n, str) and n.strip() for n in names):
            raise ValueError(f"в «standards» список «{key}» не по формату")
        lists.append(tuple(names))
    return Standards(*lists)
