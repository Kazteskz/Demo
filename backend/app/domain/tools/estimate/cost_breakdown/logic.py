"""Раскладка затрат по локальным сметам и итоговый расчёт как в ССР.

Строка раскладки — одна локальная смета. Статьи из блока «из них»:
- оборудование — отдельно оборудование Заказчика (из ведомости ресурсов) и остальное;
- затраты на труд рабочих (ЗТР) — двумя столбцами: оплата труда (ОТ) и ЗТР − ОТ;
- машины и механизмы — зарплата машинистов и эксплуатация машин (машины − машинисты);
- материалы, перевозки (транспорт).

Итоговый расчёт (одинаков в проектах Жезказган и Кызылорда, сходится с их ССР до тенге):
1. общеплощадочные затраты — % только на СМР (материалы, труд, машины, транспорт);
2. сметная прибыль — % на СМР вместе с общеплощадочными;
3. непредвиденные — % на СМР с общеплощадочными и на всё оборудование;
4. индекс пересчёта в текущие цены — ко всему;
5. возврат оборудования Заказчика — вычитается его исходная сумма, без непредвиденных и индекса
   (так в ССР Кызылорды: 3% и индекс на это оборудование остаются в контракте);
6. НДС на всё.
ПНР — итоги сметных расчётов стоимости ПНР (Форма 1ПН) без НДС, уже в текущих ценах: отдельными столбцами
справа (как у сметчиков Кызылорды), со своим НДС; «ИТОГО СМР+ПНР» — общий итог.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from app.core.issues import Issue, Severity
from app.domain.tools.estimate.cost_breakdown.commissioning import (
    CommissioningCalc,
    is_commissioning_calc,
    parse_commissioning,
)
from app.domain.tools.estimate.cost_breakdown.estimate import (
    LocalEstimate,
    Workbook,
    customer_equipment,
    parse_estimate,
    statement_number,
)

OUTPUT_TITLE = "Раскладка затрат"
# «…на ПС 500кВ "Жезказган"…», «…на ПС-220/35/10кВ "Кызылорда"» → Жезказган, Кызылорда
_SUBSTATION_RE = re.compile(r"\bПС\b[^\"«]*[\"«]\s*([^\"»]+?)\s*[\"»]")
_UNSAFE_RE = re.compile(r'[\\/:*?"<>|]+')


def output_name(construction: str) -> str:
    """Имя файла раскладки с объектом: «ПС Жезказган. Раскладка затрат.xlsx». Подстанции в «Наименовании
    стройки» нет (или его нет в сметах) — просто «Раскладка затрат.xlsx»."""
    match = _SUBSTATION_RE.search(construction)
    if not match:
        return f"{OUTPUT_TITLE}.xlsx"
    name = _UNSAFE_RE.sub(" ", match.group(1)).strip()
    return f"ПС {name}. {OUTPUT_TITLE}.xlsx"


# Столбцы затрат в порядке раскладки
CUSTOMER = "customer_equipment"
EQUIPMENT = "equipment"
MATERIALS = "materials"
LABOR = "labor"
WAGES = "wages"
MACHINIST = "machinist"
MACHINES = "machines"
TRANSPORT = "transport"
COLUMNS = (CUSTOMER, EQUIPMENT, MATERIALS, LABOR, WAGES, MACHINIST, MACHINES, TRANSPORT)
# Заголовки как в раскладке заказчика (Жезказган, лист «Общ»); LABOR — ЗТР без оплаты труда
COLUMN_TITLES = {
    CUSTOMER: "Стоимость оборудования Заказчика, в тенге",
    EQUIPMENT: "Стоимость оборудов., в тенге",
    MATERIALS: "Стоимость материала, в тенге",
    LABOR: "Затраты на труд рабочих",
    WAGES: "Оплата труда рабочих",
    MACHINIST: "З/ плата машинистов, в тенге",
    MACHINES: "Эксплуатация машин, в тенге",
    TRANSPORT: "Трансп. расходы, в тенге",
}
NUMBER_TITLE = "№ п/п"
NAME_TITLE = "Наименование работ"
TOTAL_TITLE = "Итого СМР"
GRAND_TOTAL_TITLE = "ИТОГО СМР+ПНР, тенге"
SMR = (MATERIALS, LABOR, WAGES, MACHINIST, MACHINES, TRANSPORT)
ALL_EQUIPMENT = (CUSTOMER, EQUIPMENT)

type Costs = dict[str, float]


@dataclass(frozen=True)
class BreakdownParams:
    """Параметры расчёта; проценты — в процентах (8.4, а не 0.084)."""

    site_overhead: float
    profit: float = 5
    contingency: float = 3
    index: float = 1
    vat: float = 16


@dataclass(frozen=True)
class Collected:
    """Всё нужное для раскладки из загруженных файлов: локальные сметы (по номеру) и расчёты ПНР."""

    estimates: list[LocalEstimate]
    commissioning: list[CommissioningCalc]


@dataclass(frozen=True)
class EstimateRow:
    """Строка раскладки: смета и её затраты по столбцам."""

    estimate: LocalEstimate
    costs: Costs


class LineKind(StrEnum):
    """Что считает строка итогового расчёта (по нему отчёт строит формулу Excel)."""

    SUM_ROWS = "sum_rows"  # сумма строк смет
    OVERHEAD = "overhead"  # предыдущий итог, СМР × (1 + ОПЗ)
    PROFIT = "profit"  # СМР строки OVERHEAD × прибыль
    CONTINGENCY = "contingency"  # СМР и оборудование строки OVERHEAD × непредвиденные
    SUM_CHARGES = "sum_charges"  # OVERHEAD + PROFIT + CONTINGENCY
    INDEX = "index"  # предыдущий итог × индекс
    REFUND = "refund"  # минус оборудование Заказчика из SUM_ROWS
    SUM_REFUND = "sum_refund"  # INDEX + REFUND
    VAT = "vat"  # предыдущий итог × НДС
    GRAND = "grand"  # предыдущий итог + НДС


@dataclass(frozen=True)
class SummaryLine:
    """Строка итогового расчёта под сметами: подпись, суммы по столбцам, вид и множитель (rate).

    rate — число из формулы: 1,084 для ОПЗ 8,4%, 0,05 для прибыли, индекс, 0,16 для НДС; у сумм — 1.
    """

    title: str
    costs: Costs
    kind: LineKind
    rate: float = 1


@dataclass(frozen=True)
class Breakdown:
    """Готовая раскладка: строки смет, итоговый расчёт, наименование стройки (из смет) и расчёты ПНР."""

    construction: str
    rows: list[EstimateRow]
    lines: list[SummaryLine]
    commissioning: list[CommissioningCalc]


def _issue(severity: Severity, code: str, message: str, file: str | None = None) -> Issue:
    """Проблема уровня файла или всего набора смет."""
    return Issue(severity=severity, code=code, message=message, file=file)


def _money(value: float) -> str:
    """Сумма для сообщения: целые тенге с пробелами между разрядами («1 234 567»)."""
    return f"{value:,.0f}".replace(",", " ")


def _sort_key(number: str) -> tuple[tuple[int, int | str], ...]:
    """Естественный порядок номеров: «2-1-10» после «2-1-9»."""
    return tuple((0, int(p)) if p.isdecimal() else (1, p) for p in re.split(r"[-.]", number))


def collect(workbooks: Iterable[Workbook]) -> tuple[Collected, list[Issue]]:
    """Локальные сметы и расчёты ПНР из всех файлов и проблемы.

    Файл без смет и расчётов ПНР — предупреждение. Локальная смета ПНР в строки не входит: ПНР берутся из
    расчёта по Форме 1ПН; если смета ПНР есть, а расчёта нет — предупреждение «ПНР не учтены». Повтор номера
    сметы с теми же суммами (общий файл оферты + отдельные файлы смет) — учитывается один раз, одно
    предупреждение на файл с копиями; с другими суммами — ошибка. Так же расчёт ПНР из другого файла с теми же
    суммами учитывается один раз, с предупреждением. Оборудование Заказчика больше всего
    оборудования сметы — ошибка. Нет ни одной сметы — ошибка.
    """
    estimates: dict[str, LocalEstimate] = {}
    commissioning: list[CommissioningCalc] = []
    commissioning_estimates: list[LocalEstimate] = []
    customer: dict[str, float] = {}
    copies: dict[str, list[str]] = {}  # файл с копиями → номера смет, уже загруженных из других файлов
    issues: list[Issue] = []
    for book in workbooks:
        found = 0
        for sheet, rows in book.sheets.items():
            if is_commissioning_calc(rows):
                found += 1
                calc = parse_commissioning(rows, book.file, sheet)
                if calc.issues:
                    issues.extend(calc.issues)
                    continue
                same = next((c for c in commissioning if c.file != book.file and c.same_as(calc)), None)
                if same:
                    issues.append(
                        _issue(
                            Severity.WARNING,
                            "commissioning.copy",
                            f"Расчёт ПНР в «{book.file}» совпадает с расчётом в «{same.file}» — учтён один "
                            "раз. Если это разные работы с одинаковой суммой, объедините расчёты в один файл "
                            "на разных листах.",
                            book.file,
                        )
                    )
                    continue
                commissioning.append(calc)
                continue
            if (number := statement_number(rows)) is not None:
                if (amount := customer_equipment(rows)) is not None:
                    customer[number] = amount
                continue
            estimate = parse_estimate(rows, book.file, sheet)
            if estimate is None:
                continue
            found += 1
            if estimate.is_commissioning:  # её статьи не нужны, поэтому и проблемы в них не важны
                commissioning_estimates.append(estimate)
                continue
            issues.extend(estimate.issues)
            if (twin := estimates.get(estimate.number)) is not None:
                differences = twin.differences(estimate)
                if not differences:
                    copies.setdefault(book.file, []).append(estimate.number)
                    continue
                details = "; ".join(
                    f"«{label}»: {_money(here)} и {_money(there)}" for label, here, there in differences
                )
                issues.append(
                    _issue(
                        Severity.ERROR,
                        "estimate.duplicate",
                        f"Смета № {estimate.number} есть в «{twin.file}» (лист «{twin.sheet}») и в "
                        f"«{book.file}» (лист «{sheet}»), но это разные редакции. Расходятся: {details}. "
                        "Оставьте файл с актуальной редакцией сметы.",
                        book.file,
                    )
                )
                continue
            estimates[estimate.number] = estimate
        if not found:
            issues.append(
                _issue(
                    Severity.WARNING,
                    "file.no_estimates",
                    f"В файле «{book.file}» нет локальных смет по Форме 4 (строки «Локальная смета № …») "
                    "и сметного расчёта ПНР по Форме 1ПН, он не учитывается.",
                    book.file,
                )
            )

    for number, amount in customer.items():
        estimate = estimates.get(number)
        if estimate is None:
            continue
        if amount > estimate.equipment + 1:
            issues.append(
                _issue(
                    Severity.ERROR,
                    "estimate.customer_equipment",
                    f"В ведомости к смете № {number} оборудование Заказчика ({amount:,.0f}) больше всего "
                    f"оборудования сметы ({estimate.equipment:,.0f}). Проверьте ведомость ресурсов.".replace(
                        ",", " "
                    ),
                    estimate.file,
                )
            )
            continue
        estimate.customer_equipment = amount

    for file, numbers in copies.items():
        what = (
            f"Смета № {numbers[0]} из «{file}» совпадает"
            if len(numbers) == 1
            else f"Сметы № {', '.join(numbers)} из «{file}» совпадают"
        )
        issues.append(
            _issue(
                Severity.WARNING,
                "estimate.copy",
                f"{what} с теми же сметами из других файлов — учтены один раз.",
                file,
            )
        )

    if commissioning_estimates and not commissioning:
        numbers = ", ".join(e.number for e in commissioning_estimates)
        issues.append(
            _issue(
                Severity.WARNING,
                "commissioning.no_calc",
                f"Загружена локальная смета ПНР (№ {numbers}), но нет сметного расчёта стоимости ПНР "
                "(Форма 1ПН): в нём командировочные, затраты на управление, прибыль и индекс. Без него ПНР "
                "в раскладку не попадут — добавьте файл расчёта.",
            )
        )

    if not estimates:
        issues.append(
            _issue(
                Severity.ERROR,
                "estimates.none",
                "Среди загруженных файлов нет ни одной локальной сметы по Форме 4. Загрузите выгрузку смет "
                "из АВС (.xls или .xlsx).",
            )
        )
    ordered = sorted(estimates.values(), key=lambda e: _sort_key(e.number))
    return Collected(ordered, commissioning), issues


def estimate_costs(estimate: LocalEstimate) -> Costs:
    """Затраты сметы по столбцам раскладки; ПНР у сметы нет."""
    return {
        CUSTOMER: estimate.customer_equipment,
        EQUIPMENT: estimate.equipment - estimate.customer_equipment,
        MATERIALS: estimate.materials,
        LABOR: estimate.labor - estimate.wages,
        WAGES: estimate.wages,
        MACHINIST: estimate.machinist,
        MACHINES: estimate.machines - estimate.machinist,
        TRANSPORT: estimate.transport,
    }


def total(costs: Costs) -> float:
    """Итог строки: сумма всех столбцов."""
    return sum(costs.values())


def _empty() -> Costs:
    """Нули во всех столбцах."""
    return dict.fromkeys(COLUMNS, 0.0)


def _add(*parts: Costs) -> Costs:
    """Сумма по столбцам."""
    return {key: sum(part[key] for part in parts) for key in COLUMNS}


def _share(costs: Costs, percent: float, keys: Iterable[str] = COLUMNS) -> Costs:
    """percent % от столбцов keys, остальные — 0."""
    chosen = set(keys)
    return {key: costs[key] * percent / 100 if key in chosen else 0.0 for key in COLUMNS}


def _number(value: float) -> str:
    """Число для подписи строки: 8.4 → «8,4», 1.052706199 → «1,052706199»."""
    return f"{value:.10g}".replace(".", ",")


def build(collected: Collected, params: BreakdownParams) -> Breakdown:
    """Раскладка по сметам и итоговый расчёт строками и подписями как в раскладке заказчика (Жезказган).

    Строки «Возврат стоимости оборудования Заказчика» появляются, только если такое оборудование есть.
    ПНР в строки не входят — они в Breakdown.commissioning (столбцы справа).
    """
    estimates = collected.estimates
    rows = [EstimateRow(e, estimate_costs(e)) for e in estimates]
    lines: list[SummaryLine] = []

    def line(title: str, costs: Costs, kind: LineKind, rate: float = 1) -> Costs:
        lines.append(SummaryLine(title, costs, kind, rate))
        return costs

    base = line("ИТОГО", _add(_empty(), *(r.costs for r in rows)), LineKind.SUM_ROWS)
    factor = 1 + params.site_overhead / 100
    with_overhead = line(
        f"Итого с общеплощадочными затратами К={_number(factor)} ({_number(params.site_overhead)}%)",
        {key: value * factor if key in SMR else value for key, value in base.items()},
        LineKind.OVERHEAD,
        factor,
    )
    profit = line(
        f"Сметная прибыль {_number(params.profit)}%",
        _share(with_overhead, params.profit, SMR),
        LineKind.PROFIT,
        params.profit / 100,
    )
    contingency = line(
        f"Непредвиденные затраты {_number(params.contingency)}%",
        _share(with_overhead, params.contingency, SMR + ALL_EQUIPMENT),
        LineKind.CONTINGENCY,
        params.contingency / 100,
    )
    gross = line("ИТОГО", _add(with_overhead, profit, contingency), LineKind.SUM_CHARGES)
    current = line(
        f"Итого в текущих ценах к = {_number(params.index)}",
        {key: value * params.index for key, value in gross.items()},
        LineKind.INDEX,
        params.index,
    )
    if base[CUSTOMER]:
        refund = line(
            "Возврат стоимости оборудования Заказчика", _share(base, -100, (CUSTOMER,)), LineKind.REFUND
        )
        current = line("ИТОГО", _add(current, refund), LineKind.SUM_REFUND)
    vat = line(f"НДС {_number(params.vat)}%", _share(current, params.vat), LineKind.VAT, params.vat / 100)
    line("ВСЕГО с НДС", _add(current, vat), LineKind.GRAND)

    construction = next((e.construction for e in estimates if e.construction), "")
    return Breakdown(construction=construction, rows=rows, lines=lines, commissioning=collected.commissioning)
