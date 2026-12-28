"""Разметка листа входов: шкафы (рамка с кодом), реле, клеммы с рядом и номером, надписи по размеру.

Все размеры — в долях высоты подписи входа (unit): у проектов разный масштаб листа.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.tools.kj.dismantling.page import Line, Page, Text
from app.domain.tools.signals.sas_signals.wires import Circle, Point, Wire, Wiring
from app.domain.tools.survey.survey_book.text import clean_code

CODE_RE = re.compile(r"=\w+\+[\w.]+")
_NOTE_RE = re.compile(r"\.[А-Яа-я].*")  # примечание, приклеенное к коду шкафа
_STRIP_RE = re.compile(r"-?X\w*")
_NAME_RE = re.compile(r"-?(?=\d*[A-ZА-Я])\w[\w.]{0,9}")  # ряд зажимов или аппарат с клеммами
_STRIP_PIN_RE = re.compile(r"-?(X\w+):(\w+)")
_PIN_RE = re.compile(r"[\w.:?]{1,6}")
_RELAY_RE = re.compile(r"-?[KК]\d+(\.\d+)?")
_DEVICE_RE = re.compile(r"-(?!X)[A-Z]{1,2}\d[\w.]*")
_WHOLE = 0.6  # рамка больше этой доли листа — рамка самого листа
_SLANT = 0.5  # отрезок с большим отклонением — наклонный, пт
_SIDE = 3.0  # допуск совпадения углов рамки, пт


@dataclass(frozen=True)
class Box:
    """Прямоугольник листа."""

    x0: float
    x1: float
    top: float
    bottom: float

    def holds(self, x: float, y: float) -> bool:
        """Точка внутри."""
        return self.x0 <= x <= self.x1 and self.top <= y <= self.bottom

    @property
    def area(self) -> float:
        """Площадь."""
        return (self.x1 - self.x0) * (self.bottom - self.top)


@dataclass(frozen=True)
class Cabinet:
    """Рамка шкафа на листе: код и подпись."""

    box: Box
    code: str
    description: str


@dataclass(frozen=True)
class Relay:
    """Промежуточное реле: рамка, обозначение, положение вывода A1."""

    box: Box
    name: str
    coil_x: float


def height(text: Text) -> float:
    """Высота букв (у повёрнутой надписи — её ширина)."""
    return text.x1 - text.x0 if text.vertical else text.bottom - text.top


def _gap(text: Text, box: Box) -> float:
    """Расстояние от надписи до рамки."""
    return max(box.x0 - text.x1, text.x0 - box.x1, 0.0) + max(
        box.top - text.bottom, text.top - box.bottom, 0.0
    )


def _boxes(lines: Sequence[Line], least: float) -> list[Box]:
    """Прямоугольники: две горизонтали с одинаковыми концами и хотя бы одна боковая сторона."""
    flat = sorted((n for n in lines if n.bottom - n.top < 1 and n.x1 - n.x0 >= least), key=lambda n: n.top)
    upright = [n for n in lines if n.x1 - n.x0 < 1]
    result: list[Box] = []
    for index, top in enumerate(flat):
        for bottom in flat[index + 1 :]:
            same = abs(top.x0 - bottom.x0) <= _SIDE and abs(top.x1 - bottom.x1) <= _SIDE
            if not same or bottom.top - top.top < 10:
                continue
            if any(
                min(abs(s.x0 - top.x0), abs(s.x0 - top.x1)) <= _SIDE
                and s.top <= top.top + _SIDE
                and s.bottom >= bottom.top - _SIDE
                for s in upright
            ):
                result.append(Box(top.x0, top.x1, top.top, bottom.top))
    return result


class Layout:
    """Разметка одного листа входов; unit — высота подписи входа."""

    def __init__(
        self, page: Page, circles: Sequence[Circle], unit: float, slants: Sequence[Wire] = ()
    ) -> None:
        self.page, self.unit = page, unit
        self.own = page.function + page.location
        self.cabinets = self._cabinets()
        self.relays = self._relays()
        straight = [
            Wire((n.x0, n.top), (n.x1, n.bottom))
            for n in page.lines
            if not n.dashed and min(n.x1 - n.x0, n.bottom - n.top) <= _SLANT
        ]
        self.wiring = Wiring(self._wires([*straight, *slants]), circles)

    # --- надписи по размеру ---

    def is_large(self, text: Text) -> bool:
        """Крупная надпись: название сигнала, обозначение прибора, код шкафа."""
        return height(text) >= 1.2 * self.unit

    def is_plain(self, text: Text) -> bool:
        """Обычная надпись: номер клеммы или провода."""
        return 0.85 * self.unit <= height(text) < 1.2 * self.unit

    def is_small(self, text: Text) -> bool:
        """Мелкая надпись: ссылка на другой лист."""
        return height(text) < 0.85 * self.unit

    def touches(self, text: Text, wire: Wire) -> bool:
        """Надпись стоит у провода: слева вплотную к вертикальному, над горизонтальным или на нём."""
        if text.vertical:
            low, high = sorted((wire.a[1], wire.b[1]))
            return wire.vertical and abs(text.x1 - wire.a[0]) <= 0.6 * self.unit and low <= text.cy <= high
        low, high = sorted((wire.a[0], wire.b[0]))
        y = wire.a[1]
        return wire.horizontal and low <= text.cx <= high and text.top <= y <= text.bottom + 0.8 * self.unit

    # --- шкафы и реле ---

    def _cabinets(self) -> list[Cabinet]:
        """Рамки с кодом шкафа: наименьшая вокруг кода; код подписан снаружи — ближайшая без своего кода."""
        sheet = Box(0, self.page.width, 0, self.page.height).area
        boxes = [b for b in _boxes(self.page.lines, 8 * self.unit) if b.area < _WHOLE * sheet]
        outside: list[Text] = []
        result: list[Cabinet] = []
        for code in self.page.texts:
            if not self.is_large(code) or not CODE_RE.fullmatch(code.text):
                continue
            around = [b for b in boxes if b.holds(code.cx, code.cy)]
            if around:
                box = min(around, key=lambda b: b.area)
                result.append(self._cabinet(code, box))
            else:
                outside.append(code)
        frames = _boxes([n for n in self.page.lines if n.dashed], 8 * self.unit)
        for code in outside:
            free = [
                (_gap(code, b), b)
                for b in frames
                if b.area < _WHOLE * sheet and not any(b.holds(c.box.x0 + 1, c.box.top + 1) for c in result)
            ]
            gap, box = min(free, key=lambda item: item[0], default=(self.page.width, None))
            if box is not None and gap <= 6 * self.unit:
                result.append(self._cabinet(code, box))
        return result

    def _cabinet(self, code: Text, box: Box) -> Cabinet:
        """Шкаф с кодом code и рамкой box."""
        return Cabinet(box, clean_code(_NOTE_RE.sub("", code.text)), self._description(code, box))

    def _description(self, code: Text, box: Box) -> str:
        """Подпись под кодом шкафа (у повёрнутого кода — справа от него)."""
        lines: list[tuple[float, str]] = []
        for text in self.page.texts:
            if text is code or text.vertical != code.vertical or not self.is_plain(text):
                continue
            if (
                box.holds(text.cx, text.cy) != box.holds(code.cx, code.cy)
                or text.text[0] in "=+-/"
                or not re.search(r"[^\W\d]", text.text)
            ):
                continue
            if code.vertical:
                gap, beside = text.x0 - code.x1, text.top < code.bottom and code.top < text.bottom
            else:
                gap = text.top - code.bottom
                beside = min(abs(text.x0 - code.x0), abs(text.x1 - code.x1)) <= 0.8 * self.unit
            if beside and -0.3 * self.unit <= gap <= 3 * self.unit:
                lines.append((gap, text.text))
        return " ".join(line for _, line in sorted(lines))

    def _relays(self) -> list[Relay]:
        """Реле: рамка, под которой подписан вывод A1; обозначение — вертикально слева."""
        boxes = [b for b in _boxes(self.page.lines, 4 * self.unit) if b.x1 - b.x0 <= 14 * self.unit]
        result: list[Relay] = []
        for coil in self.page.texts:
            if clean_code(coil.text) != "A1" or coil.vertical:
                continue
            above = [
                b for b in boxes if b.x0 <= coil.cx <= b.x1 and -1 <= coil.top - b.bottom <= 1.5 * self.unit
            ]
            if not above:
                continue
            box = min(above, key=lambda b: b.area)
            names = [
                t
                for t in self.page.texts
                if t.vertical
                and _RELAY_RE.fullmatch(t.text)
                and box.top - self.unit <= t.cy <= box.bottom + self.unit
                and 0 <= box.x0 - t.cx <= 6 * self.unit
            ]
            name = clean_code(max(names, key=lambda t: t.cx).text) if names else ""
            result.append(Relay(box, "-" + name.lstrip("-") if name else "?", coil.x0))
        return result

    def _wires(self, wires: Sequence[Wire]) -> list[Wire]:
        """Провода без внутренностей и рамок реле."""
        result: list[Wire] = []
        for wire in wires:
            x, y = (wire.a[0] + wire.b[0]) / 2, (wire.a[1] + wire.b[1]) / 2
            inside = any(
                r.box.x0 - 0.5 <= x <= r.box.x1 + 0.5 and r.box.top - 0.5 <= y <= r.box.bottom + 0.5
                for r in self.relays
            )
            if not inside:
                result.append(wire)
        return result

    # --- клеммы ---

    def cabinet_at(self, x: float, y: float) -> Cabinet | None:
        """Шкаф, в рамке которого точка; рамки вложены — внутренний."""
        around = [c for c in self.cabinets if c.box.holds(x, y)]
        return min(around, key=lambda c: c.box.area) if around else None

    def terminal(self, circle: Circle) -> tuple[str, str]:
        """Ряд и номер клеммы по надписям рядом с кружком («-X9», «8»); чего нет — пустая строка."""
        unit = self.unit
        pins = [
            t
            for t in self.page.texts
            if not t.vertical
            and self.is_plain(t)
            and _PIN_RE.fullmatch(t.text)
            and -0.2 * unit <= t.x0 - circle.x - circle.radius <= unit
            and abs(t.cy - circle.y) <= unit
        ]
        pin = min(pins, key=lambda t: t.x0 + abs(t.cy - circle.y)).text if pins else ""
        strip = self._strip(circle)
        joined = [
            (abs(t.cx - circle.x), match)
            for t in self.page.texts
            if not t.vertical
            and abs(t.cy - circle.y) <= 2.2 * unit
            and t.x0 - unit <= circle.x <= t.x1 + unit
            for match in [_STRIP_PIN_RE.fullmatch(t.text)]
            if match
        ]
        if joined and not (pin and strip):
            match = min(joined, key=lambda item: item[0])[1]
            return "-" + match[1], match[2]
        return strip, pin

    def _strip(self, circle: Circle) -> str:
        """Ряд зажимов: подписан у первой клеммы, у следующих (правее или ниже) подписи нет."""
        name = self._strip_name(circle, small=False) or self._strip_name(circle, small=True)
        return "-" + name.text.lstrip("-") if name else ""

    def _strip_name(self, circle: Circle, *, small: bool) -> Text | None:
        """Надпись ряда; small — набранная мелко, как номер клеммы: тогда только явное «-X02»."""
        cabinet = self.cabinet_at(circle.x, circle.y)
        names = [
            t
            for t in self.page.texts
            if not t.vertical
            and (self.is_plain(t) and re.fullmatch(r"-X\d\w*", t.text) if small else self.is_large(t))
            and _NAME_RE.fullmatch(t.text)
            and self.cabinet_at(t.cx, t.cy) == cabinet
        ]
        # В строке ряд — ближайшее слева обозначение: клеммы бывают и у аппаратов («-ABIII», «1AB»)
        row = [t for t in names if abs(t.cy - circle.y) <= self.unit and t.cx < circle.x]
        column = [
            t
            for t in names
            if _STRIP_RE.fullmatch(t.text) and t.cy < circle.y and 0 <= circle.x - t.cx <= 6 * self.unit
        ]
        return max(row, key=lambda t: t.cx) if row else max(column, key=lambda t: t.cy, default=None)

    def device_at(self, end: Point, skip: str) -> tuple[str, str] | None:
        """Вывод прибора у свободного конца провода: обозначение и вывод («-P101», «24»); skip — не прибор."""
        x, y = end
        cabinet = self.cabinet_at(x, y)
        pins = [
            t
            for t in self.page.texts
            if not t.vertical and self.is_plain(t) and _PIN_RE.fullmatch(t.text)
            if -0.2 * self.unit <= t.x0 - x <= 1.2 * self.unit
            or (_STRIP_PIN_RE.fullmatch(t.text) and abs(t.x1 - x) <= 0.5 * self.unit)
            if abs(t.cy - y) <= 2.5 * self.unit
        ]
        names = [
            # Обозначение прибора — слева от его выводов, справа — уже соседний прибор
            (abs(t.cx - x) + abs(t.cy - y) + (6 * self.unit if t.cx > x else 0), t.text)
            for t in self.page.texts
            if not t.vertical and self.is_large(t) and _DEVICE_RE.fullmatch(t.text)
            if self.cabinet_at(t.cx, t.cy) == cabinet and t.text != skip
        ]
        near = [item for item in names if item[0] <= 24 * self.unit]
        if not pins or not near:
            return None
        return min(near)[1], min(pins, key=lambda t: abs(t.cy - y)).text

    def link_at(self, end: Point, other: Point) -> str:
        """Ссылка на другой лист за концом провода («34.3/3601»); нет — пустая строка."""
        (x, y), down = end, end[1] > other[1]
        if abs(end[1] - other[1]) <= 1:
            return self._link_beside(end, end[0] > other[0])
        if abs(end[0] - other[0]) > 1:
            return ""
        flat = [
            t
            for t in self.page.texts
            if not t.vertical
            and self.is_small(t)
            and abs(t.cx - x) <= self.unit
            and 0 <= (t.top - y if down else y - t.bottom) <= 5 * self.unit
        ]
        near = [
            t
            for t in self.page.texts
            if t.vertical
            and self.is_small(t)
            and abs(t.cx - x) <= 0.8 * self.unit
            and 0 <= (t.top - y if down else y - t.bottom) <= 12 * self.unit
        ]
        return self._link(sorted(near, key=lambda t: -t.bottom) or sorted(flat, key=lambda t: t.top))

    def _link_beside(self, end: Point, right: bool) -> str:
        """Ссылка у конца горизонтального провода: «3601/48.3» справа или «11.a.5/3601» слева."""
        found = [
            t
            for t in self.page.texts
            if not t.vertical
            and self.is_small(t)
            and abs(t.cy - end[1]) <= 0.8 * self.unit
            and 0 <= (t.x0 - end[0] if right else end[0] - t.x1) <= 8 * self.unit
        ]
        # Дальше от провода бывает ссылка соседней цепи: надписи одной ссылки стоят вплотную
        chain: list[Text] = []
        for text in sorted(found, key=lambda t: t.x0 if right else -t.x1):
            if chain and (text.x0 - chain[-1].x1 if right else chain[-1].x0 - text.x1) > self.unit:
                break
            chain.append(text)
        return self._link(chain if right else chain[::-1])

    @staticmethod
    def _link(ordered: Sequence[Text]) -> str:
        """Надписи ссылки одной строкой через «/»; это не ссылка — пустая строка."""
        parts = [t.text.replace(" ", "").strip("/") for t in ordered]
        text = "/".join(part for part in parts if part)
        return text if re.search(r"\d+\.\d", text) and "/" in text else ""
