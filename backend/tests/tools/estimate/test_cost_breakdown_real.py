"""Раскладка затрат на сметах Жезказгана и Кызылорды из docs/10 Смета (без docs/ — пропуск).

Сверка с раскладками заказчика: Жезказган — «Раскладка затрат .xlsx», лист «Общ » (те же столбцы, подписи
и итоговые строки, значения итогов по каждому столбцу), Кызылорда — «Раскладка затрат Кызалорда.xlsx».
Строки у нас — сметы целиком (у заказчика Жезказгана — вручную собранные разделы), поэтому сравниваются
итоги. Ошибки эталона не повторяются: M17 у заказчика дважды прибавляет прибыль и непредвиденные, M20 и M21
вбиты числами (итог с НДС отличается на 0,12 тенге). Каждая формула результата пересчитывается
и сравнивается со значением в ячейке.
"""

from pathlib import Path

import pytest
from openpyxl import load_workbook

from app.tools.base import ToolFile
from app.tools.estimate.cost_breakdown import CostBreakdownTool
from tests.tools.estimate.formulas import recalculate

DOCS = Path(__file__).resolve().parents[4] / "docs" / "10 Смета"
JEZ = DOCS / "Жезказган"
KYZ = DOCS / "Кызылорда"
DEFAULTS = {"profit": 5, "contingency": 3, "vat": 16}


def _run(tmp_path: Path, paths: list[Path], params: dict[str, float]) -> Path:
    """Прогон инструмента без ошибок проверки; возвращает файл результата."""
    tool = CostBreakdownTool()
    files = {"estimates": ToolFile(path=paths[0], paths=tuple(paths))}
    issues = tool.validate(files)
    assert not [i for i in issues if i.severity == "error"], issues
    [out] = tool.run(files, tmp_path, DEFAULTS | params)
    return out


def _check_formulas(out: Path) -> dict[str, object]:
    """Все формулы дают сохранённые в ячейках значения; возвращает значения по адресам."""
    computed, stored = recalculate(out, "Общ")
    for ref, value in computed.items():
        if isinstance(value, float):
            assert value == pytest.approx(stored[ref], abs=0.01), ref
    return computed


def _by_label(out: Path) -> dict[str, list[object]]:
    """Строки листа по наименованию (столбец B) — последнее вхождение; значения E… как сохранены."""
    sheet = load_workbook(out, data_only=True)["Общ"]
    return {str(row[1]): list(row) for row in sheet.iter_rows(min_row=3, values_only=True)}


def _jez_paths() -> list[Path]:
    return [*sorted(JEZ.glob("Q9_*.xls")), JEZ / "ПНР.xls", JEZ / "ССР ПНР.xlsx"]


@pytest.mark.skipif(not JEZ.exists(), reason="нет docs/10 Смета/Жезказган")
def test_jezkazgan_matches_reference(tmp_path: Path) -> None:
    out = _run(tmp_path, _jez_paths(), {"site_overhead": 8.4, "index": 1.052706199})
    assert out.name == "ПС Жезказган. Раскладка затрат.xlsx"
    _check_formulas(out)
    ours = load_workbook(out, data_only=True)["Общ"]
    ref = load_workbook(JEZ / "Раскладка затрат .xlsx", data_only=True)["Общ "]

    def text(value: object) -> str:
        return " ".join(str(value or "").split())

    assert text(ours["A1"].value) == text(ref["A1"].value)
    # № … «Трансп. расходы» (A–K) как у заказчика; дальше «Итого СМР», ПНР и «ИТОГО СМР+ПНР» (как у Кызылорды)
    assert [text(ours.cell(2, c).value) for c in range(1, 12)] == [
        text(ref.cell(2, c).value) for c in range(1, 12)
    ]
    assert [text(ours.cell(2, c).value) for c in range(12, 15)] == [
        "Итого СМР",
        "Пусконаладочные работы",
        "ИТОГО СМР+ПНР, тенге",
    ]

    first = 3 + 6  # шесть смет, затем итоговый расчёт; строки 19–20 заказчика (ПНР) у нас — столбец
    for offset, ref_row in enumerate((13, 14, 15, 16, 17, 18, 21, 22)):
        row = first + offset
        if ref_row != 18:  # «2026-2027 гг.» в подписи — только у заказчика
            assert text(ours.cell(row, 2).value) == text(ref.cell(ref_row, 2).value), ref_row
        for col in range(5, 12):  # E…K
            expected = ref.cell(ref_row, col).value or 0
            assert (ours.cell(row, col).value or 0) == pytest.approx(expected, abs=0.01), (ref_row, col)
        smr = sum(float(ref.cell(ref_row, c).value or 0) for c in range(5, 12))  # type: ignore[arg-type]
        assert ours.cell(row, 12).value == pytest.approx(smr, abs=0.01), ref_row  # у заказчика M17 — ошибка
        if ref_row in (18, 21, 22):  # ПНР у заказчика — L19, L21, L22; итог с ПНР — M20…M22
            assert ours.cell(row, 13).value == pytest.approx(ref.cell(max(ref_row, 19), 12).value, abs=0.01)
            expected_total = ref.cell(20 if ref_row == 18 else ref_row, 13).value
            assert ours.cell(row, 14).value == pytest.approx(expected_total, abs=0.2), ref_row


@pytest.mark.skipif(not JEZ.exists(), reason="нет docs/10 Смета/Жезказган")
def test_jezkazgan_estimate_rows(tmp_path: Path) -> None:
    out = _run(tmp_path, _jez_paths(), {"site_overhead": 8.4, "index": 1.052706199})
    rows = _by_label(out)
    electric = rows["Электротехнические решения"]
    # № п/п, B:D, оборудование … ПНР, итого
    assert electric[0] == 3
    # E…K (транспорта нет), «Итого СМР», ПНР (у сметы нет), «ИТОГО СМР+ПНР» (только в итогах с ПНР)
    assert electric[4:14] == [
        569533653,
        54862366,
        15353354,
        15752460,
        3996467,
        7753919,
        None,
        667252219,
        None,
        None,
    ]
    labor = load_workbook(out)["Общ"]["G5"].value
    assert labor == "=31105814-H5"  # ЗТР − оплата труда, как у заказчика


@pytest.mark.skipif(not JEZ.exists(), reason="нет docs/10 Смета/Жезказган")
def test_offer_file_with_commissioning(tmp_path: Path) -> None:
    """Общий файл оферты со всеми сметами + локальная смета ПНР с тем же номером 1-1-1, что у демонтажа."""
    tool = CostBreakdownTool()
    paths = [JEZ / "ССР оферта.xlsx", JEZ / "ПНР.xls", JEZ / "объектная.xls"]
    issues = tool.validate({"estimates": ToolFile(path=paths[0], paths=tuple(paths))})
    assert [(i.severity, i.code) for i in issues] == [
        ("warning", "file.no_estimates"),
        ("warning", "commissioning.no_calc"),
    ]


@pytest.mark.skipif(not JEZ.exists(), reason="нет docs/10 Смета/Жезказган")
def test_whole_folder(tmp_path: Path) -> None:
    """Вся папка проекта: сметы есть и в отдельных файлах, и в «ССР оферта.xlsx» — учитываются один раз."""
    paths = sorted(p for p in JEZ.iterdir() if p.suffix in (".xls", ".xlsx"))
    out = _run(tmp_path, paths, {"site_overhead": 8.4, "index": 1.052706199})
    rows = _by_label(out)
    assert rows["ВСЕГО с НДС"][-1] == pytest.approx(1221581204.20, abs=0.01)  # «ИТОГО СМР+ПНР»


@pytest.mark.skipif(not KYZ.exists(), reason="нет docs/10 Смета/Кызылорда")
def test_kyzylorda(tmp_path: Path) -> None:
    paths = [*sorted(KYZ.glob("!*.xlsx")), KYZ / "Сметы на ПНР РЗА.xlsx", KYZ / "Сметы на ПНР СМИУ.xlsx"]
    out = _run(tmp_path, paths, {"site_overhead": 7.3, "index": 1.03924})
    assert out.name == "ПС Кызылорда. Раскладка затрат.xlsx"
    _check_formulas(out)
    rows = _by_label(out)
    sheet = load_workbook(out)["Общ"]
    assert [sheet.cell(2, c).value for c in (5, 13, 14, 15, 16)] == [
        "Стоимость оборудования Заказчика, в тенге",
        "Итого СМР",
        "ПНР РЗА, тенге",
        "ПНР СМИУ, тенге",
        "ИТОГО СМР+ПНР, тенге",
    ]
    assert rows["Возврат стоимости оборудования Заказчика"][4] == pytest.approx(-4281862934)
    all_rows = list(load_workbook(out, data_only=True)["Общ"].iter_rows(values_only=True))
    after_refund = all_rows[-3]  # ИТОГО после возврата: здесь ПНР в текущих ценах без НДС
    assert after_refund[1] == "ИТОГО"
    assert after_refund[12:16] == pytest.approx(
        [1303446603.338, 116651767.05, 7202850.90, 1427301221.288], abs=0.001
    )
    grand = rows["ВСЕГО с НДС"]
    # У сметчиков: M34 1 511 998 059,87, N34 135 316 049,78, O34 8 355 307,04, P34 1 655 669 416,69
    assert grand[12] == pytest.approx(1511998059.8724453)
    assert grand[13:15] == pytest.approx([135316049.778, 8355307.044], abs=0.001)
    assert grand[15] == pytest.approx(1655669416.69, abs=0.01)
    assert rows["Электротехнические решения"][4:6] == [719693006, 238718614]
