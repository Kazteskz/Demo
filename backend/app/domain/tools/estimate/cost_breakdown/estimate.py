"""Разбор локальной сметы «Форма 4» (выгрузка АВС): итог сметы и блок «из них» по статьям затрат.

Лист сметы узнаётся по строке «Локальная смета № …», ведомость ресурсов — по «к локальной смете № …».
Столбец сумм ищется по заголовку «Общая стоимость», а не по букве. Транспорт — строка «перевозки».
Оборудование Заказчика берётся из ведомости: «Итого оборудование (заказчика)».
"""

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.core.issues import Issue, Severity
from app.domain.kj.text import normalize

type Rows = Sequence[Sequence[object]]

_NUMBER_RE = re.compile(r"^Локальная смета №\s*(\S+)", re.IGNORECASE)
_STATEMENT_RE = re.compile(r"^к локальной смете №\s*(\S+)", re.IGNORECASE)
_COMMISSIONING_RE = re.compile(r"пуско-?\s*наладоч", re.IGNORECASE)
_CUSTOMER_TOTAL = "итого оборудование (заказчика)"
_TOTAL_LABEL = "всего по смете"
_VALUE_HEADER = "общая стоимость"
_HEAD_ROWS = 25  # шапка сметы: номер, наименование, заголовки таблицы
_SUM_TOLERANCE = 1.0  # тенге: суммы в сметах целые, расхождение больше — ошибка в смете

# Строки блока «из них» → поле LocalEstimate
ITEMS: dict[str, str] = {
    "затраты на труд рабочих": "labor",
    "в том числе оплата труда рабочих": "wages",
    "машины и механизмы": "machines",
    "в том числе оплата труда машинистов": "machinist",
    "материалы, изделия и конструкции": "materials",
    "оборудование, мебель и инвентарь": "equipment",
    "перевозки": "transport",
    "прочие затраты": "other",
}
_IGNORED_ITEMS = {"из них:", "из них", "нормативная трудоемкость"}
# Статьи, из которых складывается «ВСЕГО по смете» («в том числе» входят в них)
_TOTAL_PARTS = ("labor", "machines", "materials", "equipment", "transport", "other")


@dataclass
class LocalEstimate:
    """Итоги локальной сметы в тенге по строкам блока «из них».

    labor — затраты на труд рабочих (ЗТР) вместе с оплатой труда wages; machines — машины и механизмы
    вместе с оплатой машинистов machinist; equipment — всё оборудование, в том числе Заказчика
    (customer_equipment, из ведомости ресурсов); other — прочие затраты (бывают в сметах ПНР).
    """

    number: str
    name: str
    construction: str
    file: str
    sheet: str
    total: float = 0
    labor: float = 0
    wages: float = 0
    machines: float = 0
    machinist: float = 0
    materials: float = 0
    equipment: float = 0
    transport: float = 0
    other: float = 0
    customer_equipment: float = 0
    issues: list[Issue] = field(default_factory=list)

    def differences(self, other: "LocalEstimate") -> list[tuple[str, float, float]]:
        """Статьи, в которых копия сметы из другого файла расходится с этой: (статья, здесь, там).

        Пусто — копия та же (например, смета из общего файла оферты и её отдельный файл).
        """
        return [
            (label, getattr(self, key), getattr(other, key))
            for label, key in (("ВСЕГО по смете", "total"), *ITEMS.items())
            if abs(getattr(self, key) - getattr(other, key)) >= 0.5
        ]

    @property
    def is_commissioning(self) -> bool:
        """Смета пусконаладочных работ: в раскладку не входит, ПНР вводятся отдельной суммой."""
        return bool(_COMMISSIONING_RE.search(self.name))


@dataclass(frozen=True)
class Workbook:
    """Прочитанный файл смет: имя файла (для сообщений) и листы {имя: строки}."""

    file: str
    sheets: dict[str, Rows]


def to_number(value: object) -> float | None:
    """Число из ячейки: int/float как есть, текст «1 234,5» — 1234.5; пусто или не число — None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    text = normalize(value).replace(" ", "").replace(",", ".")
    try:
        number = float(text) if text else None
    except ValueError:
        return None
    return number if number is not None and math.isfinite(number) else None


def texts(row: Sequence[object]) -> list[tuple[int, str]]:
    """Непустые текстовые ячейки строки: (индекс столбца, текст без лишних пробелов)."""
    return [(i, normalize(v)) for i, v in enumerate(row) if not isinstance(v, int | float) and normalize(v)]


def _first_match(rows: Rows, pattern: re.Pattern[str]) -> str | None:
    """Первая группа pattern в шапке листа (первые _HEAD_ROWS строк) или None."""
    for row in rows[:_HEAD_ROWS]:
        for _, text in texts(row):
            if match := pattern.match(text):
                return match.group(1)
    return None


def estimate_number(rows: Rows) -> str | None:
    """Номер локальной сметы, если лист — смета «Форма 4»; иначе None."""
    return _first_match(rows, _NUMBER_RE)


def statement_number(rows: Rows) -> str | None:
    """Номер сметы, к которой относится лист-ведомость ресурсов; не ведомость — None."""
    return _first_match(rows, _STATEMENT_RE)


def _label_value(rows: Rows, label: str) -> str:
    """Текст справа от подписи в шапке («на» → наименование работ); нет подписи — пусто."""
    for row in rows[:_HEAD_ROWS]:
        cells = texts(row)
        for n, (_, text) in enumerate(cells):
            if text.lower() == label and n + 1 < len(cells):
                return cells[n + 1][1]
    return ""


def _value_column(rows: Rows, before: int) -> int | None:
    """Столбец «Общая стоимость» в заголовке таблицы выше строки before."""
    for row in rows[:before]:
        for col, text in texts(row):
            if text.lower().startswith(_VALUE_HEADER):
                return col
    return None


def _cell(row: Sequence[object], col: int) -> object:
    """Значение ячейки или None за пределами строки."""
    return row[col] if col < len(row) else None


def parse_estimate(rows: Rows, file: str, sheet: str) -> LocalEstimate | None:
    """Итоги сметы с листа «Форма 4» или None, если лист не смета.

    Проблемы — в issues сметы: нет итога или столбца сумм, неизвестная статья, статьи не сходятся с итогом.
    """
    number = estimate_number(rows)
    if number is None:
        return None
    estimate = LocalEstimate(
        number=number,
        name=_label_value(rows, "на") or _label_value(rows, "наименование объекта"),
        construction=_label_value(rows, "наименование стройки"),
        file=file,
        sheet=sheet,
    )

    def error(code: str, message: str, row: int | None = None, value: str | None = None) -> None:
        estimate.issues.append(
            Issue(
                severity=Severity.ERROR,
                code=code,
                message=message,
                file=file,
                sheet=sheet,
                row=row,
                value=value,
            )
        )

    total_index = next(
        (
            i
            for i, row in enumerate(rows)
            if any(text.lower().startswith(_TOTAL_LABEL) for _, text in texts(row))
        ),
        None,
    )
    if total_index is None:
        error(
            "estimate.no_total",
            f"В смете № {number} нет строки «ВСЕГО по смете». Нужна выгрузка локальной сметы по Форме 4.",
        )
        return estimate
    col = _value_column(rows, total_index)
    total = to_number(_cell(rows[total_index], col)) if col is not None else None
    if col is None or total is None:
        error(
            "estimate.no_value_column",
            f"В смете № {number} не найдена сумма «ВСЕГО по смете» в столбце «Общая стоимость».",
            row=total_index + 1,
        )
        return estimate
    estimate.total = total

    for index in range(total_index + 1, len(rows)):
        cells = texts(rows[index])
        if not cells:
            break
        label = cells[0][1].lower()
        if label in _IGNORED_ITEMS:
            continue
        key = ITEMS.get(label)
        if key is None:
            error(
                "estimate.unknown_item",
                f"В итогах сметы № {number} неизвестная статья затрат. Раскладка знает только статьи "
                "Формы 4: " + ", ".join(f"«{name}»" for name in ITEMS) + ".",
                row=index + 1,
                value=cells[0][1],
            )
            continue
        setattr(estimate, key, to_number(_cell(rows[index], col)) or 0.0)

    parts = sum(getattr(estimate, key) for key in _TOTAL_PARTS)
    if abs(parts - estimate.total) > _SUM_TOLERANCE:
        error(
            "estimate.sum_mismatch",
            f"В смете № {number} сумма статей блока «из них» ({parts:,.0f}) не равна «ВСЕГО по смете» "
            f"({estimate.total:,.0f}). Проверьте выгрузку сметы.".replace(",", " "),
            row=total_index + 1,
        )
    return estimate


def customer_equipment(rows: Rows) -> float | None:
    """Сумма «Итого оборудование (заказчика)» с листа ведомости ресурсов; строки нет — None."""
    for row in rows:
        cells = texts(row)
        if cells and cells[0][1].lower() == _CUSTOMER_TOTAL:
            numbers = [n for n in (to_number(v) for v in row) if n is not None]
            return numbers[-1] if numbers else None
    return None
