"""Сборка «Сигналов из SAS»: все листы входов проекта, баланс входов и листы, которые в таблицу не попали."""

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.domain.tools.kj.dismantling.page import Page
from app.domain.tools.signals.sas_signals.links import LinkFollower
from app.domain.tools.signals.sas_signals.model import Channel, Doubt, Kind, Lost, SignalPage, Supply
from app.domain.tools.signals.sas_signals.sheet import is_input_sheet, read_sheet
from app.domain.tools.signals.sas_signals.transfer import mark_staying
from app.domain.tools.survey.survey_book.page import SUBSTATION_RE
from app.domain.tools.survey.survey_book.text import normalize_text

_TITLE_RE = re.compile(r"(?:ЦИФРОВ|ДИСКРЕТН|АНАЛОГОВ)\w+ (?:ВХОД|ВЫХОД)\w*(?: -[AА]\d+)?", re.IGNORECASE)

# Цепь кончается питанием шкафа: «+COM/4.1/W3.1+» — питание W3.1+ шкафа +W3
_SUPPLY_LINK_RE = re.compile(r"/W(\d+)\.\d+[+-]$")


@dataclass
class SignalProject:
    """Проект SAS: входы, питание шкафов, пропущенное и название ПС из штампа (None — не найдено)."""

    channels: list[Channel] = field(default_factory=list)
    supplies: list[Supply] = field(default_factory=list)
    lost: list[Lost] = field(default_factory=list)
    sheets: int = 0  # разобрано листов входов
    substation: str | None = None

    def of(self, kind: Kind) -> list[Channel]:
        """Входы одного вида в порядке листов."""
        return [c for c in self.channels if c.kind is kind]


def _stamp(page: Page) -> str:
    """Текст штампа одной строкой, буквы-двойники исправлены."""
    ordered = sorted(page.stamp, key=lambda t: (t.top, t.x0))
    return normalize_text(" ".join(t.text for t in ordered), full=True)


def _unread(page: Page, stamp: str) -> Lost | None:
    """Лист входов или выходов по штампу, который не разбирается; None — это другой лист."""
    title = _TITLE_RE.search(stamp)
    if title is None:
        return None
    value = f"{title[0]}, {page.label}"
    if "АНАЛОГ" in title[0].upper() or "ВЫХОД" in title[0].upper():
        return Lost(
            "not_input",
            "Листы выходов и аналоговых сигналов в таблицу не входят: переносятся только дискретные входы. "
            "Эти сигналы перенесите вручную.",
            value,
        )
    return Lost(
        "no_inputs_on_sheet",
        "Лист подписан как лист входов, но входов контроллера на нём не найдено. Проверьте его по проекту.",
        value,
    )


def is_broken(project: SignalProject) -> bool:
    """Испорчен шрифт PDF: вместо букв — «(cid:175)», названий сигналов не прочитать."""
    values = [c.text for c in project.channels] + [n.value for n in project.lost]
    return 10 * sum("(cid:" in v for v in values) > len(project.channels)


def _check_terminals(channels: Sequence[Channel]) -> None:
    """Пометить сигналы, у которых одна и та же полевая клемма."""
    places = Counter((c.cabinet, c.strip, c.terminal) for c in channels)
    for channel in channels:
        full = channel.cabinet and channel.strip and channel.terminal not in {"", "?"}
        if full and places[channel.cabinet, channel.strip, channel.terminal] > 1:
            channel.doubts.append(Doubt.SAME_TERMINAL)


def _cabinets_by_supply(project: SignalProject) -> None:
    """Найти шкаф сигнала, цепь которого уходит на питание другого шкафа: «…/W3.1+» → «=D00+W3».

    Код берётся из этого же проекта и только если шкаф с таким номером один."""
    known = {c.cabinet: c.description for c in project.channels if c.cabinet}
    for channel in project.of(Kind.SIGNAL):
        match = None if channel.cabinet else _SUPPLY_LINK_RE.search(channel.link)
        if match is None:
            continue
        codes = [code for code in known if code.endswith(f"+W{match[1]}")]
        if len(codes) == 1:
            channel.cabinet, channel.description = codes[0], known[codes[0]]
            channel.doubts.append(Doubt.BY_SUPPLY)


def extract(pages: Sequence[SignalPage]) -> SignalProject:
    """Все дискретные входы проекта. Каждая подпись входа — либо в channels, либо в lost."""
    project = SignalProject()
    names: Counter[str] = Counter()
    units: dict[int, float] = {}
    for item in pages:
        stamp = _stamp(item.page)
        if match := SUBSTATION_RE.search(stamp):
            names[match[1].strip()] += 1
        if not is_input_sheet(item):
            if lost := _unread(item.page, stamp):
                project.lost.append(lost)
            continue
        result = read_sheet(item)
        project.sheets += 1
        units[item.page.number] = result.unit
        project.channels += result.channels
        project.lost += result.lost
        project.supplies += result.supplies
        found = len(result.channels) + sum(bool(c.twin) for c in result.channels)
        if found + sum(n.is_input for n in result.lost) != result.labels:
            project.lost.append(
                Lost(
                    "balance",
                    "Число входов в таблице не равно числу входов на листе. Сверьте лист с таблицей.",
                    f"на листе {result.labels}, в таблице {found}, {item.page.label}",
                )
            )
    LinkFollower(pages, units).follow(project.channels)
    _check_terminals(project.of(Kind.SIGNAL))
    _cabinets_by_supply(project)
    mark_staying(project.channels)
    project.substation = names.most_common(1)[0][0] if names else None
    return project
