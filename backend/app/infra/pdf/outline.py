"""Буквы контурами для рисунка аннотации: вложить в него шрифт pdfium не даёт, а без шрифта просмотрщик
показывает вместо кириллицы пустое место."""

from functools import cache
from pathlib import Path

from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont

# Arial читается на экране лучше чертёжного шрифта; нет его в системе — вложенный
_FONTS = (
    Path("C:/Windows/Fonts/arial.ttf"),
    Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
    Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
    Path(__file__).parent / "fonts" / "osifont-ru.ttf",
)
type _Command = tuple[str, list[tuple[int, int]]]

EM = 500  # точек в кегле: хватает для печати, а числа в файле короткие


class _PdfPen(BasePen):
    """Записывает контур буквы; квадратичные кривые шрифта BasePen сам делает кубическими."""

    def __init__(self, glyphs: object, scale: float) -> None:
        """glyphs — набор букв шрифта, scale — единицы шрифта → EM."""
        super().__init__(glyphs)
        self.scale = scale
        self.commands: list[_Command] = []

    def _put(self, operator: str, *points: tuple[float, float]) -> None:
        """Команда PDF с точками, округлёнными до целых."""
        self.commands.append((operator, [(round(x * self.scale), round(y * self.scale)) for x, y in points]))

    def _moveTo(self, pt: tuple[float, float]) -> None:
        """Начало контура."""
        self._put("m", pt)

    def _lineTo(self, pt: tuple[float, float]) -> None:
        """Отрезок."""
        self._put("l", pt)

    def _curveToOne(
        self, pt1: tuple[float, float], pt2: tuple[float, float], pt3: tuple[float, float]
    ) -> None:
        """Кривая."""
        self._put("c", pt1, pt2, pt3)

    def _closePath(self) -> None:
        """Конец контура."""
        self._put("h")


@cache
def _font() -> TTFont:
    """Первый шрифт списка, который есть на компьютере."""
    return TTFont(next(path for path in _FONTS if path.exists()), lazy=True)


@cache
def _glyph(char: str) -> tuple[list[_Command], float]:
    """(контур буквы, её ширина) в долях EM; нет буквы в шрифте — знак вопроса."""
    font = _font()
    names, glyphs = font.getBestCmap() or {}, font.getGlyphSet()
    glyph = glyphs[names.get(ord(char)) or names[ord("?")]]
    scale = EM / font["head"].unitsPerEm  # type: ignore[attr-defined]
    pen = _PdfPen(glyphs, scale)
    glyph.draw(pen)
    return pen.commands, glyph.width * scale


def outline_width(text: str, size: float) -> float:
    """Ширина строки в пунктах."""
    return sum(_glyph(char)[1] for char in text) * size / EM


def outline_text(text: str) -> str:
    """Строка командами PDF: начало — в нуле на базовой линии, вверх — плюс, кегль EM; цвет задаёт вызов.

    Вся строка — один контур: отдельный прямоугольник (точку, дефис) pdfium рисует жирнее букв.
    """
    parts: list[str] = []
    left = 0.0
    for char in text:
        commands, width = _glyph(char)
        for operator, points in commands:
            parts += [f"{x + round(left)} {y}" for x, y in points]
            parts.append(operator)
        left += width
    return " ".join([*parts, "f"]) if parts else ""
