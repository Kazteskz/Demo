"""Переход по стрелкам на другие листы: от «34.3/3601» — к полевой клемме на листе 34.

Стрелки EPLAN парные: на листе 48 — «34.3/3601», на листе 34 ей отвечает «3601/48.3». Путь продолжается
только от ответной стрелки: то же имя цепи и ссылка назад на исходный лист. Нет её — остаётся
Doubt.OTHER_SHEET.

Цепь, которая не выходит из старых шкафов SAS («W1 готов»: выход одного контроллера — вход другого), получает
клемму самого шкафа SAS, и transfer отмечает её как внутреннюю.
"""

import re
from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass

from app.domain.tools.kj.dismantling.page import Page
from app.domain.tools.signals.sas_signals.layout import Layout
from app.domain.tools.signals.sas_signals.model import Channel, Doubt, Kind, SignalPage
from app.domain.tools.signals.sas_signals.transfer import is_control_supply, racks_of
from app.domain.tools.signals.sas_signals.wires import Circle, Net, Point, Wire
from app.domain.tools.survey.survey_book.text import clean_code

_REF_RE = re.compile(r"(\d[\w.]*)\.(\d+)")  # «34.3», «11.a.5»: лист и колонка
_PLACE_RE = re.compile(r"(=\w+)?(\+\w*)")  # «+W1», «=D40+S1»
# Питание самих шкафов SAS («W2.3+»): шина расходится по всем шкафам, первая клемма на ней — не клемма сигнала
_SUPPLY_RE = re.compile(r"W\d+\.\d+[+-]?")
_NUMBER_RE = re.compile(r"(?=.*\d)[^\s:?]+")
_DEPTH = 4  # больше листов подряд цепь сигнала не проходит


@dataclass(frozen=True)
class Link:
    """Разобранная ссылка; function и location пустые — тот же шкаф."""

    function: str
    location: str
    sheet: str
    column: str
    name: str  # имя цепи: «3601», «MAIN1»


@dataclass(frozen=True)
class _Arrow:
    """Стрелка на листе: конец провода со ссылкой."""

    link: Link
    wire: Wire
    end: Point


@dataclass(frozen=True)
class _Found:
    """Полевая клемма на другом листе; sure — к ней подписан провод с именем цепи или она одна."""

    cabinet: str
    description: str
    strip: str
    terminal: str
    wire: str
    sure: bool
    inside: bool = False  # цепь не выходит из шкафов SAS


def parse_link(text: str) -> Link | None:
    """«+W1/31.2/MAIN1», «3601/48.3» → Link; None — нет листа или имени цепи."""
    function = location = sheet = column = ""
    names: list[str] = []
    for part in text.split("/"):
        code = clean_code(part)
        if match := _PLACE_RE.fullmatch(code):
            function, location = match[1] or "", match[2]
        elif not sheet and (match := _REF_RE.fullmatch(part)):
            sheet, column = match[1], match[2]
        elif code:
            names.append(code)
    return Link(function, location, sheet, column, names[0]) if sheet and len(names) == 1 else None


def _column(page: Page, x: float) -> str:
    """Колонка листа («3») по цифрам верхней рамки; не найдены — пусто."""
    marks = [t for t in page.texts if not t.vertical and re.fullmatch(r"\d", t.text)]
    if not marks:
        return ""
    top = min(t.top for t in marks)
    return min((t for t in marks if t.top - top < 2), key=lambda t: abs(t.cx - x)).text


class LinkFollower:
    """Проход по стрелкам листов проекта; units — высота подписи входа на разобранных листах (по номеру)."""

    def __init__(self, pages: Sequence[SignalPage], units: Mapping[int, float]) -> None:
        self._units = units
        self._pages: dict[tuple[str, str, str], list[SignalPage]] = {}  # номера листов бывают повторены
        for item in pages:
            if item.page.sheet:
                self._pages.setdefault(self._key(item.page), []).append(item)
        self._sheets: dict[int, tuple[Layout, list[_Arrow]]] = {}

    @staticmethod
    def _key(page: Page) -> tuple[str, str, str]:
        """Адрес листа: функция, место, номер."""
        return page.function, page.location, page.sheet

    def follow(self, channels: Sequence[Channel]) -> None:
        """Найти клеммы сигналов, цепь которых ушла на другой лист; у найденных сомнение снимается."""
        racks = racks_of(channels)
        for channel in channels:
            if channel.kind is not Kind.SIGNAL or not channel.link or channel.terminal:
                continue
            unit = self._units.get(channel.page.number)
            own = racks | {channel.page.function + channel.page.location}
            found = self._go(channel.page, channel.link, own, unit, set()) if unit else None
            # Питание управления не внутреннее, даже если дальше шкафа SAS его проследить не удалось
            if found is not None and not (found.inside and is_control_supply(channel.text)):
                _write(channel, found)

    def _sheet(self, item: SignalPage, scale: float) -> tuple[Layout, list[_Arrow]]:
        """Разметка листа и его стрелки; scale — высота обычной надписи (на листе может не быть входов)."""
        page = item.page
        if page.number not in self._sheets:
            layout = Layout(page, item.circles, self._units.get(page.number, scale), item.slants)
            arrows = [
                _Arrow(link, wire, end)
                for wire, end in layout.wiring.free_ends()
                if (link := parse_link(layout.link_at(end, wire.other(end))))
            ]
            self._sheets[page.number] = layout, arrows
        return self._sheets[page.number]

    def _go(
        self, page: Page, text: str, own: AbstractSet[str], unit: float, seen: set[tuple[int, str]]
    ) -> _Found | None:
        """Клемма вне шкафов own за ссылкой text листа page; seen — пройденные ссылки."""
        link = parse_link(text)
        if link is None or _SUPPLY_RE.fullmatch(link.name) or len(seen) >= _DEPTH:
            return None
        key = (link.function or page.function, link.location or page.location, link.sheet)
        found: set[_Found] = set()
        for target in self._pages.get(key, []):
            if (target.page.number, link.name) in seen:
                continue
            layout, arrows = self._sheet(target, unit)
            answers = [a for a in arrows if a.link.name == link.name and _leads_to(a.link, page, target.page)]
            exact = [a for a in answers if _column(target.page, a.end[0]) == link.column]
            for arrow in exact or answers:
                passed = seen | {(target.page.number, link.name)}
                if terminal := self._terminal(target.page, layout, arrow, own, unit, passed):
                    found.add(terminal)
        return found.pop() if len(found) == 1 else None

    def _terminal(
        self,
        page: Page,
        layout: Layout,
        arrow: _Arrow,
        own: AbstractSet[str],
        unit: float,
        seen: set[tuple[int, str]],
    ) -> _Found | None:
        """Полевая клемма по проводу от стрелки, иначе — дальше по следующей стрелке.

        Нет ни того ни другого, и цепь не выходит из шкафа SAS, — его клемма."""

        def place(x: float, y: float) -> str:
            cabinet = layout.cabinet_at(x, y)
            return cabinet.code if cabinet else page.function + page.location

        net = layout.wiring.trace(arrow.wire, arrow.end, lambda circle: place(circle.x, circle.y) not in own)
        circles = [circle for _, circle in net.circles if place(circle.x, circle.y) not in own]
        if circles:
            numbers = [_number(layout, net, circle) for circle in circles]
            named = arrow.link.name in numbers
            index = numbers.index(arrow.link.name) if named else 0
            cabinet = layout.cabinet_at(circles[index].x, circles[index].y)
            return _Found(
                place(circles[index].x, circles[index].y),
                cabinet.description if cabinet else "",
                *layout.terminal(circles[index]),
                numbers[index] or arrow.link.name,
                named or len(circles) == 1,
            )
        inside = bool(net.circles)
        for _, end, other in net.ends:
            text = "" if end == arrow.end else layout.link_at(end, other)
            if text and (found := self._go(page, text, own, unit, seen)):
                return found
            link = parse_link(text)
            supply = link is not None and _SUPPLY_RE.fullmatch(link.name) is not None
            inside = inside and (supply if text else place(*end) in own)
        if not inside:
            return None
        circle = net.circles[0][1]
        cabinet = layout.cabinet_at(circle.x, circle.y)
        return _Found(
            place(circle.x, circle.y),
            cabinet.description if cabinet else "",
            *layout.terminal(circle),
            _number(layout, net, circle) or arrow.link.name,
            sure=True,
            inside=True,
        )


def _leads_to(link: Link, page: Page, current: Page) -> bool:
    """Ссылка листа current ведёт на лист page."""
    return (link.function or current.function, link.location or current.location, link.sheet) == (
        page.function,
        page.location,
        page.sheet,
    )


def _number(layout: Layout, net: Net, circle: Circle) -> str:
    """Номер, подписанный у провода, который приходит на клемму; нет — пусто."""
    near = [
        w
        for w in net.wires
        if any(
            abs(x - circle.x) + abs(y - circle.y) <= 2 * circle.radius + layout.unit for x, y in (w.a, w.b)
        )
    ]
    for text in layout.page.texts:
        number = text.vertical and layout.is_plain(text) and _NUMBER_RE.fullmatch(text.text)
        if number and any(layout.touches(text, wire) for wire in near):
            return clean_code(text.text)
    return ""


def _write(channel: Channel, found: _Found) -> None:
    """Записать найденную клемму и что в ней проверить."""
    channel.cabinet, channel.description = found.cabinet, found.description
    channel.strip, channel.terminal = found.strip, found.terminal
    channel.wire = channel.wire or found.wire
    channel.followed = True
    channel.doubts = [d for d in channel.doubts if d not in {Doubt.OTHER_SHEET, Doubt.NO_WIRE, Doubt.NO_PIN}]
    if not found.sure:
        channel.doubts.append(Doubt.BY_LINK)
    if not found.terminal:
        channel.doubts.append(Doubt.NO_PIN)
    if found.strip in {"", "-X"} and Doubt.NO_STRIP not in channel.doubts:
        channel.doubts.append(Doubt.NO_STRIP)
