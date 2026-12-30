"""Кабельная продукция и монтажные материалы (наконечники, трубки, бирки, стяжки) по листу КЖ и Словарю.

ТЗ нет: правила перенесены из старой программы (docs/KS_materials.py), её явные ошибки исправлены
(см. CLAUDE.md, «Решения по 05 КС_материалы»). Чтение Словаря — dictionary.py, нормы расхода — norms.py.

Кабель с примечанием «Существующий кабель» не учитывается. Оптические патч-корды (марки из
norms.OPTICAL_BRANDS) считаются поштучно: ключ «<марка> <длина> м», одноволоконные («- 1Г -» в наименовании) —
вдвое.
Остальные кабели — «<марка> <жильность>» без «+SH», длины суммируются; по ним считаются материалы.
"""

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.core.filenames import safe_name
from app.core.issues import Issue, Severity, tag_file
from app.domain.kj.checks import parse_length
from app.domain.kj.table import Rows, cable_rows, cell
from app.domain.kj.text import clean
from app.domain.tools.kj.gks.logic import COLUMN_TITLES, GksLayout, is_existing
from app.domain.tools.kj.ks_materials import norms
from app.domain.tools.kj.ks_materials.dictionary import (
    CABLE_SHEET,
    DELETE_CODE,
    DICT_LABEL,
    CableEntry,
    Dictionary,
    match_key,
)

DEFAULT_SHEET = "Вновь прокладываемый кабель"
KJ_LABEL = "КЖ"
OUTPUT_TITLE = "Кабельные материалы"
OUTPUT_HEADERS = ("Наименование", "Марка", "Код", "Ед. изм.", "Количество")

SECTION_CABLES = "Кабельная продукция"
SECTION_MATERIALS = "Монтажные изделия и материалы"

_SH_RE = re.compile(r"\+SH", re.IGNORECASE)
_SINGLE_FIBER_RE = re.compile(r"-\s*1Г\b")  # в match_key: тире уже приведены к дефису
_CORES_RE = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*[xXхХ]")


@dataclass(frozen=True)
class SpecLine:
    """Строка результата. quantity None — пустая ячейка; section — заголовок раздела;
    missing — кабеля нет в Словаре (выделяется жёлтым)."""

    name: str
    mark: str = ""
    code: str = ""
    unit: str = ""
    quantity: float | None = None
    section: bool = False
    missing: bool = False


@dataclass(frozen=True)
class KjCable:
    """Учитываемый кабель КЖ: строка Excel (None — КЖ из PDF), ключ для Словаря (как показать и как
    сравнивать), длина.

    optical — номер марки в norms.OPTICAL_BRANDS (порядок вывода патч-кордов) или None для остального кабеля.
    """

    row: int | None
    label: str
    key: str
    optical: int | None
    length: float
    cores: str
    stp: bool


_OPTICAL_KEYS = [match_key(brand) for brand in norms.OPTICAL_BRANDS]


def output_name(substation: str | None, sheet: str) -> str:
    """«<ПС>. Кабельные материалы.xlsx»; для не основного листа — «… (<лист>)»; без ПС — без префикса."""
    title = OUTPUT_TITLE if sheet == DEFAULT_SHEET else f"{OUTPUT_TITLE} ({sheet})"
    return safe_name(f"{substation}. {title}.xlsx" if substation else f"{title}.xlsx")


def _format_length(length: float) -> str:
    """Длина в ключе патч-корда, как в Словаре: 7 → «7.0», 1.5 → «1.5»."""
    return str(float(length))


def make_cable(brand: str, cores: str, length: float, row: int | None = None) -> KjCable:
    """Кабель по марке, жильности и длине (м): ключ Словаря, признаки патч-корда и STP."""
    cores = cores.replace(".", ",")
    brand_key = match_key(brand)
    optical = _OPTICAL_KEYS.index(brand_key) if brand_key in _OPTICAL_KEYS else None
    label = (
        f"{brand} {_format_length(length)} м"
        if optical is not None
        else _SH_RE.sub("", f"{brand} {cores}").strip()
    )
    return KjCable(
        row=row,
        label=label,
        key=match_key(label),
        optical=optical,
        length=length,
        cores=_SH_RE.sub("", cores),
        stp=brand_key == match_key(norms.STP_BRAND),
    )


def _has_length(value: object) -> bool:
    """Длина читается: число или пусто."""
    try:
        parse_length(value)
    except ValueError:
        return False
    return True


def _kj_cables(rows: Rows, layout: GksLayout) -> list[KjCable]:
    """Учитываемые кабели листа (без существующих). Кабель с длиной не числом пропускается: о ней уже есть
    ошибка (gks.validate), а остальные кабели нужно сверить со Словарём."""
    columns = layout.table.columns
    return [
        make_cable(
            clean(cell(row, columns["brand"])),
            clean(cell(row, columns["cores"])),
            parse_length(cell(row, columns["length"])) or 0.0,
            index + 1,
        )
        for index, row in cable_rows(rows, layout.table)
        if not is_existing(row, layout) and _has_length(cell(row, columns["length"]))
    ]


def used_keys(rows: Rows, layout: GksLayout) -> set[str]:
    """Ключи Словаря, нужные этому листу КЖ."""
    return {cable.key for cable in _kj_cables(rows, layout)}


def _kj_issue(severity: Severity, code: str, message: str, sheet: str | None, cable: KjCable) -> Issue:
    """Проблема кабеля КЖ: строка и столбец «Марка кабеля», значение — ключ для Словаря."""
    return Issue(
        severity=severity,
        code=code,
        message=message,
        file=KJ_LABEL,
        sheet=sheet,
        row=cable.row,
        column=COLUMN_TITLES["brand"],
        value=cable.label,
    )


def check_cables(rows: Rows, layout: GksLayout, sheet: str, dictionary: Dictionary) -> list[Issue]:
    """Сверка кабелей листа КЖ со Словарём (check_cable_list)."""
    return check_cable_list(_kj_cables(rows, layout), sheet, dictionary)


def check_cable_list(cables: Sequence[KjCable], sheet: str | None, dictionary: Dictionary) -> list[Issue]:
    """Сверка кабелей КЖ со Словарём, по проблеме на кабель.

    Нет в Словаре, код «удалить», жильность не разобрать, пустой код — предупреждения;
    кабель с повтором в Словаре — ошибка.
    """
    issues: list[Issue] = []
    for cable in cables:
        entry = dictionary.cables.get(cable.key)
        if cable.key in dictionary.conflicts:
            first, second = dictionary.conflicts[cable.key]
            issues.append(
                _kj_issue(
                    Severity.ERROR,
                    "ks.dict_conflict",
                    f"В Словаре (лист «{CABLE_SHEET}») «{cable.label}» в строках {first} и {second} "
                    "с разными данными. Оставьте одну строку.",
                    sheet,
                    cable,
                )
            )
        elif entry is None:
            materials = "" if cable.optical is not None else ", материалы для него не посчитаны"
            issues.append(
                _kj_issue(
                    Severity.WARNING,
                    "ks.cable_not_found",
                    f"Кабеля «{cable.label}» нет в Словаре (лист «{CABLE_SHEET}», столбец «Полная марка»). "
                    f"В результате он будет без наименования и кода и выделен жёлтым{materials}. "
                    "Добавьте кабель в Словарь.",
                    sheet,
                    cable,
                )
            )
        elif match_key(entry.code) == match_key(DELETE_CODE):
            issues.append(
                _kj_issue(
                    Severity.WARNING,
                    "ks.cable_delete",
                    f"Кабель «{cable.label}» помечен в Словаре кодом «{DELETE_CODE}»: в кабельную продукцию "
                    "он не попадёт.",
                    sheet,
                    cable,
                )
            )
        elif (
            cable.optical is None
            and not cable.stp
            and (entry.lug or entry.tube)
            and _cores(cable.cores) is None
        ):
            issues.append(
                _kj_issue(
                    Severity.WARNING,
                    "ks.cores",
                    f"Не удалось определить число жил из «{cable.cores}»: наконечники и маркировочная трубка "
                    "для кабеля не посчитаны. Укажите жильность в виде «10x1,5».",
                    sheet,
                    cable,
                )
            )
        elif not entry.code:
            issues.append(
                _kj_issue(
                    Severity.WARNING,
                    "ks.no_code",
                    f"У кабеля «{cable.label}» в Словаре не заполнен «Код».",
                    sheet,
                    cable,
                )
            )
    return issues


def unused_conflicts(dictionary: Dictionary, used: set[str]) -> list[Issue]:
    """Повторы в Словаре, не нужные этому КЖ: предупреждения (результат не портят, но Словарь стоит
    поправить)."""
    return tag_file(
        [
            Issue(
                severity=Severity.WARNING,
                code="ks.dict_conflict",
                message=f"«{dictionary.cables[key].key}» уже есть в строке {first} с другими данными. "
                "В этом КЖ такого кабеля нет, но Словарь стоит исправить: оставьте одну строку.",
                sheet=CABLE_SHEET,
                row=second,
                column="Полная марка",
            )
            for key, (first, second) in dictionary.conflicts.items()
            if key not in used
        ],
        DICT_LABEL,
    )


def _cores(cores: str) -> int | None:
    """Число жил из «Жильность x сечение» («10x1,5» → 10); None, если не разобрать."""
    match = _CORES_RE.match(cores)
    return round(float(match.group(1).replace(",", "."))) if match else None


def _cable_line(label: str, entry: CableEntry | None, quantity: float) -> SpecLine:
    """Строка кабельной продукции; без записи в Словаре — с ключом вместо наименования и пометкой missing."""
    if entry is None:
        return SpecLine(label, quantity=quantity, missing=True)
    return SpecLine(entry.name, entry.mark.replace("X", "x"), entry.code, entry.unit, quantity)


def _optical_lines(cables: Sequence[KjCable], dictionary: Dictionary) -> list[SpecLine]:
    """Патч-корды поштучно: марки в порядке OPTICAL_BRANDS, внутри — по длине; одноволоконные — вдвое."""
    counts: dict[str, tuple[int, float, str, int]] = {}
    for cable in cables:
        if cable.optical is not None:
            _, _, _, count = counts.get(cable.key, (cable.optical, cable.length, cable.label, 0))
            counts[cable.key] = (cable.optical, cable.length, cable.label, count + 1)
    lines: list[SpecLine] = []
    for key, (_, _, label, count) in sorted(counts.items(), key=lambda item: item[1][:2]):
        entry = dictionary.cables.get(key)
        # Кабеля нет в Словаре — одноволоконный ли он, видно по самой марке
        double = _SINGLE_FIBER_RE.search(match_key(entry.name if entry else label))
        lines.append(_cable_line(label, entry, count * 2 if double else count))
    return lines


def _copper_lines(cables: Sequence[KjCable], dictionary: Dictionary) -> list[SpecLine]:
    """Остальной кабель: длины суммируются по «<марка> <жильность>», по алфавиту."""
    totals: dict[str, tuple[str, float]] = {}
    for cable in cables:
        if cable.optical is None:
            label, total = totals.get(cable.key, (cable.label, 0.0))
            totals[cable.key] = (label, total + cable.length)
    return [
        _cable_line(label, dictionary.cables.get(key), round(total, 3))
        for key, (label, total) in sorted(totals.items())
    ]


def _material_lines(totals: dict[str, float], dictionary: Dictionary) -> list[SpecLine]:
    """Материалы {марка: количество} строками по алфавиту марок."""
    lines: list[SpecLine] = []
    for key in sorted(totals, key=lambda k: dictionary.materials[k].mark):
        material = dictionary.materials[key]
        lines.append(SpecLine(material.name, material.mark, material.code, material.unit, totals[key]))
    return lines


def material_lines(cables: Sequence[KjCable], dictionary: Dictionary) -> list[SpecLine]:
    """Наконечники, термоусадка и маркировочная трубка по медным кабелям (кроме STP), найденным в Словаре."""
    lugs: dict[str, float] = {}
    shrinks: dict[str, float] = {}
    tubes: dict[str, float] = {}
    for cable in cables:
        entry = dictionary.cables.get(cable.key)
        if cable.optical is not None or cable.stp or entry is None:
            continue
        cores = _cores(cable.cores) or 0
        for mark, totals, amount in (
            (entry.lug, lugs, cores),
            (entry.shrink, shrinks, 1),
            (entry.tube, tubes, cores),
        ):
            if mark:
                key = match_key(mark)
                totals[key] = totals.get(key, 0) + amount

    def lug_count(cores: float) -> int:
        """Жилы × 2 конца × запас, вверх до сотни (round гасит погрешность float: 250 × 2,4 = 600,000…1)."""
        hundreds = cores * norms.LUG_ENDS * norms.LUG_RESERVE / norms.LUG_ROUND
        return math.ceil(round(hundreds, 9)) * norms.LUG_ROUND

    return (
        _material_lines({k: lug_count(v) for k, v in lugs.items()}, dictionary)
        + _material_lines({k: round(v * norms.SHRINK_PER_CABLE, 3) for k, v in shrinks.items()}, dictionary)
        + _material_lines(
            {k: round(v * norms.LUG_ENDS * norms.TUBE_PER_CORE_END, 3) for k, v in tubes.items()}, dictionary
        )
    )


def fixed_lines(cables: Sequence[KjCable]) -> list[SpecLine]:
    """Бирки, разъёмы RJ45, стяжки, изолента и труба — по числу и длине всех учитываемых кабелей."""
    length = sum(cable.length for cable in cables)
    tags_raw = (len(cables) * norms.TAGS_PER_CABLE + length / norms.TAG_EVERY_M) * norms.TAG_RESERVE
    tags = math.ceil(round(tags_raw, 9))
    rj45 = math.ceil(round(sum(cable.stp for cable in cables) * norms.RJ45_RESERVE, 9))
    ties = math.ceil(tags / norms.TIES_ROUND) * norms.TIES_ROUND
    rj45_line, tie_180, tie_265, tape, pipe = norms.FIXED_LINES
    return [
        SpecLine(*norms.TAG_LINE, quantity=tags),
        SpecLine(*rj45_line, quantity=rj45),
        SpecLine(*tie_180, quantity=ties),
        SpecLine(*tie_265, quantity=ties),
        SpecLine(*tape, quantity=norms.TAPE_KG),
        SpecLine(*pipe),
    ]


def product_lines(cables: Sequence[KjCable], dictionary: Dictionary) -> list[SpecLine]:
    """Кабельная продукция: оптика, затем остальной кабель; с кодом «удалить» — не попадают."""
    return [
        line
        for line in _optical_lines(cables, dictionary) + _copper_lines(cables, dictionary)
        if match_key(line.code) != match_key(DELETE_CODE)
    ]


def build(rows: Rows, layout: GksLayout, dictionary: Dictionary) -> list[SpecLine]:
    """Таблица результата: раздел кабельной продукции (оптика, затем остальной кабель) и раздел материалов.

    Кабели с кодом «удалить» в кабельную продукцию не попадают. Вызывается только без ошибок проверки.
    """
    cables = _kj_cables(rows, layout)
    return [
        SpecLine(SECTION_CABLES, section=True),
        *product_lines(cables, dictionary),
        SpecLine(SECTION_MATERIALS, section=True),
        *material_lines(cables, dictionary),
        *fixed_lines(cables),
    ]


def rows_for_excel(lines: Sequence[SpecLine]) -> list[tuple[str, str, str, str, str | float]]:
    """Строки для записи: пустое количество — пустая ячейка, целые числа без «.0»."""
    result: list[tuple[str, str, str, str, str | float]] = []
    for line in lines:
        quantity: str | float = "" if line.quantity is None else line.quantity
        if isinstance(quantity, float) and quantity.is_integer():
            quantity = int(quantity)
        result.append((line.name, line.mark, line.code, line.unit, quantity))
    return result
