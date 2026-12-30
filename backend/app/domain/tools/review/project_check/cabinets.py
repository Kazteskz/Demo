"""Обозначения шкафов и адреса сети: один код у двух шкафов, разная нумерация одной установки, IP-адреса."""

import re
from collections import defaultdict
from collections.abc import Sequence

from app.domain.tools.review.project_check.letters import to_cyrillic, to_latin
from app.domain.tools.review.project_check.model import Finding, Level
from app.domain.tools.review.project_check.page import Page, Text

_CABINET_RE = re.compile(r"=\w+\+\w+")
_IN_TEXT_RE = re.compile(r"(=\w+)\+([A-Z]+?)([IVX]+|\d+)(?!\w)")
_NUMBER_RE = re.compile(r"(?:№|\bN[оo]?)\s*(\d+)")
_IP_RE = re.compile(r"(?<!\d)(?<!\d\.)(\d{1,3}(?:\.\d{1,3}){3})(?![\d.]*\d)")
_IP_BLANK_RE = re.compile(r"\d{1,3}\.\d{1,3}\.[xх]{3}\.[xх]{3}", re.IGNORECASE)


def _captions(page: Page) -> dict[str, list[tuple[str, Text]]]:
    """Коды шкафов на листе и подписи сразу под ними: код → (подпись, надпись кода)."""
    result: dict[str, list[tuple[str, Text]]] = defaultdict(list)
    flat = [t for t in page.texts if not t.vertical and not page.in_stamp(t)]
    for code in flat:
        if _CABINET_RE.fullmatch(to_latin(code.text)):
            under = [t for t in flat if abs(t.x0 - code.x0) < 3 and 0 < t.top - code.top < 16]
            if under:
                caption = min(under, key=lambda t: t.top)
                if not caption.text.startswith(("=", "+", "-")):
                    result[to_latin(code.text)].append((caption.text, code))
    return result


def check_captions(pages: Sequence[Page]) -> list[Finding]:
    """Один код шкафа подписан на листе как шкафы с разными номерами («шк. №1» и «шк. №2»)."""
    result = []
    for page in pages:
        for code, items in _captions(page).items():
            numbers = {
                m[1]: caption for caption, _ in items if (m := _NUMBER_RE.search(to_cyrillic(caption)))
            }
            if len(numbers) > 1:
                result.append(
                    Finding(
                        "Шкафы/один код",
                        Level.CRITICAL,
                        "Один код у двух разных шкафов",
                        f"{code}: {'; '.join(sorted(numbers.values()))}",
                        "Исправьте код одного из шкафов",
                        page.ref,
                        page.number,
                        tuple(text.box for _, text in items),
                    )
                )
    return result


def check_numbering(pages: Sequence[Page]) -> list[Finding]:
    """Шкафы одной установки с арабскими («+N52») и римскими («+NII») номерами: возможно, это одни шкафы.
    «+NX», «+NXX» — условный номер ещё не известного шкафа, а не римская цифра."""
    arabic: dict[tuple[str, str], set[str]] = defaultdict(set)
    roman: dict[tuple[str, str], list[tuple[str, Page, Text]]] = defaultdict(list)
    for page in pages:
        for text in page.texts:
            for function, letters, number in _IN_TEXT_RE.findall(to_latin(text.text)):
                code = f"{function}+{letters}{number}"
                if number.isdecimal():
                    arabic[function, letters].add(code)
                elif number.strip("X"):
                    roman[function, letters].append((code, page, text))
    result = []
    for group, items in roman.items():
        for code in sorted({code for code, _, _ in items}) if arabic[group] else ():
            _, page, text = next(item for item in items if item[0] == code)
            sheets = ", ".join(dict.fromkeys(p.ref or f"стр. {p.number}" for c, p, _ in items if c == code))
            known = ", ".join(sorted(arabic[group])[:8])
            advice = f"Листы: {sheets}. Есть и {known}: если это те же шкафы, обозначьте их одинаково"
            message = "Шкаф обозначен римской цифрой, а другие шкафы этой установки — арабскими"
            boxes = (text.box,)
            result.append(
                Finding("Шкафы/нумерация", Level.MAJOR, message, code, advice, page.ref, page.number, boxes)
            )
    return result


def check_addresses(pages: Sequence[Page]) -> list[Finding]:
    """IP-адреса: невозможные, повторённые на листе, из разных подсетей (к сведению) и незаполненные."""
    result = []
    for page in pages:
        found = [(ip, t) for t in page.texts for ip in _IP_RE.findall(t.text) if not ip.startswith("255.")]
        blank = [t for t in page.texts if _IP_BLANK_RE.search(t.text)]
        boxes = tuple(text.box for _, text in found)

        def add(
            rule: str, level: Level, message: str, value: str, advice: str, places: tuple, page=page
        ) -> None:
            """Замечание об адресах листа."""
            result.append(Finding(rule, level, message, value, advice, page.ref, page.number, places))

        for ip, text in found:
            if any(int(part) > 255 for part in ip.split(".")):
                add("Сеть/адрес", Level.MAJOR, "Невозможный IP-адрес", ip, "Числа — от 0 до 255", (text.box,))
        for ip in sorted({ip for ip, _ in found if sum(ip == other for other, _ in found) > 1}):
            places = tuple(text.box for other, text in found if other == ip)
            add(
                "Сеть/повтор",
                Level.INFO,
                "IP-адрес указан на листе дважды",
                ip,
                "Проверьте, один ли прибор",
                places,
            )
        nets = {ip.rpartition(".")[0] for ip, _ in found}
        if len(nets) > 1:
            value = ", ".join(sorted({ip for ip, _ in found}))
            advice = "Если приборы связаны напрямую, подсеть должна быть одна; через шлюз — может быть разной"
            add("Сеть/подсети", Level.INFO, "Адреса на листе из разных подсетей", value, advice, boxes)
        if blank:
            value = ", ".join(dict.fromkeys(t.text for t in blank))
            places = tuple(t.box for t in blank)
            add("Сеть/не заполнен", Level.INFO, "IP-адрес не заполнен", value, "Впишите адрес", places)
    return result


def check_cabinets(pages: Sequence[Page]) -> list[Finding]:
    """Все проверки шкафов и адресов."""
    return [*check_captions(pages), *check_numbering(pages), *check_addresses(pages)]
