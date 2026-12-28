"""Компоновка схемы (ТЗ, п. 6): лучевая раскладка шкафов от центрального, трассы, подписи кабелей.

Раскладка:
- схема целиком помещается в FRAME_W × FRAME_H; каждая группа раскладывается в нескольких вариантах (OPTIONS),
  группы расставляются на листе (pack), берётся сочетание с наименьшим уменьшением;
- у каждой связной группы шкафов свой центр — шкаф с наибольшим числом связей; от него строится дерево
  обходом в ширину: каждый шкаф подключается к ближайшему (по числу связей до центра) и стоит под ним;
  кольцо так превращается в две ветки, замыкающая связь — короткая линия между соседними нижними блоками;
- центральный шкаф растягивается над шкафами первого ряда — лучи к ним идут прямо вниз (как в эталонной СКС);
  в зависимости от варианта одиночные шкафы встают по бокам от него, а часть веток — сверху;
- соседи в ряду упорядочены так, чтобы связанные между собой ветки стояли рядом (меньше пересечений);
- каждый кабель — своя тонкая линия (CABLES_NEW; существующий — пунктир
  CABLES_EXIST), кабели одной пары шкафов идут параллельно с шагом PITCH;
- связь соседних рядов идёт по коридору между ними, у каждой линии своя дорожка (порядок дорожек выбирается
  так, чтобы линии не пересекались, где это возможно); соседи в ряду — горизонталью между блоками; дальние
  связи — по обходному коридору сбоку от схемы;
- номер кабеля — у линии, рядом со шкафом с меньшим числом связей: горизонтально, если помещается между
  линиями, иначе вертикально; у горизонтали — над линией.
"""

import math
from collections import defaultdict, deque
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Literal

from app.domain.kj.text import add_brackets, upper_patch
from app.domain.tools.kj.sks_scheme.drawing import (
    CABLES_EXIST,
    CABLES_NEW,
    FRAME,
    LABELS,
    NODES,
    NODES_UNKNOWN,
    Drawing,
    Entity,
    Polyline,
    Text,
    bounds,
    moved,
)
from app.domain.tools.kj.sks_scheme.links import (
    Bundle,
    Cable,
    Node,
    Scheme,
    is_existing,
    natural_key,
)
from app.domain.tools.kj.sks_scheme.pack import Variant, fit
from app.domain.tools.kj.sks_scheme.text_fit import lines_height, min_width, text_width, wrap

LEGEND = "* — Вновь прокладываемый кабель"
LEGEND_EXIST = "Пунктир — существующий кабель"

TEXT_H = 2.5  # высота подписей кабелей и текста обычного блока, мм
BIG_TEXT_H = 3.5
PITCH = 6.5  # шаг параллельных линий и дорожек коридора: подпись посередине, до линий по 2 мм
MARGIN = 5.0  # от угла блока до первой линии
LABEL_OFFSET = 2.0  # от блока до подписи
LABEL_SHIFT = PITCH / 2  # от линии до середины подписи: ровно между параллельными линиями
GAP = 6.0  # наименьший промежуток между блоками в ряду
MIN_CHANNEL = 10.0  # наименьшая высота коридора между рядами
CORRIDOR_GAP = 8.0  # от схемы до первого обходного коридора
LEGEND_GAP = 6.0  # от схемы до примечания
COMPONENT_GAP = 12.0  # между несвязанными группами шкафов
MAX_SIDE = 3  # шкафов в столбце сбоку
FRAME_W, FRAME_H = 395.0, 272.0  # место под схему на листе А3 в EPLAN (решение пользователя), мм
FRAME_MARGIN = 10.0  # отступ схемы от краёв этого места, не меньше, мм
CORNER = 1.0  # длина метки угла, мм
MIN_TEXT = 1.8  # мельче на бумаге читать трудно — предупреждение, мм
EPS = 0.01


@dataclass(frozen=True)
class _Option:
    """Вариант раскладки группы: ширина блока, шкафов по бокам центра, часть веток — вверх от центра."""

    block_w: float
    sides: int
    split: bool


OPTIONS = [
    _Option(block_w, sides, split)
    for block_w in (50.0, 44.0, 38.0, 32.0)
    for sides in range(2 * MAX_SIDE + 1)
    for split in (False, True)
]

type Side = Literal["top", "bottom", "left", "right"]
type Edge = Literal["top", "bottom"]  # сторона коридора, с которой линия входит в него


@dataclass
class _End:
    """Конец кабеля у блока: шкаф, сторона, желаемая координата вдоль стороны, координата второго конца
    (для порядка гнёзд), номер в пучке и итоговая координата."""

    node: str
    side: Side
    want: float = 0.0
    target: float = 0.0
    rank: int = 0
    pos: float = 0.0


@dataclass
class _Pin:
    """Вход линии в коридор: конец у блока или точка обходного коридора (x задан)."""

    edge: Edge
    end: _End | None = None
    x: float = 0.0

    @property
    def at(self) -> float:
        return self.end.pos if self.end else self.x


@dataclass(eq=False)
class _Net:
    """Участок одного кабеля в коридоре между рядами: два входа и номер дорожки (−1 — прямая без дорожки)."""

    channel: int
    pins: tuple[_Pin, _Pin]
    track: int = -1

    @property
    def lo(self) -> float:
        return min(p.at for p in self.pins)

    @property
    def hi(self) -> float:
        return max(p.at for p in self.pins)

    @property
    def straight(self) -> bool:
        a, b = self.pins
        return a.edge != b.edge and abs(a.at - b.at) < EPS


@dataclass
class _Route:
    """Трасса кабеля: вид, концы, участки в коридорах, обходной коридор и конец, у которого подпись."""

    cable: Cable
    kind: Literal["channel", "loop", "bypass", "side"]
    a: _End
    b: _End
    nets: list[_Net] = field(default_factory=list)
    bypass: int = 0  # номер обходного коридора (со знаком стороны: −1, −2 … слева; 1, 2 … справа)
    label: _End | None = None
    flat: int = 0  # подпись у вертикальной линии: 1 — горизонтально справа, −1 — слева, 0 — вдоль линии


@dataclass(frozen=True)
class _Box:
    """Положение блока: левый верхний угол, ширина, высота."""

    x: float
    y: float
    w: float
    h: float

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def bottom(self) -> float:
        return self.y - self.h

    @property
    def cx(self) -> float:
        return self.x + self.w / 2


def _label_text(cable: Cable) -> str:
    """Подпись кабеля на схеме: номер в скобках, как в исходном КЖ (решение пользователя)."""
    return add_brackets(cable.number)


def _is_big(node: Node, hub: str) -> bool:
    """Крупный блок: центральный шкаф и оптические коробки."""
    return node.key == hub or "PATCH" in node.key


@dataclass(frozen=True)
class _Content:
    """Надписи блока шкафа: помещение, наименование, код — и сколько места им нужно."""

    texts: tuple[str, str, str]
    height: float  # высота букв

    @property
    def min_width(self) -> float:
        return max(min_width(text, self.height) for text in self.texts)

    def sections(self, w: float) -> tuple[list[list[str]], list[float]]:
        """Строки трёх секций при ширине блока w и наименьшие высоты секций (пустая — как под одну строку)."""
        lines = [wrap(text, self.height, w) for text in self.texts]
        return lines, [lines_height(max(1, len(section)), self.height) for section in lines]


def _content(node: Node, big: bool) -> _Content:
    """Надписи шкафа; нет в справочнике — только код, у ячеек =K и =L — ещё помещение."""
    name = upper_patch(node.match.entry.name) if node.match else ""
    return _Content((node.room, name, node.code), BIG_TEXT_H if big else TEXT_H)


def _cabinet(content: _Content, box: _Box, layer: str) -> list[Entity]:
    """Шкаф обычными линиями и текстами: рамка, две черты, помещение / наименование / код."""
    left, right = box.x, box.right
    lines, (top, _, bottom) = content.sections(box.w)
    ys = [box.y, box.y - top, box.bottom + bottom, box.bottom]
    return [
        Polyline(((left, ys[0]), (right, ys[0]), (right, ys[3]), (left, ys[3])), layer, closed=True),
        *(Polyline(((left, y), (right, y)), layer) for y in ys[1:3]),
        *(
            Text((left + right) / 2, (y1 + y2) / 2, "\n".join(section), content.height, layer)
            for section, y1, y2 in zip(lines, ys, ys[1:], strict=False)
            if section
        ),
    ]


def _components(scheme: Scheme) -> list[list[str]]:
    """Связные группы шкафов схемы; крупные первыми."""
    adjacent: dict[str, set[str]] = defaultdict(set)
    for bundle in scheme.bundles:
        adjacent[bundle.a].add(bundle.b)
        adjacent[bundle.b].add(bundle.a)
    seen: set[str] = set()
    result: list[list[str]] = []
    for start in scheme.nodes:
        if start in seen:
            continue
        group, queue = [], deque([start])
        seen.add(start)
        while queue:
            key = queue.popleft()
            group.append(key)
            for other in sorted(adjacent[key] - seen):
                seen.add(other)
                queue.append(other)
        result.append(group)
    return sorted(result, key=len, reverse=True)


def _farthest(start: str, adjacent: Mapping[str, Collection[str]]) -> int:
    """Число связей от шкафа до самого дальнего в его группе."""
    distance = {start: 0}
    queue = deque([start])
    while queue:
        key = queue.popleft()
        for other in adjacent[key]:
            if other not in distance:
                distance[other] = distance[key] + 1
                queue.append(other)
    return max(distance.values())


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _spread(ends: list[_End], lo: float, hi: float) -> None:
    """Гнёзда на стороне блока: по желаемым координатам, не ближе PITCH друг к другу, в пределах [lo, hi]."""
    ends.sort(key=lambda e: (e.want, e.target, e.rank))
    previous = -math.inf
    for end in ends:
        end.pos = max(_clamp(end.want, lo, hi), previous + PITCH)
        previous = end.pos
    following = math.inf
    for end in reversed(ends):
        end.pos = min(end.pos, following - PITCH, hi)
        following = end.pos


def route_channel(nets: Sequence[_Net]) -> int:
    """Дорожки коридора (0 — верхняя); возвращает их число.

    Линия, входящая сверху в точке внутри пролёта другой, должна идти выше неё, входящая снизу — ниже: тогда
    они не пересекаются. Пролёты на одной дорожке не перекрываются. Противоречия (цикл) —
    неизбежное пересечение: правило отбрасывается.
    """
    active = [n for n in nets if not n.straight]
    above: dict[_Net, set[_Net]] = {n: set() for n in active}  # кто должен идти выше
    for net in nets:
        if net.straight:
            continue
        for pin in net.pins:
            for other in active:
                if other is net or not other.lo - EPS <= pin.at <= other.hi + EPS:
                    continue
                if pin.edge == "top":
                    above[other].add(net)
                else:
                    above[net].add(other)
    tracks: list[list[_Net]] = []
    remaining = set(active)
    while remaining:
        ready = [n for n in remaining if not above[n] & remaining]
        if not ready:
            ready = [min(remaining, key=lambda n: (len(above[n] & remaining), n.lo, n.hi))]
        for net in sorted(ready, key=lambda n: (n.lo, n.hi)):
            track = max((p.track + 1 for p in above[net] if p.track >= 0), default=0)
            while track < len(tracks) and any(
                net.lo <= o.hi + PITCH / 2 and o.lo <= net.hi + PITCH / 2 for o in tracks[track]
            ):
                track += 1
            if track == len(tracks):
                tracks.append([])
            tracks[track].append(net)
            net.track = track
            remaining.discard(net)
    return len(tracks)


class _Component:
    """Раскладка одной связной группы шкафов в собственных координатах (центральный шкаф — у x = 0, y = 0)."""

    def __init__(
        self, keys: list[str], bundles: list[Bundle], nodes: dict[str, Node], option: _Option
    ) -> None:
        self.nodes = nodes
        self.option = option
        self.bundles = bundles
        self.adjacent: dict[str, dict[str, Bundle]] = defaultdict(dict)
        for bundle in bundles:
            self.adjacent[bundle.a][bundle.b] = bundle
            self.adjacent[bundle.b][bundle.a] = bundle
        cables = {k: sum(len(b.cables) for b in self.adjacent[k].values()) for k in keys}
        # При равенстве — ближе к середине: длинная цепочка делится на две ветки поровну
        self.root = min(
            keys,
            key=lambda k: (
                -len(self.adjacent[k]),
                -cables[k],
                _farthest(k, self.adjacent),
                natural_key(nodes[k].code),
            ),
        )
        self.kids: dict[str, list[str]] = defaultdict(list)
        self.left: list[str] = []
        self.right: list[str] = []
        self.layer: dict[str, int] = {}
        self.rows: dict[int, list[str]] = defaultdict(list)
        self.size: dict[str, tuple[float, float]] = {}
        self.box: dict[str, _Box] = {}
        self.routes: list[_Route] = []
        self.ends: dict[tuple[str, Side], list[_End]] = defaultdict(list)
        self._tree()
        self._classify()
        self._sizes()
        self._place_x()
        self._pins()
        self._place_y()

    def _sort_key(self, key: str) -> tuple[object, ...]:
        node = self.nodes[key]
        return (node.match is None, node.room, natural_key(node.code))

    # --- дерево и порядок -------------------------------------------------------------------------------

    def _tree(self) -> None:
        """Дерево обходом в ширину от центра, порядок веток, боковые столбцы и верхние ряды."""
        parent: dict[str, str | None] = {self.root: None}
        children: dict[str, list[str]] = defaultdict(list)
        queue = deque([self.root])
        while queue:
            key = queue.popleft()
            for other in sorted(self.adjacent[key], key=self._sort_key):
                if other not in parent:
                    parent[other] = key
                    children[key].append(other)
                    queue.append(other)
        self.extra = [b for b in self.bundles if parent.get(b.a) != b.b and parent.get(b.b) != b.a]
        self.sub: dict[str, set[str]] = {}

        def collect(key: str) -> set[str]:
            members = {key}
            for child in children[key]:
                members |= collect(child)
            self.sub[key] = members
            return members

        collect(self.root)
        for key, items in children.items():
            if key != self.root:
                self.kids[key] = [k for unit in self._units(items) for k in unit]

        units = self._units(children[self.root])
        touched = {k for b in self.extra for k in (b.a, b.b)}
        count = len(children[self.root])
        leaves = [u for u in units if len(u) == 1 and not children[u[0]] and u[0] not in touched]
        sides = min(len(leaves), self.option.sides, count - 1)
        chosen = [u[0] for u in leaves[len(leaves) - sides :]] if sides else []
        self.left, self.right = chosen[: (sides + 1) // 2], chosen[(sides + 1) // 2 :]
        units = [u for u in units if u[0] not in chosen]

        weights = [sum(max(1, self._leaf_count(k, children)) for k in u) for u in units]
        split = len(units)
        if self.option.split and len(units) > 1:
            total, best = sum(weights), math.inf
            for index in range(1, len(units)):
                below = sum(weights[:index])
                if below >= total - below and below - (total - below) < best:
                    best, split = below - (total - below), index
        self.below = [k for u in units[:split] for k in u]
        self.above = [k for u in units[split:] for k in u]

        self.layer[self.root] = 0
        for key in self.left + self.right:
            self.layer[key] = 0

        def assign(key: str, layer: int, step: int) -> None:
            self.layer[key] = layer
            self.rows[layer].append(key)
            for child in self.kids[key]:
                assign(child, layer + step, step)

        self.rows[0].append(self.root)
        for key in self.below:
            assign(key, 1, 1)
        for key in self.above:
            assign(key, -1, -1)

    def _leaf_count(self, key: str, children: dict[str, list[str]]) -> int:
        """Ширина ветки в листьях — для деления первого ряда на нижний и верхний."""
        return sum(self._leaf_count(c, children) for c in children[key]) or 1

    def _units(self, items: list[str]) -> list[list[str]]:
        """Дочерние ветки, сгруппированные по связям между ними: связанные ветки — подряд, цепочкой."""
        weight: dict[tuple[str, str], int] = defaultdict(int)
        for bundle in self.extra:
            owner_a = next((k for k in items if bundle.a in self.sub[k]), None)
            owner_b = next((k for k in items if bundle.b in self.sub[k]), None)
            if owner_a and owner_b and owner_a != owner_b:
                weight[(owner_a, owner_b)] += 1
                weight[(owner_b, owner_a)] += 1
        linked: dict[str, set[str]] = defaultdict(set)
        for a, b in weight:
            linked[a].add(b)
        seen: set[str] = set()
        units: list[list[str]] = []
        for start in sorted(items, key=self._sort_key):
            if start in seen:
                continue
            group, stack = set(), [start]
            while stack:
                key = stack.pop()
                if key not in group:
                    group.add(key)
                    stack.extend(linked[key] - group)
            seen |= group
            # Цепочка: от ветки с наименьшим числом соседей к самой связанной с последней
            first = min(group, key=lambda k: (len(linked[k]), self._sort_key(k)))
            chain = [first]
            while len(chain) < len(group):
                rest = group - set(chain)
                near = [k for k in rest if (chain[-1], k) in weight]
                pool = near or list(rest)
                chain.append(
                    min(pool, key=lambda k: (-weight[(chain[-1], k)], len(linked[k]), self._sort_key(k)))
                )
            units.append(chain)
        return units

    # --- связи ------------------------------------------------------------------------------------------

    def _end(self, node: str, side: Side, rank: int) -> _End:
        end = _End(node, side, rank=rank)
        self.ends[(node, side)].append(end)
        return end

    def _classify(self) -> None:
        """Вид трассы каждого кабеля: соседние ряды, соседи в ряду, петля по коридору, обход сбоку."""
        index = {k: i for row in self.rows.values() for i, k in enumerate(row)}
        bypasses = {"left": 0, "right": 0}
        for bundle in self.bundles:
            a, b = bundle.a, bundle.b
            la, lb = self.layer[a], self.layer[b]
            if la > lb or (la == lb and index.get(a, 0) > index.get(b, 0)):
                a, b, la, lb = b, a, lb, la
            for rank, cable in enumerate(bundle.cables):
                if b in self.left or a in self.left:
                    leaf = a if a in self.left else b
                    route = _Route(
                        cable, "side", self._end(leaf, "right", rank), self._end(self.root, "left", rank)
                    )
                elif b in self.right or a in self.right:
                    leaf = a if a in self.right else b
                    route = _Route(
                        cable, "side", self._end(self.root, "right", rank), self._end(leaf, "left", rank)
                    )
                elif la == lb and abs(index[a] - index[b]) == 1:
                    route = _Route(cable, "side", self._end(a, "right", rank), self._end(b, "left", rank))
                elif la == lb:
                    edge: Edge = "top" if la >= 0 else "bottom"
                    side: Side = "bottom" if edge == "top" else "top"
                    route = _Route(cable, "loop", self._end(a, side, rank), self._end(b, side, rank))
                    channel = la if la >= 0 else la - 1
                    route.nets.append(_Net(channel, (_Pin(edge, route.a), _Pin(edge, route.b))))
                elif lb - la == 1:
                    route = _Route(cable, "channel", self._end(a, "bottom", rank), self._end(b, "top", rank))
                    route.nets.append(_Net(la, (_Pin("top", route.a), _Pin("bottom", route.b))))
                else:
                    route = _Route(cable, "bypass", self._end(a, "bottom", rank), self._end(b, "top", rank))
                    route.nets.append(_Net(la, (_Pin("top", route.a), _Pin("bottom"))))
                    route.nets.append(_Net(lb - 1, (_Pin("top"), _Pin("bottom", route.b))))
                    rows_a, rows_b = self.rows[la], self.rows[lb]
                    share = (index[a] + 0.5) / len(rows_a) + (index[b] + 0.5) / len(rows_b)
                    if share > 1:
                        bypasses["right"] += 1
                        route.bypass = bypasses["right"]
                    else:
                        bypasses["left"] += 1
                        route.bypass = -bypasses["left"]
                self.routes.append(route)
        degree = {k: len(v) for k, v in self.adjacent.items()}
        for route in self.routes:
            if route.kind != "side":
                # Подпись — у шкафа с меньшим числом связей; при равенстве — у нижнего
                route.label = min((route.b, route.a), key=lambda e: degree[e.node])

    # --- размеры и положения ----------------------------------------------------------------------------

    def _sizes(self) -> None:
        """Размеры блоков: под надписи и число гнёзд на сторонах; центр — под боковые столбцы."""
        for key in self.layer:
            big = _is_big(self.nodes[key], self.root)
            across = max(len(self.ends[(key, "top")]), len(self.ends[(key, "bottom")]))
            along = max(len(self.ends[(key, "left")]), len(self.ends[(key, "right")]))
            content = _content(self.nodes[key], big)
            w = max(self.option.block_w, (across - 1) * PITCH + 2 * MARGIN, content.min_width)
            _, needs = content.sections(w)
            self.size[key] = (w, max((along - 1) * PITCH + 2 * MARGIN, sum(needs)))
        stacks = [self._stack_height(s) for s in (self.left, self.right)]
        w, h = self.size[self.root]
        self.size[self.root] = (w, max(h, *stacks))
        # Соседи в ряду, связанные горизонталью, — по высоте меньшего из пары
        for route in self.routes:
            if route.kind == "side" and route.a.node not in self.left and route.b.node not in self.right:
                need = (len(self.ends[(route.a.node, "right")]) - 1) * PITCH + 2 * MARGIN
                for key in (route.a.node, route.b.node):
                    w, h = self.size[key]
                    self.size[key] = (w, max(h, need))
        # Блоки одного ряда — одной высоты
        for row in self.rows.values():
            height = max((self.size[k][1] for k in row), default=0.0)
            for key in row:
                self.size[key] = (self.size[key][0], height)

    def _stack_height(self, keys: list[str]) -> float:
        return sum(self.size[k][1] for k in keys) + GAP * max(0, len(keys) - 1)

    def _labels_on(self, kind: str, nodes: set[str] | None = None) -> float:
        """Длина самой длинной горизонтальной подписи среди трасс вида kind (у шкафов nodes, если заданы)."""
        return max(
            (
                text_width(_label_text(r.cable), TEXT_H)
                for r in self.routes
                if r.kind == kind and (nodes is None or {r.a.node, r.b.node} & nodes)
            ),
            default=0.0,
        )

    def _place_x(self) -> None:
        """Положения по x: ветки без наложений, родитель над детьми, центр — над всем первым рядом."""
        linked = [
            (r.a.node, r.b.node, text_width(_label_text(r.cable), TEXT_H))
            for r in self.routes
            if r.kind == "side"
        ]

        def gaps(keys: list[str]) -> list[float]:
            """Промежутки между соседними ветками: под подпись, если между ветками есть горизонталь."""
            return [
                max(
                    [GAP]
                    + [
                        length + 2 * LABEL_OFFSET
                        for a, b, length in linked
                        if (a in self.sub[one] and b in self.sub[two])
                        or (b in self.sub[one] and a in self.sub[two])
                    ]
                )
                for one, two in pairwise(keys)
            ]

        span: dict[str, float] = {}

        def measure(key: str) -> float:
            inner = sum(measure(c) for c in self.kids[key]) + sum(gaps(self.kids[key]))
            span[key] = max(self.size[key][0], inner)
            return span[key]

        x: dict[str, float] = {}

        def place(key: str, left: float) -> None:
            kids = self.kids[key]
            w = self.size[key][0]
            if not kids:
                x[key] = left + (span[key] - w) / 2
                return
            inner = sum(span[c] for c in kids) + sum(gaps(kids))
            cursor = left + (span[key] - inner) / 2
            for child, gap in zip(kids, [*gaps(kids), 0.0], strict=True):
                place(child, cursor)
                cursor += span[child] + gap
            middle = (x[kids[0]] + self.size[kids[0]][0] / 2 + x[kids[-1]] + self.size[kids[-1]][0] / 2) / 2
            x[key] = _clamp(middle - w / 2, left, left + span[key] - w)

        for forest in (self.below, self.above):
            inner = sum(measure(k) for k in forest) + sum(gaps(forest))
            cursor = -inner / 2
            for key, gap in zip(forest, [*gaps(forest), 0.0], strict=bool(forest)):
                place(key, cursor)
                cursor += span[key] + gap

        w, h = self.size[self.root]
        first = self.below + self.above
        x1 = min([-w / 2, *(x[k] for k in first)])
        x2 = max([w / 2, *(x[k] + self.size[k][0] for k in first)])
        self.size[self.root] = (x2 - x1, h)
        x[self.root] = x1

        side_gap = max(GAP, self._labels_on("side", {*self.left, *self.right}) + 2 * LABEL_OFFSET)
        for key in self.left:
            x[key] = x1 - side_gap - self.size[key][0]
        for key in self.right:
            x[key] = x2 + side_gap
        self.x = x

    def _pins(self) -> None:
        """Желаемые координаты гнёзд по положению второго конца, затем раскладка гнёзд по сторонам."""
        xs = [self.x[k] for k in self.layer] + [self.x[k] + self.size[k][0] for k in self.layer]
        self.left_edge, self.right_edge = min(xs), max(xs)

        def bypass_x(number: int) -> float:
            if number > 0:
                return self.right_edge + CORRIDOR_GAP + (number - 1) * PITCH
            return self.left_edge - CORRIDOR_GAP - (-number - 1) * PITCH

        def bounds(key: str) -> tuple[float, float]:
            return self.x[key] + MARGIN, self.x[key] + self.size[key][0] - MARGIN

        def center(key: str) -> float:
            return self.x[key] + self.size[key][0] / 2

        by_pair: dict[tuple[str, str], list[_Route]] = defaultdict(list)
        for route in self.routes:
            by_pair[(route.a.node, route.b.node)].append(route)
        for (a, b), routes in by_pair.items():
            n = len(routes)
            for route in routes:
                shift = (route.a.rank - (n - 1) / 2) * PITCH
                if route.kind == "side":
                    continue
                if route.kind == "bypass":
                    xc = bypass_x(route.bypass)
                    for end in (route.a, route.b):
                        lo, hi = bounds(end.node)
                        end.want, end.target = _clamp(xc, lo, hi) + shift, xc
                    for net in route.nets:
                        for pin in net.pins:
                            if pin.end is None:
                                pin.x = xc
                    continue
                (alo, ahi), (blo, bhi) = bounds(a), bounds(b)
                lo, hi = max(alo, blo), min(ahi, bhi)
                if route.kind == "channel" and hi - lo >= (n - 1) * PITCH:
                    route.a.want = route.b.want = (lo + hi) / 2 + shift
                else:
                    route.a.want = _clamp(center(b), alo, ahi) + shift
                    route.b.want = _clamp(center(a), blo, bhi) + shift
                route.a.target, route.b.target = center(b), center(a)

        for (key, side), ends in self.ends.items():
            if side in ("top", "bottom"):
                _spread(ends, *bounds(key))

        # Вход сверху и вход снизу одного коридора в одной точке — линии легли бы друг на друга: сдвиг на 1 мм
        by_channel: dict[int, list[_Net]] = defaultdict(list)
        for route in self.routes:
            for net in route.nets:
                by_channel[net.channel].append(net)
        self.channels = by_channel
        for nets in by_channel.values():
            tops = [(p.at, net) for net in nets for p in net.pins if p.edge == "top"]
            for net in nets:
                for pin in net.pins:
                    if pin.edge != "bottom" or pin.end is None:
                        continue
                    while any(abs(pin.end.pos - x) < 0.75 and other is not net for x, other in tops):
                        pin.end.pos += 1.0

    def _flatten(self, routes: list[_Route], lines: list[float]) -> bool:
        """Ставит подписи одной стороны коридора горизонтально, справа или слева от своих линий, если все
        помещаются между соседними линиями; иначе все остаются вертикальными (False)."""
        taken = sorted({round(x, 3) for x in lines})
        spans: list[tuple[float, float]] = []
        chosen: list[int] = []
        for route in sorted(routes, key=lambda r: r.label.pos if r.label else 0.0):
            assert route.label is not None
            x, length = route.label.pos, text_width(_label_text(route.cable), TEXT_H) + 2 * LABEL_OFFSET
            for side in (1, -1):
                lo, hi = (x, x + length) if side > 0 else (x - length, x)
                if any(lo + EPS < line < hi - EPS for line in taken):
                    continue
                if any(lo < b - EPS and a + EPS < hi for a, b in spans):
                    continue
                spans.append((lo, hi))
                chosen.append(side)
                break
            else:
                return False
        for route, side in zip(
            sorted(routes, key=lambda r: r.label.pos if r.label else 0.0), chosen, strict=True
        ):
            route.flat = side
        return True

    def _place_y(self) -> None:
        """Ряды сверху вниз, между ними коридоры: зона подписей сверху, дорожки, зона подписей снизу."""
        tracks = {c: route_channel(nets) for c, nets in self.channels.items()}
        zone_top: dict[int, float] = defaultdict(float)
        zone_bottom: dict[int, float] = defaultdict(float)
        labelled: dict[tuple[int, Edge], list[_Route]] = defaultdict(list)
        for route in self.routes:
            for net in route.nets:
                for pin in net.pins:
                    if route.label is not None and pin.end is route.label:
                        labelled[(net.channel, pin.edge)].append(route)
        for (channel, edge), routes in labelled.items():
            zones = zone_top if edge == "top" else zone_bottom
            flat = self._flatten(routes, [p.at for n in self.channels[channel] for p in n.pins])
            zones[channel] = TEXT_H if flat else max(text_width(_label_text(r.cable), TEXT_H) for r in routes)
        layers = sorted(set(self.layer.values()))
        heights = {
            layer: max(
                self.size[k][1]
                for k in self.layer
                if self.layer[k] == layer and k not in self.left + self.right
            )
            for layer in layers
        }

        def channel_height(c: int) -> float:
            count = tracks.get(c, 0)
            middle = (count + 1) * PITCH if count else 0.0
            return max(MIN_CHANNEL, _zone(zone_top[c]) + middle + _zone(zone_bottom[c]))

        self.channel_top: dict[int, float] = {}
        self.zone_top = zone_top
        layer_top: dict[int, float] = {}
        y = 0.0
        if layers[0] - 1 in self.channels:
            self.channel_top[layers[0] - 1] = y
            y -= channel_height(layers[0] - 1)
        for layer in layers:
            layer_top[layer] = y
            y -= heights[layer]
            if layer != layers[-1] or layer in self.channels:
                self.channel_top[layer] = y
                y -= channel_height(layer)
        self.bottom = y
        self.layer_top = layer_top

        for key, layer in self.layer.items():
            w, h = self.size[key]
            self.box[key] = _Box(self.x[key], layer_top[layer], w, h)
        root = self.box[self.root]
        for keys in (self.left, self.right):
            top = root.y - (root.h - self._stack_height(keys)) / 2
            for key in keys:
                w, h = self.size[key]
                self.box[key] = _Box(self.x[key], top, w, h)
                top -= h + GAP

        # Горизонтали: у соседей в ряду — по высоте меньшего блока, у боковых — по середине бокового блока
        by_pair: dict[tuple[str, str], list[_Route]] = defaultdict(list)
        for route in self.routes:
            if route.kind == "side":
                by_pair[(route.a.node, route.b.node)].append(route)
        for (a, b), routes in by_pair.items():
            box_a, box_b = self.box[a], self.box[b]
            if a in self.left or b in self.right:
                leaf = box_a if a in self.left else box_b
                middle = leaf.y - leaf.h / 2
            else:
                middle = box_a.y - min(box_a.h, box_b.h) / 2
            n = len(routes)
            for route in routes:
                route.a.pos = route.b.pos = middle + ((n - 1) / 2 - route.a.rank) * PITCH

    # --- чертёж -----------------------------------------------------------------------------------------

    def track_y(self, net: _Net) -> float:
        return self.channel_top[net.channel] - _zone(self.zone_top[net.channel]) - (net.track + 1) * PITCH

    def _pin_y(self, end: _End) -> float:
        box = self.box[end.node]
        return box.bottom if end.side == "bottom" else box.y

    def _points(self, route: _Route) -> list[tuple[float, float]]:
        """Точки линии кабеля."""
        a, b = route.a, route.b
        if route.kind == "side":
            return [(self.box[a.node].right, a.pos), (self.box[b.node].x, b.pos)]
        if route.kind == "bypass":
            first, second = route.nets
            xc = first.pins[1].x
            y1, y2 = self.track_y(first), self.track_y(second)
            return [
                (a.pos, self._pin_y(a)),
                (a.pos, y1),
                (xc, y1),
                (xc, y2),
                (b.pos, y2),
                (b.pos, self._pin_y(b)),
            ]
        [net] = route.nets
        if net.straight:
            return [(a.pos, self._pin_y(a)), (b.pos, self._pin_y(b))]
        y = self.track_y(net)
        return [(a.pos, self._pin_y(a)), (a.pos, y), (b.pos, y), (b.pos, self._pin_y(b))]

    def _label(self, route: _Route) -> Text:
        """Номер кабеля: у горизонтали — над ней посередине; иначе вертикально слева от линии у блока."""
        number = _label_text(route.cable)
        if route.kind == "side":
            left, right = self.box[route.a.node].right, self.box[route.b.node].x
            return Text(
                (left + right) / 2,
                route.a.pos + LABEL_SHIFT,
                number,
                TEXT_H,
                LABELS.name,
            )
        end = route.label or route.b
        if route.flat:
            y = self._pin_y(end) + (1 if end.side == "top" else -1) * (LABEL_OFFSET + TEXT_H / 2)
            return Text(
                end.pos + route.flat * LABEL_OFFSET,
                y,
                number,
                TEXT_H,
                LABELS.name,
                attach="middle_left" if route.flat > 0 else "middle_right",
            )
        x = end.pos - LABEL_SHIFT
        if end.side == "top":  # подпись над блоком, читается снизу вверх от блока
            return Text(
                x,
                self._pin_y(end) + LABEL_OFFSET,
                number,
                TEXT_H,
                LABELS.name,
                attach="middle_left",
                rotation=90,
            )
        y = self._pin_y(end)
        # Под блоком: конец подписи — у нижней границы ряда (блоки ряда выровнены по верху)
        layer_bottom = self.layer_top[self.layer[end.node]] - max(
            self.box[k].h for k in self.rows[self.layer[end.node]]
        )
        y = min(y, layer_bottom) - LABEL_OFFSET
        return Text(x, y, number, TEXT_H, LABELS.name, attach="middle_right", rotation=90)

    def draw(self) -> list[Entity]:
        """Шкафы, линии и подписи."""
        result: list[Entity] = []
        for key in sorted(self.layer, key=lambda k: natural_key(self.nodes[k].code)):
            node = self.nodes[key]
            layer = NODES if node.match else NODES_UNKNOWN
            result += _cabinet(_content(node, _is_big(node, self.root)), self.box[key], layer.name)
        for route in self.routes:
            layer = CABLES_EXIST if is_existing(route.cable) else CABLES_NEW
            points = _simplify(self._points(route))
            result += [Polyline(points, layer.name, cable=route.cable.number), self._label(route)]
        return result


def _zone(value: float) -> float:
    """Высота зоны подписей коридора с отступами; подписей нет — 0."""
    return value + 2 * LABEL_OFFSET if value else 0.0


def _crossings(entities: Sequence[Entity]) -> int:
    """Число пересечений линий разных кабелей."""
    horizontal: list[tuple[int, float, float, float]] = []
    vertical: list[tuple[int, float, float, float]] = []
    for index, line in enumerate(e for e in entities if isinstance(e, Polyline) and e.cable):
        for (x1, y1), (x2, y2) in pairwise(line.points):
            if abs(y1 - y2) < EPS:
                horizontal.append((index, y1, min(x1, x2), max(x1, x2)))
            else:
                vertical.append((index, x1, min(y1, y2), max(y1, y2)))
    return sum(
        1
        for i, y, x1, x2 in horizontal
        for j, x, y1, y2 in vertical
        if i != j and x1 + EPS < x < x2 - EPS and y1 + EPS < y < y2 - EPS
    )


def _variants(keys: list[str], bundles: list[Bundle], nodes: dict[str, Node]) -> list[Variant]:
    """Раскладки одной группы шкафов: с наименьшим числом пересечений, без повторов и заведомо худших."""
    found: list[tuple[int, Variant]] = []
    for option in OPTIONS:
        entities = _Component(keys, bundles, nodes, option).draw()
        x1, y1, x2, y2 = bounds(entities)
        found.append((_crossings(entities), Variant(x2 - x1, y2 - y1, (x1, y1), entities)))
    fewest = min(count for count, _ in found)
    result: list[Variant] = []
    for count, variant in found:
        if count == fewest and not any(v.w <= variant.w + EPS and v.h <= variant.h + EPS for v in result):
            result.append(variant)
    return result


def build(scheme: Scheme, nodes: dict[str, Node], notes: Sequence[str] = ()) -> Drawing:
    """Чертёж схемы в мм, по середине прямоугольника FRAME_W × FRAME_H от точки (0, 0),
    не ближе FRAME_MARGIN к его краям; углы прямоугольника отмечены.

    Из вариантов раскладки групп шкафов выбираются те, при которых схему приходится уменьшать меньше всего;
    масштаб — в Drawing.scale (1 — без уменьшения). notes — строки под условными обозначениями (длинные
    переносятся). Деление на листы — sheets.split.
    """
    existing = any(is_existing(c) for b in scheme.bundles for c in b.cables)
    lines = [LEGEND, LEGEND_EXIST] if existing else [LEGEND]
    for text in notes:
        lines += wrap(text, TEXT_H, FRAME_W - 2 * FRAME_MARGIN) or [""]
    note = Text(0, 0, "\n".join(lines), TEXT_H, LABELS.name, attach="bottom_left")
    _, bottom, _, top = bounds([note])
    groups = []
    for keys in _components(scheme):
        members = set(keys)
        groups.append(_variants(keys, [b for b in scheme.bundles if b.a in members], nodes))
    scale, placed = fit(
        groups,
        FRAME_W - 2 * FRAME_MARGIN,
        FRAME_H - 2 * FRAME_MARGIN,
        COMPONENT_GAP,
        top - bottom + LEGEND_GAP,
        MIN_TEXT / TEXT_H,
    )
    entities: list[Entity] = [moved(note, 0, -bottom, scale)]
    for variant, x, y in placed:
        dx, dy = x - variant.origin[0], y - variant.origin[1]
        entities += [moved(e, dx, dy, scale) for e in variant.entities]
    x1, y1, x2, y2 = bounds(entities)
    dx, dy = (FRAME_W - x1 - x2) / 2, (FRAME_H - y1 - y2) / 2
    return Drawing([*(moved(e, dx, dy, 1.0) for e in entities), *_corners()], scale)


def _corners() -> list[Entity]:
    """Метки четырёх углов места под схему: короткие штрихи поверх боковых линий рамки листа."""
    return [
        Polyline(((x, y), (x, y + step)), FRAME.name)
        for x in (0.0, FRAME_W)
        for y, step in ((0.0, CORNER), (FRAME_H, -CORNER))
    ]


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
