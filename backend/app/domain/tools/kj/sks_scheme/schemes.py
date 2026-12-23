"""Деление кабелей на схемы (Оптика, Коммуникации, Медь) по марке, жильности, номеру и шкафам.

Правила — в том же файле, что и монтажные единицы (раздел «schemes»): у схемы название, имя файла и шаблоны
марки, жильности, номера кабеля и кода шкафа. Подходит первая схема, у которой совпал любой шаблон.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel, ValidationError

from app.domain.tools.kj.sks_scheme.groups import RulesError

# Схема для кабелей, марка которых не подошла ни под одно правило; создаётся, только если такие есть
UNASSIGNED_NAME = "Нераспределенные"
UNASSIGNED_FILE = "Схема_Нераспределенные"


class SchemeRuleModel(BaseModel):
    """Правило из файла: название схемы, имя файла без расширения, шаблоны марки, жильности, номера
    кабеля и кода шкафа на любом его конце."""

    name: str
    file: str
    brand: list[str] = []
    cores: list[str] = []
    number: list[str] = []
    address: list[str] = []


class SchemesModel(BaseModel):
    """Раздел «schemes» файла правил; порядок — порядок проверки."""

    schemes: list[SchemeRuleModel]


@dataclass(frozen=True)
class SchemeRule:
    """Разобранное правило схемы."""

    name: str
    file: str
    brand: tuple[re.Pattern[str], ...]
    cores: tuple[re.Pattern[str], ...]
    number: tuple[re.Pattern[str], ...]
    address: tuple[re.Pattern[str], ...]


@dataclass(frozen=True)
class SchemeRules:
    """Правила всех схем по порядку проверки."""

    rules: tuple[SchemeRule, ...]

    def classify(self, brand: str, cores: str, number: str = "", cabinets: Sequence[str] = ()) -> int | None:
        """Индекс первой подходящей схемы; None — марка нераспознана (кабель пойдёт в «Нераспределенные»)."""
        for index, rule in enumerate(self.rules):
            checks = (
                (rule.brand, (brand,)),
                (rule.cores, (cores,)),
                (rule.number, (number,)),
                (rule.address, cabinets),
            )
            if any(p.search(text) for patterns, texts in checks for p in patterns for text in texts):
                return index
        return None


def _compile(scheme: str, patterns: list[str]) -> tuple[re.Pattern[str], ...]:
    """Шаблоны без учёта регистра; RulesError, если шаблон записан с ошибкой."""
    compiled: list[re.Pattern[str]] = []
    for pattern in patterns:
        try:
            compiled.append(re.compile(pattern, re.IGNORECASE))
        except re.error as exc:
            raise RulesError(
                f"В правилах схемы «{scheme}» шаблон «{pattern}» записан с ошибкой: {exc}."
            ) from exc
    return tuple(compiled)


def parse_schemes(data: object) -> SchemeRules:
    """Правила схем: {"schemes": [{"name", "file", "brand", "cores", "number", "address"}]}."""
    try:
        model = SchemesModel.model_validate(data)
    except ValidationError as exc:
        raise RulesError(
            "Файл правил не по формату: нужен список «schemes» из записей "
            "с «name», «file», «brand» и «cores»."
        ) from exc
    return SchemeRules(
        tuple(
            SchemeRule(
                s.name,
                s.file,
                _compile(s.name, s.brand),
                _compile(s.name, s.cores),
                _compile(s.name, s.number),
                _compile(s.name, s.address),
            )
            for s in model.schemes
        )
    )
