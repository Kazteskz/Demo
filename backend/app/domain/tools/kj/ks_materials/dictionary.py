"""Словарь «Кабельные материалы»: чтение листов «Кабель» и «Словарь», проверки, сравнение марок.

- лист «Кабель»: «Полная марка» → наконечник, маркировочная трубка, термоусадочная трубка и строка
  спецификации (наименование, марка, код, ед. изм.);
- лист «Словарь»: марка материала → наименование, код, ед. изм.
"""

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass

from app.core.issues import Issue, Severity, tag_file
from app.domain.kj.table import Rows, cell, locate_columns
from app.domain.kj.text import clean

CABLE_SHEET = "Кабель"
MATERIAL_SHEET = "Словарь"
DICT_LABEL = "Словарь"
DELETE_CODE = "удалить"

CABLE_COLUMNS: dict[str, tuple[str, ...]] = {
    "key": ("полная марка",),
    "lug": ("наконечник",),
    "tube": ("трубка",),
    "shrink": ("термоусадочная трубка",),
    "name": ("наименование",),
    "mark": ("марка",),
    "code": ("код",),
    "unit": ("ед. изм.", "ед.изм.", "единица измерения"),
}
MATERIAL_COLUMNS = {key: CABLE_COLUMNS[key] for key in ("name", "mark", "code", "unit")}
_TITLES = {
    "key": "Полная марка",
    "lug": "Наконечник",
    "tube": "Трубка",
    "shrink": "Термоусадочная трубка",
    "name": "Наименование",
    "mark": "Марка",
    "code": "Код",
    "unit": "Ед. изм.",
}
_HINT = "Шапка — в первой строке листа."

_DASHES_RE = re.compile(r"[‐-―−]")  # все виды тире и минуса → дефис
_SPACES_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class CableEntry:
    """Строка листа «Кабель»: материалы (марки из листа «Словарь», пусто — не нужны) и строка спецификации."""

    row: int
    key: str
    lug: str
    tube: str
    shrink: str
    name: str
    mark: str
    code: str
    unit: str

    def data(self) -> tuple[str, ...]:
        """Всё, кроме номера строки: по этому сравниваются повторы."""
        return (self.lug, self.tube, self.shrink, self.name, self.mark, self.code, self.unit)


@dataclass(frozen=True)
class Material:
    """Строка листа «Словарь»: материал по марке."""

    name: str
    mark: str
    code: str
    unit: str


@dataclass(frozen=True)
class Dictionary:
    """Словарь, ключи — match_key(«Полная марка») и match_key(«Марка»).

    conflicts — ключи, у которых в «Кабель» несколько строк с разными данными: (первая строка, повтор).
    Ошибка ли это, зависит от того, нужен ли такой кабель в КЖ (check_cables / unused_conflicts).
    """

    cables: dict[str, CableEntry]
    materials: dict[str, Material]
    conflicts: dict[str, tuple[int, int]]


def match_key(text: object) -> str:
    """Значение для сравнения марок: без регистра, лишних пробелов, с одним видом тире; NFC (macOS)."""
    text = unicodedata.normalize("NFC", clean(text))
    return _SPACES_RE.sub(" ", _DASHES_RE.sub("-", text)).strip().upper()


def _error(code: str, message: str, sheet: str, row: int | None = None, value: str | None = None) -> Issue:
    """Ошибка в Словаре (метка файла добавляется в read_dictionary)."""
    return Issue(severity=Severity.ERROR, code=code, message=message, sheet=sheet, row=row, value=value)


def _read_materials(rows: Rows) -> tuple[dict[str, Material], list[Issue]]:
    """Лист «Словарь»: {марка: материал}; одна марка с разными данными — ошибка."""
    layout, issues = locate_columns(rows, MATERIAL_SHEET, MATERIAL_COLUMNS, _TITLES, _HINT)
    if layout is None:
        return {}, issues
    materials: dict[str, Material] = {}
    for index in range(layout.data_start, len(rows)):
        values = {key: clean(cell(rows[index], col)) for key, col in layout.columns.items()}
        if not values["mark"]:
            continue
        material = Material(values["name"], values["mark"], values["code"], values["unit"])
        key = match_key(material.mark)
        known = materials.setdefault(key, material)
        if known != material:
            issues.append(
                _error(
                    "ks.dict_material_conflict",
                    f"Материал «{material.mark}» встречается несколько раз с разными данными. "
                    "Оставьте одну строку.",
                    MATERIAL_SHEET,
                    index + 1,
                    material.mark,
                )
            )
    return materials, issues


def _read_cables(
    rows: Rows, materials: Mapping[str, Material]
) -> tuple[dict[str, CableEntry], dict[str, tuple[int, int]], list[Issue]]:
    """Лист «Кабель»: записи, повторы с разными данными и ошибки (материала нет на листе «Словарь»)."""
    layout, issues = locate_columns(rows, CABLE_SHEET, CABLE_COLUMNS, _TITLES, _HINT)
    if layout is None:
        return {}, {}, issues
    cables: dict[str, CableEntry] = {}
    conflicts: dict[str, tuple[int, int]] = {}
    for index in range(layout.data_start, len(rows)):
        values = {key: clean(cell(rows[index], col)) for key, col in layout.columns.items()}
        if not values["key"]:
            continue
        entry = CableEntry(row=index + 1, **values)
        for column in ("lug", "tube", "shrink"):
            mark = values[column]
            if mark and match_key(mark) not in materials:
                issues.append(
                    _error(
                        "ks.dict_material",
                        f"Материала «{mark}» (столбец «{_TITLES[column]}») нет на листе «{MATERIAL_SHEET}». "
                        "Добавьте его туда с наименованием, кодом и единицей измерения.",
                        CABLE_SHEET,
                        entry.row,
                        mark,
                    )
                )
        key = match_key(entry.key)
        known = cables.setdefault(key, entry)
        if known.data() != entry.data() and key not in conflicts:
            conflicts[key] = (known.row, entry.row)
    return cables, conflicts, issues


def read_dictionary(book: Mapping[str, Rows]) -> tuple[Dictionary | None, list[Issue]]:
    """Словарь из листов «Кабель» и «Словарь»; None, если листа или столбца нет. Проблемы помечены «Словарь».

    Повторы «Полной марки» с разными данными здесь не сообщаются: см. Dictionary.conflicts.
    """
    missing = [sheet for sheet in (CABLE_SHEET, MATERIAL_SHEET) if sheet not in book]
    if missing:
        found = ", ".join(f"«{name}»" for name in book)
        issues = [
            _error("ks.dict_sheet", f"В Словаре нет листа «{sheet}». В файле есть листы: {found}.", sheet)
            for sheet in missing
        ]
        return None, tag_file(issues, DICT_LABEL)
    materials, issues = _read_materials(book[MATERIAL_SHEET])
    cables, conflicts, cable_issues = _read_cables(book[CABLE_SHEET], materials)
    issues += cable_issues
    if not materials or not cables:
        return None, tag_file(issues, DICT_LABEL)
    return Dictionary(cables, materials, conflicts), tag_file(issues, DICT_LABEL)
