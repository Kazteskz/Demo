"""Пометки поверх готового PDF: цветные рамки с номером, выноской и комментарием (аннотации, содержимое
страниц не меняется).

Пишет pypdfium2: pypdf копирует документ рекурсивно и падает на томах EPLAN, где листы ссылаются
друг на друга. Тип аннотации — «текст» со своим рисунком, а не «прямоугольник»: у прямоугольника Chrome при
наведении раскрывает жёлтое окно, где вместо букв кириллицы пусто.
"""

import ctypes
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as raw

from app.infra.pdf.callouts import Callout, FreeSpace
from app.infra.pdf.outline import EM, outline_text, outline_width
from app.infra.pdf.pdfium import PDFIUM_LOCK
from app.infra.pdf.reader import PdfReadError

_MARGIN = 3.0  # отступ рамки от надписи, пт
_BORDER = 1.5
_LABEL_SIZE = 8.0  # кегль номера на ярлыке
_NOTE_SIZE, _NOTE_LINE, _NOTE_PAD = 7.5, 9.2, 2.5  # выноска: кегль, шаг строк, поля
_MAX_NOTES = 12  # выносок на листе, дальше только номера: иначе за ними не видно самого листа
_PAD = 2.0  # поля ярлыка

type _Box = tuple[float, float, float, float]
type _Layout = tuple[_Box | None, Callout | None]  # место ярлыка и выноска


@dataclass(frozen=True)
class PdfMark:
    """Рамка: страница (с 1), место (x0, верх, x1, низ — от левого верхнего угла, как у PdfString), цвет
    (0…255), номер на ярлыке (пусто — без ярлыка), заголовок и текст комментария, текст выноски на листе
    (пусто — без неё) и другие места того же замечания: линия выноски может идти и к ним."""

    page: int
    box: _Box
    color: tuple[int, int, int]
    label: str
    title: str
    text: str
    note: str = ""
    anchors: tuple[_Box, ...] = ()


class _Place:
    """Перевод координат листа, каким его видят, в координаты PDF: начало — левый нижний угол до поворота."""

    def __init__(self, page: pdfium.PdfPage) -> None:
        """Размеры и поворот листа."""
        self.left, self.bottom, right, top = page.get_mediabox() or (0.0, 0.0, *page.get_size())
        self.width, self.height = right - self.left, top - self.bottom
        self.rotation = page.get_rotation()

    def point(self, x: float, y: float) -> tuple[float, float]:
        """Точка в координатах PDF."""
        match self.rotation:
            case 90:
                px, py = y, x
            case 180:
                px, py = self.width - x, y
            case 270:
                px, py = self.width - y, self.height - x
            case _:
                px, py = x, self.height - y
        return px + self.left, py + self.bottom

    def view(self, px: float, py: float) -> tuple[float, float]:
        """Обратно: точка PDF на листе, каким его видят."""
        x, y = px - self.left, py - self.bottom
        match self.rotation:
            case 90:
                return y, x
            case 180:
                return self.width - x, y
            case 270:
                return self.height - y, self.width - x
            case _:
                return x, self.height - y

    def path(self, points: Iterable[tuple[float, float]], close: bool) -> str:
        """Ломаная командами PDF, без обводки и заливки."""
        lines = [
            f"{px:.2f} {py:.2f} {'l' if index else 'm'}"
            for index, (px, py) in enumerate(self.point(x, y) for x, y in points)
        ]
        return " ".join([*lines, *(["h"] if close else [])])

    def text(self, text: str, x: float, y: float, size: float) -> str:
        """Строка контурами, (x, y) — начало базовой линии; на повёрнутом листе стоит прямо для читателя."""
        step = size / EM
        (ox, oy), (ax, ay), (bx, by) = self.point(x, y), self.point(x + 1, y), self.point(x, y - 1)
        matrix = [(ax - ox) * step, (ay - oy) * step, (bx - ox) * step, (by - oy) * step]
        numbers = " ".join(f"{value:.5f}" for value in matrix)
        return f"q {numbers} {ox:.2f} {oy:.2f} cm {outline_text(text)} Q"

    def rect(self, box: _Box) -> raw.FS_RECTF:
        """Прямоугольник аннотации."""
        (xa, ya), (xb, yb) = self.point(box[0], box[1]), self.point(box[2], box[3])
        return raw.FS_RECTF(left=min(xa, xb), bottom=min(ya, yb), right=max(xa, xb), top=max(ya, yb))


def _corners(box: _Box) -> list[tuple[float, float]]:
    """Углы прямоугольника по кругу."""
    x0, y0, x1, y1 = box
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def _frame(box: _Box) -> _Box:
    """Рамка с отступом от надписи."""
    x0, y0, x1, y1 = box
    return (x0 - _MARGIN, y0 - _MARGIN, x1 + _MARGIN, y1 + _MARGIN)


def _badge(mark: PdfMark, space: FreeSpace) -> _Box | None:
    """Ярлык с номером: слева, справа, сверху или снизу от рамки — где закроет меньше нарисованного."""
    if not mark.label:
        return None
    x0, y0, x1, y1 = _frame(mark.box)
    width, height = outline_width(mark.label, _LABEL_SIZE) + 2 * _PAD, _LABEL_SIZE * 0.72 + 2 * _PAD
    corners = [(x0 - width, y0), (x1, y0), (x0, y0 - height), (x0, y1)]
    boxes = [(x, y, x + width, y + height) for x, y in corners]
    return min(boxes, key=space.count)


def _drawing(place: _Place, mark: PdfMark, badge: _Box | None, callout: Callout | None) -> tuple[str, _Box]:
    """Рисунок пометки командами PDF и место, которое он занимает. Заливки у рамки нет: надпись видна."""
    frame = _frame(mark.box)
    color = " ".join(f"{part / 255:.3f}" for part in mark.color)
    commands = [f"q {color} RG {color} rg {_BORDER} w", place.path(_corners(frame), True) + " S"]
    boxes = [frame]
    if badge:
        red, green, blue = mark.color
        ink = "0 g" if red * 0.3 + green * 0.6 + blue * 0.1 > 140 else "1 g"  # чёрным по светлому и наоборот
        commands.append(place.path(_corners(badge), True) + f" f {ink}")
        commands.append(place.text(mark.label, badge[0] + _PAD, badge[3] - _PAD, _LABEL_SIZE))
        boxes.append(badge)
    if callout:
        x0, y0, _, _ = callout.box
        commands.append(f"0.8 w {place.path(callout.leader, False)} S")
        commands.append(f"1 g {place.path(_corners(callout.box), True)} B 0 g")
        commands += [
            place.text(
                line, x0 + _NOTE_PAD, y0 + _NOTE_PAD + _NOTE_LINE * index + _NOTE_SIZE * 0.85, _NOTE_SIZE
            )
            for index, line in enumerate(callout.lines)
        ]
        boxes.append(callout.box)
    pad = _BORDER / 2
    x0, y0 = min(box[0] for box in boxes), min(box[1] for box in boxes)
    x1, y1 = max(box[2] for box in boxes), max(box[3] for box in boxes)
    return " ".join([*commands, "Q"]), (x0 - pad, y0 - pad, x1 + pad, y1 + pad)


def _space(page: pdfium.PdfPage, place: _Place) -> FreeSpace:
    """Свободные места листа. Видна только область CropBox, а место рамок отсчитывается от всего листа."""
    image = page.render(scale=1, grayscale=True).to_numpy()
    left, bottom, right, top = page.get_cropbox() or (0.0, 0.0, *page.get_size())
    corners = [place.view(left, bottom), place.view(right, top)]
    size = (place.width, place.height) if place.rotation in (0, 180) else (place.height, place.width)
    offset = (min(x for x, _ in corners), min(y for _, y in corners))
    return FreeSpace(image.reshape(image.shape[0], image.shape[1]), size, offset)


def _layouts(page: pdfium.PdfPage, place: _Place, marks: Sequence[PdfMark]) -> list[_Layout]:
    """Ярлыки и выноски пометок листа; выноски нет — не нужна или нет места. Раньше стоящие важнее."""
    space = _space(page, place)
    for mark in marks:
        space.take(_frame(mark.box), 1)
    badges = []
    for mark in marks:
        badge = _badge(mark, space)
        if badge:
            space.take(badge, 1)
        badges.append(badge)
    result: list[_Layout] = []
    count = 0
    for mark, badge in zip(marks, badges, strict=True):
        callout = None
        if mark.note and count < _MAX_NOTES:
            callout = space.place(
                [_frame(box) for box in (mark.box, *mark.anchors)],
                mark.note,
                lambda text: outline_width(text, _NOTE_SIZE),
                _NOTE_LINE,
                _NOTE_PAD,
            )
            count += callout is not None
        result.append((badge, callout))
    return result


def _wide(text: str) -> ctypes.Array[ctypes.c_ushort]:
    """Строка для pdfium: UTF-16LE с нулём в конце."""
    data = text.encode("utf-16-le") + b"\0\0"
    return (ctypes.c_ushort * (len(data) // 2)).from_buffer_copy(data)


def _add(page: pdfium.PdfPage, place: _Place, mark: PdfMark, layout: _Layout) -> None:
    """Аннотация со своим рисунком, печатается вместе со страницей."""
    note = raw.FPDFPage_CreateAnnot(page, raw.FPDF_ANNOT_FREETEXT)
    if not note:
        raise PdfReadError(f"не удалось поставить рамку на странице {mark.page}")
    try:
        drawing, box = _drawing(place, mark, *layout)
        raw.FPDFAnnot_SetFlags(note, raw.FPDF_ANNOT_FLAG_PRINT)
        raw.FPDFAnnot_SetStringValue(note, b"T", _wide(mark.title))
        raw.FPDFAnnot_SetStringValue(note, b"Contents", _wide(mark.text))
        raw.FPDFAnnot_SetRect(note, place.rect(box))
        if not raw.FPDFAnnot_SetAP(note, raw.FPDF_ANNOT_APPEARANCEMODE_NORMAL, _wide(drawing)):
            raise PdfReadError(f"не удалось нарисовать рамку на странице {mark.page}")
    finally:
        raw.FPDFPage_CloseAnnot(note)


def annotate_pdf(source: Path, target: Path, marks: Sequence[PdfMark]) -> int:
    """Копия source с пометками; исходный файл не меняется. Возвращает, скольким выноскам не нашлось места.
    PdfReadError — PDF не читается."""
    missed = 0
    by_page: dict[int, list[PdfMark]] = defaultdict(list)
    for mark in marks:
        by_page[mark.page].append(mark)
    try:
        with PDFIUM_LOCK:
            document = pdfium.PdfDocument(source)
            try:
                for number, items in by_page.items():
                    page = document[number - 1]
                    place = _Place(page)
                    for mark, layout in zip(items, _layouts(page, place, items), strict=True):
                        _add(page, place, mark, layout)
                        missed += bool(mark.note) and layout[1] is None
                    page.close()
                document.save(target)
            finally:
                document.close()
    except (pdfium.PdfiumError, OSError, ValueError) as exc:
        raise PdfReadError(str(exc)) from exc
    return missed
