"""Тесты очистки текста ячеек: коды оптических боксов в результатах — «_PATCH»."""

import pytest

from app.core.form_book import Fill, FormColumn, FormSheet, Formula, PlainCell, PlainSheet, Summary, map_text
from app.domain.kj.text import upper_patch


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("=X00+A_Patch-C4", "=X00+A_PATCH-C4"),
        ("+D1_patch", "+D1_PATCH"),
        ("=X00+B Patch-C1", "=X00+B_PATCH-C1"),
        ("+A_Patch; +D_Patch", "+A_PATCH; +D_PATCH"),
        ("ОПУ: Оптический бокс +A_Patch", "ОПУ: Оптический бокс +A_PATCH"),
        ("Оптический бокс A_Patch", "Оптический бокс A_PATCH"),
        ("Patch Cord RJ45", "Patch Cord RJ45"),
        ("=X00+W1 Patch Cord", "=X00+W1 Patch Cord"),
        ("=X00+W1-X1", "=X00+W1-X1"),
    ],
)
def test_patch_is_uppercase_in_codes(text: str, expected: str) -> None:
    assert upper_patch(text) == expected


def test_all_texts_of_form_book_are_changed() -> None:
    sheet = map_text(
        FormSheet(
            "Шкафы",
            [FormColumn("Код", 10, Fill.AUTO, choices=["+A_Patch"])],
            [["+A_Patch"], [Formula('="+A_Patch"', "+A_Patch")], [5], [None]],
            summaries=[Summary(["Код"], [["+B_Patch"]])],
        ),
        upper_patch,
    )
    assert isinstance(sheet, FormSheet)
    assert sheet.rows == [["+A_PATCH"], [Formula('="+A_PATCH"', "+A_PATCH")], [5], [None]]
    assert sheet.columns[0].choices == ["+A_PATCH"] and sheet.summaries[0].rows == [["+B_PATCH"]]
    plain = map_text(PlainSheet("Пояснения", [PlainCell(0, 0, "+A_Patch")]), upper_patch)
    assert isinstance(plain, PlainSheet) and plain.cells[0].text == "+A_PATCH"
