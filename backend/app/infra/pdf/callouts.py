"""Место для выносок на листе: рядом с рамкой, но только там, где на листе ничего не нарисовано."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from math import atan2, hypot, pi

import numpy as np

type Box = tuple[float, float, float, float]
type Point = tuple[float, float]

WIDTHS = (
    125.0,
    175.0,
    240.0,
    330.0,
)  # ширина текста, пт: программа берёт ту, с которой выноска ближе к рамке
MAX_LINES = 6
# (длина линии, сколько занятых точек она пересечёт): сначала место рядом, не нашлось — подальше
_LIMITS = ((230.0, 30), (450.0, 70))
_ANCHORS = 12  # столько рамок одного замечания примеряется
_EDGE = 8  # поле у края листа
_CLEAR = 2  # просвет вокруг выноски
_STEP = 3
_SECTORS, _PER_SECTOR = 16, 3  # сколько мест сравнивать: ближайшие в каждую сторону
_CROSSING = 4.0  # цена одной занятой точки под линией к рамке


@dataclass(frozen=True)
class Callout:
    """Выноска: место, строки текста и линия к рамке."""

    box: Box
    lines: list[str]
    leader: tuple[Point, Point]


def wrap(text: str, width: float, measure: Callable[[str], float]) -> list[str]:
    """Текст по строкам не шире width. Слово длиннее строки режется, лишнее после MAX_LINES — «…»."""
    lines: list[str] = []
    line = ""
    for source in text.split():
        word = source
        if line and measure(f"{line} {word}") <= width:
            line = f"{line} {word}"
            continue
        if line:
            lines.append(line)
        while measure(word) > width:
            cut = next(n for n in range(len(word) - 1, 0, -1) if n == 1 or measure(word[:n]) <= width)
            lines.append(word[:cut])
            word = word[cut:]
        line = word
    lines = [*lines, line] if line else lines
    if len(lines) <= MAX_LINES:
        return lines
    last = lines[MAX_LINES - 1]
    while last and measure(last + "…") > width:
        last = last[:-1]
    return [*lines[: MAX_LINES - 1], last.rstrip(" ,;:.") + "…"]


def _span(a0: float, a1: float, b0: float, b1: float) -> tuple[float, float]:
    """Ближайшие точки двух отрезков на оси; перекрываются — середина общей части."""
    if a1 < b0:
        return a1, b0
    if b1 < a0:
        return a0, b1
    middle = (max(a0, b0) + min(a1, b1)) / 2
    return middle, middle


def _leader(frame: Box, box: Box) -> tuple[Point, Point]:
    """Кратчайшая линия от рамки к выноске."""
    ax, bx = _span(frame[0], frame[2], box[0], box[2])
    ay, by = _span(frame[1], frame[3], box[1], box[3])
    return (ax, ay), (bx, by)


class FreeSpace:
    """Занятые точки листа (одна точка — один пункт). Поставленная выноска занимает своё место."""

    def __init__(self, image: np.ndarray, size: tuple[float, float], offset: tuple[float, float]) -> None:
        """image — видимая часть листа в оттенках серого (фон — самый частый цвет), size — весь лист с
        обрезанными полями, offset — где на нём видимая часть. Обрезанное поле занято: там выноски не видно.
        """
        background = int(np.bincount(image.ravel(), minlength=256).argmax())
        left, top = max(round(offset[0]), 0), max(round(offset[1]), 0)
        height, width = image.shape
        rows, columns = max(int(size[1]) + 1, top + height), max(int(size[0]) + 1, left + width)
        self.used = np.ones((rows, columns), dtype=bool)
        self.used[top : top + height, left : left + width] = np.abs(image.astype(np.int16) - background) > 10

    def count(self, box: Box) -> int:
        """Сколько точек места занято; место за краем листа — занято целиком."""
        rows, columns = self.used.shape
        x0, y0, x1, y1 = int(box[0]), int(box[1]), int(box[2]) + 1, int(box[3]) + 1
        if x0 < 0 or y0 < 0 or x1 > columns or y1 > rows:
            return (x1 - x0) * (y1 - y0)
        return int(self.used[y0:y1, x0:x1].sum())

    def take(self, box: Box, clear: float = 0) -> None:
        """Отмечает место занятым."""
        x0, y0 = max(int(box[0] - clear), 0), max(int(box[1] - clear), 0)
        self.used[y0 : int(box[3] + clear) + 1, x0 : int(box[2] + clear) + 1] = True

    def _along(self, leader: tuple[Point, Point]) -> tuple[np.ndarray, np.ndarray]:
        """Точки листа под линией: строки и столбцы."""
        (ax, ay), (bx, by) = leader
        count = int(max(abs(bx - ax), abs(by - ay))) + 1
        height, width = self.used.shape
        ys = np.linspace(ay, by, count).astype(int).clip(0, height - 1)
        return ys, np.linspace(ax, bx, count).astype(int).clip(0, width - 1)

    def _spots(self, sums: np.ndarray, frame: Box, size: tuple[float, float], reach: float) -> list[Box]:
        """Свободные места под выноску: ближайшие к рамке в каждую сторону от неё."""
        width, height = int(size[0]) + 1 + 2 * _CLEAR, int(size[1]) + 1 + 2 * _CLEAR
        rows, columns = self.used.shape
        xs = np.arange(
            max(_EDGE, int(frame[0] - reach) - width),
            min(columns - _EDGE - width, int(frame[2] + reach)),
            _STEP,
        )
        ys = np.arange(
            max(_EDGE, int(frame[1] - reach) - height),
            min(rows - _EDGE - height, int(frame[3] + reach)),
            _STEP,
        )
        if not len(xs) or not len(ys):
            return []
        x, y = np.meshgrid(xs, ys)
        free = (sums[y + height, x + width] - sums[y, x + width] - sums[y + height, x] + sums[y, x]) == 0
        x, y = x[free] + _CLEAR, y[free] + _CLEAR
        dx = np.maximum(np.maximum(frame[0] - (x + size[0]), x - frame[2]), 0)
        dy = np.maximum(np.maximum(frame[1] - (y + size[1]), y - frame[3]), 0)
        distance = np.hypot(dx, dy)
        taken = [0] * _SECTORS
        result: list[Box] = []
        for index in np.argsort(distance, kind="stable"):
            if distance[index] > reach or len(result) == _SECTORS * _PER_SECTOR:
                break
            left, top = float(x[index]), float(y[index])
            angle = atan2(
                top + size[1] / 2 - (frame[1] + frame[3]) / 2, left + size[0] / 2 - (frame[0] + frame[2]) / 2
            )
            sector = int((angle + pi) / (2 * pi) * _SECTORS) % _SECTORS
            if taken[sector] < _PER_SECTOR:
                taken[sector] += 1
                result.append((left, top, left + size[0], top + size[1]))
        return result

    def place(
        self,
        frames: Sequence[Box],
        text: str,
        measure: Callable[[str], float],
        line_height: float,
        pad: float,
    ) -> Callout | None:
        """Выноска к одной из рамок замечания: ближе к ней и чтобы линия пересекала поменьше нарисованного.
        None — места нет."""
        sums = np.pad(self.used.cumsum(0, dtype=np.int32).cumsum(1, dtype=np.int32), ((1, 0), (1, 0)))
        step = max(1, -(-len(frames) // _ANCHORS))
        anchors = list(dict.fromkeys([*frames[::step], frames[-1]]))
        for reach, crossing in _LIMITS:
            best: tuple[float, Callout] | None = None
            for width in WIDTHS:
                lines = wrap(text, width, measure)
                size = (max(map(measure, lines)) + 2 * pad, len(lines) * line_height + 2 * pad)
                for frame in anchors:
                    for box in self._spots(sums, frame, size, reach):
                        leader = _leader(frame, box)
                        (ax, ay), (bx, by) = leader
                        crossed = int(self.used[self._along(leader)].sum())
                        cost = hypot(bx - ax, by - ay) + _CROSSING * crossed
                        if crossed <= crossing and (best is None or cost < best[0]):
                            best = (cost, Callout(box, lines, leader))
            if best:
                self.take(best[1].box, 1)
                self.used[self._along(best[1].leader)] = True
                return best[1]
        return None
