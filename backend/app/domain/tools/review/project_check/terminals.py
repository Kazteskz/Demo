"""Листы «Ряды зажимов»: одна клемма у двух приборов, кабели ряда против кабельного журнала."""

import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.kj.text import strip_brackets
from app.domain.tools.kj.sks_scheme.journal import JournalCable
from app.domain.tools.review.project_check.letters import compare_key, to_latin
from app.domain.tools.review.project_check.model import Finding, Level
from app.domain.tools.review.project_check.page import Page, Text

_STRIP_RE = re.compile(r"=\w+\+\w+-X\w+")
_TERMINAL_RE = re.compile(r"[\w.:+-]+")
_CABLE_RE = re.compile(r"\(=[^)\s]+\)")
_TYPE_RE = re.compile(r"(\S.*?)\s+(\d+)\s*[xх×]\s*([\d.,]+)")
_SAME = 14.0  # надписи одной клеммы стоят в столбце шириной не больше, пт


@dataclass(frozen=True)
class Terminal:
    """Клемма ряда: номер, прибор шкафа, подключённый к ней («-A302.7-X1»), и вывод прибора."""

    strip: str
    number: str
    device: str
    pin: str
    page: Page
    text: Text


def _strip(page: Page) -> Text | None:
    """Обозначение ряда — крупная повёрнутая надпись «=X00+W1-X300» на листе «Ряды зажимов»."""
    if "рядызажимов" not in {compare_key(t.text) for t in page.texts}:
        return None
    found = [t for t in page.texts if t.vertical and _STRIP_RE.fullmatch(t.text)]
    return max(found, key=lambda t: t.x1 - t.x0, default=None)


def read_terminals(pages: Sequence[Page]) -> list[Terminal]:
    """Клеммы всех рядов. Номер клеммы — повёрнутая надпись того же кегля и на той же высоте, что имя ряда."""
    result = []
    for page in pages:
        strip = _strip(page)
        if strip is None:
            continue
        size = strip.x1 - strip.x0
        vertical = [t for t in page.texts if t.vertical and t is not strip]
        numbers = [
            t
            for t in vertical
            if abs(t.x1 - t.x0 - size) < 1
            and t.x0 > strip.x1
            and strip.top - 20 < t.cy < strip.bottom + 20
            and _TERMINAL_RE.fullmatch(t.text)
        ]
        for number in numbers:
            column = [
                t for t in vertical if t.bottom < number.top and -_SAME - 2 < t.cx - number.cx < _SAME / 2
            ]
            devices = [t for t in column if t.text.startswith("-")]
            device = max(devices, key=lambda t: t.bottom, default=None)
            pins = [t for t in column if device and t.bottom < device.top and abs(t.cx - device.cx) < 3]
            pin = max(pins, key=lambda t: t.bottom, default=None)
            result.append(
                Terminal(
                    strip.text,
                    number.text,
                    to_latin(device.text) if device else "",
                    pin.text if pin else "",
                    page,
                    number,
                )
            )
    return result


def _device(name: str) -> str:
    """Прибор без разъёма: «-A302.7-X1» → «-A302.7»."""
    return "-" + name.lstrip("-").partition("-")[0]


def check_terminals(terminals: Sequence[Terminal]) -> list[Finding]:
    """Клемма, к которой подключены модули двух разных мест («-A302.7» и «-A302.8»): номера задвоены.
    Два провода на клемме от реле, автомата и клеммника — обычная схема, это не замечание."""
    if not terminals:
        return [
            Finding(
                "Клеммы/нет",
                Level.INFO,
                "Листы «Ряды зажимов» не найдены: повторы клемм не проверены",
                "«Ряды зажимов»",
            )
        ]
    places: dict[tuple[str, str], list[Terminal]] = defaultdict(list)
    for item in terminals:
        places[item.strip, item.number].append(item)
    clashes: dict[tuple[str, str, int], list[Terminal]] = defaultdict(list)
    for (strip, _), items in places.items():
        modules = sorted({_device(i.device) for i in items if re.match(r"-A\d", i.device)})
        if len(modules) > 1:
            for item in items:
                clashes[strip, ", ".join(modules), item.page.number].append(item)
    return [
        Finding(
            "Клеммы/повтор",
            Level.CRITICAL,
            "Одни и те же клеммы подключены к двум модулям",
            f"{strip}: {', '.join(dict.fromkeys(i.number for i in items))} — {modules}",
            "Исправьте номера клемм одного из модулей",
            items[0].page.ref,
            number,
            tuple(item.text.box for item in items),
        )
        for (strip, modules, number), items in clashes.items()
    ]


def check_strip_cables(pages: Sequence[Page], cables: Sequence[JournalCable]) -> list[Finding]:
    """Кабели на листах рядов, которых нет в журнале или у которых там другая марка, число жил, сечение."""
    journal = {to_latin(cable.number): cable for cable in cables if not cable.second}
    result = []
    for page in pages if journal else ():
        if _strip(page) is None:
            continue
        flat = [t for t in page.texts if not t.vertical]
        for text in flat:
            if not _CABLE_RE.fullmatch(text.text):
                continue
            number = to_latin(strip_brackets(text.text))
            cable = journal.get(number)
            if cable is None:
                result.append(
                    Finding(
                        "Кабели/нет в журнале",
                        Level.MAJOR,
                        "Кабель есть на листе рядов зажимов, но не в кабельном журнале",
                        number,
                        "Добавьте кабель в журнал или исправьте номер",
                        page.ref,
                        page.number,
                        (text.box,),
                    )
                )
                continue
            right = [t for t in flat if abs(t.cy - text.cy) < 3 and 0 < t.x0 - text.x1 < 60]
            shown = next((m for t in right if (m := _TYPE_RE.match(t.text))), None)
            if shown is None:
                continue
            known = _TYPE_RE.match(f"{cable.brand} {cable.cores}")
            if known and [_plain(p) for p in shown.groups()] != [_plain(p) for p in known.groups()]:
                result.append(
                    Finding(
                        "Кабели/тип",
                        Level.MAJOR,
                        "Тип кабеля на листе рядов зажимов не такой, как в кабельном журнале",
                        f"{number}: на листе {shown[0]}, в журнале {cable.brand} {cable.cores}",
                        "Приведите к одному типу",
                        page.ref,
                        page.number,
                        (text.box,),
                    )
                )
    return result


def _plain(value: str) -> str:
    """Марка или сечение для сравнения: запятая — точкой, двойники букв не важны."""
    return compare_key(value.replace(",", ".").rstrip(".").replace(".", "p"))
