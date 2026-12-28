"""Разбор листа дискретных входов: от каждого входа — по проводу через реле до клеммы полевого шкафа.

Два вида листов: 6MD10xx (входы в ряд сверху, провода вниз, обычно через реле) и DI-xxxx (входы в два столбца
посередине, провода в стороны). Координаты не зашиты: всё ищется по надписям и проводам.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.tools.kj.dismantling.page import Text
from app.domain.tools.signals.sas_signals.layout import Layout, Relay, height
from app.domain.tools.signals.sas_signals.model import (
    Channel,
    Doubt,
    Kind,
    Lost,
    SheetResult,
    SignalPage,
    Supply,
)
from app.domain.tools.signals.sas_signals.wires import Circle, Net, Point, Wire, Wiring
from app.domain.tools.survey.survey_book.text import clean_code, normalize_text

_ROW_RE = re.compile(r"E ?\d+\.\d")  # вход 6MD10xx: «E3.4»
_COLUMN_RE = re.compile(r"IN D\d\d")  # вход DI-xxxx: «IN D10»
_COLUMN_PIN_RE = re.compile(r"X\d+:\d+")
_MODEL_RE = re.compile(r"(6MD1\S*(?: \d{3}-\S+)?|DI-\d{4})")
_MODULE_RE = re.compile(r"(=\w+\+\w+)?(-A\d{3}(?:\.\d+)?)")
_WIRE_RE = re.compile(r"(?=.*\d)[^\s:?]+")
_POTENTIAL_RE = re.compile(r"[A-Z]*\d[\d.]*\+")
_SPARE_RE = re.compile(r"резерв\w*\.?", re.IGNORECASE)
_MARK_RE = re.compile(r"[A-FА-Я]")  # буква строки листа
_FRAME_RE = re.compile(r"Подпись и дата|(?:Инв|Взам)\..*№.*", re.IGNORECASE)  # графы рамки листа
_LEAST = 4  # меньше входов на листе не бывает: это перечень или ссылка


@dataclass
class _Input:
    """Вход с начатым разбором: провод, по которому искать надписи и полевую клемму."""

    channel: Channel
    net: Net
    guide: Sequence[Wire]  # у чего искать название сигнала
    start: tuple[Wire, Point] | None = None  # откуда начат путь


def _words(block: Sequence[Text]) -> str:
    """Надпись целиком, буквы-двойники исправлены."""
    return normalize_text(" ".join(t.text for t in block))


def _channels(page: SignalPage, pattern: re.Pattern[str]) -> list[Text]:
    """Подписи входов листа."""
    return [t for t in page.page.texts if not t.vertical and pattern.fullmatch(clean_code(t.text))]


def is_input_sheet(page: SignalPage) -> bool:
    """Лист схемы дискретных входов: есть контроллер 6MD10xx или DI-xxxx и подписи его входов."""
    if not any(_MODEL_RE.match(t.text) for t in page.page.texts):
        return False
    return any(len(_channels(page, pattern)) >= _LEAST for pattern in (_ROW_RE, _COLUMN_RE))


class _Reader:
    """Разбор одного листа."""

    def __init__(self, page: SignalPage) -> None:
        self.page = page.page
        self.inputs: list[_Input] = []
        self.result = SheetResult()
        self.used: set[Circle] = set()  # полевые клеммы сигналов
        rows = _channels(page, _ROW_RE)
        self.labels = rows or _channels(page, _COLUMN_RE)
        self.in_row = bool(rows)
        self.layout = Layout(self.page, page.circles, height(self.labels[0]), page.slants)
        self.unit = self.layout.unit

    def read(self) -> SheetResult:
        """Все входы листа и питание шкафов."""
        if self.in_row:
            self._read_row()
        else:
            self._read_columns()
        self.result.labels = len(self.labels)
        self._texts()
        for item in self.inputs:
            self._wire_number(item)
            self._judge(item.channel, bool(item.channel.relay and item.start))
            self.result.channels.append(item.channel)
        self._supplies()
        return self.result

    # --- контроллеры ---

    def _module(self, label: Text) -> tuple[str, str]:
        """Обозначение контроллера входа вместе со шкафом и его марка."""
        names = [
            (t, match)
            for t in self.page.texts
            if not t.vertical and self.layout.is_large(t)
            for match in [_MODULE_RE.fullmatch(t.text)]
            if match and (not self.in_row or 0 < label.top - t.top <= 12 * self.unit)
        ]
        if not names:
            return "", ""
        name, match = max(names, key=lambda item: item[0].top)
        cabinet = self.layout.cabinet_at(name.cx, name.cy)
        models = [
            t for t in self.page.texts if _MODEL_RE.match(t.text) and abs(t.cy - name.cy) <= 5 * self.unit
        ]
        model = _MODEL_RE.match(models[0].text) if models else None
        return (match[1] or (cabinet.code if cabinet else self.layout.own)) + match[2], model[
            1
        ] if model else ""

    def _trace(self, wire: Wire, origin: Point) -> Net:
        """Путь по проводу до клемм чужих шкафов; дальше, внутрь шкафа, он не идёт."""
        return self.layout.wiring.trace(wire, origin, lambda circle: self._place(circle) != self.layout.own)

    # --- листы 6MD10xx ---

    def _start(self, label: Text) -> tuple[Wire, Point] | None:
        """Начало провода под подписью входа."""
        found: list[tuple[float, Wire, Point]] = []
        for wire in self.layout.wiring.wires:
            top = min(wire.a, wire.b, key=lambda p: p[1])
            if not wire.vertical or not label.x0 - self.unit <= top[0] <= label.x1 + self.unit:
                continue
            long = abs(wire.a[1] - wire.b[1]) > 2 * self.unit  # короче — рисунок вывода, а не провод
            if long and 0 <= top[1] - label.bottom <= 4 * self.unit:
                found.append(
                    (abs(top[0] - label.x0 - 0.8 * self.unit) + abs(top[1] - label.bottom), wire, top)
                )
        if not found:
            return None
        _, wire, top = min(found, key=lambda item: item[0])
        return wire, top

    def _read_row(self) -> None:
        """Входы в ряд. Два контроллера на одних проводах: основной — своего шкафа, второй — в «twin»."""
        modules: dict[str, list[Text]] = {}
        models: dict[str, str] = {}
        for label in self.labels:
            module, model = self._module(label)
            if module:
                modules.setdefault(module, []).append(label)
                models[module] = model
            else:
                self._lose("no_module", "Не найдено обозначение контроллера: вход пропущен.", label)
        if not modules:
            return
        own = [m for m in modules if m.startswith(self.layout.own + "-")]
        main = own[-1] if own else list(modules)[-1]
        twins = {clean_code(t.text): m for m, labels in modules.items() if m != main for t in labels}
        for module, labels in modules.items():
            for label in sorted(labels, key=lambda t: t.x0):
                name = clean_code(label.text).replace(" ", "")
                if module != main and name in {clean_code(t.text).replace(" ", "") for t in modules[main]}:
                    continue
                channel = Channel(self.page, module, models[module], name)
                if module == main:
                    channel.twin = twins.get(clean_code(label.text), "")
                self._follow(channel, label)

    def _follow(self, channel: Channel, label: Text) -> None:
        """Путь от входа: до реле и от его катушки либо сразу до клеммы."""
        started = self._start(label)
        if started is None:
            self._lose("no_wire", "У входа контроллера не найден провод: вход пропущен.", label)
            return
        wire, origin = started
        channel.pin = self._pin(origin)
        net = self._trace(wire, origin)
        contact = self._contact(net)
        if contact is None:
            self._field(channel, net, origin)
            self.inputs.append(_Input(channel, net, net.wires, (wire, origin)))
            return
        relay, channel.contact = contact
        channel.relay = relay.name
        coil = self._coil(relay)
        if coil is None:  # реле свободно: название («РЕЗЕРВ») ищется там, где был бы провод
            bottom = (relay.coil_x, relay.box.bottom)
            guide = [Wire(bottom, (relay.coil_x, self.page.height))]
            self.inputs.append(_Input(channel, Net(), guide))
            return
        guide = net.wires  # название бывает и у провода от входа до реле
        wire, origin = coil
        net = self._trace(wire, origin)
        self._field(channel, net, origin)
        guide = [*net.wires, *guide]
        second = self._contact(net) if channel.doubts == [Doubt.DEVICE] else None
        further = self._coil(second[0]) if second else None
        if further:  # второе реле в чужом шкафу: название — у его катушки
            guide += self._trace(*further).wires
        if channel.link:  # стрелка на другой лист короткая, название — под ней
            guide.append(Wire((relay.coil_x, relay.box.bottom), (relay.coil_x, self.page.height)))
        self.inputs.append(_Input(channel, net, guide, coil))

    def _pin(self, origin: Point) -> str:
        """Номер вывода контроллера — справа от начала провода."""
        near = [
            t
            for t in self.page.texts
            if not t.vertical
            and self.layout.is_plain(t)
            and t.text.isdigit()
            and 0 <= t.x0 - origin[0] <= 2.5 * self.unit
            and abs(t.cy - origin[1]) <= 1.5 * self.unit
        ]
        return min(near, key=lambda t: t.x0).text if near else ""

    def _contact(self, net: Net) -> tuple[Relay, str] | None:
        """Реле, к контакту которого пришёл провод, и номер контакта (14 или 12)."""
        for relay in self.layout.relays:
            for _, (x, y), _ in net.ends:
                if not relay.box.x0 <= x <= relay.box.x1 or not -self.unit <= relay.box.top - y <= self.unit:
                    continue
                pins = [
                    t
                    for t in self.page.texts
                    if t.text in {"12", "14"}
                    and abs(t.cy - relay.box.top) <= 1.5 * self.unit
                    and -1 <= t.x0 - x <= 1.2 * self.unit
                ]
                if pins:
                    return relay, min(pins, key=lambda t: t.x0 - x).text
        return None

    def _coil(self, relay: Relay) -> tuple[Wire, Point] | None:
        """Провод от вывода A1 реле; None — к катушке ничего не подключено."""
        for wire in self.layout.wiring.wires:
            top, bottom = sorted((wire.a, wire.b), key=lambda p: p[1])
            if (
                wire.vertical
                and -0.6 * self.unit <= relay.coil_x - top[0] <= 0.8 * self.unit
                and -1 <= top[1] - relay.box.bottom <= self.unit
                and bottom[1] - top[1] > self.unit
            ):
                return wire, top
        return None

    # --- листы DI-xxxx ---

    def _read_columns(self) -> None:
        """Входы в столбцах: провод идёт от вывода «X1:3» в сторону от контроллера."""
        pins = [t for t in self.page.texts if not t.vertical and _COLUMN_PIN_RE.fullmatch(clean_code(t.text))]
        pairs: list[tuple[Text, Text]] = []
        for label in self.labels:
            near = [
                p
                for p in pins
                if 0 < p.cy - label.cy <= 6 * self.unit and abs(p.cx - label.cx) <= 9 * self.unit
            ]
            if near:
                pairs.append((label, min(near, key=lambda p: abs(p.cy - label.cy) + abs(p.cx - label.cx))))
            else:
                self._lose("no_wire", "У входа контроллера не найден провод: вход пропущен.", label)
        left = [pin.x1 for label, pin in pairs if pin.cx < label.cx]
        right = [pin.x0 for label, pin in pairs if pin.cx > label.cx]
        middle = (max(left, default=0.0), min(right, default=self.page.width))
        everything = self.layout.wiring
        wires = [w for w in everything.wires if not middle[0] < (w.a[0] + w.b[0]) / 2 < middle[1]]
        self.layout.wiring = Wiring(wires, everything.circles)
        for label, pin in pairs:
            module, model = self._module(label)
            channel = Channel(self.page, module or self.layout.own, model, label.text, clean_code(pin.text))
            near = [
                w
                for w in self.layout.wiring.wires
                if w.horizontal
                and min(w.a[0], w.b[0]) <= pin.x1 + self.unit
                and max(w.a[0], w.b[0]) >= pin.x0 - self.unit
                and label.cy < w.a[1] <= pin.bottom + self.unit
            ]
            if not near:
                self._lose("no_wire", "У входа контроллера не найден провод: вход пропущен.", label)
                continue
            wire = min(near, key=lambda w: abs(w.a[1] - pin.cy))
            origin = (min if pin.cx > label.cx else max)(wire.a, wire.b)
            net = self._trace(wire, origin)
            self._field(channel, net, origin)
            self.inputs.append(_Input(channel, net, net.wires, (wire, origin)))

    # --- полевая сторона ---

    def _place(self, circle: Circle) -> str:
        """Код шкафа, в рамке которого клемма; вне рамок — свой шкаф."""
        return self._code_at(circle.x, circle.y)

    def _code_at(self, x: float, y: float) -> str:
        """Код шкафа, в рамке которого точка; вне рамок — свой шкаф."""
        cabinet = self.layout.cabinet_at(x, y)
        return cabinet.code if cabinet else self.layout.own

    def _field(self, channel: Channel, net: Net, origin: Point) -> None:
        """Ближайшая по проводу клемма чужого шкафа, иначе вывод прибора, иначе последняя клемма своего."""
        for _, circle in net.circles:
            if self._place(circle) != self.layout.own:
                self._set_terminal(channel, circle)
                return
            strip, pin = self.layout.terminal(circle)
            channel.passed.append(f"{strip}:{pin}")
        ends = [
            (e, o) for _, e, o in net.ends if abs(e[0] - origin[0]) + abs(e[1] - origin[1]) > 1.2 * self.unit
        ]
        for end, other in ends:  # провод дошёл до контакта: клемма — по ту сторону промежутка
            circle = self._beyond(end, other)
            if circle is not None:
                self._set_terminal(channel, circle)
                return
        contact = self._contact(net)
        if contact and self._code_at(contact[0].box.x0, contact[0].box.top) != self.layout.own:
            relay, pin = contact
            self._set_device(channel, (relay.box.x0, relay.box.top), (relay.name, pin))
            return
        for end, _ in ends:
            device = self.layout.device_at(end, "-" + channel.module.rpartition("-")[2])
            if device:
                self._set_device(channel, end, device)
                return
        channel.link = next((link for end, other in ends if (link := self.layout.link_at(end, other))), "")
        if not channel.link and not channel.passed:  # провод дошёл до рамки шкафа, а клеммы нет
            for (x, y), (_, y0) in ends:
                cabinet = self.layout.cabinet_at(x, y + (self.unit if y > y0 else 0))
                if cabinet and cabinet.code != self.layout.own:
                    channel.cabinet, channel.description = cabinet.code, cabinet.description
                    return

    def _set_device(self, channel: Channel, place: Point, device: tuple[str, str]) -> None:
        """Записать прибор вместо клеммы; place — точка внутри рамки его шкафа."""
        cabinet = self.layout.cabinet_at(*place)
        channel.cabinet = cabinet.code if cabinet else self.layout.own
        channel.description = cabinet.description if cabinet else ""
        channel.strip, channel.terminal = device
        channel.doubts.append(Doubt.DEVICE)

    def _beyond(self, end: Point, other: Point) -> Circle | None:
        """Клемма чужого шкафа на продолжении провода за небольшим промежутком."""
        ahead = (end[0] - other[0], end[1] - other[1])
        length = (ahead[0] ** 2 + ahead[1] ** 2) ** 0.5
        if length < self.unit:  # засечка контакта, а не провод
            return self._level(end)
        way = (ahead[0] / length, ahead[1] / length)
        for circle in self.layout.wiring.circles:
            gap = (circle.x - end[0], circle.y - end[1])
            along, across = gap[0] * way[0] + gap[1] * way[1], gap[0] * way[1] - gap[1] * way[0]
            if 0 < along <= 6 * self.unit and abs(across) <= 2 and self._place(circle) != self.layout.own:
                return circle
        return None

    def _level(self, end: Point) -> Circle | None:
        """Клемма чужого шкафа на высоте засечки, которой кончается горизонтальный провод."""
        if self.in_row:
            return None
        near = [
            c
            for c in self.layout.wiring.circles
            if abs(c.x - end[0]) <= 6 * self.unit
            and 0 <= end[1] - c.y <= 1.2 * self.unit
            and self._place(c) != self.layout.own
        ]
        return min(near, key=lambda c: abs(c.x - end[0]) + abs(c.y - end[1])) if near else None

    def _set_terminal(self, channel: Channel, circle: Circle) -> None:
        """Записать полевую клемму."""
        cabinet = self.layout.cabinet_at(circle.x, circle.y)
        assert cabinet is not None  # клемма вне рамки считается своей
        channel.cabinet, channel.description = cabinet.code, cabinet.description
        channel.strip, channel.terminal = self.layout.terminal(circle)
        self.used.add(circle)

    # --- надписи ---

    def _texts(self) -> None:
        """Названия сигналов: соседние строки надписи — одно название, оно у ближайшего провода."""
        blocks: list[list[Text]] = []
        relays = {r.name.lstrip("-") for r in self.layout.relays}
        for text in sorted(self.page.texts, key=lambda t: (t.x0, t.top) if self.in_row else (t.top, t.x0)):
            if text.vertical != self.in_row or not self.layout.is_large(text):
                continue
            if text.text[0] in "=+-" or clean_code(text.text).lstrip("-") in relays:
                continue
            if not re.search(r"[^\W\d]", text.text) or _COLUMN_PIN_RE.fullmatch(clean_code(text.text)):
                continue
            if _MARK_RE.fullmatch(text.text) or _FRAME_RE.fullmatch(text.text):
                continue
            for block in blocks:
                last = block[-1]
                if self.in_row:
                    close = text.x0 - last.x0 <= 2.5 * self.unit
                    beside = text.top < last.bottom and last.top < text.bottom
                else:
                    close = text.top - last.top <= 2.8 * self.unit
                    beside = text.x0 < last.x1 and last.x0 < text.x1
                if close and beside:
                    block.append(text)
                    break
            else:
                blocks.append([text])
        left = [b for b in blocks if not self._assign(b, [(i, i.guide) for i in self.inputs])]
        # Название бывает и за клеммой чужого шкафа: там его ищут входы, оставшиеся без названия
        nameless = [i for i in self.inputs if not i.channel.text and i.start and i.channel.cabinet]
        further = [(i, self.layout.wiring.trace(*i.start).wires) for i in nameless if left and i.start]
        for block in left:
            if not self._assign(block, further):
                self.result.lost.append(
                    Lost(
                        "text",
                        "Надпись на листе входов не удалось отнести ни к одному сигналу. "
                        "Проверьте, не название ли это сигнала.",
                        f"{_words(block)}, {self.page.label}",
                    )
                )

    def _assign(self, block: Sequence[Text], guides: Sequence[tuple[_Input, Sequence[Wire]]]) -> bool:
        """Отдать надпись входу, чей провод ближе всего; False — рядом провода нет.

        Реле без провода под катушкой получает надпись, только если рядом с ней нет ничьего провода.
        """
        if self._gap(block, self.layout.wiring.wires) <= 2 * self.unit:
            guides = [(item, guide) for item, guide in guides if item.start]
        near = [(self._gap(block, guide), index) for index, (_, guide) in enumerate(guides)]
        gap, index = min(near, default=(self.page.width, 0))
        if gap > (4 if self.in_row else 2.5) * self.unit:
            return False
        channel = guides[index][0].channel
        channel.text = f"{channel.text} {_words(block)}".strip()
        return True

    def _gap(self, block: Sequence[Text], wires: Sequence[Wire]) -> float:
        """Расстояние от надписи до провода, идущего вдоль неё."""
        x0, x1 = min(t.x0 for t in block), max(t.x1 for t in block)
        top, bottom = min(t.top for t in block), max(t.bottom for t in block)
        gaps = [self.page.width]
        for wire in wires:
            if self.in_row and wire.vertical:
                low, high = sorted((wire.a[1], wire.b[1]))
                if min(high, bottom) - max(low, top) > self.unit:
                    gaps.append(max(x0 - wire.a[0], wire.a[0] - x1, 0.0))
            elif not self.in_row and wire.horizontal:
                low, high = sorted((wire.a[0], wire.b[0]))
                if min(high, x1) - max(low, x0) > self.unit:
                    gaps.append(max(top - wire.a[1], wire.a[1] - bottom, 0.0))
        return min(gaps)

    def _touches(self, text: Text, wire: Wire) -> bool:
        """Надпись стоит у провода: слева вплотную к вертикальному, над горизонтальным или на нём."""
        if text.vertical:
            low, high = sorted((wire.a[1], wire.b[1]))
            return wire.vertical and abs(text.x1 - wire.a[0]) <= 0.6 * self.unit and low <= text.cy <= high
        low, high = sorted((wire.a[0], wire.b[0]))
        y = wire.a[1]
        return wire.horizontal and low <= text.cx <= high and text.top <= y <= text.bottom + 0.8 * self.unit

    def _wire_number(self, item: _Input) -> None:
        """Номер провода: у нескольких номеров на пути — ближайший к полевому шкафу."""
        channel = item.channel
        found = [
            (order, text.text)
            for text in self.page.texts
            if text.vertical == self.in_row and self.layout.is_plain(text)
            if _WIRE_RE.fullmatch(text.text) and not _POTENTIAL_RE.fullmatch(text.text)
            for order, wire in enumerate(item.net.wires)
            if self._touches(text, wire) and not self._is_pin(text)
        ]
        if not found:
            return
        if self.in_row:
            channel.wire = max(found)[1]
            return
        # У горизонтального провода весь путь — один отрезок: берётся самый длинный номер, а не «9»
        channel.wire = max((number for _, number in found), key=len)

    def _is_pin(self, text: Text) -> bool:
        """Надпись — номер клеммы у кружка, а не провода."""
        return not text.vertical and any(
            0 <= text.x0 - c.x <= self.unit and abs(text.cy - c.y) <= 1.5 * self.unit
            for c in self.layout.wiring.circles
        )

    # --- питание шкафов и итог ---

    def _supplies(self) -> None:
        """Клеммы полевых шкафов, на которые подан «плюс» («W2.3+», «5+»)."""
        for text in self.page.texts:
            if not self.layout.is_plain(text) or not _POTENTIAL_RE.fullmatch(clean_code(text.text)):
                continue
            wire = next((w for w in self.layout.wiring.wires if self._touches(text, w)), None)
            if wire is None:
                continue
            net = self.layout.wiring.trace(wire, (text.cx if wire.horizontal else wire.a[0], text.cy))
            for _, circle in net.circles:
                cabinet = self.layout.cabinet_at(circle.x, circle.y)
                if cabinet is None or cabinet.code == self.layout.own or circle in self.used:
                    continue
                strip, pin = self.layout.terminal(circle)
                supply = Supply(
                    cabinet.code, cabinet.description, f"{strip}:{pin}", clean_code(text.text), self.page
                )
                if supply not in self.result.supplies:
                    self.result.supplies.append(supply)
                break

    def _judge(self, channel: Channel, wired: bool) -> None:
        """Сигнал, резерв или дубль, и что проверить; wired — к катушке реле подведён провод."""
        empty = not (channel.text or channel.terminal or channel.link or channel.cabinet)
        if _SPARE_RE.fullmatch(channel.text) or (empty and not wired):
            channel.kind = Kind.SPARE
            channel.doubts = []
            return
        if not channel.text and channel.link and not channel.relay:
            channel.kind = Kind.TWIN
            return
        doubts = channel.doubts
        if not channel.text:
            doubts.append(Doubt.NO_TEXT)
        if channel.link:
            doubts.append(Doubt.OTHER_SHEET)
        elif not channel.strip and not channel.terminal:
            if channel.passed:  # цепь кончается на клемме своего шкафа
                channel.cabinet = self.layout.own
                channel.strip, _, channel.terminal = channel.passed.pop().partition(":")
            else:
                doubts.append(Doubt.NO_FIELD)
        if channel.cabinet and Doubt.NO_FIELD not in doubts:
            if "?" in channel.terminal:
                doubts.append(Doubt.UNKNOWN_PIN)
            elif not channel.terminal:
                doubts.append(Doubt.NO_PIN)
            if channel.strip in {"", "-X"}:
                doubts.append(Doubt.NO_STRIP)
            if not channel.wire and channel.cabinet != self.layout.own:
                doubts.append(Doubt.NO_WIRE)
        if channel.contact == "12":
            doubts.append(Doubt.INVERTED)

    def _lose(self, code: str, message: str, label: Text) -> None:
        """Вход не разобран: в предупреждения."""
        self.result.lost.append(Lost(code, message, f"{label.text}, {self.page.label}", is_input=True))


def read_sheet(page: SignalPage) -> SheetResult:
    """Входы и питание шкафов листа; лист должен пройти is_input_sheet."""
    return _Reader(page).read()
