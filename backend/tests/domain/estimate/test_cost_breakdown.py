"""Раскладка затрат: разбор Формы 4 и Формы 1ПН, итоговый расчёт на маленьких сметах."""

import pytest

from app.domain.tools.estimate.cost_breakdown import logic
from app.domain.tools.estimate.cost_breakdown.estimate import Workbook, parse_estimate

HEADER: list[object] = ["", "", "Наименование работ и затрат", "", "", "", "Общая стоимость, \nтенге"]


def form4(
    number: str,
    name: str,
    total: float,
    items: dict[str, float],
    construction: str = "Стройка",
) -> list[list[object]]:
    """Лист локальной сметы как в выгрузке АВС: шапка, «ВСЕГО по смете» и блок «из них» (сумма в G)."""
    rows: list[list[object]] = [
        ["", "", "", "", "", "НДЦС РК 8.01-08-2022", "Форма 4*"],
        ["Наименование стройки", "", construction],
        [f"Локальная смета № {number}"],
        ["", "на ", name],
        HEADER,
        ["", "", "ВСЕГО по смете:", "", "", "", total],
        ["", "", "из них:"],
    ]
    rows += [["", "", label, "тенге", "", "", value] for label, value in items.items()]
    rows += [["", "", "нормативная трудоемкость", "чел.-ч", 100.0], [], ["1", "", "работа"]]
    return rows


def statement(number: str, customer: float) -> list[list[object]]:
    """Лист ведомости ресурсов к смете с итогом оборудования Заказчика."""
    return [
        ["Ведомость материальных ресурсов и оборудования"],
        [f"к локальной смете № {number}"],
        ["Итого оборудование (заказчика)", "", "", "тенге", "", "", customer],
    ]


def form1pn(total: float, vat: float, header_vat: float = 1.0) -> list[list[object]]:
    """Сметный расчёт стоимости ПНР (Форма 1ПН), суммы в тыс. тенге; header_vat — НДС в шапке «Утверждена»."""
    rows: list[list[object]] = [
        ["", "", "", "", "Форма 1ПН"],
        ["Утверждена"],
        ["в сумме", "", total, "тыс. тенге"],
        ["в том числе:"],
        ["налог на добавленную стоимость", "", f"{header_vat}".replace(".", ","), "тыс. тенге"],
    ]
    rows += [[] for _ in range(12)]
    rows += [
        ["1", "2-1-1", "Пусконаладочные работы", "", 100.0],
        ["", "", "Итого в текущих ценах", "", total - vat],
        ["", "", "Налог на добавленную стоимость", "", vat],
        ["", "", "Всего по сметному расчету", "", total],
    ]
    return rows


ELECTRIC = {
    "затраты на труд рабочих": 200.0,
    "в том числе оплата труда рабочих": 120.0,
    "машины и механизмы": 100.0,
    "в том числе оплата труда машинистов": 30.0,
    "материалы, изделия и конструкции": 300.0,
    "оборудование, мебель и инвентарь": 1000.0,
}
DEMOLITION = {
    "затраты на труд рабочих": 50.0,
    "в том числе оплата труда рабочих": 20.0,
    "перевозки": 10.0,
}


def test_parse_estimate_items() -> None:
    estimate = parse_estimate(form4("2-1-2", "Электротехнические решения", 1600, ELECTRIC), "a.xls", "2-1-2")
    assert estimate is not None
    assert (estimate.number, estimate.name, estimate.construction) == (
        "2-1-2",
        "Электротехнические решения",
        "Стройка",
    )
    assert estimate.issues == []
    costs = logic.estimate_costs(estimate)
    assert costs == {
        logic.CUSTOMER: 0,
        logic.EQUIPMENT: 1000,
        logic.MATERIALS: 300,
        logic.LABOR: 80,
        logic.WAGES: 120,
        logic.MACHINIST: 30,
        logic.MACHINES: 70,
        logic.TRANSPORT: 0,
    }
    assert logic.total(costs) == 1600


def test_not_an_estimate() -> None:
    assert parse_estimate([["Ведомость"], ["к локальной смете № 1"]], "a.xls", "в") is None


def test_sum_mismatch_and_unknown_item() -> None:
    items = ELECTRIC | {"накладные расходы": 5.0}
    estimate = parse_estimate(form4("1", "Работы", 1700, items), "a.xls", "1")
    assert estimate is not None
    assert [i.code for i in estimate.issues] == ["estimate.unknown_item", "estimate.sum_mismatch"]
    assert estimate.issues[0].value == "накладные расходы"


def test_no_total() -> None:
    rows = form4("1", "Работы", 1600, ELECTRIC)
    rows[5][2] = "Итого"
    estimate = parse_estimate(rows, "a.xls", "1")
    assert estimate is not None
    assert [i.code for i in estimate.issues] == ["estimate.no_total"]


def test_collect_customer_equipment_commissioning_and_order() -> None:
    books = [
        Workbook(
            "все сметы.xlsx",
            {
                "Q9_2": form4("2-1-10", "Электротехнические решения", 1600, ELECTRIC),
                "QM_2": statement("2-1-10", 400),
                "Q9_1": form4("2-1-9", "Демонтаж", 60, DEMOLITION),
            },
        ),
        Workbook("ПНР.xls", {"1-1-1": form4("1-1-1", "Пусконаладочные работы", 1, {"прочие затраты": 9})}),
        Workbook("ССР.xlsx", {"ССР": [["Сводный сметный расчёт"]]}),
    ]
    collected, issues = logic.collect(books)
    assert [e.number for e in collected.estimates] == ["2-1-9", "2-1-10"]
    assert collected.estimates[1].customer_equipment == 400
    assert collected.commissioning == []
    assert [(i.severity, i.code) for i in issues] == [
        ("warning", "file.no_estimates"),
        ("warning", "commissioning.no_calc"),
    ]


def test_commissioning_from_form_1pn() -> None:
    books = [
        Workbook("сметы.xlsx", {"1": form4("1", "Демонтаж", 60, DEMOLITION)}),
        Workbook("ПНР.xls", {"1-1-1": form4("1-1-1", "Пусконаладочные работы", 1, {"прочие затраты": 9})}),
        Workbook("ССР ПНР.xlsx", {"Лист1": form1pn(total=41851.161, vat=5772.574)}),
    ]
    collected, issues = logic.collect(books)
    assert issues == []
    [calc] = collected.commissioning
    assert calc.amount == 36078587  # НДС из шапки (1,0) не используется
    assert calc.title == "Пусконаладочные работы"  # в имени файла после «ПНР» ничего нет


@pytest.mark.parametrize(
    ("file", "title"),
    [
        ("Сметы на ПНР РЗА.xlsx", "ПНР РЗА, тенге"),
        ("Сметы на ПНР СМИУ.xlsx", "ПНР СМИУ, тенге"),
        ("ССР ПНР.xlsx", "Пусконаладочные работы"),
    ],
)
def test_commissioning_column_title(file: str, title: str) -> None:
    collected, _ = logic.collect([Workbook(file, {"1ПН": form1pn(total=116, vat=16)})])
    assert collected.commissioning[0].title == title


def test_commissioning_with_tiyns() -> None:
    # как «Сметы на ПНР РЗА» Кызылорды: (зарплата + управление) × 1,079 до тенге, затем прибыль 5% с тиынами
    rows: list[list[object]] = [["", "", "", "", "Форма 1ПН"], *[[] for _ in range(10)]]
    rows += [
        ["", "", "Сметная заработная плата", "", 98529.048],
        [
            "",
            "НДЦС РК п.12.32",
            "Затраты на управление и организацию пусконаладочных работ - 4,5%",
            "",
            4433.807,
        ],
        ["", "НДЦС РК п.12.33", "Сметная прибыль - 5%", "", 5148.143],
        ["", "", "Итого в текущих ценах", "", 108110.998],
        ["1", "", "в том числе на 2026 год - 100 % К=1,079", "", 116651.767],
        ["", "", "Налог на добавленную стоимость", "", 18664.283],
        ["", "", "Всего по сметному расчету", "", 135316.05],
    ]
    collected, issues = logic.collect([Workbook("Сметы на ПНР РЗА.xlsx", {"1ПН_abc": rows})])
    assert [i.code for i in issues] == ["estimates.none"]  # в книге только расчёт ПНР
    [calc] = collected.commissioning
    assert (calc.base, calc.profit_rate) == (111096921, 0.05)
    assert calc.amount == 116651767.05


def test_commissioning_sum_mismatch() -> None:
    rows = form1pn(total=116, vat=16)
    rows[-3][-1] = 90.0  # «Итого в текущих ценах» без индекса не даёт «Всего − НДС»
    rows.insert(-3, ["", "", "К=1,079", "", 0])
    collected, issues = logic.collect([Workbook("ПНР.xlsx", {"1ПН": rows})])
    assert [i.code for i in issues] == ["commissioning.no_total", "estimates.none"]
    assert "не сходится" in issues[0].message
    assert collected.commissioning == []  # с ошибкой расчёт не учитывается


def test_commissioning_without_totals() -> None:
    rows = form1pn(total=100, vat=16)[:-1]
    collected, issues = logic.collect([Workbook("ПНР.xlsx", {"1ПН": rows})])
    assert collected.commissioning == []
    assert [i.code for i in issues] == ["commissioning.no_total", "estimates.none"]


def test_collect_duplicate_and_too_much_customer_equipment() -> None:
    other = ELECTRIC | {"материалы, изделия и конструкции": 400.0}
    books = [
        Workbook("a.xls", {"1": form4("1", "Работы", 1600, ELECTRIC), "в": statement("1", 5000)}),
        Workbook("b.xls", {"1": form4("1", "Работы", 1700, other)}),
    ]
    collected, issues = logic.collect(books)
    assert len(collected.estimates) == 1
    assert [i.code for i in issues] == ["estimate.duplicate", "estimate.customer_equipment"]
    assert issues[0].message == (
        "Смета № 1 есть в «a.xls» (лист «1») и в «b.xls» (лист «1»), но это разные редакции. Расходятся: "
        "«ВСЕГО по смете»: 1 600 и 1 700; «материалы, изделия и конструкции»: 300 и 400. "
        "Оставьте файл с актуальной редакцией сметы."
    )


def test_identical_copies_counted_once() -> None:
    books = [
        Workbook(
            "оферта.xlsx",
            {"1": form4("1", "Электрика", 1600, ELECTRIC), "2": form4("2", "Демонтаж", 60, DEMOLITION)},
        ),
        Workbook("1.xls", {"1": form4("1", "Электрика", 1600, ELECTRIC)}),
        Workbook("2.xls", {"2": form4("2", "Демонтаж", 60, DEMOLITION)}),
    ]
    collected, issues = logic.collect(books)
    assert [e.number for e in collected.estimates] == ["1", "2"]
    assert [(i.severity, i.code, i.file) for i in issues] == [
        ("warning", "estimate.copy", "1.xls"),
        ("warning", "estimate.copy", "2.xls"),
    ]


def test_collect_nothing() -> None:
    collected, issues = logic.collect([Workbook("a.xlsx", {"Лист1": [["x"]]})])
    assert collected.estimates == []
    assert [i.code for i in issues] == ["file.no_estimates", "estimates.none"]


def test_build_summary() -> None:
    books = [
        Workbook(
            "a.xlsx",
            {
                "1": form4("1", "Электрика", 1600, ELECTRIC),
                "в": statement("1", 400),
                "2": form4("2", "Демонтаж", 60, DEMOLITION),
            },
        ),
        Workbook("ПНР.xlsx", {"1ПН": form1pn(total=0.058, vat=0.008)}),
    ]
    collected, _ = logic.collect(books)
    params = logic.BreakdownParams(site_overhead=10, profit=5, contingency=3, index=2, vat=10)
    result = logic.build(collected, params)
    lines = {line.kind: line for line in result.lines}
    totals = {kind: logic.total(line.costs) for kind, line in lines.items()}
    smr = 300 + 200 + 100 + 50 + 10  # материалы, труд, машины, транспорт
    kind = logic.LineKind
    assert totals[kind.SUM_ROWS] == 1660
    assert lines[kind.OVERHEAD].title == "Итого с общеплощадочными затратами К=1,1 (10%)"
    assert totals[kind.OVERHEAD] == pytest.approx(1660 + smr * 0.1)
    assert totals[kind.PROFIT] == pytest.approx(smr * 1.1 * 0.05)
    assert totals[kind.CONTINGENCY] == pytest.approx((smr * 1.1 + 1000) * 0.03)
    gross = 1660 + smr * 0.1 + smr * 1.1 * 0.05 + (smr * 1.1 + 1000) * 0.03
    assert lines[kind.INDEX].title == "Итого в текущих ценах к = 2"
    assert totals[kind.INDEX] == pytest.approx(gross * 2)
    assert totals[kind.REFUND] == -400
    assert totals[kind.GRAND] == pytest.approx((gross * 2 - 400) * 1.1)  # ПНР — отдельно, не в строках
    [calc] = result.commissioning
    assert (calc.title, calc.amount) == ("Пусконаладочные работы", 50)
    assert result.construction == "Стройка"


def test_build_without_customer_equipment_and_commissioning() -> None:
    collected, _ = logic.collect([Workbook("a.xlsx", {"2": form4("2", "Демонтаж", 60, DEMOLITION)})])
    result = logic.build(collected, logic.BreakdownParams(site_overhead=8.4))
    assert [line.title for line in result.lines] == [
        "ИТОГО",
        "Итого с общеплощадочными затратами К=1,084 (8,4%)",
        "Сметная прибыль 5%",
        "Непредвиденные затраты 3%",
        "ИТОГО",
        "Итого в текущих ценах к = 1",
        "НДС 16%",
        "ВСЕГО с НДС",
    ]


@pytest.mark.parametrize(
    ("construction", "name"),
    [
        (
            'Реконструкция ячеек 500 кВ с заменой разъединителей на ПС 500кВ "Жезказган" в г.Сатпаев',
            "ПС Жезказган. Раскладка затрат.xlsx",
        ),
        (
            'Реконструкция с заменой силовых трансформаторов Т-1 и Т-2 на ПС-220/35/10кВ "Кызылорда"',
            "ПС Кызылорда. Раскладка затрат.xlsx",
        ),
        ("Реконструкция ПС 110 кВ «Северная»", "ПС Северная. Раскладка затрат.xlsx"),
        ("Строительство ВЛ 220 кВ", "Раскладка затрат.xlsx"),
        ("", "Раскладка затрат.xlsx"),
    ],
)
def test_output_name(construction: str, name: str) -> None:
    assert logic.output_name(construction) == name


def test_same_commissioning_in_two_files_counts_once() -> None:
    calc = form1pn(total=41851.161, vat=5772.574)
    estimates = Workbook("сметы.xlsx", {"1": form4("1", "Демонтаж", 60, DEMOLITION)})
    collected, issues = logic.collect(
        [estimates, *(Workbook(name, {"Лист1": calc}) for name in ("ССР.xlsx", "ПНР.xlsx"))]
    )
    assert [i.code for i in issues] == ["commissioning.copy"]
    assert [c.file for c in collected.commissioning] == ["ССР.xlsx"]


def test_different_commissioning_calcs_are_all_counted() -> None:
    first, second = form1pn(total=41851.161, vat=5772.574), form1pn(total=41851.161, vat=5672.574)
    estimates = Workbook("сметы.xlsx", {"1": form4("1", "Демонтаж", 60, DEMOLITION)})
    collected, _ = logic.collect(
        [estimates, Workbook("ПНР РЗА.xlsx", {"1": first}), Workbook("ПНР СС.xlsx", {"1": second})]
    )
    assert len(collected.commissioning) == 2
