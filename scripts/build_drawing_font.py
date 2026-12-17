"""Запасной шрифт PDF osifont-ru.ttf: размер, ширина и начертания букв — как в чертёжном ISOCPEUR.

osifont крупнее ISOCPEUR, а часть букв («д», «в», «т», «а», «к», «л»…) в нём другой формы. Здесь все знаки
уменьшаются до высоты ISOCPEUR и получают его ширину, непохожие буквы рисуются заново штрихами.
Нужен только при правке шрифта; исходник — osifont с возвращёнными «Ё», «ё», «Э» (см. fonts/README.md):
uv run --project backend --with skia-pathops python scripts/build_drawing_font.py исходник.ttf результат.ttf
"""

import math
import sys
from pathlib import Path

import pathops
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

EM = 2048
SCALE = 0.877  # во столько раз ISOCPEUR ниже osifont; толщина штриха при этом тоже совпадает
STROKE = 131
DEFAULT_WIDTH = 0.9  # во столько раз уже знаки, которых нет в WIDTHS

# Ширина знаков ISOCPEUR в тысячных кегля, измерена по эталонным PDF
WIDTHS = {
    193: ".:Ii", 226: ",", 258: "l", 267: "()", 322: "1", 387: ' "Jcfrt', 400: "с“”", 434: "з",
    451: "+-023568=CEFLabdehnopsuxбвгеийклнопчья", 467: "/79ГСдрух", 483: "З", 534: "PS«»Вмы", 548: "ю",
    516: "*4BDGHKNOQRTUБИКЛНОПРТУЧЭЯац–", 580: "VXY_mДМЦтш", 601: "AMАжф", 645: "Шщ",
    667: "Ж", 709: "WЩ", 773: "№",
}  # fmt: skip
WIDTH = {char: width for width, chars in WIDTHS.items() for char in chars}

# Одинаковые с латинскими: берутся оттуда
TWINS = dict(zip("АВЕКМНОРСТХеорсх", "ABEKMHOPCTXeopcx", strict=True))

# Осевые линии: низ, верх строчных, верх прописных, низ выносных; левый край
B, X, C, D, L = 66, 864, 1257, -327, 201
R = 723  # правый край обычной строчной буквы
W = 987  # … широкой строчной
P = 855  # … обычной прописной
TAIL = -140  # низ хвостика «ц», «щ», «Д»

# Буквы из штрихов: точка — (x, y) или (x, y, радиус скругления)
OVAL = [(462, X), (R, X, 260), (R, B, 260), (L, B, 260), (L, X, 260), (462, X)]
DRAWN: dict[str, list[list[tuple[float, ...]]]] = {
    "а": [[(R, 600), (R, B, 190), (L, B, 200), (L, X, 200), (R, X), (R, B, 100), (862, B)]],
    "б": [OVAL, [(R, C), (L + 20, C), (R - 70, 760)]],
    "в": [OVAL, [(L, 465), (L, C, 200), (602, C, 200), (602, X, 160), (430, X)]],
    "д": [[(R, X), (L, X, 210), (L, B, 210), (R, B, 210), (R, C, 170), (333, C)]],
    "ж": [[(L, X), (1030, B)], [(1030, X), (L, B)], [(615, X), (615, B)]],
    "з": [
        [(L, X), (655, X, 190), (655, 485, 190), (430, 485)],
        [(430, 485), (688, 485, 210), (688, B, 210), (L, B)],
    ],
    "и": [[(L, X), (L, B, 180), (R, B), (R, X)]],
    "й": [[(L, X), (L, B, 180), (R, B), (R, X)], [(325, C), (599, C)]],
    "к": [[(L, X), (L, B)], [(L, 340), (R, X)], [(395, 535), (R, B)]],
    "л": [[(L, B), (465, X), (R, X), (R, B)]],
    "м": [[(L, B), (L, X), (547, 400), (893, X), (893, B)]],
    "н": [[(L, X), (L, B)], [(R, X), (R, B)], [(L, 465), (R, 465)]],
    "п": [[(L, B), (L, X), (R, X, 190), (R, B)]],
    "т": [[(L, B), (L, X), (W, X, 190), (W, B)], [(594, X), (594, B)]],
    "у": [[(L, X), (L, B, 190), (R, B)], [(R, X), (R, D, 190), (L, D)]],
    "ф": [
        [(615, X), (1030, X, 230), (1030, B, 230), (L, B, 230), (L, X, 230), (615, X)],
        [(615, 1165), (615, D)],
    ],
    "ц": [[(L, X), (L, B, 180), (P, B), (P, TAIL)], [(R + 30, X), (R + 30, B)]],
    "ч": [[(L, X), (L, 430, 190), (R, 430)], [(R, X), (R, B)]],
    "ш": [[(L, X), (L, B, 180), (W, B), (W, X)], [(594, X), (594, B)]],
    "щ": [[(L, X), (L, B, 180), (1120, B), (1120, TAIL)], [(1020, X), (1020, B)], [(610, X), (610, B)]],
    "ы": [[(L, X), (L, B), (620, B, 200), (620, 471, 200), (L, 471)], [(893, X), (893, B)]],
    "ь": [[(L, X), (L, B), (R, B, 202), (R, 471, 202), (L, 471)]],
    "Д": [[(290, B), (470, C), (860, C), (860, B)], [(L, TAIL), (L, B), (W, B), (W, TAIL)]],
    "Ж": [[(L, C), (1165, B)], [(1165, C), (L, B)], [(683, C), (683, B)]],
    "Л": [[(L, B), (515, C), (P, C), (P, B)]],
    "У": [[(L, C), (L, 530, 220), (P, 530)], [(P, C), (P, B, 220), (L + 60, B)]],
    "Ч": [[(L, C), (L, 560, 230), (P, 560)], [(P, C), (P, B)]],
    "7": [[(L, C), (755, C), (474, B)], [(460, 650), (747, 650)]],
}  # fmt: skip


def stroke(points: list[tuple[float, ...]]) -> pathops.Path:
    """Штрих толщиной STROKE по точкам, со скруглёнными концами и углами."""

    def toward(corner: tuple[float, ...], point: tuple[float, ...], length: float) -> tuple[float, float]:
        ratio = length / math.dist(corner[:2], point[:2])
        return corner[0] + (point[0] - corner[0]) * ratio, corner[1] + (point[1] - corner[1]) * ratio

    path = pathops.Path()
    pen = path.getPen()
    pen.moveTo(points[0][:2])
    for before, corner, after in zip(points, points[1:], points[2:], strict=False):
        radius = corner[2] if len(corner) == 3 else 0
        if radius:
            start, end = toward(corner, before, radius), toward(corner, after, radius)
            pen.lineTo(start)
            handle = radius * 0.4477  # дуга окружности кривой Безье
            pen.curveTo(toward(corner, before, handle), toward(corner, after, handle), end)
        else:
            pen.lineTo(corner[:2])
    pen.lineTo(points[-1][:2])
    pen.endPath()
    path.stroke(STROKE, pathops.LineCap.ROUND_CAP, pathops.LineJoin.ROUND_JOIN, 4)
    path.convertConicsToQuads()
    path.simplify(fix_winding=True)
    return path


def main(source: Path, target: Path) -> None:
    """Перестраивает все знаки шрифта source под размеры ISOCPEUR и сохраняет в target."""
    font = TTFont(source)
    cmap, glyphs, metrics = font.getBestCmap(), font.getGlyphSet(), font["hmtx"]

    def resized(name: str, width: float, mirrored: bool = False) -> pathops.Path:
        """Знак исходного шрифта, уменьшенный и вписанный по центру ширины width."""
        bounds = BoundsPen(glyphs)
        glyphs[name].draw(bounds)
        path = pathops.Path()
        if bounds.bounds is None or not metrics[name][0]:
            return path
        scale = min(max(width / metrics[name][0], 0.8), 1.0) * (-1 if mirrored else 1)
        shift = width / 2 - (bounds.bounds[0] + bounds.bounds[2]) / 2 * scale
        glyphs[name].draw(TransformPen(path.getPen(glyphSet=glyphs), (scale, 0, 0, SCALE, shift, 0)))
        path.simplify(fix_winding=True)
        return path

    chars: dict[str, str] = {}
    for code, name in cmap.items():
        if name not in chars or chr(code) in WIDTH:
            chars[name] = chr(code)
    built: dict[str, tuple[pathops.Path, float]] = {}
    for name in font.getGlyphOrder():
        char = chars.get(name, "")
        width = WIDTH[char] * EM / 1000 if char in WIDTH else metrics[name][0] * DEFAULT_WIDTH
        if char in DRAWN:
            outline = stroke(DRAWN[char][0])
            for points in DRAWN[char][1:]:
                outline = pathops.op(outline, stroke(points), pathops.PathOp.UNION, fix_winding=True)
        elif char == "г":
            outline = resized(cmap[ord("s")], width, mirrored=True)
        else:
            outline = resized(cmap[ord(TWINS[char])] if char in TWINS else name, width)
        outline.convertConicsToQuads()
        built[name] = (outline, width)

    for name, (outline, width) in built.items():
        pen = TTGlyphPen(None)
        outline.draw(Cu2QuPen(pen, max_err=2))
        glyph = pen.glyph()
        glyph.recalcBounds(font["glyf"])
        font["glyf"][name] = glyph
        metrics[name] = (round(width), getattr(glyph, "xMin", 0))
    for table in ("fpgm", "prep", "cvt ", "kern", "GPOS", "GSUB"):  # относятся к прежним контурам и ширинам
        if table in font:
            del font[table]
    font.save(target)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
