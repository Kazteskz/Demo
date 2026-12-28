"""Прогон «ГКС» на реальных КЖ: Excel из docs/04 и PDF из EPLAN (локально; без папки docs пропускается).

Эталоны «<лист> ГСИКБ» должны совпасть построчно для обоих листов. В образце КЖ у существующих кабелей
длина «-», поэтому ошибки проверки здесь не учитываются: «-» по ТЗ запрещён, и наша проверка такой файл
не пропускает.
"""

from pathlib import Path

import pytest

from app.domain.tools.kj.gks import logic
from app.infra.excel import read_workbook
from app.tools.base import ToolFile
from app.tools.kj.gks import GksTool

DOCS = Path(__file__).resolve().parents[4] / "docs" / "04_ВПО. ГКС"
PDF_DOCS = DOCS.parent / "Создание кж и скс схем"
KJ = DOCS / "PAS_SS_Satpaev_Cable_List_C1 кабельный журнал.xlsx"


@pytest.mark.skipif(not KJ.exists(), reason="нет docs/ с реальными КЖ")
@pytest.mark.parametrize("sheet", ["Вновь прокладываемый кабель", "Демонтируемый кабель"])
def test_matches_reference(sheet: str) -> None:
    rows = read_workbook(KJ)[sheet]
    layout, _ = logic.validate(rows, sheet)
    assert layout is not None
    got = [
        (r.cable_type, r.manufacturer, r.length, r.quantity)
        for r in logic.build(logic.read_cables(rows, layout))
    ]

    reference = next(iter(read_workbook(DOCS / logic.output_name(sheet)).values()))
    expected = [(str(r[1]), str(r[3]), float(str(r[4])), int(float(str(r[5])))) for r in reference[2:]]
    assert got == expected


@pytest.mark.parametrize(
    ("name", "pieces", "total", "codes"),
    [
        ("1102796-2025-1-1-CC_КЖ.pdf", 56, 124, set()),
        ("1199489-2026-1-1-СС-КЖ.pdf", 76, 125, {"gks.other_project"}),
    ],
)
def test_eplan_pdf(tmp_path: Path, name: str, pieces: int, total: int, codes: set[str]) -> None:
    """pieces — патч-корды (одноволоконные — вдвое), total — кабели, вошедшие в спецификацию."""
    path = PDF_DOCS / name
    if not path.exists():
        pytest.skip("нет docs/ с реальными КЖ")
    files = {"kj": ToolFile(path, None)}
    tool = GksTool()
    prepared = tool.prepare(files)
    assert {i.code for i in prepared.issues} == codes
    assert prepared.data is not None
    assert sum(logic.is_included(c) for c in prepared.data.cables) == total
    [output] = tool.produce(prepared.data, files, tmp_path, {})
    assert output.name == f"{path.stem} ГСИКБ.xlsx"
    rows = next(iter(read_workbook(output).values()))[1:]
    assert sum(int(float(str(r[5]))) for r in rows if str(r[1]).endswith(" м")) == pieces
