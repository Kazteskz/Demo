"""Разбор СВС (лист Listing) по разделам: оборудование, наружная установка, кабели, материалы, демонтаж."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.core.issues import Issue, Severity
from app.domain.tools.estimate.smeta_sheets.listing import (
    MARK,
    NAME,
    QUANTITY,
    UNIT,
    Entry,
    Position,
    Section,
)
from app.domain.tools.estimate.work_lists.rules import Rules


class Part(StrEnum):
    """Раздел СВС."""

    EQUIPMENT = "Оборудование"
    OUTDOOR = "Наружная установка"
    CABLES = "Кабельная продукция"
    MATERIALS = "Монтажные материалы"
    DISMANTLED = "Демонтаж"


# Раздел — по словам заголовка; порядок важен: «Демонтаж оборудования и кабельной продукции»
_TITLES = (
    (re.compile("демонт", re.IGNORECASE), Part.DISMANTLED),
    (re.compile("наружн", re.IGNORECASE), Part.OUTDOOR),
    (re.compile("материал", re.IGNORECASE), Part.MATERIALS),
    (re.compile("кабел", re.IGNORECASE), Part.CABLES),
    (re.compile("коммуникац|оборудован|шкаф", re.IGNORECASE), Part.EQUIPMENT),
)


@dataclass(frozen=True)
class Row:
    """Позиция СВС. quantity: число, текст (не число) или None — пусто."""

    part: Part
    name: str
    mark: str
    unit: str
    quantity: float | str | None

    @property
    def amount(self) -> float:
        """Количество для расчётов; не число — 0 (о такой строке уже есть предупреждение)."""
        return self.quantity if isinstance(self.quantity, float) else 0.0

    def fits(self, pattern: re.Pattern[str]) -> bool:
        """Подходит ли наименование или марка."""
        return bool(pattern.search(self.name) or pattern.search(self.mark))


@dataclass(frozen=True)
class Svs:
    """СВС одного проекта: label — «СВС СС» или «ТН 110кВ», voltage — для порядка разделов ТН."""

    label: str
    rows: tuple[Row, ...]
    voltage: int = 0

    def part(self, *parts: Part) -> list[Row]:
        """Позиции разделов в порядке СВС."""
        return [row for row in self.rows if row.part in parts]


def warning(code: str, message: str, value: str | None = None) -> Issue:
    """Предупреждение о содержимом СВС."""
    return Issue(severity=Severity.WARNING, code=code, message=message, value=value)


def _row(part: Part, position: Position) -> Row:
    """Позиция листа → строка раздела."""
    name, mark, unit = (str(position.values[i] or "") for i in (NAME, MARK, UNIT))
    quantity = position.values[QUANTITY]
    if isinstance(quantity, int | float):
        quantity = round(float(quantity), 2)
    return Row(part, name or mark, mark, unit, quantity)


def split_parts(entries: Sequence[Entry]) -> tuple[list[Row], list[Issue]]:
    """Позиции с разделами. Раздел с незнакомым заголовком считается оборудованием, с предупреждением."""
    rows: list[Row] = []
    issues: list[Issue] = []
    part: Part | None = None
    for entry in entries:
        if isinstance(entry, Section):
            found = next((kind for pattern, kind in _TITLES if pattern.search(entry.title)), None)
            if found is None:
                message = "Раздел СВС не узнан по заголовку: его позиции обработаны как оборудование."
                issues.append(warning("wl.section", message, entry.title))
            part = found or Part.EQUIPMENT
            continue
        if part is None:
            message = "Позиция стоит до первого заголовка раздела: обработана как оборудование."
            issues.append(warning("wl.no_section", message, str(entry.values[NAME] or "")))
        rows.append(_row(part or Part.EQUIPMENT, entry))
    return rows, issues


def main_svs(entries: Sequence[Entry], rules: Rules) -> tuple[Svs, list[Issue]]:
    """СВС проекта СС; предупреждения о разделах, которых в ней нет."""
    rows, issues = split_parts(entries)
    svs = Svs("СВС СС", tuple(rows))
    for part in Part:
        if not svs.part(part):
            message = "В СВС проекта СС нет раздела: в ведомостях не будет его строк и расчётов по нему."
            issues.append(warning("wl.no_part", message, part.value))
    cabinets = [row for row in svs.part(Part.EQUIPMENT) if row.fits(rules.cabinet)]
    if cabinets and all(row.fits(rules.tn) for row in cabinets):
        message = "В СВС проекта СС все шкафы — ТН. Проверьте, не перепутаны ли файлы СС и ТН."
        issues.append(warning("wl.swapped", message))
    return svs, issues


def tn_svs(entries: Sequence[Entry], file_name: str, rules: Rules) -> tuple[Svs, list[Issue]]:
    """СВС проекта ТН; напряжение — из названия шкафа, нет — из имени файла, нет и там — с предупреждением."""
    rows, issues = split_parts(entries)
    cabinets = [row for row in rows if row.part is Part.EQUIPMENT and row.fits(rules.cabinet)]
    found = {int(m[1]) for row in cabinets for m in rules.tn.finditer(row.name)}
    if not found:
        found = {int(m[1]) for m in rules.tn.finditer(file_name.replace("_", " "))}
        message = "В СВС проекта ТН нет шкафа ТН с напряжением в названии"
        if found:
            message += ": напряжение взято из имени файла."
        else:
            message += ", нет его и в имени файла: раздел назван просто «ТН»."
        issues.append(warning("wl.no_tn_cabinet", message, file_name))
    voltages = sorted(found, reverse=True)
    label = f"ТН {'/'.join(map(str, voltages))}кВ" if voltages else "ТН"
    return Svs(label, tuple(rows), max(voltages, default=0)), issues
