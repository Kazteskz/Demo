"""Прогон «ГКС» на реальном КЖ из docs/04 (локально; без папки docs тест пропускается).

Эталоны «<лист> ГСИКБ» должны совпасть построчно для обоих листов. В образце КЖ у существующих кабелей
длина «-», поэтому ошибки проверки здесь не учитываются: «-» по ТЗ запрещён, и наша проверка такой файл
не пропускает.
"""

from pathlib import Path

import pytest

from app.domain.tools.kj.gks import logic
from app.infra.excel import read_workbook

DOCS = Path(__file__).resolve().parents[4] / "docs" / "04_ВПО. ГКС"
KJ = DOCS / "PAS_SS_Satpaev_Cable_List_C1 кабельный журнал.xlsx"


@pytest.mark.skipif(not KJ.exists(), reason="нет docs/ с реальными КЖ")
@pytest.mark.parametrize("sheet", ["Вновь прокладываемый кабель", "Демонтируемый кабель"])
def test_matches_reference(sheet: str) -> None:
    rows = read_workbook(KJ)[sheet]
    layout, _ = logic.validate(rows, sheet)
    assert layout is not None
    got = [(r.cable_type, r.manufacturer, r.length, r.quantity) for r in logic.build(rows, layout)]

    reference = next(iter(read_workbook(DOCS / logic.output_name(sheet)).values()))
    expected = [(str(r[1]), str(r[3]), float(str(r[4])), int(float(str(r[5])))) for r in reference[2:]]
    assert got == expected
