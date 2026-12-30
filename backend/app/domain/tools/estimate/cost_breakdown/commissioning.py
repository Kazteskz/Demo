"""Сметный расчёт стоимости пусконаладочных работ (Форма 1ПН): сумма ПНР без НДС для раскладки, с тиынами.

Сумма считается как у сметчиков (Жезказган и Кызылорда сходятся до тиына):
1. база — «Итого в текущих ценах» без сметной прибыли (зарплата + управление ПНР или командировочные);
2. база × индекс (К = 1,079 из строки «… К=1,079»; если его нет в тексте — отношение проиндексированной суммы
   к «Итого в текущих ценах», до 3 знаков), округлённая до тенге;
3. + сметная прибыль (% из строки «Сметная прибыль - 5%»), если она есть в расчёте.

Например, РЗА Кызылорды: (98 529,048 + 4 433,807) тыс. × 1,079 = 111 096 921 + 5% = 116 651 767,05. Итог
расчёта «Всего − НДС» (в тыс. тенге с 3 знаками, то есть без тиынов) служит проверкой: расхождение больше
тенге — ошибка. НДС в шапке расчёта («в том числе: налог…») не используется: в Жезказгане он чужой.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.core.issues import Issue, Severity
from app.domain.tools.estimate.cost_breakdown.estimate import Rows, texts, to_number

_FORM_RE = re.compile(r"^Форма 1ПН$", re.IGNORECASE)
_NAME_RE = re.compile(r"ПНР\s+(\S.*)$")
_INDEX_RE = re.compile(r"К\s*=\s*(\d+[.,]\d+)")
_PERCENT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")
_TOTAL = "всего по сметному расчету"
_VAT = "налог на добавленную стоимость"
_CURRENT = "итого в текущих ценах"
_PROFIT = "сметная прибыль"
_THOUSAND = 1000
_HEAD_ROWS = 5
_TOLERANCE = 1.5  # тенге: итог расчёта в тыс. тенге с 3 знаками округлён до тенге


@dataclass
class CommissioningCalc:
    """Расчёт ПНР из файла.

    base — проиндексированная база без прибыли, в целых тенге; profit_rate — доля прибыли (0.05) или 0;
    amount — сумма ПНР без НДС с тиынами (base × (1 + profit_rate)); 0, если расчёт не прочитан (см. issues).
    """

    file: str
    sheet: str
    base: float = 0
    profit_rate: float = 0
    issues: list[Issue] = field(default_factory=list)

    @property
    def amount(self) -> float:
        """Сумма ПНР без НДС, с тиынами."""
        return round(self.base * (1 + self.profit_rate), 2)

    def same_as(self, other: "CommissioningCalc") -> bool:
        """Тот же расчёт: совпадают база и прибыль."""
        return (self.base, self.profit_rate) == (other.base, other.profit_rate)

    @property
    def title(self) -> str:
        """Заголовок столбца раскладки по имени файла: «Сметы на ПНР РЗА» → «ПНР РЗА, тенге» (как у сметчиков
        Кызылорды); в имени после «ПНР» ничего нет — «Пусконаладочные работы»."""
        stem = self.file.rsplit(".", 1)[0]
        match = _NAME_RE.search(stem)
        return f"ПНР {match.group(1).strip()}, тенге" if match else "Пусконаладочные работы"


def is_commissioning_calc(rows: Rows) -> bool:
    """Лист — сметный расчёт стоимости ПНР по Форме 1ПН."""
    return any(_FORM_RE.match(text) for row in rows[:_HEAD_ROWS] for _, text in texts(row))


def _last_number(row: Sequence[object]) -> float | None:
    """Последнее число в строки (сумма стоит правее подписи) или None."""
    numbers = [n for n in (to_number(v) for v in row) if n is not None]
    return numbers[-1] if numbers else None


def _decimal(text: str) -> float:
    """«1,079» → 1.079."""
    return float(text.replace(",", "."))


def parse_commissioning(rows: Rows, file: str, sheet: str) -> CommissioningCalc:
    """Сумма ПНР без НДС из Формы 1ПН (см. модуль); нет итогов или сумма не сходится — ошибка в issues."""
    calc = CommissioningCalc(file=file, sheet=sheet)

    def error(message: str) -> CommissioningCalc:
        calc.issues.append(
            Issue(
                severity=Severity.ERROR,
                code="commissioning.no_total",
                message=f"В сметном расчёте ПНР (Форма 1ПН) {message} ПНР не могут быть учтены.",
                file=file,
                sheet=sheet,
            )
        )
        return calc

    labels = [" ".join(text for _, text in texts(row)).lower() for row in rows]
    total_index = max((i for i, label in enumerate(labels) if _TOTAL in label), default=None)
    current_index = next((i for i, label in enumerate(labels) if i >= _HEAD_ROWS and _CURRENT in label), None)
    if total_index is None or current_index is None:
        return error("не найдены строки «Итого в текущих ценах» и «Всего по сметному расчету».")
    vat = next(
        (
            _last_number(rows[i])
            for i in range(total_index - 1, current_index, -1)
            if _VAT in labels[i]  # НДС из таблицы, не из шапки «Утверждена»
        ),
        None,
    )
    total, current = _last_number(rows[total_index]), _last_number(rows[current_index])
    if total is None or vat is None or not current:
        return error("не найдены суммы «Итого в текущих ценах», «Налог на добавленную стоимость» и «Всего».")
    expected = (total - vat) * _THOUSAND  # без тиынов

    profit = 0.0
    for i in range(current_index):
        # перед подписью — шифр норматива («НДЦС РК 8.01-08-2022 п.12.33 Сметная прибыль - 5%»)
        _, found, rest = labels[i].partition(_PROFIT)
        if found and (match := _PERCENT_RE.search(rest)):
            profit = _last_number(rows[i]) or 0.0
            calc.profit_rate = _decimal(match.group(1)) / 100
    index_match = next(
        (m for label in labels[current_index:total_index] if (m := _INDEX_RE.search(label.upper()))), None
    )
    index = _decimal(index_match.group(1)) if index_match else round(expected / (current * _THOUSAND), 3)

    calc.base = round((current - profit) * index * _THOUSAND)
    if abs(calc.amount - expected) > _TOLERANCE:
        calc.base, calc.profit_rate = 0, 0
        return error(
            f"сумма по составляющим ({calc.amount:,.2f}) не сходится с «Всего» без НДС ({expected:,.0f}). "
            "Проверьте расчёт.".replace(",", " ").replace(".", ",")
        )
    return calc
