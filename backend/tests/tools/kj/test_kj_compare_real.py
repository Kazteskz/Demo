"""Прогон «Проверка КЖ» на реальных КЖ из docs/02 (локально; без папки docs тест пропускается).

Эталон: Ред 17 — результат сравнения Ред 15 (старый) с Ред 16 (новый) по листу «Вновь прокладываемый кабель»:
заливка должна совпасть с эталоном ячейка в ячейку, остальные листы — остаться без заливки.
"""

from pathlib import Path

import openpyxl
import pytest
from python_calamine import CalamineWorkbook

from app.tools.base import ToolFile
from app.tools.kj.kj_compare import KjCompareTool

DOCS = Path(__file__).resolve().parents[4] / "docs" / "02_ВПО. Проверка КЖ"
OLD = DOCS / "PAS_TURKIBAS кабельный журнал. Ред 15.xlsx"
NEW = DOCS / "PAS_TURKIBAS кабельный журнал. Ред 16.xlsx"
REFERENCE = DOCS / "PAS_TURKIBAS кабельный журнал. Ред 17.xlsx"
REF_ERRORS = DOCS / "ПС Туркибас. Шкафы. Ошибки.xlsx"
SHEET = "Вновь прокладываемый кабель"


def yellow(path: Path, sheet: str) -> set[str]:
    """Адреса ячеек листа с жёлтой заливкой."""
    ws = openpyxl.load_workbook(path)[sheet]
    return {
        c.coordinate
        for row in ws.iter_rows()
        for c in row
        if c.fill.fill_type == "solid" and str(c.fill.fgColor.rgb).endswith("FFFF00")
    }


@pytest.mark.skipif(not REFERENCE.exists(), reason="нет docs/ с реальными КЖ")
def test_matches_reference(tmp_path: Path) -> None:
    files = {"old": ToolFile(OLD, SHEET), "new": ToolFile(NEW, SHEET)}
    tool = KjCompareTool()
    data = tool.prepare(files).data  # проверку эталон не проходит (кириллица), поэтому produce напрямую
    assert data is not None
    kj, errors = tool.produce(data, files, tmp_path, {})

    # Имена файлов не по шаблону «<ПС>. Кабельный журнал. Ред <N>» — результат получает имя по умолчанию
    assert kj.name == "PAS_TURKIBAS кабельный журнал. Ред 16 (проверка).xlsx"
    assert errors.name == "Шкафы. Ошибки.xlsx"
    assert yellow(kj, SHEET) == yellow(REFERENCE, SHEET)
    assert yellow(kj, "Демонтируемый кабель") == set()
    assert len(openpyxl.load_workbook(kj)[SHEET].merged_cells.ranges) == 22  # объединения сохранены

    got = CalamineWorkbook.from_path(str(errors)).get_sheet_by_index(0).to_python()[1:]
    ref = CalamineWorkbook.from_path(str(REF_ERRORS)).get_sheet_by_index(0).to_python()
    expected = [[str(r[0]).removesuffix(".0"), str(r[1]), str(r[2])] for r in ref if r[1] and r[0] != ""]
    assert got == expected  # строка, номер, ошибка
