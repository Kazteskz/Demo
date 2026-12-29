"""Чтение готовой книги (или CSV) для просмотра в браузере: текст, заливки, рамки, объединения, ширины.

Не переносится: картинки, условное форматирование, формулы без сохранённого значения (помечаются).
"""

import warnings
from pathlib import Path
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.cell.cell import Cell, MergedCell
from openpyxl.utils import get_column_letter, range_boundaries
from openpyxl.workbook import Workbook
from openpyxl.worksheet.worksheet import Worksheet

from app.core.sheet_preview import (
    CellPlace,
    CellStyle,
    ChoiceRange,
    MergedRange,
    PreviewCell,
    PreviewColumn,
    PreviewRow,
    SheetPreview,
    WorkbookPreview,
)
from app.infra.excel.display import cell_text, css_color, theme_colors
from app.infra.excel.reader import WorkbookReadError, read_csv

MAX_ROWS = 5000  # больше на экране не просматривают, а память сервера ограничена
MAX_COLUMNS = 100
_MAX_GAP = 20  # пустых строк подряд, которые ещё показываются; дальше — разрыв в нумерации
_HEADER_SEARCH = 15  # шапка ищется в первых строках листа
_DEFAULT_WIDTH = 8.43  # ширина столбца Excel по умолчанию, символов
_ALIGN = {"center": "center", "centerContinuous": "center", "right": "right", "left": "left"}
_VALIGN = {"top": "top", "center": "middle", "justify": "middle", "distributed": "middle"}

type _Cells = dict[int, dict[int, Cell | MergedCell]]


def load_book(path: Path, data_only: bool) -> Workbook:
    """Открывает книгу openpyxl; не открылась — WorkbookReadError."""
    try:
        with warnings.catch_warnings():  # предупреждения о непонятных openpyxl расширениях Excel
            warnings.simplefilter("ignore")
            return load_workbook(path, data_only=data_only)
    except (OSError, ValueError, KeyError, BadZipFile) as exc:
        raise WorkbookReadError(str(exc)) from exc


def _formula_cells(path: Path) -> dict[str, set[tuple[int, int]]]:
    """Координаты формул по листам: в книге со значениями непосчитанная формула выглядит пустой."""
    workbook = load_book(path, data_only=False)
    try:
        return {
            sheet.title: {key for key, cell in sheet._cells.items() if cell.data_type == "f"}
            for sheet in workbook.worksheets
        }
    finally:
        workbook.close()


def _is_shown(cell: Cell | MergedCell) -> bool:
    """В ячейке есть что показать: значение, заливка или рамка."""
    if cell.value is not None:
        return True
    if not cell.has_style:
        return False
    border = cell.border
    return bool(
        cell.fill.fill_type
        or any(side and side.style for side in (border.left, border.right, border.top, border.bottom))
    )


def _shown_cells(sheet: Worksheet, formulas: set[tuple[int, int]]) -> _Cells:
    """Ячейки видимых строк и столбцов, которым есть что показать: {строка: {столбец: ячейка}}.

    Обходятся только ячейки из файла: перебор по размерам листа создал бы миллионы пустых.
    """
    hidden_cols = _hidden_columns(sheet)
    rows: _Cells = {}
    for (row, col), cell in sorted(sheet._cells.items()):
        if col in hidden_cols or (row in sheet.row_dimensions and sheet.row_dimensions[row].hidden):
            continue
        if (row, col) in formulas or _is_shown(cell):
            rows.setdefault(row, {})[col] = cell
    return rows


def _hidden_columns(sheet: Worksheet) -> set[int]:
    """Номера скрытых столбцов (в файле одинаковые столбцы записаны одним диапазоном)."""
    hidden: set[int] = set()
    for dimension in sheet.column_dimensions.values():
        if dimension.hidden and dimension.min and dimension.max:
            hidden.update(range(dimension.min, min(dimension.max, MAX_COLUMNS) + 1))
    return hidden


def _columns(sheet: Worksheet, last: int) -> list[PreviewColumn]:
    """Видимые столбцы до last с шириной в пикселях."""
    default = sheet.sheet_format.defaultColWidth or _DEFAULT_WIDTH
    widths: dict[int, float] = {}
    for dimension in sheet.column_dimensions.values():
        if dimension.width and dimension.min and dimension.max:
            for col in range(dimension.min, min(dimension.max, last) + 1):
                widths[col] = dimension.width
    hidden = _hidden_columns(sheet)
    return [
        PreviewColumn(index=col, letter=get_column_letter(col), width=round(widths.get(col, default) * 7 + 5))
        for col in range(1, last + 1)
        if col not in hidden
    ]


def _header_row(sheet: Worksheet, cells: _Cells, merges: list[MergedRange]) -> int:
    """Последняя строка шапки: по закреплённым строкам, автофильтру, иначе — первая строка, где заполнено
    больше половины столбцов (с продолжением её объединённых ячеек вниз)."""
    if sheet.freeze_panes:
        frozen = sheet[sheet.freeze_panes].row - 1
        if frozen:
            return frozen
    if sheet.auto_filter.ref:
        return range_boundaries(sheet.auto_filter.ref)[1] or 0
    filled = {
        row: sum(cell.value is not None for cell in line.values())
        for row, line in cells.items()
        if row <= _HEADER_SEARCH
    }
    widest = max(filled.values(), default=0)
    for row, count in filled.items():
        if count > 1 and count * 2 > widest:
            return max([row, *(m.bottom for m in merges if m.top == row and m.bottom <= _HEADER_SEARCH)])
    return 0


def _choices(sheet: Worksheet) -> list[ChoiceRange]:
    """Выпадающие списки с перечисленными значениями («ДА,НЕТ»); списки-ссылки на диапазон не нужны."""
    return [
        ChoiceRange(
            top=area.min_row,
            left=area.min_col,
            bottom=area.max_row,
            right=area.max_col,
            values=rule.formula1[1:-1].split(","),
        )
        for rule in sheet.data_validations.dataValidation
        if rule.type == "list" and rule.formula1 and rule.formula1.startswith('"')
        for area in rule.sqref.ranges
    ]


class _Styles:
    """Оформления листа без повторов: ячейка хранит только номер."""

    def __init__(self, sheet: Worksheet, theme: list[str]) -> None:
        """theme — цвета темы книги."""
        self._sheet = sheet
        self._theme = theme
        self._index: dict[str, int] = {}
        self.items: list[CellStyle] = []

    def _side(self, row: int, col: int, side: str) -> bool:
        """Есть ли у ячейки рамка с этой стороны; несуществующая ячейка не создаётся."""
        cell = self._sheet._cells.get((row, col))
        line = getattr(cell.border, side) if cell is not None and cell.has_style else None
        return bool(line and line.style)

    def add(self, cell: Cell | MergedCell, top: int, left: int, merge: MergedRange | None) -> int:
        """Номер оформления ячейки (top, left); у объединённой рамка — с правого и нижнего края."""
        bottom, right = (merge.bottom, merge.right) if merge else (top, left)
        fill, font, alignment = cell.fill, cell.font, cell.alignment
        numeric = isinstance(cell.value, int | float) and not isinstance(cell.value, bool)
        style = CellStyle.model_validate(
            {
                "fill": css_color(fill.fgColor, self._theme) if fill.fill_type == "solid" else None,
                "color": css_color(font.color, self._theme),
                "bold": bool(font.b),
                "italic": bool(font.i),
                "size": font.sz or 11,
                "align": _ALIGN.get(alignment.horizontal or "", "right" if numeric else "left"),
                "valign": _VALIGN.get(alignment.vertical or "", "bottom"),
                "wrap": bool(alignment.wrap_text),
                "vertical": alignment.textRotation in (90, 180, 255),
                "right": self._side(top, right, "right") or self._side(top, right + 1, "left"),
                "bottom": self._side(bottom, left, "bottom") or self._side(bottom + 1, left, "top"),
            }
        )
        key = style.model_dump_json()
        if key not in self._index:
            self._index[key] = len(self.items)
            self.items.append(style)
        return self._index[key]


def _with_gaps(numbers: list[int]) -> list[int]:
    """Номера строк вместе с короткими пустыми промежутками (отступы между таблицами)."""
    result: list[int] = []
    previous = 0
    for number in numbers:
        if number - previous - 1 <= _MAX_GAP:
            result.extend(range(previous + 1, number))
        result.append(number)
        previous = number
    return result


def _sheet(sheet: Worksheet, formulas: set[tuple[int, int]], theme: list[str]) -> SheetPreview:
    """Лист для просмотра, не больше MAX_ROWS строк и MAX_COLUMNS столбцов."""
    merges = [
        MergedRange(top=r.min_row, left=r.min_col, bottom=r.max_row, right=r.max_col)
        for r in sheet.merged_cells.ranges
    ]
    cells = _shown_cells(sheet, formulas)
    last_col = max((max(line) for line in cells.values()), default=0)
    hidden = {n for n, d in sheet.row_dimensions.items() if d.hidden}
    numbers = [n for n in _with_gaps(list(cells)) if n not in hidden]
    anchors = {(m.top, m.left): m for m in merges}
    styles = _Styles(sheet, theme)
    rows: list[PreviewRow] = []
    for number in numbers[:MAX_ROWS]:
        line: list[PreviewCell] = []
        for col, cell in cells.get(number, {}).items():
            if col > MAX_COLUMNS or isinstance(cell, MergedCell):
                continue  # внутренность объединения показывает его левая верхняя ячейка
            line.append(
                PreviewCell(
                    col=col,
                    text=cell_text(cell.value, cell.number_format),
                    style=styles.add(cell, number, col, anchors.get((number, col))),
                    pending=cell.value is None and (number, col) in formulas,
                )
            )
        height = sheet.row_dimensions[number].height if number in sheet.row_dimensions else None
        rows.append(PreviewRow(number=number, height=height, cells=line))
    return SheetPreview(
        name=sheet.title,
        columns=_columns(sheet, min(last_col, MAX_COLUMNS)),
        rows=rows,
        merges=merges,
        styles=styles.items or [CellStyle()],
        header_row=_header_row(sheet, cells, merges),
        gridlines=sheet.sheet_view.showGridLines is not False,
        truncated=len(numbers) > MAX_ROWS or last_col > MAX_COLUMNS,
        choices=_choices(sheet),
        formulas=[CellPlace(row=row, col=col) for row, col in sorted(formulas)],
    )


def _csv_preview(path: Path) -> WorkbookPreview:
    """CSV как книга из одного листа без оформления; ширина столбцов — по содержимому."""
    table = read_csv(path)
    count = min(max(map(len, table), default=0), MAX_COLUMNS)
    widths = [max((len(str(row[c])) for row in table if c < len(row)), default=0) for c in range(count)]
    sheet = SheetPreview(
        name=path.stem,
        columns=[
            PreviewColumn(index=c + 1, letter=get_column_letter(c + 1), width=min(max(w * 8 + 16, 64), 400))
            for c, w in enumerate(widths)
        ],
        rows=[
            PreviewRow(
                number=n,
                cells=[PreviewCell(col=c, text=str(v)) for c, v in enumerate(row[:count], start=1) if v],
            )
            for n, row in enumerate(table[:MAX_ROWS], start=1)
        ],
        merges=[],
        styles=[CellStyle()],
        header_row=1,
        truncated=len(table) > MAX_ROWS or max(map(len, table), default=0) > MAX_COLUMNS,
    )
    return WorkbookPreview(sheets=[sheet])


def read_preview(path: Path) -> WorkbookPreview:
    """Видимые листы книги xlsx (или CSV) для показа на экране; не читается — WorkbookReadError.

    Книга открывается дважды (формулы, затем значения), но не одновременно: память ограничена.
    """
    if path.suffix.lower() == ".csv":
        return _csv_preview(path)
    formulas = _formula_cells(path)
    workbook = load_book(path, data_only=True)
    try:
        theme = theme_colors(workbook.loaded_theme)
        return WorkbookPreview(
            sheets=[
                _sheet(sheet, formulas.get(sheet.title, set()), theme)
                for sheet in workbook.worksheets
                if sheet.sheet_state == "visible"
            ]
        )
    finally:
        workbook.close()
