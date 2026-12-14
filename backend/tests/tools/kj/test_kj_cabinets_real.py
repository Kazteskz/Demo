"""Прогон «КЖ + шкафы» на реальных файлах из docs/03 (локально; без папки docs тест пропускается).

Эталон Ред 15 = Ред 14 + Словарь. Ред 14 содержит кириллицу в номерах («=Е08+U1»), которую старая программа
молча исправляла, а наша проверка не пропускает. Поэтому вызывается produce, минуя проверку,
а расхождения с эталоном допускаются только там, где они сводятся к кириллическим двойникам латинских букв.
"""

from pathlib import Path

import openpyxl
import pytest

from app.tools.base import ToolFile
from app.tools.kj.kj_cabinets import KjCabinetsTool

DOCS = Path(__file__).resolve().parents[4] / "docs" / "03_ВПО. КЖ+шкафы"
KJ = DOCS / "ПС Жетысу. Кабельный журнал. Ред 14.xlsx"
DICTIONARY = DOCS / "ПС Жетысу. Шкафы. Словарь.xlsx"
REFERENCE = DOCS / "ПС Жетысу. Кабельный журнал. Ред 15.xlsx"
LATIN = str.maketrans("АВЕКМНОРСТХ", "ABEKMHOPCTX")


@pytest.mark.skipif(not REFERENCE.exists(), reason="нет docs/ с реальными файлами")
def test_matches_reference(tmp_path: Path) -> None:
    tool, files = KjCabinetsTool(), {"kj": ToolFile(KJ), "dict": ToolFile(DICTIONARY)}
    data = tool.prepare(files).data  # проверку эталон не проходит (кириллица), поэтому produce напрямую
    assert data is not None
    kj, errors = tool.produce(data, files, tmp_path, {})
    assert (kj.name, errors.name) == (
        "ПС Жетысу. Кабельный журнал. Ред 15.xlsx",
        "ПС Жетысу. Шкафы. Ошибки.xlsx",
    )

    got, ref = openpyxl.load_workbook(kj), openpyxl.load_workbook(REFERENCE)
    for sheet in ref.sheetnames:
        for row in ref[sheet].iter_rows(min_row=1, max_col=10):
            for expected in row:
                actual = got[sheet][expected.coordinate]
                if actual.fill.fill_type == "solid":  # шкаф с кириллицей не найден в Словаре
                    continue
                assert str(actual.value or "").translate(LATIN) == str(expected.value or "").translate(
                    LATIN
                ), (
                    sheet,
                    expected.coordinate,
                )
