"""Строки групповой кабельной спецификации: группировка кабелей, порядок блоков и разбивка на листы А3.

Правила — ТЗ «Переделка ГКС: PDF → DXF» и лист +COM/201 ПС Сатпаев:
- оптика — поштучно по длинам; у одноволоконной (1Г) штук вдвое больше: на линию связи нужно два волокна;
- остальные кабели — по марке и жильности, длины складываются, «Кол-во» пустое;
- блоки: оптика LC-LC, оптика ST-ST, LiYCY, NYCY, STP, прочие; между ними и в конце — пустая строка;
- на лист А3 над штампом помещается 31 строка вместе с шапкой.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.kj.text import clean
from app.domain.tools.kj.gks.logic import SpecCable

HEADERS = ("Тип кабеля", "Код заказа", "Завод-изготовитель", "Длина, м", "Кол-во, шт")
TABLE_HEADERS = ("№", *HEADERS)  # в Excel ещё и номер строки
MAX_ROWS = 31  # строк на листе А3 вместе с шапкой
OPTIONAL_BRAND = "509427"  # кабель, который инженер может скрыть
_SIEMENS_PREFIX = "6XV"

_FIBER_RE = re.compile(r"FO\b", re.IGNORECASE)
_SINGLE_FIBER_RE = re.compile(r"[-–—]\s*1Г\b", re.IGNORECASE)
# «ОВК-Б-нг(А)-HF-2Г LC-LC» из КЖ; в спецификации у каждого типа своё полное имя
_OVK_RE = re.compile(r"ОВК-Б-нг\([АA]\)[-\s]HF[-\s]([12])Г\s+(\w+-\w+)", re.IGNORECASE)
_OVK_NAMES = {"1": "ОВК-Б-нг(А) HF – 1Г – 0,5 кН", "2": "ОВК-Б-нг(А) HF – 2Г – 2,7 кН"}
_TIMES_RE = re.compile(r"(?<=\d)\s*[xхXХ×]\s*(?=\d)")
_NUMBER_RE = re.compile(r"\d+(?:,\d+)?")
_FIBER_COUNT_RE = re.compile(r"[-–—\s](\d+)Г\b", re.IGNORECASE)
_OTHER_BLOCK = 5


@dataclass(frozen=True)
class SpecRow:
    """Строка спецификации; пустая — разделитель блоков. length и quantity — текст, если вписано не число."""

    cable_type: str = ""
    order_code: str = ""
    manufacturer: str = ""
    length: float | str | None = None
    quantity: float | str | None = None

    def texts(self) -> tuple[str, ...]:
        """Ячейки таблицы текстом, в порядке HEADERS."""
        values = (self.length, self.quantity)
        return (self.cable_type, self.order_code, self.manufacturer, *(_number_text(v) for v in values))


BLANK = SpecRow()


@dataclass(frozen=True)
class SpecOptions:
    """Галочки формы: вдвое для 1Г, пустые строки между блоками, скрыть кабель 509427."""

    double_single_fiber: bool = True
    separators: bool = True
    hide_optional: bool = False


def _number_text(value: float | str | None) -> str:
    """Число по-русски, целое — без «,0»: 334.5 → «334,5», 7.0 → «7»; None — пусто."""
    if value is None or isinstance(value, str):
        return value or ""
    return str(int(value)) if float(value).is_integer() else str(value).replace(".", ",")


def _fiber_name(brand: str, length: float) -> str:
    """Название отрезка оптики с длиной: «ОВК-Б-нг(А) HF – 1Г – 0,5 кН LC-LC 1,5 м», «… 7,0 м»."""
    match = _OVK_RE.fullmatch(brand)
    name = f"{_OVK_NAMES[match[1]]} {match[2].upper()}" if match else brand
    text = f"{length:.1f}" if round(length, 1) == length else str(length)
    return f"{name} {text.replace('.', ',')} м"


def _fiber_block(brand: str) -> int:
    """Блок оптики — по разъёмам в марке."""
    upper = brand.upper()
    return 0 if "LC-LC" in upper else 1 if "ST-ST" in upper else _OTHER_BLOCK


def _copper_block(brand: str) -> int:
    """Блок остальных кабелей — по марке."""
    upper = brand.upper()
    for block, name in ((2, "LIYCY"), (3, "NYCY"), (4, "STP")):
        if name in upper:
            return block
    return _OTHER_BLOCK


def _sizes(cores: str) -> tuple[float, ...]:
    """Числа жильности для сортировки: «10x1,5» → (10, 1.5)."""
    return tuple(float(n.replace(",", ".")) for n in _NUMBER_RE.findall(cores))


def build(cables: Sequence[SpecCable], options: SpecOptions = SpecOptions()) -> list[SpecRow]:
    """Строки спецификации по отобранным кабелям; с разделителями — и пустая строка в конце."""
    pieces: dict[tuple[str, float], int] = {}
    totals: dict[tuple[str, str], float] = {}
    for cable in cables:
        if options.hide_optional and cable.brand.startswith(OPTIONAL_BRAND):
            continue
        factor = 2 if options.double_single_fiber and _SINGLE_FIBER_RE.search(cable.brand) else 1
        cores = _TIMES_RE.sub("x", cable.cores.replace(".", ","))
        length = float(cable.length or 0)
        if _FIBER_RE.search(cores):
            pieces[cable.brand, length] = pieces.get((cable.brand, length), 0) + factor
        else:
            totals[cable.brand, cores] = totals.get((cable.brand, cores), 0.0) + length * factor

    blocks: dict[int, list[tuple[tuple[object, ...], SpecRow]]] = {}
    for (brand, length), count in pieces.items():
        fibers = _FIBER_COUNT_RE.search(brand)
        maker = "SIEMENS" if brand.upper().startswith(_SIEMENS_PREFIX) else ""
        row = SpecRow(_fiber_name(brand, length), "", maker, length, count)
        key = (0, (float(fibers[1]) if fibers else 0.0,), brand, length)
        blocks.setdefault(_fiber_block(brand), []).append((key, row))
    for (brand, cores), total in totals.items():
        row = SpecRow(f"{brand} {cores}".strip(), length=round(total, 3))
        block = _copper_block(brand)
        # В блоке прочих кабели одной марки рядом, в остальных порядок задают жилы и сечение
        sizes = _sizes(cores)
        key = (1, (), brand, sizes, cores) if block == _OTHER_BLOCK else (1, sizes, brand, cores)
        blocks.setdefault(block, []).append((key, row))

    result: list[SpecRow] = []
    for block in sorted(blocks):
        result += [row for _, row in sorted(blocks[block], key=lambda item: item[0])]
        if options.separators:
            result.append(BLANK)
    return result


def table_rows(rows: Sequence[SpecRow]) -> list[tuple[str | float, ...]]:
    """Строки листа Excel (TABLE_HEADERS); у разделителей номера нет."""
    result: list[tuple[str | float, ...]] = []
    number = 0
    for row in rows:
        number += row != BLANK
        cells = (row.cable_type, row.order_code, row.manufacturer, row.length, row.quantity)
        result.append((number if row != BLANK else "", *("" if c is None else c for c in cells)))
    return result


def _edited_number(value: object) -> float | str | None:
    """Число или текст из ячейки, как вписал инженер."""
    if isinstance(value, (int, float)):
        return float(value)
    return clean(value) or None


def read_table(rows: Sequence[Sequence[object]]) -> list[SpecRow] | None:
    """Спецификация с листа, который написан по table_rows и поправлен инженером; шапка другая — None.

    Строка с номером, у которой стёрто всё остальное, удаляется; без номера — остаётся разделителем.
    """
    if not rows or tuple(clean(v) for v in rows[0][: len(TABLE_HEADERS)]) != TABLE_HEADERS:
        return None
    result: list[SpecRow] = []
    for source in rows[1:]:
        cells = [*source, *([None] * len(TABLE_HEADERS))][: len(TABLE_HEADERS)]
        row = SpecRow(
            clean(cells[1]),
            clean(cells[2]),
            clean(cells[3]),
            _edited_number(cells[4]),
            _edited_number(cells[5]),
        )
        if row != BLANK or not clean(cells[0]):
            result.append(row)
    return result


def paginate(rows: Sequence[SpecRow]) -> list[list[SpecRow]]:
    """Строки по листам А3 (без шапки, не больше MAX_ROWS − 1); пустых — не больше одной подряд.

    Пустая строка на стыке листов и в конце, если для неё нет места, отбрасывается: ради неё новый лист
    не заводится.
    """
    limit = MAX_ROWS - 1
    pages: list[list[SpecRow]] = [[]]
    for row in rows:
        page = pages[-1]
        if row == BLANK and (not page or page[-1] == BLANK or len(page) == limit):
            continue
        if len(page) == limit:
            page = []
            pages.append(page)
        page.append(row)
    for page in pages[:-1]:
        if page[-1] == BLANK:
            page.pop()
    return [page for page in pages if page]
