"""Чтение листа Listing ведомости работ: 5 столбцов по заголовкам, разделы, сквозная нумерация в разделе."""

from collections.abc import Sequence

from app.core.issues import Issue, Severity
from app.domain.tools.estimate.smeta_sheets.listing import Entry, Position, Section, Value, cell_text
from app.domain.tools.estimate.smeta_task.book import LISTING
from app.domain.tools.estimate.work_lists.book import COLUMNS
from app.domain.tools.kj.sks_scheme.journal import header_text, parse_length

NUMBER, NAME, UNIT, QUANTITY, NOTE = range(len(COLUMNS))
_HEADER_STARTS = ("Поз", "Наименование", "Ед", "Кол", "Примечание")


def _issue(severity: Severity, code: str, message: str, row: int | None = None, value: str = "") -> Issue:
    """Проблема листа Listing."""
    return Issue(severity=severity, code=code, message=message, sheet=LISTING, row=row, value=value or None)


def _find_columns(row: Sequence[object]) -> list[int] | None:
    """Индексы столбцов COLUMNS в строке шапки; None — это не шапка."""
    header = [header_text(cell_text(cell)) for cell in row]
    if any(title.startswith(header_text("Тип, марка")) for title in header):
        return None  # это СВС: столбцы похожие, но документ другой
    starts = [header_text(start) for start in _HEADER_STARTS]
    found = [next((i for i, title in enumerate(header) if title.startswith(s)), None) for s in starts]
    columns = [index for index in found if index is not None]
    return columns if len(columns) == len(COLUMNS) else None


def _check(values: Sequence[Value], row: int) -> list[Issue]:
    """Чего не хватает позиции."""
    name = str(values[NAME] or "")
    issues: list[Issue] = []
    if not name:
        message = "У строки нет наименования: на лист она попадёт как есть. Впишите его или удалите строку."
        issues.append(_issue(Severity.WARNING, "ws.no_name", message, row))
    if values[QUANTITY] is None:
        message = "У позиции нет количества: на листе графа останется пустой."
        issues.append(_issue(Severity.WARNING, "ws.no_quantity", message, row, name))
    elif isinstance(values[QUANTITY], str):
        message = "Количество — не число: на листе будет так, как записано."
        issues.append(_issue(Severity.WARNING, "ws.quantity", message, row, str(values[QUANTITY])))
    if not values[UNIT]:
        issues.append(_issue(Severity.WARNING, "ws.no_unit", "У позиции нет единицы измерения.", row, name))
    return issues


def read_listing(rows: Sequence[Sequence[object]]) -> tuple[list[Entry], list[Issue]]:
    """Разделы и позиции; номера ставятся заново с 1 в каждом разделе, о расхождении — предупреждение."""
    start = next((i for i, row in enumerate(rows[:20]) if _find_columns(row)), None)
    columns = _find_columns(rows[start]) if start is not None else None
    if start is None or columns is None:
        message = (
            "На листе «Listing» не найдена шапка: нужны столбцы «Поз.», «Наименование работ», «Ед. изм.», "
            "«Кол-во», «Примечание». Загрузите результат «Ведомостей работ»."
        )
        return [], [_issue(Severity.ERROR, "ws.header", message)]
    entries: list[Entry] = []
    issues: list[Issue] = []
    number = 0
    for row_number, row in enumerate(rows[start + 1 :], start=start + 2):
        texts = [cell_text(row[index]) if index < len(row) else "" for index in columns]
        if not any(texts):
            continue
        if texts[NUMBER] and not texts[NUMBER].isdecimal() and not any(texts[1:]):
            entries.append(Section(texts[NUMBER]))
            number = 0
            continue
        number += 1
        if texts[NUMBER] != str(number):
            message = "Номер позиции не по порядку: на листах позиции раздела пронумерованы заново."
            value = f"{texts[NUMBER] or 'пусто'} → {number}"
            issues.append(_issue(Severity.WARNING, "ws.number", message, row_number, value))
        values: list[Value] = [text or None for text in texts]
        values[NUMBER] = float(number)
        quantity = parse_length(texts[QUANTITY])
        values[QUANTITY] = round(quantity, 2) if isinstance(quantity, float) else quantity
        entries.append(Position(tuple(values)))
        issues += _check(values, row_number)
    if not any(isinstance(entry, Position) for entry in entries):
        issues.append(_issue(Severity.ERROR, "ws.empty", "На листе «Listing» нет ни одной позиции."))
    return entries, issues
