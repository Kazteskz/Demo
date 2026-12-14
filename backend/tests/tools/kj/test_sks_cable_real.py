"""Прогон «Кабель СКС» на реальном КЖ из docs/ (локально; без папки docs тест пропускается).

Эталон «Кабель для СКС. Ред 14» в docs построен из другой редакции КЖ, поэтому сверяются правила, а не строки.
"""

from pathlib import Path

import pytest
from python_calamine import CalamineWorkbook

from app.domain.tools.kj.sks_cable.logic import DEFAULT_SHEET, PRIORITY_CABINETS
from app.tools.base import ToolFile
from app.tools.kj.sks_cable import SksCableTool

DOCS = Path(__file__).resolve().parents[4] / "docs" / "01_ВПО. Кабель СКС"
KJ = DOCS / "ПС Жетысу. Кабельный журнал. Ред 14.xlsx"


@pytest.mark.skipif(not KJ.exists(), reason="нет docs/ с реальными КЖ")
def test_real_kj(tmp_path: Path) -> None:
    tool = SksCableTool()
    files = {"kj": ToolFile(KJ, DEFAULT_SHEET)}
    assert [i for i in tool.validate(files) if i.severity == "error"] == []

    [out] = tool.run(files, tmp_path, {})
    assert out.name == "ПС Жетысу. Кабель для СКС. Ред 14.xlsx"
    sheet = CalamineWorkbook.from_path(str(out)).get_sheet_by_index(0).to_python()
    rows = [[str(v) for v in row] for row in sheet[1:]]

    assert len(rows) > 100
    assert [r[0] for r in rows] == sorted(r[0] for r in rows)
    rank = {c: i for i, c in enumerate(PRIORITY_CABINETS)}
    for number, src, dst in rows:
        assert src != dst, number
        assert rank.get(src, 9) <= rank.get(dst, 9), number
        assert "\n" not in src and "-" not in src.split("+", 1)[-1], number
