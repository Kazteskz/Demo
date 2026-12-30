"""Книга ведомости работ: Listing (5 столбцов, как в шаблоне Boq), QA_Сверка и реквизиты штампа."""

from collections.abc import Mapping, Sequence

from app.core.form_book import Fill, FormCell, FormColumn, FormSheet
from app.domain.tools.estimate.smeta_task.book import LISTING, QA, quantity_cell, stamp_sheet
from app.domain.tools.estimate.work_lists.logic import Quantity, WorkSection
from app.domain.tools.estimate.work_lists.svs import Row

COLUMNS = ("Поз.", "Наименование работ", "Ед. изм.", "Кол-во", "Примечание")
_WIDTHS = (7, 100, 11, 12, 26)
_QA_COLUMNS = (
    ("Поз.", 7),
    ("Раздел", 44),
    ("Наименование", 80),
    ("Тип, марка", 26),
    ("Ед. изм.", 10),
    ("Кол-во", 11),
    ("Источник", 52),
    ("Комментарий", 36),
)
_NUMBERS = ("Поз.", "Кол-во")
_SKIPPED = "Не перенесено из СВС СС"


def _cell(value: Quantity) -> FormCell:
    """Количество: целое без «.0», текст — как есть."""
    return value if isinstance(value, str) else quantity_cell(value)


def _columns(titles: Sequence[tuple[str, float]]) -> list[FormColumn]:
    """Столбцы без цветов происхождения; текстовые — в формате «@»."""
    return [FormColumn(title, width, Fill.AUTO, text=title not in _NUMBERS) for title, width in titles]


def build_book(
    sections: Sequence[WorkSection], skipped: Sequence[Row], stamp: Mapping[str, object], title: str
) -> list[FormSheet]:
    """Листы книги. Строки нумеруются в каждом разделе с 1; skipped — внизу листа сверки."""
    rows: list[list[FormCell]] = []
    fills: list[Fill | None] = []
    qa: list[list[FormCell]] = []
    for section in sections:
        rows.append([section.title, None, None, None, None])
        fills.append(Fill.AUTO)
        for number, work in enumerate(section.works, start=1):
            quantity = _cell(work.quantity)
            rows.append([number, work.name, work.unit or None, quantity, work.note or None])
            fills.append(Fill.MANUAL if work.attention else None)
            texts = (work.unit, quantity, work.source, work.comment)
            qa.append([number, section.title, work.name, work.mark, *texts])
    qa_fills = [fill for fill in fills if fill is not Fill.AUTO] + [None] * len(skipped)
    for row in skipped:
        source = f"СВС СС, «{row.part.value}»"
        qa.append([None, _SKIPPED, row.name, row.mark, row.unit, _cell(row.quantity), source, None])
    listing = _columns(list(zip(COLUMNS, _WIDTHS, strict=True)))
    return [
        FormSheet(LISTING, listing, rows, reserve=0, row_fills=fills, colored=False, print_a3=True),
        FormSheet(QA, _columns(_QA_COLUMNS), qa, reserve=0, row_fills=qa_fills, colored=False, print_a3=True),
        stamp_sheet(stamp, title),
    ]
