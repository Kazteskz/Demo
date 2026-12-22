"""Кольца датчиков 7KG6000: какие датчики листа соединены одной линией RS485 и в каком порядке.

Кольцо — провода схемы, а не лист: на листе бывает два кольца, а одно кольцо — продолжаться на следующем.
Линия начинается стрелкой с другого листа («13.3 / A») или конвертером и заканчивается
резистором (-R1, 220 Om).
"""

import heapq
import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

from app.domain.tools.survey.survey_book.page import Page, Segment, Word, joined, text_lines

_TOUCH = 1.5  # концы проводов совпадают с такой точностью, пт
_TERMINAL_GAP = 10.0  # разрыв вертикального провода на клемме (кружок -X700:1), пт
_BOX_WIDTH = (25.0, 200.0)  # ширина рамки датчика, пт
_BOX_HEIGHT = 130.0  # от марки датчика до верха и низа его рамки не дальше, пт
_BOX_EDGE = 4.0  # провод доходит до рамки или чуть заходит в неё, пт
_LABEL_REACH = 45.0  # подпись стрелки и резистора стоит у своего провода не дальше, пт
_SOURCE_RE = re.compile(r"(?:\+[A-Z]+\d*/)?(\d+\.\d)\s*/\s*[ABАВ]\b")  # «13.3 / A»: откуда приходит линия
_RESISTOR_RE = re.compile(r"-R\d+|[OО][mм]", re.IGNORECASE)

type _Node = tuple[int, float, float]  # отрезок и точка на нём


@dataclass
class Bus:
    """Кольцо на одном листе: датчики по порядку от начала линии.

    source — откуда пришла линия («13.3»), пусто — начинается на этом листе; ended — есть резистор;
    ordered — порядок получен по проводам, иначе датчики идут сверху вниз и слева направо.
    """

    sensors: list[Word]
    source: str = ""
    ended: bool = False
    ordered: bool = True


def _on(x: float, y: float, segment: Segment) -> bool:
    """Точка лежит на отрезке; у наклонного (отвод провода) — только на его концах."""
    if not (
        segment.x0 - _TOUCH <= x <= segment.x1 + _TOUCH
        and segment.top - _TOUCH <= y <= segment.bottom + _TOUCH
    ):
        return False
    if segment.x1 - segment.x0 < 1 or segment.bottom - segment.top < 1:
        return True
    return min(abs(x - segment.x0), abs(x - segment.x1)) < _TOUCH and (
        min(abs(y - segment.top), abs(y - segment.bottom)) < _TOUCH
    )


def _ends(segment: Segment) -> list[tuple[float, float]]:
    """Концы отрезка; у наклонного — все углы: направление наклона в данных не хранится."""
    return sorted({(x, y) for x in (segment.x0, segment.x1) for y in (segment.top, segment.bottom)})


def _box(wires: Sequence[Segment], word: Word) -> tuple[float, float, float, float]:
    """Рамка датчика вокруг его марки (x0, верх, x1, низ); не найдена — сама марка с запасом."""
    edges = [
        s
        for s in wires
        if s.bottom - s.top < 1
        and _BOX_WIDTH[0] < s.x1 - s.x0 < _BOX_WIDTH[1]
        and s.x0 < word.cx < s.x1
        and abs(s.top - word.cy) < _BOX_HEIGHT
    ]
    # Верх и низ рамки — одинаковой ширины: разъём D-SUB внутри рамки уже, его края не в счёт
    pairs = [
        (above, below)
        for above in edges
        for below in edges
        if above.top < word.cy < below.top
        and abs(above.x0 - below.x0) < _TOUCH
        and abs(above.x1 - below.x1) < _TOUCH
    ]
    if not pairs:
        return word.x0, word.top, word.x1, word.bottom
    above, below = min(pairs, key=lambda pair: pair[1].top - pair[0].top)
    return above.x0, above.top, above.x1, below.top


def _graph(wires: Sequence[Segment]) -> dict[_Node, list[tuple[_Node, float]]]:
    """Провода как граф: точки на отрезках, соседние соединены длиной провода, касания — нулём."""
    points: dict[int, set[tuple[float, float]]] = {i: set(_ends(s)) for i, s in enumerate(wires)}
    graph: dict[_Node, list[tuple[_Node, float]]] = defaultdict(list)

    def link(a: _Node, b: _Node, length: float) -> None:
        graph[a].append((b, length))
        graph[b].append((a, length))

    for i, a in enumerate(wires):
        vertical = a.x1 - a.x0 < 1
        for x, y in _ends(a):
            for j, b in enumerate(wires):
                if i == j:
                    continue
                if _on(x, y, b):
                    points[j].add((x, y))
                    link((i, x, y), (j, x, y), 0.0)
                elif (
                    vertical
                    and b.x1 - b.x0 < 1
                    and abs(a.x0 - b.x0) < _TOUCH
                    and y == a.bottom
                    and 0 < b.top - y <= _TERMINAL_GAP
                ):
                    link((i, x, y), (j, b.x0, b.top), b.top - y)
    for i, found in points.items():
        ordered = sorted(found)
        for p, q in pairwise(ordered):
            link((i, *p), (i, *q), abs(p[0] - q[0]) + abs(p[1] - q[1]))
    return graph


def _distances(graph: dict[_Node, list[tuple[_Node, float]]], start: Sequence[_Node]) -> dict[_Node, float]:
    """Длина провода от ближайшей из точек start до каждой достижимой точки."""
    result: dict[_Node, float] = {}
    queue = [(0.0, node) for node in start]
    heapq.heapify(queue)
    while queue:
        length, node = heapq.heappop(queue)
        if node in result:
            continue
        result[node] = length
        for other, step in graph[node]:
            if other not in result:
                heapq.heappush(queue, (length + step, other))
    return result


def _near(nodes: Sequence[_Node], word: Word) -> list[_Node]:
    """Точки проводов рядом с подписью (от края подписи не дальше _LABEL_REACH) — ближайшие."""

    def gap(node: _Node) -> float:
        dx = max(word.x0 - node[1], node[1] - word.x1, 0.0)
        dy = max(word.top - node[2], node[2] - word.bottom, 0.0)
        return dx + dy

    closest = min(map(gap, nodes), default=_LABEL_REACH + 1)
    return [n for n in nodes if gap(n) <= closest + _TOUCH] if closest <= _LABEL_REACH else []


def page_buses(page: Page, sensors: Sequence[Word]) -> list[Bus]:
    """Кольца листа (сверху вниз по первому датчику); sensors — слова с маркой датчика."""
    wires = [s for s in page.segments if not s.dash_dot and (s.x1 - s.x0) + (s.bottom - s.top) > 0.5]
    graph = _graph(wires)
    taps: list[list[_Node]] = []
    for word in sensors:
        x0, top, x1, bottom = _box(wires, word)
        taps.append(
            [n for n in graph if x0 - 1 <= n[1] <= x1 + 1 and top - _BOX_EDGE <= n[2] <= bottom + _BOX_EDGE]
        )
    # Точки одного датчика соединены между собой: провода A, B и экран — одна линия
    joined_graph = defaultdict(list, {k: list(v) for k, v in graph.items()})
    for nodes in taps:
        for a, b in pairwise(nodes):
            joined_graph[a].append((b, 0.0))
            joined_graph[b].append((a, 0.0))
    left = set(range(len(sensors)))
    groups: list[tuple[list[int], set[_Node]]] = []
    while left:
        first = min(left)
        reach = set(_distances(joined_graph, taps[first]))
        members = [i for i in sorted(left) if i == first or any(n in reach for n in taps[i])]
        groups.append((members, reach))
        left -= set(members)
    # Только провода колец: стрелка и сам резистор — отдельные линии, они ближе к подписи
    all_nodes = [n for _, reach in groups for n in reach if n in graph]
    sources: dict[_Node, str] = {}
    for line in text_lines(page.words):
        for start in range(len(line)):
            match = _SOURCE_RE.match(joined(line[start : start + 3]))
            if match:
                sources |= {n: match.group(1) for n in _near(all_nodes, line[start])}
    ends = [n for w in page.words if _RESISTOR_RE.fullmatch(w.text) for n in _near(all_nodes, w)]
    buses: list[Bus] = []
    for members, reach in groups:
        source = [n for n in sources if n in reach]
        end = [n for n in ends if n in reach]
        distances = _distances(graph, end or source)
        lengths = {i: min((distances[n] for n in taps[i] if n in distances), default=None) for i in members}
        known = bool(distances) and all(v is not None for v in lengths.values())
        if known:
            order = sorted(members, key=lambda i: lengths[i] or 0.0, reverse=bool(end))
        else:
            order = sorted(members, key=lambda i: (round(sensors[i].top / 30), sensors[i].x0))
        buses.append(
            Bus(
                [sensors[i] for i in order],
                source=sources[source[0]] if source else "",
                ended=bool(end),
                ordered=known or len(members) == 1,
            )
        )
    return sorted(buses, key=lambda b: min((w.top, w.x0) for w in b.sensors))
