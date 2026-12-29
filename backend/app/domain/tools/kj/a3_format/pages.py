"""Листы А3 по шаблону «штамп, листы эксель.xlsm» (листы CS 01 и CS 02): таблица, рамка, основная надпись.

Первый лист — большой штамп и 21 строка таблицы, следующие — малый штамп и 25 строк. Строка таблицы занимает
две строки сетки. Номера строк и столбцов в коде — как в Excel-шаблоне, но с 0.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from app.core.print_grid import GridCell, GridFormat, GridImage, GridSheet, Line, Measure, fit_size
from app.domain.tools.kj.a3_format.journal import CableRow, JournalRow, UnitRow

FIRST_PAGE_ROWS = 21
NEXT_PAGE_ROWS = 25
# Столбцы A–U и строки 1–58 шаблона
GRID = GridFormat(
    columns=(17, 17, 17, 105, 281, 105, 52, 193, 34, 34, 34, 34, 52, 34, 34, 52, 52, 105, 52, 52, 70),
    rows=58,
    row_height=14.1,
)
_A, _B, _C, _D, _E, _F, _G, _H, _I, _J, _K, _L, _M, _N, _O, _P, _Q, _R, _S, _T, _U = range(21)
_PT_PER_PX = 0.75
_PRINTED_PT_PER_PX = 0.806  # на печати столбцы Excel шире, чем на экране: измерено по эталону
_WRAP_RESERVE = 0.98
_LINE: Line = "thin"  # все линии листа одной толщины — по решению пользователя, в шаблоне их две
_HEADER_ROWS = 4
# Столбцы таблицы: (первый, последний) в сетке, перенос строк
_TABLE = (
    (_D, _D, False),
    (_E, _E, False),
    (_F, _F, False),
    (_G, _G, False),
    (_H, _I, True),
    (_J, _O, True),
    (_P, _P, False),
    (_Q, _Q, False),
    (_R, _U, True),
)
_HEADER = (
    (0, _D, 3, _D, "Марка кабеля по проекту"),
    (0, _E, 1, _G, "Заводская марка"),
    (0, _H, 1, _O, "Направление кабеля"),
    (0, _P, 1, _Q, "Длина (м)"),
    (0, _R, 3, _U, "Примечание\n(способ прокладки)"),
    (2, _E, 3, _E, "Тип"),
    (2, _F, 3, _F, "Число и сечение жил"),
    (2, _G, 3, _G, "Кол. исп. жил"),
    (2, _H, 3, _I, "Откуда"),
    (2, _J, 3, _O, "Куда"),
    (2, _P, 3, _P, "По проекту"),
    (2, _Q, 3, _Q, "Проло-\nжено"),
)
_CHANGE_TITLES = ((_I, "Изм."), (_J, "Кол.уч"), (_K, "Лист"), (_L, "№ док."), (_M, "Подпись"), (_N, "Дата"))
# Боковые графы: (строки, подпись)
_SIDE = ((41, 45, "Взам. Инв. №"), (46, 52, "Подп. И дата"), (53, 57, "Инв. № подл."))
_AGREED = ((28, 29), (30, 32), (33, 36), (37, 40))  # клетки «Согласовано»


@dataclass(frozen=True)
class Person:
    """Строка «Разраб./Пров./…» большого штампа; signature — имя картинки с росписью, None — без неё.

    aspect — отношение ширины к высоте загруженной росписи: она вписывается в графу «Подпись».
    None — роспись из шаблона, у неё своё место.
    """

    role: str
    name: str
    signature: str | None = None
    aspect: float | None = None


@dataclass(frozen=True)
class Stamp:
    """Данные основной надписи. people — шесть строк подписей (пустые — с пустой должностью и фамилией)."""

    code: str
    project: str
    system: str
    title: str
    stage: str
    organization: str
    date: str
    people: tuple[Person, ...]


# Место росписей на листе, пиксели сетки: снято с рисунка в шаблоне (x, y, ширина, высота)
_ROW_PX = GRID.row_height / _PT_PER_PX
_INK = (sum(GRID.columns[:_L]) + 33, 51 * _ROW_PX + 14, 58, 119)
_UPLOADED_MAX = (50, 25)  # загруженная роспись: в ширину графы, по высоте — чуть выше строки, как в шаблоне
_SIGNATURE_PARTS = {
    "developer": (-0.0235, -0.0114, 0.9733, 0.1963),
    "checker": (0.0645, 0.1798, 0.661, 0.3583),
    "gip": (0.1708, 0.3173, 0.8233, 0.6194),
    "approver": (0.0502, 0.743, 1.0235, 1.0114),
}


def paginate(rows: Sequence[JournalRow]) -> list[list[JournalRow]]:
    """Делит строки по листам: до 21 на первом, до 25 на следующих; листов не меньше одного.

    Заголовок монтажной единицы не остаётся внизу листа без кабелей: он переносится на следующий лист,
    а его место остаётся пустой строкой.
    """
    pages: list[list[JournalRow]] = []
    start = 0
    while start < len(rows) or not pages:
        end = min(start + (NEXT_PAGE_ROWS if pages else FIRST_PAGE_ROWS), len(rows))
        if end < len(rows):
            cut = end
            while cut > start and isinstance(rows[cut - 1], UnitRow):
                cut -= 1
            end = cut if cut > start else end  # лист из одних заголовков не переносится
        pages.append(list(rows[start:end]))
        start = end
    return pages


def fitted(
    cell: GridCell, measure: Measure, grid: GridFormat = GRID, pt_per_px: float = _PRINTED_PT_PER_PX
) -> GridCell:
    """Ячейка с кеглем, при котором её текст виден целиком; пустые и числовые — без изменений.

    pt_per_px — сколько пунктов на печати занимает пиксель ширины столбца.
    """
    if not isinstance(cell.text, str) or not cell.text:
        return cell
    # Запас ширины — только тексту с переносом: если Excel перенесёт его иначе, адрес шкафа не будет виден
    scale = pt_per_px * (_WRAP_RESERVE if cell.wrap else 1)
    width = sum(grid.columns[cell.col : cell.last_col + 1]) * scale
    height = (cell.last_row - cell.row + 1) * grid.row_height
    if cell.rotated:
        width, height = height, width
    styled = cell.wrap and (cell.bold or cell.italic)
    return replace(cell, size=fit_size(cell.text, width, height, cell.size, measure, cell.wrap, styled))


def _header() -> list[GridCell]:
    """Шапка таблицы: полужирная."""
    return [
        GridCell(
            row,
            col,
            last_row,
            last_col,
            text,
            bold=True,
            wrap=True,
            left=_LINE,
            right=_LINE,
            top=_LINE,
            bottom=_LINE,
        )
        for row, col, last_row, last_col, text in _HEADER
    ]


def _table_row(top: int, row: JournalRow | None) -> list[GridCell]:
    """Строка таблицы с верхней строкой сетки top; None — пустая разлинованная."""
    if isinstance(row, UnitRow):
        return [
            GridCell(
                top, _D, top + 1, _U, row.name, wrap=True,
                left=_LINE, right=_LINE, top=_LINE, bottom=_LINE,
            )
        ]  # fmt: skip
    values: tuple[str | float | None, ...] = (None,) * len(_TABLE)
    if isinstance(row, CableRow):
        used = float(row.used) if row.used.isdigit() else row.used
        values = (
            row.number, row.brand, row.cores, used, row.source, row.target, row.length, row.fact, row.note
        )  # fmt: skip
    return [
        GridCell(
            top,
            col,
            top + 1,
            last_col,
            value,
            align="left" if col == _E else "center",
            wrap=wrap,
            left=_LINE,
            right=_LINE,
            top=_LINE,
            bottom=_LINE,
        )
        for (col, last_col, wrap), value in zip(_TABLE, values, strict=True)
    ]


def _boxed(
    row: int, col: int, last_row: int, last_col: int, text: str | float | None = None, size: float = 10,
    *, italic: bool = False, wrap: bool = False, rotated: bool = False,
) -> GridCell:  # fmt: skip
    """Клетка штампа или боковой графы в толстой рамке."""
    return GridCell(
        row, col, last_row, last_col, text, size, False, italic, "center",
        "bottom" if rotated else "center", wrap, rotated, _LINE, _LINE, _LINE, _LINE,
    )  # fmt: skip


def _side(first: bool) -> list[GridCell]:
    """Боковые графы слева от рамки; «Согласовано» — только на первом листе."""
    cells = [
        cell
        for top, bottom, text in _SIDE
        for cell in (_boxed(top, _B, bottom, _B, text, rotated=True), _boxed(top, _C, bottom, _C))
    ]
    if not first:
        return cells
    cells.append(_boxed(28, _A, 40, _A, "Согласовано", rotated=True))
    return cells + [_boxed(top, col, bottom, col) for top, bottom in _AGREED for col in (_B, _C)]


def _frame(table_end: int, stamp_top: int) -> list[GridCell]:
    """Пустое поле под таблицей до штампа и слева от него: продолжение общей рамки листа."""
    last = GRID.rows - 1
    cells = [GridCell(stamp_top, _D, last, _H, left=_LINE, bottom=_LINE)]
    if table_end < stamp_top:
        cells.append(GridCell(table_end, _D, stamp_top - 1, _U, left=_LINE, right=_LINE))
    return cells


def _changes(first_row: int, rows: int, spans: Sequence[tuple[int, int]]) -> list[GridCell]:
    """Таблица изменений: rows пустых строк, разбитых на графы spans, и подписи граф под ними."""
    cells = [
        GridCell(
            row, col, row, last_col, left=_LINE, right=_LINE,
            top=_LINE, bottom=_LINE,
        )
        for row in range(first_row, first_row + rows)
        for col, last_col in spans
    ]  # fmt: skip
    title_row = first_row + rows
    return cells + [
        _boxed(title_row, col, title_row, col, text, 8, italic=True) for col, text in _CHANGE_TITLES
    ]


def _first_stamp(stamp: Stamp, total: int) -> list[GridCell]:
    """Большой штамп первого листа (строки 48–58 шаблона)."""
    cells = _changes(47, 4, [(col, col) for col in range(_I, _O)])
    for index, person in enumerate(stamp.people):
        row = 52 + index
        for col, last_col, text, size, left in (
            (_I, _J, person.role, 10, True),
            (_K, _L, person.name, 8, True),
            (_M, _M, None, 10, False),
            (_N, _N, stamp.date, 5, False),
        ):
            cells.append(
                GridCell(
                    row, col, row, last_col, text, size, italic=True, align="left" if left else "center",
                    valign="bottom" if left else "center",
                    left=_LINE, right=_LINE, top=_LINE,
                    bottom=_LINE,
                )
            )  # fmt: skip
    return [
        *cells,
        _boxed(47, _O, 48, _U, stamp.code, 20, italic=True),
        _boxed(49, _O, 51, _U, stamp.project, 11, italic=True, wrap=True),
        _boxed(52, _O, 54, _R, stamp.system, 12, italic=True, wrap=True),
        _boxed(55, _O, 57, _R, stamp.title, 11, italic=True, wrap=True),
        _boxed(52, _S, 52, _S, "Стадия"),
        _boxed(52, _T, 52, _T, "Лист"),
        _boxed(52, _U, 52, _U, "Листов"),
        _boxed(53, _S, 54, _S, stamp.stage, 16),
        _boxed(53, _T, 54, _T, 1, 16),
        _boxed(53, _U, 54, _U, total, 16),
        _boxed(55, _S, 57, _U, stamp.organization, 12, wrap=True),
    ]


def _next_stamp(stamp: Stamp, number: int) -> list[GridCell]:
    """Малый штамп следующих листов (строки 56–58): шифр с первого листа и номер листа."""
    return [
        # В малом штампе шаблона «Изм.» и «Кол.уч», «Лист» и «№ док.» над подписями не разделены
        *_changes(55, 2, [(_I, _J), (_K, _L), (_M, _M), (_N, _N)]),
        _boxed(55, _O, 57, _T, stamp.code, 20, italic=True),
        _boxed(55, _U, 55, _U, "Лист", 12),
        _boxed(56, _U, 57, _U, number, 16),
    ]


def title_block(stamp: Stamp, number: int, total: int) -> list[GridCell]:
    """Боковые графы и штамп листа number, без рамки под таблицей: их же берут листы других форматов."""
    return [*_side(number == 1), *(_first_stamp(stamp, total) if number == 1 else _next_stamp(stamp, number))]


def stamp_cells(stamp: Stamp, number: int, total: int, table_end: int) -> list[GridCell]:
    """Всё на листе number, кроме таблицы: боковые графы, рамка под таблицей (от строки table_end) и штамп."""
    return [*_frame(table_end, 47 if number == 1 else 55), *title_block(stamp, number, total)]


def _signature(person: Person, index: int) -> GridImage | None:
    """Роспись в строке подписи index (с 0); None — без росписи."""
    if person.signature is None:
        return None
    if person.aspect is None:
        x, y, width, height = _INK
        left, top, right, bottom = _SIGNATURE_PARTS[person.signature]
        return GridImage(
            person.signature,
            x + left * width,
            y + top * height,
            (right - left) * width,
            (bottom - top) * height,
        )
    max_width, max_height = _UPLOADED_MAX
    width = min(max_width, max_height * person.aspect)
    height = width / person.aspect
    center_x = sum(GRID.columns[:_M]) + GRID.columns[_M] / 2
    center_y = (52 + index + 0.5) * _ROW_PX
    return GridImage(person.signature, center_x - width / 2, center_y - height / 2, width, height)


def signatures(stamp: Stamp) -> list[GridImage]:
    """Росписи всех строк подписей."""
    images = (_signature(person, index) for index, person in enumerate(stamp.people))
    return [image for image in images if image is not None]


def build(rows: Sequence[JournalRow], stamp: Stamp, measure: Measure) -> list[GridSheet]:
    """Все листы журнала: на первом — большой штамп с числом листов, на остальных — малый с номером листа.

    measure — ширина текста шрифтом штампа: по ней длинный текст уменьшается, чтобы не обрезался.
    """
    pages = paginate(rows)
    sheets: list[GridSheet] = []
    for number, page in enumerate(pages, start=1):
        first = number == 1
        capacity = FIRST_PAGE_ROWS if first else NEXT_PAGE_ROWS
        padded: list[JournalRow | None] = [*page, *[None] * (capacity - len(page))]
        table_end = _HEADER_ROWS + capacity * 2
        cells = _header()
        for index, row in enumerate(padded):
            cells += _table_row(_HEADER_ROWS + index * 2, row)
        cells += stamp_cells(stamp, number, len(pages), table_end)
        sheets.append(
            GridSheet(
                f"Лист {number}",
                [fitted(cell, measure) for cell in cells],
                signatures(stamp) if first else [],
            )
        )
    return sheets
