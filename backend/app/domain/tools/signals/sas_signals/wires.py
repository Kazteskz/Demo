"""Провода листа: отрезки линий и кружки клемм, путь по проводу от заданного отрезка.

Провода соединены там, где конец одного лежит на другом; пересечение без конца — не соединение. Сквозь клемму
путь идёт только на противоположную сторону: так питание, подведённое к клемме с той же стороны, не
принимается за продолжение сигнала.
"""

import heapq
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field

_TOUCH = 0.7  # допуск касания, пт
_REACH = 4.0  # насколько провод, направленный на кружок клеммы, может до него не доходить, пт

type Point = tuple[float, float]


@dataclass(frozen=True)
class Wire:
    """Отрезок провода от a до b."""

    a: Point
    b: Point

    @property
    def vertical(self) -> bool:
        """Вертикальный отрезок."""
        return abs(self.a[0] - self.b[0]) < _TOUCH

    @property
    def horizontal(self) -> bool:
        """Горизонтальный отрезок."""
        return abs(self.a[1] - self.b[1]) < _TOUCH

    def other(self, end: Point) -> Point:
        """Противоположный конец."""
        return self.b if end == self.a else self.a


@dataclass(frozen=True)
class Circle:
    """Кружок клеммы."""

    x: float
    y: float
    radius: float


@dataclass
class Net:
    """Всё, до чего дошёл путь: отрезки, клеммы и свободные концы с расстоянием по проводу."""

    wires: list[Wire] = field(default_factory=list)
    circles: list[tuple[float, Circle]] = field(default_factory=list)
    ends: list[tuple[float, Point, Point]] = field(default_factory=list)  # расстояние, конец, другой конец


def _distance(a: Point, b: Point) -> float:
    """Расстояние между точками."""
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5


def _on(point: Point, wire: Wire) -> bool:
    """Лежит ли точка на отрезке (с допуском)."""
    (x, y), (ax, ay), (bx, by) = point, wire.a, wire.b
    length = (bx - ax) ** 2 + (by - ay) ** 2
    share = 0.0 if not length else max(0.0, min(1.0, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / length))
    return _distance(point, (ax + share * (bx - ax), ay + share * (by - ay))) <= _TOUCH


def _close(one: Wire, two: Wire) -> bool:
    """Рамки отрезков соприкасаются: только такие отрезки могут быть соединены."""
    return all(
        min(one.a[axis], one.b[axis]) - _TOUCH <= max(two.a[axis], two.b[axis])
        and min(two.a[axis], two.b[axis]) - _TOUCH <= max(one.a[axis], one.b[axis])
        for axis in (0, 1)
    )


def _merge(wires: Sequence[Wire]) -> list[Wire]:
    """Наложенные друг на друга отрезки одной прямой — один отрезок.

    EPLAN рисует соединение коротким отрезком поверх провода; конец такого отрезка — не конец провода, и
    линия, которая случайно через него проходит, с проводом не соединена.
    """
    result = [w for w in wires if not w.vertical and not w.horizontal]
    for axis in (0, 1):  # 0 — горизонтальные: общая координата y, 1 — вертикальные: общая x
        rows: dict[int, list[tuple[float, float, float]]] = {}
        for wire in wires:
            if (wire.horizontal, wire.vertical)[axis]:
                low, high = sorted((wire.a[axis], wire.b[axis]))
                rows.setdefault(round(wire.a[1 - axis] * 2), []).append((low, high, wire.a[1 - axis]))
        for row in rows.values():
            merged: list[tuple[float, float, float]] = []
            for low, high, level in sorted(row):
                if merged and low < merged[-1][1] - _TOUCH:
                    merged[-1] = (merged[-1][0], max(high, merged[-1][1]), merged[-1][2])
                else:
                    merged.append((low, high, level))
            for low, high, level in merged:
                result.append(
                    Wire((low, level), (high, level)) if axis == 0 else Wire((level, low), (level, high))
                )
    return result


class Wiring:
    """Провода и клеммы одного листа."""

    def __init__(self, wires: Iterable[Wire], circles: Sequence[Circle]) -> None:
        self.wires = _merge([w for w in wires if _distance(w.a, w.b) > 0.1])
        self.circles = list(circles)
        self._at = [(self._near(w.a, w.b), self._near(w.b, w.a)) for w in self.wires]

    def _near(self, point: Point, far: Point) -> Circle | None:
        """Клемма, к кружку которой подходит конец провода point; far — его другой конец."""
        for circle in self.circles:
            if abs(circle.x - point[0]) + abs(circle.y - point[1]) > 2 * (circle.radius + _REACH):
                continue
            gap = _distance(point, (circle.x, circle.y))
            if gap <= circle.radius + _TOUCH:
                return circle
            length = _distance(point, far)
            if gap > circle.radius + _REACH or length < _TOUCH:
                continue
            way = ((point[0] - far[0]) / length, (point[1] - far[1]) / length)
            to = (circle.x - point[0], circle.y - point[1])
            if way[0] * to[0] + way[1] * to[1] > 0 and abs(way[0] * to[1] - way[1] * to[0]) <= _TOUCH:
                return circle
        return None

    def _joints(self, index: int) -> list[tuple[Point, int]]:
        """Соединения отрезка с другими вне клемм: точка и номер соседа."""
        wire = self.wires[index]
        free = [p for p, circle in zip((wire.a, wire.b), self._at[index], strict=True) if circle is None]
        result: list[tuple[Point, int]] = []
        for other, candidate in enumerate(self.wires):
            if other == index or not _close(wire, candidate):
                continue
            result += [(p, other) for p in free if _on(p, candidate)]
            ends = zip((candidate.a, candidate.b), self._at[other], strict=True)
            result += [(p, other) for p, circle in ends if circle is None and _on(p, wire)]
        return result

    def free_ends(self) -> list[tuple[Wire, Point]]:
        """Концы проводов, которые ни с чем не соединены: ни с клеммой, ни с другим проводом."""
        result: list[tuple[Wire, Point]] = []
        for index, wire in enumerate(self.wires):
            joints = self._joints(index)
            for end, circle in zip((wire.a, wire.b), self._at[index], strict=True):
                if circle is None and not any(_distance(point, end) <= 2 * _TOUCH for point, _ in joints):
                    result.append((wire, end))
        return result

    def _through(self, wire: Wire, end: Point, circle: Circle) -> list[tuple[Point, int]]:
        """Отрезки по другую сторону клеммы: точка входа и номер отрезка."""
        far = wire.other(end)
        side = (far[0] - circle.x, far[1] - circle.y)
        result: list[tuple[Point, int]] = []
        for index, candidate in enumerate(self.wires):
            for point, reached in zip((candidate.a, candidate.b), self._at[index], strict=True):
                if reached != circle:
                    continue
                opposite = candidate.other(point)
                if side[0] * (opposite[0] - circle.x) + side[1] * (opposite[1] - circle.y) < -_TOUCH:
                    result.append((point, index))
        return result

    def trace(self, start: Wire, origin: Point, last: Callable[[Circle], bool] = lambda _: False) -> Net:
        """Путь от отрезка start; расстояния считаются от точки origin на нём. За клемму last путь не идёт."""
        net = Net()
        seen: set[int] = set()
        circles: set[Circle] = set()
        queue: list[tuple[float, int, Point]] = [(0.0, self.wires.index(start), origin)]
        while queue:
            passed, index, entry = heapq.heappop(queue)
            if index in seen:
                continue
            seen.add(index)
            wire = self.wires[index]
            net.wires.append(wire)
            joints = self._joints(index)
            for point, other in joints:
                if other not in seen:
                    heapq.heappush(queue, (passed + _distance(entry, point), other, point))
            for end, circle in zip((wire.a, wire.b), self._at[index], strict=True):
                reached = passed + _distance(entry, end)
                if circle is None:
                    if not any(_distance(point, end) <= 2 * _TOUCH for point, _ in joints):
                        net.ends.append((reached, end, wire.other(end)))
                    continue
                if circle not in circles:
                    circles.add(circle)
                    net.circles.append((reached, circle))
                if last(circle):
                    continue
                for point, other in self._through(wire, end, circle):
                    if other not in seen:
                        heapq.heappush(queue, (reached, other, point))
        net.circles.sort(key=lambda item: item[0])
        net.ends.sort(key=lambda item: item[0])
        return net
