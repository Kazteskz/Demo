"""Кабели SAS: находки разных листов об одном кабеле — в одну запись, расхождения — в лог.

Каждое поле берётся из источника с наивысшим приоритетом, где оно есть (_PRIORITY).
"""

import re
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from app.domain.tools.kj.dismantling import tables
from app.domain.tools.kj.dismantling.address import cabinet_key, cable_key, cable_tail, split_ends
from app.domain.tools.kj.dismantling.drawing import PARTIAL, Devices, read_scheme
from app.domain.tools.kj.dismantling.found import Event, Findings, Found
from app.domain.tools.kj.dismantling.page import Kind, Page
from app.domain.tools.kj.dismantling.rings import RING_RE, read_terminals, ring_ends
from app.domain.tools.kj.sks_scheme.links import natural_key

UNCERTAIN = "(уточн.)"  # пометка типа и сечения, которых в SAS нет
# Журнал и «Информация о кабеле» равноценны (ТЗ, 3.2); адреса журнала короче, поэтому он первый
_PRIORITY = (Kind.JOURNAL, Kind.SPEC, Kind.STRIP, Kind.RING, Kind.SCHEME, Kind.BOM)
# Семейство номеров одного назначения: «=D00-WA» у «=D00-WA117», «=DC-W» у «=DC-W132»; у «=D00-W260» его нет
_FAMILY_RE = re.compile(r"^(=[A-Z0-9]+-W[A-Z]+|=(?:DC|AC)-W|=[A-Z0-9]+-W\d+R)\d+$")


@dataclass
class SasCable:
    """Кабель старого проекта: поля КЖ, ключи шкафов на концах (по всем источникам — ends) и источники."""

    number: str
    brand: str = ""
    cores: str = ""
    used: int | None = None
    source: str = ""
    target: str = ""
    length: float | None = None
    cabinets: tuple[str, ...] = ()
    places: list[str] = field(default_factory=list)  # «Кабельный журнал, стр. 192»
    uncertain: bool = False

    @property
    def key(self) -> str:
        """Ключ сравнения номеров."""
        return cable_key(self.number)


@dataclass
class SasProject:
    """Старый проект: кабели в естественном порядке номеров, подписи шкафов, «в консервации», лог, листы."""

    cables: list[SasCable]
    captions: dict[str, str]
    mothballed: set[str]
    events: list[Event]
    pages: dict[Kind, int]


def read_pages(pages: Sequence[Page]) -> Findings:
    """Находки со всех листов SAS."""
    result = Findings()
    devices = Devices(pages)
    for page in pages:
        if page.kind is not Kind.OTHER:
            result.pages[page.kind] = result.pages.get(page.kind, 0) + 1
        if page.kind is Kind.SCHEME:
            found, captions, events = read_scheme(page)
            for key, text in captions.items():
                if text and len(text) > len(result.captions.get(key, "")):
                    result.captions[key] = text
        elif page.kind is Kind.BOM:
            found, events = tables.read_bom(page, devices)
        elif page.kind in _READERS:
            found, events = _READERS[page.kind](page)
        else:
            if page.kind is Kind.PATCH:
                result.mothballed |= _mothballed(page)
            continue
        result.found += found
        result.events += events
    result.found += ring_ends(result.found, read_terminals(pages))
    return result


_READERS = {Kind.JOURNAL: tables.read_journal, Kind.SPEC: tables.read_spec, Kind.STRIP: tables.read_strip}


def _mothballed(page: Page) -> set[str]:
    """Коробки листа с пометкой «В консервации» под кодом: ключи шкафов."""
    marks = [t for t in page.texts if "КОНСЕРВАЦ" in t.text.upper()]
    codes = [t for t in page.texts if t.text.startswith(("=", "+"))]
    result: set[str] = set()
    for mark in marks:
        above = [c for c in codes if c.top < mark.top and abs(c.x0 - mark.x0) < 40]
        if above:
            code = max(above, key=lambda c: c.top).text
            result.add(cabinet_key(code if code.startswith("=") else page.function + code))
    return result


def _best[T](items: Sequence[Found], value: Callable[[Found], T]) -> T | None:
    """Первое непустое значение по приоритету источников."""
    for kind in _PRIORITY:
        for item in items:
            if item.kind is kind and (got := value(item)):
                return got
    return None


def _used(items: Sequence[Found], cores: str) -> tuple[int | None, bool]:
    """Использованных жил; (None, True) — по рядам зажимов видна только часть.

    На рядах зажимов считаются крестики каждого шкафа отдельно (кабель виден с двух сторон). Если найдено не
    больше половины жил, остальные подключены мимо зажимов, и число было бы неверным.
    """
    exact = _best([i for i in items if i.kind in (Kind.JOURNAL, Kind.SPEC)], lambda i: i.used)
    if exact:
        return exact, False
    by_strip: dict[str, int] = defaultdict(int)
    for item in items:
        if item.kind is Kind.STRIP and item.used:
            by_strip[item.strip] += item.used
    if not by_strip:
        return None, False
    count = max(by_strip.values())
    total = re.match(r"\d+", cores)
    if total and count * 2 <= int(total[0]):
        return None, True
    return count, False


def _sides(items: Sequence[Found]) -> tuple[list[str], list[str], Kind | None]:
    """Адреса концов из лучшего источника, где видны оба; нет такого — где виден хотя бы один."""
    for both in (True, False):
        for kind in _PRIORITY:
            same = [
                i
                for i in items
                if i.kind is kind and (bool(i.left and i.right) if both else i.left or i.right)
            ]
            if same:
                # Одинаковые схемы одного кабеля не складываются: на схеме он бывает подписан дважды
                same = same[:1] if kind is Kind.SCHEME else same
                return [a for i in same for a in i.left], [a for i in same for a in i.right], kind
    return [], [], None


def _location(key: str) -> str:
    """Шкаф без функции: «=W00+N52» и «=D00+N52» — «+N52», «=ZVN» — «+ZVN»."""
    return key[key.find("+") :] if "+" in key else "+" + key.lstrip("=")


def _compare(number: str, items: Sequence[Found], main: Kind, keys: set[str]) -> list[Event]:
    """Расхождения других источников с выбранными концами и типов между собой."""
    events: list[Event] = []
    for item in items:
        other = {cabinet_key(a) for a in (*item.left, *item.right)}
        if item.kind is main or not other or other <= keys:
            continue
        same_place = {_location(k) for k in other} <= {_location(k) for k in keys}
        events.append(
            Event(
                number,
                item.label,
                "Листы SAS расходятся, куда идёт кабель: взят более надёжный источник, проверьте адреса.",
                warning=not same_place,
                detail=f"здесь {', '.join(sorted(other))}; взято «{main.value}»: {', '.join(sorted(keys))}",
            )
        )
    types = {(i.brand, i.cores): i for i in items if i.brand and i.cores and i.kind is not Kind.BOM}
    if len(types) > 1:
        text = "; ".join(f"{b} {c} ({i.kind.value})" for (b, c), i in types.items())
        message = "Тип или сечение кабеля на листах SAS разные: взято первое из указанных."
        events.append(Event(number, "", message, detail=text))
    return events


def _merge(items: Sequence[Found]) -> tuple[SasCable, list[Event]]:
    """Одна запись из находок об одном кабеле."""
    items = sorted(items, key=lambda i: (_PRIORITY.index(i.kind), i.page))
    number = items[0].number
    left, right, kind = _sides(items)
    events: list[Event] = []
    a, b = split_ends(left, right)
    # На рядах зажимов «Откуда» — всегда сам ряд. Внутри шкафа и между шкафами по порядку: сначала прибор и W1
    if kind is Kind.STRIP and left and right:
        near, far = cabinet_key(left[0]), cabinet_key(right[0])
        if near == far or (far < near and _location(far)[:2] == _location(near)[:2]):
            a, b = b, a
        elif number.startswith(("=DC-", "=AC-")) and _location(far)[:2] != _location(near)[:2]:
            # питание приходит на ряд зажимов
            a, b = b, a
    cores = _best(items, lambda i: i.cores) or ""
    used, partial = _used(items, cores)
    if partial:
        events.append(
            Event(
                number,
                "",
                "На рядах зажимов видно не больше половины жил кабеля, остальные подключены мимо них: число "
                "использованных жил не указано, уточните.",
            )
        )
    cabinets = tuple(dict.fromkeys(cabinet_key(x) for x in (*left, *right)))
    if kind is not None:
        events += _compare(number, items, kind, set(cabinets))
    places = dict.fromkeys(f"{i.kind.value}, стр. {i.page}" for i in items)
    cable = SasCable(
        number,
        _best(items, lambda i: i.brand) or "",
        cores,
        used,
        a,
        b,
        _best(items, lambda i: i.length),
        cabinets,
        list(places),
    )
    return cable, events


def _is_typo(wrong: str, right: str) -> bool:
    """Номера отличаются одним лишним или пропущенным знаком после «W»: «W11147/1» и «W1147/1»."""
    long, short = (wrong, right) if len(wrong) > len(right) else (right, wrong)
    head = short.rfind("-W")
    if len(long) != len(short) + 1 or head < 0 or long[: head + 2] != short[: head + 2]:
        return False
    return any(long[:i] + long[i + 1 :] == short for i in range(head + 2, len(long)))


def _scheme_alias(items: Sequence[Found], known: dict[str, list[Found]]) -> tuple[str, bool] | None:
    """Настоящий номер кабеля, который есть только на схеме, и опечатка ли это; None — номер самостоятельный.

    «=D00+W2-W1140» и «=D00+W329» — номера «=D00-W1140» и «=D00-W329» в другой записи; «=D00-W11147/1» —
    опечатка в «=D00-W1147/1», если шкафы на концах те же.
    """
    key = cable_key(items[0].number)
    for short in (re.sub(r"\+[^-]+-", "-", key), key.replace("+", "-", 1)):
        if short != key and short in known:
            return short, False
    ends = {cabinet_key(a) for i in items for a in (*i.left, *i.right)}
    for other, found in known.items():
        same_page = any(i.kind is Kind.SCHEME and i.page == items[0].page for i in found)
        other_ends = {cabinet_key(a) for i in found for a in (*i.left, *i.right)}
        if not same_page and _is_typo(key, other) and ends and ends <= other_ends:
            return other, True
    return None


def _by_analogy(cables: Sequence[SasCable]) -> list[Event]:
    """Тип кабеля, которого нет в SAS, — как у однотипных номеров, если у них он один («=D00-WA117» — как у
    остальных «=D00-WA…»), с пометкой «(уточн.)»; у кабелей кольца — без неё: кольцо собрано одним кабелем.

    Не нашлось — только пометка.
    """
    families: dict[str, set[tuple[str, str]]] = defaultdict(set)
    for cable in cables:
        match = _FAMILY_RE.match(cable.key)
        if match and cable.brand and cable.cores:
            families[match[1]].add((cable.brand, cable.cores))
    ring_used = {RING_RE.search(c.key)[1]: c.used for c in cables if RING_RE.search(c.key) and c.used}  # type: ignore[index]
    events: list[Event] = []
    for cable in cables:
        if cable.brand and (cable.cores or cable.length is not None):
            continue
        match = _FAMILY_RE.match(cable.key)
        types = families.get(match[1], set()) if match else set()
        ring = RING_RE.search(cable.key)
        if not cable.brand and not cable.cores and len(types) == 1:
            cable.brand, cable.cores = next(iter(types))
            if ring:
                cable.used = cable.used or ring_used.get(ring[1])
                message = "Типа кабеля в SAS нет: взят как у остальных кабелей этого кольца."
                events.append(Event(cable.number, "", message, warning=False))
                continue
            cable.brand, cable.cores = f"{cable.brand} {UNCERTAIN}", f"{cable.cores} {UNCERTAIN}"
            message = f"Типа и сечения в SAS нет: взяты как у однотипных кабелей, с пометкой «{UNCERTAIN}»."
        else:
            missing = "типа" if cable.cores else "сечения" if cable.brand else "типа и сечения"
            cable.brand = cable.brand or UNCERTAIN
            message = f"В SAS нет {missing} кабеля: впишите в таблицу проверки."
        cable.uncertain = True
        events.append(Event(cable.number, "", message))
    return events


def build_project(pages: Sequence[Page]) -> SasProject:
    """Все кабели старого проекта по листам SAS."""
    findings = read_pages(pages)
    groups: dict[str, list[Found]] = defaultdict(list)
    events = list(findings.events)
    for item in findings.found:
        if any(c.isalnum() for c in cable_tail(item.number)):
            groups[cable_key(item.number)].append(item)
        else:
            message = "В SAS у кабеля неполный номер: в таблицу не попал, найдите его на листе."
            ends = " → ".join("; ".join(side) for side in (item.left, item.right))
            events.append(Event("", item.label, message, detail=f"{item.number} {ends}".strip()))
    known = {key: g for key, g in groups.items() if any(i.kind is not Kind.SCHEME for i in g)}
    for key in [k for k in groups if k not in known]:
        alias = _scheme_alias(groups[key], known)
        if alias is None:
            continue
        real, typo = alias
        items = groups.pop(key)
        name = known[real][0].number
        message = (
            "На схеме кабельных связей номер кабеля с опечаткой: отнесён к кабелю с теми же шкафами."
            if typo
            else "На схеме кабельных связей номер кабеля записан иначе."
        )
        detail = f"на схеме «{items[0].number}»"
        events.append(Event(name, items[0].label, message, typo, detail))
        groups[real] += items
    cables: list[SasCable] = []
    for items in groups.values():
        cable, problems = _merge(items)
        cables.append(cable)
        events += problems
    cables.sort(key=lambda c: natural_key(c.key))
    # Оба конца видны в другом источнике — неполная схема не важна
    whole = {c.key for c in cables if c.source and c.target}
    events = [e for e in events if not (e.message == PARTIAL and cable_key(e.number) in whole)]
    events += _by_analogy(cables)
    return SasProject(cables, findings.captions, findings.mothballed, events, findings.pages)
