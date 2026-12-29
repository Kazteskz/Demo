"""Чтение книги «…_COM.xlsx»: лист Listing (разделы и позиции) и лист Stamp_Data (реквизиты штампа).

Книгу между инструментами правят: добавляют строки, дописывают количество. Поэтому столбцы ищутся по
заголовкам, а всё непонятное — предупреждение.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime

from app.core.issues import Issue, Severity
from app.domain.tools.estimate.smeta_task.book import LISTING, STAMP, STAMP_CELLS
from app.domain.tools.kj.sks_scheme.journal import header_text, parse_length

COLUMNS = (
    "Позиция",
    "Наименование",
    "Тип, марка",
    "Код",
    "Завод",
    "Единица",
    "Количество",
    "Масса",
    "Примечание",
)
POSITION, NAME, MARK, CODE, MAKER, UNIT, QUANTITY, MASS, NOTE = range(len(COLUMNS))
NUMBERS = (QUANTITY, MASS)
_TEMPLATE_STAMP = "Stamp"  # лист штампа в книгах с макросом (Specificator 005, Boq)
_YEAR_RE = re.compile(r",?\s*\d{4}\s*г\.?$")  # «г. Караганда, 2026г.»: год — отдельное поле формы
_CELL_RE = re.compile(r"([A-Z])(\d+)")
# Ячейка листа Stamp шаблона → поле формы; O11 (организация и город) и I8 (дата) разбираются отдельно
_STAMP_FIELDS = {
    "J3": "code",
    "J5": "project",
    "J8": "system",
    "J11": "title",
    "D8": "developer",
    "D9": "checker",
    "D10": "gip",
    "D13": "approver",
    "O9": "stage",
}

type Value = str | float | None


@dataclass(frozen=True)
class Section:
    """Заголовок раздела — строка на всю ширину таблицы."""

    title: str


@dataclass(frozen=True)
class Position:
    """Позиция: значения по столбцам COLUMNS; количество и масса — числа (или текст, если не число)."""

    values: tuple[Value, ...]


type Entry = Section | Position


def _issue(severity: Severity, code: str, message: str, row: int | None = None, value: str = "") -> Issue:
    """Проблема листа Listing."""
    return Issue(severity=severity, code=code, message=message, sheet=LISTING, row=row, value=value or None)


def cell_text(value: object) -> str:
    """Текст ячейки: целое без «.0», неразрывные пробелы — обычные, переносы строк сохраняются."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return "\n".join(" ".join(line.split()) for line in str(value).strip().splitlines())


def _find_columns(row: Sequence[object]) -> list[int] | None:
    """Индексы столбцов COLUMNS в строке шапки; None — это не шапка."""
    header = [header_text(cell_text(cell)) for cell in row]
    found = [next((i for i, h in enumerate(header) if h.startswith(header_text(c))), None) for c in COLUMNS]
    columns = [index for index in found if index is not None]
    return columns if len(columns) == len(COLUMNS) else None


def _check(position: Position, row: int) -> list[Issue]:
    """Чего не хватает позиции."""
    values = position.values
    name = str(values[MARK] or values[NAME] or values[CODE] or "")
    issues: list[Issue] = []
    if not values[NAME]:
        message = "У строки нет наименования: на лист она попадёт как есть. Впишите его или удалите строку."
        issues.append(_issue(Severity.WARNING, "svs.no_name", message, row, name))
    if values[QUANTITY] is None:
        message = "У позиции нет количества: на листе графа останется пустой."
        issues.append(_issue(Severity.WARNING, "svs.no_quantity", message, row, name))
    elif isinstance(values[QUANTITY], str):
        message = "Количество — не число: на листе будет так, как записано."
        issues.append(_issue(Severity.WARNING, "svs.quantity", message, row, str(values[QUANTITY])))
    if not values[UNIT]:
        message = "У позиции нет единицы измерения."
        issues.append(_issue(Severity.WARNING, "svs.no_unit", message, row, name))
    return issues


def read_listing(rows: Sequence[Sequence[object]]) -> tuple[list[Entry], list[Issue]]:
    """Разделы и позиции листа; пустые строки не нужны: отступы ставятся на листах заново."""
    start = next((i for i, row in enumerate(rows[:20]) if _find_columns(row)), None)
    columns = _find_columns(rows[start]) if start is not None else None
    if start is None or columns is None:
        message = (
            "На листе «Listing» не найдена шапка: нужны столбцы «Позиция», «Наименование…», «Тип, марка…», "
            "«Код…», «Завод-изготовитель», «Единица измерения», «Количество», «Масса…», «Примечание». "
            "Загрузите результат «Задания сметчику»."
        )
        return [], [_issue(Severity.ERROR, "svs.header", message)]
    entries: list[Entry] = []
    issues: list[Issue] = []
    for number, row in enumerate(rows[start + 1 :], start=start + 2):
        texts = [cell_text(row[index]) if index < len(row) else "" for index in columns]
        if not any(texts):
            continue
        if texts[POSITION] and not any(texts[1:]):
            entries.append(Section(texts[POSITION]))
            continue
        values: list[Value] = [text or None for text in texts]
        for index in NUMBERS:
            values[index] = parse_length(texts[index])
        position = Position(tuple(values))
        entries.append(position)
        issues += _check(position, number)
    if not any(isinstance(entry, Position) for entry in entries):
        issues.append(_issue(Severity.ERROR, "svs.empty", "На листе «Listing» нет ни одной позиции."))
    return entries, issues


def _iso_date(value: object) -> str | None:
    """Дата «16.03.2026» или дата Excel → «2026-03-16»; None — не дата."""
    if isinstance(value, datetime | date):
        return value.strftime("%Y-%m-%d")
    try:
        return datetime.strptime(cell_text(value), "%d.%m.%Y").date().isoformat()
    except ValueError:
        return None


def _template_value(rows: Sequence[Sequence[object]], cell: str) -> object:
    """Значение ячейки «J3» листа Stamp; None — лист короче."""
    found = _CELL_RE.fullmatch(cell)
    if found is None:
        return None
    row, column = int(found[2]) - 1, ord(found[1]) - ord("A")
    return rows[row][column] if row < len(rows) and column < len(rows[row]) else None


def _stamp_rows(book: Mapping[str, Sequence[Sequence[object]]]) -> Sequence[Sequence[object]] | None:
    """Строки «ячейка, подпись, значение» с листа Stamp_Data или из ячеек листа Stamp; None — нет обоих."""
    if STAMP in book:
        return book[STAMP][1:]
    if _TEMPLATE_STAMP not in book:
        return None
    rows = book[_TEMPLATE_STAMP]
    return [(cell, title, _template_value(rows, cell)) for cell, title, _ in STAMP_CELLS]


def read_stamp(book: Mapping[str, Sequence[Sequence[object]]]) -> tuple[dict[str, float | str], list[Issue]]:
    """Поля формы из листа Stamp_Data (в книге с макросом — Stamp).

    О пустых — предупреждение, в форме останется умолчание.
    """
    rows = _stamp_rows(book)
    if rows is None:
        message = f"В книге нет листа «{STAMP}»: заполните данные штампа в форме."
        return {}, [Issue(severity=Severity.WARNING, code="svs.no_stamp", message=message)]
    cells = {cell_text(row[0]): row[2] for row in rows if len(row) > 2}
    fields: dict[str, float | str] = {}
    for cell, key in _STAMP_FIELDS.items():
        if text := cell_text(cells.get(cell)):
            fields[key] = text
    if day := _iso_date(cells.get("I8")):
        fields["date"] = day
        fields["year"] = float(day[:4])
    organization, _, city = cell_text(cells.get("O11")).partition("\n")
    if organization:
        fields["organization"] = organization
    if city := _YEAR_RE.sub("", city):
        fields["city"] = city
    names = {cell_text(row[0]): cell_text(row[1]) for row in rows if len(row) > 1}
    message = "Реквизит штампа в книге не заполнен: проверьте в форме, что подставлено, или впишите его."
    issues = [
        Issue(severity=Severity.WARNING, code="svs.stamp_field", message=message, sheet=STAMP, value=name)
        for cell, name in names.items()
        if (cell in _STAMP_FIELDS or cell in ("I8", "O11")) and not cell_text(cells.get(cell))
    ]
    return fields, issues
