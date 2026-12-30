"""Описание книги-формы для заполнения на объекте: таблицы с цветом столбцов по происхождению данных,
формулами, выпадающими списками и сводками под таблицей. Строит domain, пишет infra/excel.

Строки и столбцы — как в Excel: данные таблицы начинаются со строки FIRST_ROW (шапка — строка 1).
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum

FIRST_ROW = 2  # первая строка данных под шапкой (нумерация Excel)
RESERVE_ROWS = 10  # пустых строк с оформлением под данными — для дописывания на объекте


class Fill(StrEnum):
    """Происхождение данных столбца — цвет шапки и ячеек."""

    AUTO = "auto"  # серый: вытянуто из PDF, база для сверки
    MANUAL = "manual"  # жёлтый: инженер заполняет на объекте
    FORMULA = "formula"  # зелёный: формула, руками не править
    QUESTION = "question"  # красный: вопрос, который нужно закрыть на объекте (для легенды)


@dataclass(frozen=True)
class Formula:
    """Формула Excel с «=» в начале и английскими именами функций («=COUNTIF(…)») и её значение.

    Значение показывают программы, которые не пересчитывают книгу (и читатель нарезки, пока книгу
    не сохранили в Excel).
    """

    expr: str
    value: str | float = ""


type FormCell = str | int | float | Formula | None


@dataclass(frozen=True)
class FormColumn:
    """Столбец таблицы.

    formula — шаблон формулы строки с «{r}» вместо номера строки: пишется и в строки данных (если там
    не задано значение), и в резервные. text — формат «@»: «=D02+U1», набранный руками, останется текстом.
    choices — выпадающий список: значения или ссылка на диапазон («='Помещения'!$B$2:$B$20»); ввод не
    из списка разрешён после предупреждения. alert — значения, при которых ячейка краснеет; alert_text —
    краснеет, если содержит этот текст. alert_row — при значении из alert краснеет вся строка таблицы, а при
    построении — и ярлык листа. hidden — скрыт. wrap — перенос длинного текста по строкам.
    """

    title: str
    width: float
    fill: Fill
    formula: str | None = None
    text: bool = False
    choices: Sequence[str] | str | None = None
    alert: Sequence[str] = ()
    hidden: bool = False
    alert_text: str = ""
    alert_row: bool = False
    wrap: bool = False


@dataclass(frozen=True)
class Summary:
    """Сводка под таблицей: шапка и строки с первого столбца.

    limit_check — (столбец значения, столбец лимита): ячейка значения краснеет, когда больше лимита.
    Строки — по одной на кольцо, сегмент и т. п.
    """

    headers: Sequence[str]
    rows: Sequence[Sequence[FormCell]]
    limit_check: tuple[int, int] | None = None


@dataclass(frozen=True)
class FormSheet:
    """Лист-таблица: шапка, строки данных (значения по столбцам), резервные строки и сводки под ними.

    Формулы в строках данных уже с номером строки; шаблон столбца (formula) — для строк без значения.
    """

    name: str
    columns: Sequence[FormColumn]
    rows: Sequence[Sequence[FormCell]]
    reserve: int = RESERVE_ROWS
    summaries: Sequence[Summary] = ()
    breaks: frozenset[int] = frozenset()  # строки данных (с 0), над которыми толстая линия: новая группа
    row_fills: Sequence[Fill | None] = ()  # цвет строк данных целиком (None — цвет столбцов)
    colored: bool = True  # False — без цветов происхождения: шапка и ячейки как в файлах заказчика
    print_a3: bool = False  # печать на А3 (альбомная) по ширине листа, шапка — на каждой странице

    @property
    def last_row(self) -> int:
        """Последняя строка таблицы (с резервом), нумерация Excel."""
        return FIRST_ROW + len(self.rows) + self.reserve - 1

    @property
    def summary_row(self) -> int:
        """Первая строка первой сводки: через одну пустую под таблицей."""
        return self.last_row + 2


@dataclass(frozen=True)
class PlainCell:
    """Ячейка листа-пояснения (строка и столбец с 0); last_col — объединение до столбца; fill — цвет фона."""

    row: int
    col: int
    text: str
    last_col: int | None = None
    bold: bool = False
    size: float = 11
    fill: Fill | None = None
    wrap: bool = False


@dataclass(frozen=True)
class PlainSheet:
    """Лист с произвольными ячейками: «Пояснения», «Титлист»."""

    name: str
    cells: Sequence[PlainCell]
    widths: Sequence[float] = field(default_factory=lambda: (30, 90))


def map_text(sheet: FormSheet | PlainSheet, change: Callable[[str], str]) -> FormSheet | PlainSheet:
    """Лист, в котором change применён ко всем текстам: ячейкам, формулам и их значениям, спискам выбора и
    сводкам. Имя листа, шапка и числа не меняются."""

    def cell(value: FormCell) -> FormCell:
        if isinstance(value, Formula):
            result = change(value.value) if isinstance(value.value, str) else value.value
            return Formula(change(value.expr), result)
        return change(value) if isinstance(value, str) else value

    def column(item: FormColumn) -> FormColumn:
        if item.choices is None or isinstance(item.choices, str):
            return item
        return replace(item, choices=[change(choice) for choice in item.choices])

    if isinstance(sheet, PlainSheet):
        return replace(sheet, cells=[replace(c, text=change(c.text)) for c in sheet.cells])
    return replace(
        sheet,
        columns=[column(c) for c in sheet.columns],
        rows=[[cell(v) for v in row] for row in sheet.rows],
        summaries=[replace(s, rows=[[cell(v) for v in row] for row in s.rows]) for s in sheet.summaries],
    )


def column_letter(index: int) -> str:
    """Буква столбца Excel по номеру с 0: 0 → «A», 27 → «AB»."""
    letters = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        letters = chr(ord("A") + rest) + letters
    return letters
