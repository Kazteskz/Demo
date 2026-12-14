"""Логика «Кабель СКС» по docs/01_ВПО. Кабель СКС/ВПО. Кабель СКС. Описание. Ред 1.docx.

Из выбранного листа (по умолчанию «Вновь прокладываемый кабель») берутся кабели между разными шкафами
(кабели внутри шкафа отбрасываются), для каждого — номер кабеля и номера шкафов «Откуда» / «Куда»
без названий и приборов.
"""

from dataclasses import dataclass

from app.core.issues import Issue
from app.domain.kj.checks import check_duplicates, check_endpoints
from app.domain.kj.endpoint import parse_endpoint
from app.domain.kj.table import Rows, TableLayout, cable_rows, cell, locate_columns
from app.domain.kj.text import clean

# Лист по умолчанию; пользователь может выбрать другой
DEFAULT_SHEET = "Вновь прокладываемый кабель"
OUTPUT_TITLE = "Кабель для СКС"
OUTPUT_HEADERS = ("№ кабеля", "Откуда", "Куда")

# Эти шкафы всегда ставятся в «Откуда», по убыванию приоритета (W1 важнее W2, W2 важнее W3)
PRIORITY_CABINETS = ("=X00+W1", "=X00+W2", "=X00+W3")


@dataclass(frozen=True)
class SksCable:
    """Строка результата: номер кабеля и номера шкафов."""

    number: str
    from_cabinet: str
    to_cabinet: str


def cable_number(value: object) -> str:
    """Номер кабеля без внешних скобок: «(=D00-W1R01*)» → «=D00-W1R01*»."""
    text = clean(value)
    if text.startswith("(") and text.endswith(")"):
        text = text[1:-1].strip()
    return text


def order_cabinets(a: str, b: str) -> tuple[str, str]:
    """Порядок «Откуда» → «Куда».

    Шкаф из PRIORITY_CABINETS с более высоким приоритетом идёт в «Откуда». Если таких нет —
    по алфавиту (так сделано во всех 95 подобных строках эталона, в описании правило не указано).
    """

    def rank(cabinet: str) -> int:
        return PRIORITY_CABINETS.index(cabinet) if cabinet in PRIORITY_CABINETS else len(PRIORITY_CABINETS)

    return (a, b) if (rank(a), a) <= (rank(b), b) else (b, a)


def validate(rows: Rows, sheet: str = DEFAULT_SHEET) -> tuple[TableLayout | None, list[Issue]]:
    """Проверяет лист sheet (имя — для привязки ошибок): шапку и ячейки «Откуда»/«Куда» у каждого кабеля.

    Длины и прочие столбцы не проверяются — на результат они не влияют.
    Повтор номера кабеля — предупреждение (в результат попадёт первая строка).
    """
    layout, issues = locate_columns(rows, sheet)
    if layout is None:
        return None, issues
    issues += check_endpoints(rows, layout, sheet)
    issues += check_duplicates(
        rows, layout, sheet, "В результат попадёт только первая строка.", key=cable_number
    )
    return layout, issues


def output_title(sheet: str) -> str:
    """Название результата; для не основного листа — с именем листа, чтобы файлы не путались."""
    return OUTPUT_TITLE if sheet == DEFAULT_SHEET else f"{OUTPUT_TITLE} ({sheet})"


def build(rows: Rows, layout: TableLayout) -> list[SksCable]:
    """Строит таблицу СКС: без кабелей внутри шкафа и повторов, отсортированную по номеру кабеля.

    Строки без разбираемых номеров шкафов пропускаются (их ловит validate).
    """
    cables: dict[str, SksCable] = {}
    for _, row in cable_rows(rows, layout):
        number = cable_number(cell(row, layout.columns["number"]))
        start = parse_endpoint(cell(row, layout.columns["from"]))
        end = parse_endpoint(cell(row, layout.columns["to"]))
        if start is None or end is None or number in cables:
            continue
        if start.cabinet == end.cabinet:
            continue
        from_cabinet, to_cabinet = order_cabinets(start.cabinet, end.cabinet)
        cables[number] = SksCable(number, from_cabinet, to_cabinet)
    return sorted(cables.values(), key=lambda c: c.number)
