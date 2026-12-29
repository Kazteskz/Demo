"""Печатные листы А3 и А4 в PDF по описанию core/print_grid: те же ячейки, что в Excel, на полях шаблона."""

import math
from collections.abc import Mapping, Sequence
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from reportlab.lib.pagesizes import A3, A4, landscape
from reportlab.pdfgen.canvas import Canvas

from app.core.print_grid import LINE_SPACING, GridCell, GridFormat, GridSheet, text_area, wrap_text
from app.infra.pdf.drawing_font import font_runs, text_width

_SIZE = {"A3": landscape(A3), "A4": A4}
# Границы сетки на странице, пт (левая, правая, верхняя, нижняя): сняты с эталонов, напечатанных из Excel
_BOUNDS = {"A3": (20.4, 1169.2, 34.4, 821.0), "A4": (4.9, 590.4, 12.3, 828.7)}
# Тонкая — тоньше, чем печатает Excel (0,96): по решению пользователя
_LINE_WIDTH = {"thin": 0.5, "medium": 1.92}
_PX_PER_PT = 96 / 72
# Линия рамки: номер линии сетки, начало и конец вдоль неё, стиль
type _Run = tuple[int, int, int, str]
_SLANT = math.tan(math.radians(13))  # наклон курсива: у шрифта нет отдельного начертания
_BOLD = 0.035  # обводка полужирного, в долях кегля
_CAP_HEIGHT = 0.65  # высота прописных, в долях кегля
_DESCENT = 0.45  # отступ строки от низа ячейки при valign="bottom", в долях кегля


def _shown(value: str | float | None, decimals: int) -> str:
    """Текст ячейки; число — с decimals знаками после запятой, половина вверх, как показывает Excel."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    rounded = Decimal(str(value)).quantize(Decimal(1).scaleb(-decimals), ROUND_HALF_UP)
    return str(rounded).replace(".", ",")


def _line_runs(cells: Sequence[GridCell]) -> tuple[list[_Run], list[_Run]]:
    """Горизонтальные и вертикальные линии рамок: (номер линии сетки, начало, конец, стиль), без повторов."""
    horizontal: dict[tuple[int, int], str] = {}
    vertical: dict[tuple[int, int], str] = {}

    def mark(edges: dict[tuple[int, int], str], line: int, steps: range, style: str) -> None:
        for step in steps:
            if style and edges.get((line, step)) != "medium":
                edges[line, step] = style

    for cell in cells:
        columns, rows = range(cell.col, cell.last_col + 1), range(cell.row, cell.last_row + 1)
        mark(horizontal, cell.row, columns, cell.top)
        mark(horizontal, cell.last_row + 1, columns, cell.bottom)
        mark(vertical, cell.col, rows, cell.left)
        mark(vertical, cell.last_col + 1, rows, cell.right)

    def joined(edges: dict[tuple[int, int], str]) -> list[_Run]:
        runs: list[_Run] = []
        for (line, step), style in sorted(edges.items()):
            if runs and (runs[-1][0], runs[-1][2], runs[-1][3]) == (line, step, style):
                runs[-1] = (line, runs[-1][1], step + 1, style)
            else:
                runs.append((line, step, step + 1, style))
        return runs

    return joined(horizontal), joined(vertical)


class _Page:
    """Одна страница: перевод координат сетки в пункты и рисование ячеек, линий и картинок."""

    def __init__(self, canvas: Canvas, grid: GridFormat) -> None:
        """Границы столбцов растягиваются на ширину рамки эталона, строки — на её высоту."""
        self.canvas = canvas
        self.left, right, self.top, bottom = _BOUNDS[grid.paper]
        self.height = _SIZE[grid.paper][1]
        self.scale_x = (right - self.left) / sum(grid.columns)
        self.row = (bottom - self.top) / grid.rows
        self.scale_y = self.row / (grid.row_height * _PX_PER_PT)
        self.x = [self.left + self.scale_x * sum(grid.columns[:i]) for i in range(len(grid.columns) + 1)]

    def _y(self, row: int) -> float:
        """Верх строки row: ось PDF направлена вверх."""
        return self.height - self.top - self.row * row

    def borders(self, cells: Sequence[GridCell]) -> None:
        """Линии рамок — закрашенными полосами, каждая один раз и целиком.

        Отрезки отдельных ячеек просмотрщики сглаживают в серый цвет, а полосу рисуют чёткой (так же печатает
        в PDF Excel). Где сходятся тонкая и толстая линии соседних ячеек, остаётся толстая.
        """
        horizontal, vertical = _line_runs(cells)
        for row, start, end, style in horizontal:
            self._bar(self.x[start], self._y(row), self.x[end], self._y(row), _LINE_WIDTH[style])
        for col, start, end, style in vertical:
            self._bar(self.x[col], self._y(end), self.x[col], self._y(start), _LINE_WIDTH[style])

    def _bar(self, x1: float, y1: float, x2: float, y2: float, width: float) -> None:
        """Полоса толщиной width вокруг оси (x1, y1)–(x2, y2); концы продлены, чтобы углы были без выемок."""
        half = width / 2
        self.canvas.rect(x1 - half, y1 - half, x2 - x1 + width, y2 - y1 + width, stroke=0, fill=1)

    def text(self, cell: GridCell) -> None:
        """Текст ячейки по центру высоты, строки — с переносом, как рассчитан кегль."""
        value = _shown(cell.text, cell.decimals)
        if not value:
            return
        width = self.x[cell.last_col + 1] - self.x[cell.col]
        height = self._y(cell.row) - self._y(cell.last_row + 1)
        if cell.rotated:
            width, height = height, width
        area = text_area(width, cell.wrap and (cell.bold or cell.italic))
        lines = wrap_text(value, area, cell.size, text_width) if cell.wrap else [value]

        canvas = self.canvas
        canvas.saveState()
        if cell.rotated:
            canvas.translate(self.x[cell.last_col + 1], self._y(cell.last_row + 1))
            canvas.rotate(90)
        else:
            canvas.translate(self.x[cell.col], self._y(cell.last_row + 1))
        step = cell.size * LINE_SPACING
        baseline = (height + step * (len(lines) - 1) - cell.size * _CAP_HEIGHT) / 2
        if cell.valign == "bottom" and not cell.rotated:
            baseline = step * (len(lines) - 1) + cell.size * _DESCENT
        for index, line in enumerate(lines):
            indent = (width - area) / 2
            if cell.align == "center" and not (cell.rotated and cell.valign == "bottom"):
                indent = (width - text_width(line, cell.size)) / 2
            run = canvas.beginText()
            if cell.bold:
                canvas.setLineWidth(cell.size * _BOLD)
                run.setTextRenderMode(2)
            run.setTextTransform(1, 0, _SLANT if cell.italic else 0, 1, indent, baseline - step * index)
            for font, part in font_runs(line):
                run.setFont(font, cell.size)
                run.textOut(part)
            canvas.drawText(run)
        canvas.restoreState()

    def image(self, path: Path, x: float, y: float, width: float, height: float) -> None:
        """Прозрачный PNG в координатах сетки (пиксели)."""
        self.canvas.drawImage(
            str(path),
            self.left + x * self.scale_x,
            self.height - self.top - (y + height) * self.scale_y,
            width * self.scale_x,
            height * self.scale_y,
            mask="auto",
        )


def write_grid_pdf(
    path: Path, title: str, grid: GridFormat, sheets: Sequence[GridSheet], images: Mapping[str, Path]
) -> None:
    """PDF с листами А3 (альбомная) или А4 (книжная), по странице на лист.

    title — заголовок документа в свойствах файла.
    """
    canvas = Canvas(str(path), pagesize=_SIZE[grid.paper])
    canvas.setTitle(title)
    for sheet in sheets:
        page = _Page(canvas, grid)
        page.borders(sheet.cells)
        for cell in sheet.cells:
            page.text(cell)
        for image in sheet.images:
            page.image(images[image.name], image.x, image.y, image.width, image.height)
        canvas.showPage()
    canvas.save()
