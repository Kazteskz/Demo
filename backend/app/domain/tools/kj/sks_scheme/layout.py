"""Компоновка схемы (ТЗ, п. 6): блоки шкафов по сетке, ортогональные трассы по коридорам, подписи кабелей.

Раскладка (первая версия):
- центральный шкаф (больше всего связей) — отдельно сверху и крупнее; оптические коробки (PATCH) — крупнее;
- остальные шкафы — рядами по сетке, по помещению, затем по коду;
- связь подходит к блоку снизу (или сверху, если второй шкаф в ряду ниже) в своём «гнезде»; трасса идёт
  только по коридорам между рядами и столбцами, у каждой связи своя дорожка — линии не проходят через блоки
  и не накладываются друг на друга (пересекаться могут);
- у одиночного кабеля номер — вертикально у линии, у пучка — табличка со всеми номерами в рамке. Подпись
  ставится у шкафа с меньшим числом связей, чтобы не перегружать центральный.
"""

import math
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Literal

from app.domain.tools.kj.sks_scheme.drawing import (
    BLOCK_LAYER,
    CABLES_BUNDLE,
    CABLES_NEW,
    LABELS,
    NODES,
    NODES_UNKNOWN,
    BlockRef,
    Drawing,
    Polyline,
    Text,
)
from app.domain.tools.kj.sks_scheme.links import Bundle, Node, Scheme, natural_key

LEGEND = "* — Вновь прокладываемый кабель"

TEXT_H = 2.5  # высота подписей кабелей и текста обычного блока, мм
BIG_TEXT_H = 3.5
STEP = 4.5  # шаг дорожек и строк табличек
CHAR_W = 0.7  # средняя ширина знака Arial в долях высоты — для оценки длины подписи
BLOCK_W, BLOCK_H = 50.0, 30.0
BIG_W, BIG_H = 70.0, 40.0
MARGIN = 4.0  # поля внутри блока до первого гнезда
GAP = 2.5  # промежуток между гнёздами
LABEL_OFFSET = 2.0  # отступ подписи от блока
MIN_STUB = 8.0  # минимальная высота зоны подписей в коридоре
COL_GAP = 12.0  # минимальная ширина вертикального коридора
MAX_COLUMNS = 8

type Side = Literal["top", "bottom"]


@dataclass
class _End:
    """Конец связи у блока: шкаф, сторона, строки подписи (пусто — без подписи), координата линии."""

    node: str
    side: Side
    lines: list[str]
    x: float = 0.0
    slot_left: float = 0.0

    @property
    def width(self) -> float:
        """Ширина гнезда: табличка (строки × шаг) и сама линия."""
        return len(self.lines) * STEP + 1.0


@dataclass
class _Link:
    """Связь пары шкафов на схеме: концы a (выше или левее по порядку) и b, пучок."""

    a: _End
    b: _End
    bundle: Bundle
    tracks: list[tuple[str, int, int]] = field(default_factory=list)  # (вид коридора, индекс, дорожка)


@dataclass(frozen=True)
class _Box:
    """Положение блока: левый верхний угол, ширина, высота."""

    x: float
    y: float
    w: float
    h: float

    @property
    def bottom(self) -> float:
        return self.y - self.h


def label_length(text: str, height: float = TEXT_H) -> float:
    """Оценка длины строки текста, мм."""
    return len(text) * height * CHAR_W


def _is_big(node: Node, hub: str) -> bool:
    """Крупный блок: центральный шкаф и оптические коробки."""
    return node.key == hub or "PATCH" in node.key


def _block_name(node: Node, used: set[str]) -> str:
    """Имя блока AutoCAD из кода шкафа: только буквы, цифры и «_», уникальное в чертеже."""
    base = "SKS_" + "".join(ch if ch.isalnum() else "_" for ch in node.code)
    name, index = base, 2
    while name in used:
        name, index = f"{base}_{index}", index + 1
    used.add(name)
    return name


def _block(node: Node, w: float, h: float) -> list[Polyline | Text]:
    """Блок шкафа (базовая точка — левый верхний угол): рамка, две черты, помещение / наименование / код."""
    big = h > BLOCK_H
    text_h = BIG_TEXT_H if big else TEXT_H
    edge = h * 0.24  # высота верхней и нижней секций
    room, name = (node.match.entry.room, node.match.entry.name) if node.match else ("", "")
    return [
        Polyline(((0, 0), (w, 0), (w, -h), (0, -h)), BLOCK_LAYER, closed=True),
        Polyline(((0, -edge), (w, -edge)), BLOCK_LAYER),
        Polyline(((0, -h + edge), (w, -h + edge)), BLOCK_LAYER),
        *([Text(w / 2, -edge / 2, room, text_h, BLOCK_LAYER, width=w - 2)] if room else []),
        *([Text(w / 2, -h / 2, name, text_h, BLOCK_LAYER, width=w - 2)] if name else []),
        Text(w / 2, -h + edge / 2, node.code, text_h, BLOCK_LAYER, width=w - 2),
    ]


def _grid(scheme: Scheme, nodes: dict[str, Node], hub: str) -> dict[str, tuple[int, int | None]]:
    """(ряд, столбец) шкафов: центральный — ряд 0 без столбца, остальные рядами по помещению и коду."""
    others = sorted(
        (k for k in scheme.nodes if k != hub),
        key=lambda k: (
            nodes[k].match is None,
            nodes[k].match.entry.room if nodes[k].match else "",  # pyright: ignore[reportOptionalMemberAccess]
            natural_key(nodes[k].code),
        ),
    )
    columns = min(MAX_COLUMNS, max(3, math.ceil(math.sqrt(len(others) or 1))))
    grid: dict[str, tuple[int, int | None]] = {hub: (0, None)}
    for index, key in enumerate(others):
        grid[key] = (1 + index // columns, index % columns)
    return grid


def build(scheme: Scheme, nodes: dict[str, Node]) -> Drawing:
    """Чертёж одной схемы в мм: блоки шкафов, трассы, подписи и примечание под схемой."""
    degree: dict[str, int] = defaultdict(int)
    for bundle in scheme.bundles:
        degree[bundle.a] += 1
        degree[bundle.b] += 1
    hub = min(scheme.nodes, key=lambda k: (-degree[k], natural_key(nodes[k].code)))
    grid = _grid(scheme, nodes, hub)
    columns = 1 + max((c for _, c in grid.values() if c is not None), default=0)
    rows = 1 + max(r for r, _ in grid.values())

    def column_of(key: str) -> float:
        column = grid[key][1]
        return (columns - 1) / 2 if column is None else column

    # Связи и их концы: верхний шкаф — снизу, нижний — сверху; в одном ряду — оба снизу
    links: list[_Link] = []
    for bundle in scheme.bundles:
        a, b = bundle.a, bundle.b
        if (grid[a][0], column_of(a)) > (grid[b][0], column_of(b)):
            a, b = b, a
        same_row = grid[a][0] == grid[b][0]
        labelled = (
            b if (degree[b], natural_key(nodes[b].code)) <= (degree[a], natural_key(nodes[a].code)) else a
        )
        numbers = [c.number for c in bundle.cables]
        links.append(
            _Link(
                _End(a, "bottom", numbers if labelled == a else []),
                _End(b, "bottom" if same_row else "top", numbers if labelled == b else []),
                bundle,
            )
        )

    # Гнёзда на сторонах блоков, по порядку положения второго шкафа (меньше пересечений у блока)
    ends: dict[tuple[str, Side], list[tuple[_End, str]]] = defaultdict(list)
    for link in links:
        ends[(link.a.node, link.a.side)].append((link.a, link.b.node))
        ends[(link.b.node, link.b.side)].append((link.b, link.a.node))
    for items in ends.values():
        items.sort(key=lambda item: (column_of(item[1]), grid[item[1]][0]))

    size: dict[str, tuple[float, float]] = {}
    for key in scheme.nodes:
        big = _is_big(nodes[key], hub)
        need = max(
            (
                sum(e.width for e, _ in ends[(key, side)]) + GAP * len(ends[(key, side)])
                for side in ("top", "bottom")
            ),
            default=0.0,
        )
        size[key] = (max(BIG_W if big else BLOCK_W, need + 2 * MARGIN), BIG_H if big else BLOCK_H)

    # Горизонтальный коридор r — под рядом r: сверху подписи нижних гнёзд ряда r, затем дорожки,
    # снизу подписи верхних гнёзд ряда r + 1. Вертикальный коридор c — справа от столбца c.
    def stub(items: list[_End]) -> float:
        longest = max((label_length(line) for e in items for line in e.lines), default=0.0)
        return max(MIN_STUB, longest + 2 * LABEL_OFFSET + 2) if longest else MIN_STUB

    bottom_ends: dict[int, list[_End]] = defaultdict(list)
    top_ends: dict[int, list[_End]] = defaultdict(list)
    for (key, side), items in ends.items():
        (bottom_ends if side == "bottom" else top_ends)[grid[key][0]].extend(e for e, _ in items)

    h_tracks: dict[int, int] = defaultdict(int)
    v_tracks: dict[int, int] = defaultdict(int)
    for link in links:
        ra, rb = grid[link.a.node][0], grid[link.b.node][0]
        link.tracks.append(("h", ra, h_tracks[ra]))
        h_tracks[ra] += 1
        if rb > ra + 1:
            ca, cb = grid[link.a.node][1], grid[link.b.node][1] or 0  # нижний шкаф всегда в сетке
            column = cb if ca is None else min(ca, cb)
            link.tracks.append(("v", column, v_tracks[column]))
            v_tracks[column] += 1
            link.tracks.append(("h", rb - 1, h_tracks[rb - 1]))
            h_tracks[rb - 1] += 1

    top_stub = {r: stub(bottom_ends[r]) for r in range(rows)}
    bottom_stub = {r: stub(top_ends[r + 1]) for r in range(rows)}
    channel_h = {r: top_stub[r] + (h_tracks[r] + 1) * STEP + bottom_stub[r] for r in range(rows)}

    # Координаты столбцов и рядов
    col_w = [
        max((size[k][0] for k, (_, c) in grid.items() if c == i), default=BLOCK_W) for i in range(columns)
    ]
    v_gap = [max(COL_GAP, (v_tracks[i] + 1) * STEP + 2 * GAP) for i in range(columns)]
    col_x: list[float] = []
    x = 0.0
    for i in range(columns):
        col_x.append(x)
        x += col_w[i] + v_gap[i]
    grid_w = x - v_gap[-1]
    hub_w = size[hub][0]
    shift = max(0.0, (hub_w - grid_w) / 2)
    col_x = [cx + shift for cx in col_x]
    row_top: list[float] = []
    y = 0.0
    for r in range(rows):
        row_top.append(y)
        row_h = max(size[k][1] for k, (rr, _) in grid.items() if rr == r)
        y -= row_h + channel_h[r]

    boxes: dict[str, _Box] = {}
    for key, (r, c) in grid.items():
        w, h = size[key]
        left = (max(grid_w, hub_w) - w) / 2 if c is None else col_x[c] + (col_w[c] - w) / 2
        boxes[key] = _Box(left, row_top[r], w, h)

    def row_bottom(r: int) -> float:
        return min(boxes[k].bottom for k, (rr, _) in grid.items() if rr == r)

    # Гнёзда: подряд, по центру стороны блока
    for (key, _side), items in ends.items():
        box = boxes[key]
        total = sum(e.width for e, _ in items) + GAP * (len(items) - 1)
        cursor = box.x + (box.w - total) / 2
        for end, _ in items:
            end.slot_left = cursor
            end.x = cursor + len(end.lines) * STEP + 0.5
            cursor += end.width + GAP

    # Отводы к блокам в одном коридоре (снизу ряда r и сверху ряда r + 1) и вертикальные коридоры не должны
    # совпасть по x, иначе линии лягут друг на друга: совпавший отвод сдвигается на 1 мм (в пределах гнезда)
    def track_x(c: int, track: int) -> float:
        return col_x[c] + col_w[c] + GAP + (track + 1) * STEP

    v_xs = [track_x(c, t) for c in range(columns) for t in range(v_tracks[c])]
    for r in range(rows):
        taken = list(v_xs)
        for end in [*bottom_ends[r], *top_ends[r + 1]]:
            while any(abs(end.x - x) < 0.75 for x in taken):
                end.x += 1.0
            taken.append(end.x)

    def track_y(r: int, track: int) -> float:
        return row_bottom(r) - top_stub[r] - (track + 1) * STEP

    drawing = Drawing()
    used: set[str] = set()
    for key in scheme.nodes:
        node, box = nodes[key], boxes[key]
        name = _block_name(node, used)
        drawing.blocks[name] = list(_block(node, box.w, box.h))
        drawing.entities.append(BlockRef(name, box.x, box.y, (NODES if node.match else NODES_UNKNOWN).name))

    for link in links:
        a, b = boxes[link.a.node], boxes[link.b.node]
        end_y = b.bottom if link.b.side == "bottom" else b.y
        _, row1, track1 = link.tracks[0]
        y1 = track_y(row1, track1)
        if len(link.tracks) == 1:  # соседние ряды или один ряд: по коридору под верхним шкафом
            points = [(link.a.x, a.bottom), (link.a.x, y1), (link.b.x, y1), (link.b.x, end_y)]
        else:  # через вертикальный коридор к коридору над нижним шкафом
            (_, column, v_track), (_, row2, track2) = link.tracks[1], link.tracks[2]
            xv, y2 = track_x(column, v_track), track_y(row2, track2)
            points = [
                (link.a.x, a.bottom),
                (link.a.x, y1),
                (xv, y1),
                (xv, y2),
                (link.b.x, y2),
                (link.b.x, end_y),
            ]
        layer = CABLES_BUNDLE if len(link.bundle.cables) > 1 else CABLES_NEW
        drawing.entities.append(Polyline(_simplify(points), layer.name))
        for end, box in ((link.a, a), (link.b, b)):
            if end.lines:
                drawing.entities += _label(end, box)

    lowest = min(row_bottom(r) - channel_h[r] for r in range(rows))
    drawing.entities.append(Text(0, lowest - 5, LEGEND, BIG_TEXT_H, LABELS.name, attach="top_left"))
    return drawing


def _simplify(points: list[tuple[float, float]]) -> tuple[tuple[float, float], ...]:
    """Без повторных точек и лишних вершин на прямых участках."""
    result: list[tuple[float, float]] = []
    for point in points:
        if result and math.isclose(point[0], result[-1][0]) and math.isclose(point[1], result[-1][1]):
            continue
        if len(result) >= 2:
            (x1, y1), (x2, y2) = result[-2], result[-1]
            if (math.isclose(x1, x2) and math.isclose(x2, point[0])) or (
                math.isclose(y1, y2) and math.isclose(y2, point[1])
            ):
                result[-1] = point
                continue
        result.append(point)
    return tuple(result)


def _label(end: _End, box: _Box) -> list[Polyline | Text]:
    """Подпись у гнезда: номер кабеля вертикально; у пучка — номера столбцом в рамке (табличка)."""
    text = "\n".join(end.lines)
    length = max(label_length(line) for line in end.lines)
    width = len(end.lines) * STEP
    if end.side == "bottom":
        anchor_y = box.bottom - LABEL_OFFSET
        label = Text(end.slot_left, anchor_y, text, TEXT_H, LABELS.name, attach="top_right", rotation=90)
        y1, y2 = anchor_y - length - 1, anchor_y + 1
    else:
        anchor_y = box.y + LABEL_OFFSET
        label = Text(end.slot_left, anchor_y, text, TEXT_H, LABELS.name, attach="top_left", rotation=90)
        y1, y2 = anchor_y - 1, anchor_y + length + 1
    if len(end.lines) == 1:
        return [label]
    x1, x2 = end.slot_left - 0.5, end.slot_left + width
    return [label, Polyline(((x1, y1), (x2, y1), (x2, y2), (x1, y2)), LABELS.name, closed=True)]
