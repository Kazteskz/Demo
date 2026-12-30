"""Кабельный журнал тома (=KAB): жилы, длины, типы однотипных кабелей и оптические кольца."""

import re
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from app.domain.kj.text import strip_brackets
from app.domain.tools.kj.sks_scheme.journal import JournalCable
from app.domain.tools.review.project_check.letters import to_latin
from app.domain.tools.review.project_check.model import Finding, Level
from app.domain.tools.review.project_check.page import Page, Text

_RING_RE = re.compile(r"W(\d+)R\d+")
_PORT_RE = re.compile(r"(.+)-(CH\d)")
_FIBER_RE = re.compile(r"[-–]\s*([12])\s*Г\b")
_NUMBER_TAIL_RE = re.compile(r"\d+(?:[._]\d+)?\*{0,2}$")

_BOX = "оптические коробки"

type Report = Callable[[str, Level, str, str, str, JournalCable], None]


@dataclass(frozen=True)
class _Place:
    """Где кабель записан в журнале."""

    page: Page
    text: Text


def _places(pages: Sequence[Page], numbers: set[str]) -> dict[str, _Place]:
    """Места номеров кабелей на листах журнала."""
    found: dict[str, _Place] = {}
    for page in pages:
        if not page.ref.startswith("=KAB"):
            continue
        for text in page.texts:
            number = to_latin(strip_brackets(text.text))
            if number in numbers:
                found.setdefault(number, _Place(page, text))
    return found


def _cabinet(address: str) -> str:
    """Шкаф адреса: «=D02+U1-F601-CH1» → «=D02+U1»."""
    return address.partition("-")[0]


def _cores(value: str) -> int:
    """Число жил из «3x0,14+SH»; 0 — не распознано."""
    match = re.match(r"\d+", value)
    return int(match[0]) if match else 0


def _node(address: str) -> str:
    """Прибор кольца без порта. Оптические коробки — один узел: разъёмы A_PATCH и B_PATCH соединяет
    магистраль, которой в кольце нет."""
    if "PATCH" in to_latin(address).upper():
        return _BOX
    port = _PORT_RE.fullmatch(address)
    return port[1] if port else address


def is_new(cable: JournalCable) -> bool:
    """Новый кабель — со звёздочкой в номере."""
    return "*" in cable.number


def _check_rows(cables: Sequence[JournalCable], report: Report) -> None:
    """Каждый кабель: занятых жил не больше, чем есть; у нового — длина и оба конца."""
    for cable in cables:
        cores, used = _cores(cable.cores), _cores(cable.used)
        if 0 < cores < used:
            value = f"{cable.number}: жил {cores}, занято {used}"
            report("Кабели/жилы", Level.CRITICAL, "Занятых жил больше, чем есть в кабеле", value, "", cable)
        if "WOP" in cable.number:  # магистраль другого проекта: длину и концы ведут там
            continue
        if is_new(cable) and not cable.length:
            advice = "Впишите проектную длину"
            report("Кабели/длина", Level.MAJOR, "У нового кабеля нет длины", cable.number, advice, cable)
        if is_new(cable) and not (cable.source and cable.target):
            advice = "Заполните «Откуда» и «Куда»"
            report("Кабели/адрес", Level.MAJOR, "У нового кабеля нет адреса", cable.number, advice, cable)


def _check_repeats(cables: Sequence[JournalCable], report: Report) -> None:
    """Один номер у нескольких кабелей."""
    counts = Counter(cable.number for cable in cables)
    for cable in cables:
        if counts[cable.number] > 1:
            message = "Один номер у нескольких кабелей журнала"
            report("Кабели/повтор", Level.CRITICAL, message, cable.number, "Исправьте номер", cable)


def _check_replacements(cables: Sequence[JournalCable], report: Report) -> None:
    """Новый кабель той же марки, что существующие с такими же номерами, но жил меньше: у шины RS-485 так
    теряется провод GND. К сведению: причина бывает верной."""
    groups: dict[str, list[JournalCable]] = defaultdict(list)
    for cable in cables:
        groups[_NUMBER_TAIL_RE.sub("", cable.number)].append(cable)
    for items in groups.values():
        old = Counter((c.brand, c.cores) for c in items if not is_new(c))
        if not old or old.most_common(1)[0][1] < 3:
            continue
        brand, usual = old.most_common(1)[0][0]
        for cable in items:
            if is_new(cable) and cable.brand == brand and 0 < _cores(cable.cores) < _cores(usual):
                report(
                    "Кабели/меньше жил",
                    Level.INFO,
                    "У нового кабеля меньше жил, чем у существующих с такими же номерами",
                    f"{cable.number}: {brand} {cable.cores}, у существующих {usual}",
                    "Проверьте, хватает ли жил: для RS-485 нужен ещё провод GND",
                    cable,
                )


def _check_fibers(cables: Sequence[JournalCable], report: Report) -> None:
    """Оптика колец: внутри шкафа — один тип (1Г), между шкафами — другой (2Г). Замечание — на кабеле, который
    выбивается из порядка этого тома; если порядка нет, судить не о чем."""
    kinds: dict[bool, list[tuple[str, JournalCable]]] = defaultdict(list)
    for cable in cables:
        fiber = _FIBER_RE.search(cable.brand)
        if fiber and _RING_RE.search(cable.number):
            kinds[_cabinet(cable.source) == _cabinet(cable.target)].append((fiber[1], cable))
    for inside, items in kinds.items():
        usual, count = Counter(kind for kind, _ in items).most_common(1)[0]
        if count < 4 or count < len(items) * 0.8:
            continue
        where = "внутри шкафа" if inside else "между шкафами"
        for kind, cable in items:
            if kind != usual:
                report(
                    "Кабели/оптика",
                    Level.MAJOR,
                    f"Оптический кабель {where} не того типа, что остальные",
                    f"{cable.number}: {kind}Г, у остальных {usual}Г ({cable.source} → {cable.target})",
                    "Проверьте тип кабеля и длину к закупке",
                    cable,
                )


def _check_rings(cables: Sequence[JournalCable], report: Report) -> None:
    """Кольца W1R…, W2R…: порт занят одним кабелем, у прибора подключены оба порта, кольцо не распадается
    и обоими концами приходит на коммутатор."""
    rings: dict[str, list[JournalCable]] = defaultdict(list)
    for cable in cables:
        if match := _RING_RE.search(cable.number):
            rings[match[1]].append(cable)
    for name, items in rings.items():
        ports: dict[str, list[JournalCable]] = defaultdict(list)
        devices: dict[str, dict[str, JournalCable]] = defaultdict(dict)
        links: dict[str, set[str]] = defaultdict(set)
        for cable in items:
            for end in (cable.source, cable.target):
                ports[end].append(cable)
                if port := _PORT_RE.fullmatch(end):
                    devices[port[1]][port[2]] = cable
            first, second = _node(cable.source), _node(cable.target)
            links[first].add(second)
            links[second].add(first)
        for port, users in ports.items():
            if port and len(users) > 1:
                value = f"{port}: {', '.join(c.number for c in users)}"
                message = f"В кольце {name} к одному порту подключены два кабеля"
                report("Кольца/порт", Level.CRITICAL, message, value, "Исправьте адрес", users[1])
        for device, used in devices.items():
            if len(used) == 1:
                port, cable = next(iter(used.items()))
                message = f"В кольце {name} у терминала подключён только один порт: кольцо разорвано"
                report("Кольца/разрыв", Level.CRITICAL, message, f"{device}: только {port}", "", cable)
        _check_names(name, devices, report)
        if sum(not _PORT_RE.fullmatch(end) and _node(end) != _BOX for end in ports) < 2:
            message = f"Кольцо {name} не приходит на коммутатор двумя концами"
            report(
                "Кольца/разрыв", Level.CRITICAL, message, items[0].number, "Проверьте концы кольца", items[0]
            )
        reached, queue = set(), [next(iter(links))]
        while queue:
            node = queue.pop()
            if node not in reached:
                reached.add(node)
                queue += links[node]
        if lost := [node for node in links if node not in reached]:
            message = f"Кольцо {name} распадается на части"
            cable = next(c for c in items if lost[0] in (_node(c.source), _node(c.target)))
            report("Кольца/разрыв", Level.CRITICAL, message, ", ".join(lost[:5]), "", cable)


def _check_names(name: str, devices: dict[str, dict[str, JournalCable]], report: Report) -> None:
    """Терминал с другим числом цифр в обозначении, чем у остальных в кольце («-F01» среди «-F601»)."""
    sizes = {device: len(re.sub(r"\D", "", device.rpartition("-")[2])) for device in devices}
    if len(sizes) < 5:
        return
    usual, count = Counter(sizes.values()).most_common(1)[0]
    for device, size in sizes.items():
        if size != usual and count >= len(sizes) * 0.8:
            message = f"Обозначение терминала не такое, как у остальных в кольце {name}"
            cable = next(iter(devices[device].values()))
            report("Кольца/обозначение", Level.MAJOR, message, device, "Проверьте номер прибора", cable)


def check_cables(pages: Sequence[Page], cables: Sequence[JournalCable]) -> list[Finding]:
    """Замечания к журналу; второе соединение под тем же номером не считается отдельным кабелем."""
    if not cables:
        return [
            Finding(
                "Кабели/нет журнала",
                Level.INFO,
                "Кабельный журнал (=KAB) не найден: кабели и кольца не проверены",
                "«Перечень кабелей», «Кабельный журнал»",
            )
        ]
    rows = [cable for cable in cables if not cable.second]
    places = _places(pages, {to_latin(cable.number) for cable in rows})
    result: list[Finding] = []

    def report(rule: str, level: Level, message: str, value: str, advice: str, cable: JournalCable) -> None:
        """Замечание на строке кабеля в журнале."""
        place = places.get(to_latin(cable.number))
        where = (place.page.ref, place.page.number, (place.text.box,)) if place else ("", None, ())
        result.append(Finding(rule, level, message, value, advice, *where))

    for check in (
        _check_rows,
        _check_repeats,
        _check_replacements,
        _check_fibers,
        _check_rings,
    ):
        check(rows, report)
    return result
