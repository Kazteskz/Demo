"""Схемы SAS: рамки шкафов и приборов, линии кабелей между ними.

Кабель на схеме кабельных связей — подпись у линии; линия прослеживается до рамок шкафов на её концах.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.tools.kj.dismantling.address import cabinet_key
from app.domain.tools.kj.dismantling.found import Event, Found
from app.domain.tools.kj.dismantling.page import Kind, Line, Page, Text

PARTIAL = "На схеме кабельных связей виден не весь кабель: проверьте «Откуда» и «Куда»."
_DEVICE_RE = re.compile(r"-A\d+")
_JOINT = 2.5  # концы отрезков одной линии сходятся не дальше, пт
_TOUCH = 6.0  # линия подходит к рамке не дальше, пт
_NEAR = 14.0  # подпись стоит у своей линии не дальше, пт
_SIDE = 2.0  # допуск совпадения сторон рамки, пт
_LABEL_GAP = 60.0  # обозначение прибора слева от его рамки, пт


@dataclass(frozen=True)
class Box:
    """Прямоугольная рамка."""

    x0: float
    top: float
    x1: float
    bottom: float

    @property
    def area(self) -> float:
        """Площадь."""
        return (self.x1 - self.x0) * (self.bottom - self.top)

    @property
    def cx(self) -> float:
        """Середина по горизонтали."""
        return (self.x0 + self.x1) / 2

    def holds(self, x: float, y: float, margin: float = 0.0) -> bool:
        """Точка внутри рамки (margin — запас наружу)."""
        return self.x0 - margin <= x <= self.x1 + margin and self.top - margin <= y <= self.bottom + margin


def find_boxes(lines: Sequence[Line]) -> list[Box]:
    """Рамки из сплошных линий: две вертикали с одинаковыми концами и горизонтали сверху и снизу."""
    vertical = [n for n in lines if not n.dashed and abs(n.x0 - n.x1) < 1 and n.bottom - n.top > 10]
    horizontal = [n for n in lines if not n.dashed and abs(n.top - n.bottom) < 1 and n.x1 - n.x0 > 10]
    boxes: set[Box] = set()
    for a in vertical:
        for b in vertical:
            if b.x0 - a.x0 < 10 or abs(a.top - b.top) > _SIDE or abs(a.bottom - b.bottom) > _SIDE:
                continue
            sides = [h for h in horizontal if abs(h.x0 - a.x0) <= _SIDE and abs(h.x1 - b.x0) <= _SIDE]
            if any(abs(h.top - a.top) <= _SIDE for h in sides) and any(
                abs(h.top - a.bottom) <= _SIDE for h in sides
            ):
                boxes.add(Box(a.x0, a.top, b.x0, a.bottom))
    return sorted(boxes, key=lambda b: b.area)


def _cabinets(page: Page) -> dict[Box, Text]:
    """Рамки шкафов: наименьшая рамка вокруг каждого кода шкафа («=D00+W1», «=FirePanel»)."""
    boxes = [b for b in find_boxes(page.lines) if b.area < page.width * page.height * 0.3]
    result: dict[Box, Text] = {}
    for text in page.texts:
        if text.text[:1] in {"=", "+"} and len(text.text) > 2:
            box = next((b for b in boxes if b.holds(text.cx, text.cy)), None)
            if box is not None:
                result.setdefault(box, text)
    return result


def _caption(page: Page, box: Box, code: Text) -> str:
    """Подпись шкафа: строки внутри рамки, кроме кода."""
    inside = [t for t in page.texts if t is not code and box.holds(t.cx, t.cy) and t.text[0] not in "=+-"]
    ordered = sorted(inside, key=lambda t: t.x0 if t.vertical else t.top)
    return " ".join(t.text for t in ordered)


def _wire_ends(start: Line, wires: Sequence[Line], boxes: Sequence[Box]) -> list[Box]:
    """Рамки, к которым приходит линия, начиная с отрезка start; отрезки сцепляются концами."""
    seen, queue = {start}, [start]
    ends: list[Box] = []
    while queue:
        wire = queue.pop()
        for x, y in ((wire.x0, wire.top), (wire.x1, wire.bottom)):
            touched = next((b for b in boxes if b.holds(x, y, _TOUCH)), None)
            if touched is not None:
                if touched not in ends:
                    ends.append(touched)
                continue
            for other in wires:
                if other not in seen and any(
                    abs(x - ox) <= _JOINT and abs(y - oy) <= _JOINT
                    for ox, oy in ((other.x0, other.top), (other.x1, other.bottom))
                ):
                    seen.add(other)
                    queue.append(other)
    return ends


def _wire_of(label: Text, wires: Sequence[Line]) -> Line | None:
    """Линия, к которой относится подпись: параллельная ей, ближайшая."""
    if label.vertical:
        near = [n for n in wires if abs(n.x0 - n.x1) < 1 and n.top - 5 <= label.cy <= n.bottom + 5]
        distance = {n: abs(n.x0 - label.cx) for n in near}
    else:
        near = [n for n in wires if abs(n.top - n.bottom) < 1 and n.x0 - 5 <= label.cx <= n.x1 + 5]
        distance = {n: abs(n.top - label.cy) for n in near}
    best = min(distance, key=lambda n: distance[n], default=None)
    return best if best is not None and distance[best] <= _NEAR else None


def read_scheme(page: Page) -> tuple[list[Found], dict[str, str], list[Event]]:
    """Кабели схемы кабельных связей, подписи шкафов (ключ → текст) и лог.

    Подпись кабеля — обозначение с «=» вне рамок. Концы — по порядку: левее или выше — «Откуда».
    """
    cabinets = _cabinets(page)
    boxes = list(cabinets)
    wires = [
        n
        for n in page.lines
        if not n.dashed
        and n.bottom < page.height * 0.92
        and not any(
            b.holds(n.x0, n.top, _SIDE) and b.holds(n.x1, n.bottom, _SIDE) for b in boxes
        )  # стороны рамок и линейки внутри них
    ]
    captions = {cabinet_key(t.text): _caption(page, box, t) for box, t in cabinets.items()}
    found: list[Found] = []
    events: list[Event] = []
    for label in page.texts:
        if not label.text.startswith("=") or len(label.text) < 4:
            continue
        if any(b.holds(label.cx, label.cy) for b in boxes):
            continue
        wire = _wire_of(label, wires)
        ends = _wire_ends(wire, wires, boxes) if wire is not None else []
        ends.sort(key=lambda b: (b.top, b.x0) if label.vertical else (b.x0, b.top))
        codes = [cabinets[b].text for b in ends]
        if len(codes) != 2:
            events.append(
                Event(
                    label.text,
                    page.label,
                    PARTIAL,
                    detail=f"виден {', '.join(codes)}" if codes else "линия не доведена до шкафов",
                )
            )
        found.append(
            Found(
                label.text,
                Kind.SCHEME,
                page.number,
                page.label,
                left=tuple(codes[:1]),
                right=tuple(codes[1:]),
            )
        )
    return found, captions, events


class Devices:
    """Приборы на листах схем: по ссылке «=D00+COM/20.2» — раздел, лист и столбец сетки."""

    def __init__(self, pages: Sequence[Page]) -> None:
        self._pages = {(p.function, p.location, p.sheet): p for p in pages if p.sheet}

    def at(self, function: str, location: str, sheet: str, column: str) -> list[tuple[str, ...]]:
        """Группы приборов, стоящих друг под другом (адреса сверху вниз), от ближайшей к столбцу; дальше
        столбца от него — не берутся. Листа или столбца нет — пусто."""
        page = self._pages.get((function, location, sheet))
        if page is None or not column:
            return []
        digits = sorted(
            (t for t in page.texts if t.text in set("12345678") and t.bottom < page.height * 0.11),
            key=lambda t: t.x0,
        )
        mark = next((t for t in digits if t.text == column), None)
        if mark is None or len(digits) < 2:
            return []
        step = (digits[-1].cx - digits[0].cx) / (len(digits) - 1)
        boxes = [b for b in find_boxes(page.lines) if abs(b.cx - mark.cx) <= step]
        stacks: dict[int, list[tuple[float, str]]] = {}
        centers: list[float] = []
        for device in page.texts:
            if device.vertical or not _DEVICE_RE.fullmatch(device.text):
                continue
            box = next(
                (
                    b
                    for b in boxes
                    if b.holds(device.cx, device.cy)
                    or (0 <= b.x0 - device.x1 <= _LABEL_GAP and b.top - 5 <= device.cy <= b.bottom)
                ),
                None,
            )
            place = self._place(page, device)
            if box is None or not place:
                continue
            index = next((i for i, x in enumerate(centers) if abs(x - box.cx) < _TOUCH), len(centers))
            if index == len(centers):
                centers.append(box.cx)
            stacks.setdefault(index, []).append((box.top, place + device.text))
        order = sorted(stacks, key=lambda i: abs(centers[i] - mark.cx))
        return [tuple(address for _, address in sorted(stacks[i])) for i in order]

    @staticmethod
    def _place(page: Page, device: Text) -> str:
        """Шкаф прибора: ближайший слева код шкафа вверху листа."""
        codes = [t for t in page.texts if t.text.startswith("=") and "+" in t.text and t.top < device.top]
        left = [t for t in codes if t.x0 <= device.x0 + 5]
        return max(left, key=lambda t: (t.x0, -t.top)).text if left else ""
