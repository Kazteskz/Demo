"""Помещения шкафов: что о них сказано в самом PDF (перечни панелей, подписи на схемах) и правила по коду.

Код говорит напряжение и вид шкафа, но не всегда помещение: одинаковые «=E01+U1» на одних ПС стоят в ОПУ,
на других — в релейном щите. Поэтому сначала берутся данные проекта, а выбор только по коду отмечается
словом «проверить».
"""

import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from app.domain.tools.survey.survey_book.page import CABINET_RE, Kind, Page, Word, joined, text_lines
from app.domain.tools.survey.survey_book.rules import SurveyRules
from app.domain.tools.survey.survey_book.text import clean_code, code_key, normalize_text

CHECK = "по коду — проверить"
BY_CODE = "по коду"
_LIST_RE = re.compile(r"ПЕРЕЧЕНЬ\s+ПАНЕЛЕЙ\s+(ОПУ|РЩ)\b")
_SWITCHGEAR_RE = re.compile(r"\b(ЗРУ|КРУН?)[-\s]*(6|10)\s*кВ")
_SWITCHGEAR_ROOM_RE = re.compile(r"(?:ЗРУ|КРУ)-(6|10)кВ")
_SPLIT_RELAY_RE = re.compile(r"РЩ-\d+")  # РЩ, разделённый по напряжению: «РЩ-110», «РЩ-220»
_PANEL_CODE_RE = re.compile(r"=[A-Z]\d{2,3}[A-Z]?\+[UWN]")
# Начало кода шкафа, набранного в перечне по кускам: «=E», «=E 0», «=E 0 1 +»
_CODE_START_RE = re.compile(r"=(?:[A-Z](?:\d{1,3}(?:[A-Za-z]?(?:\+(?:[A-Z][A-Z0-9]*)?)?)?)?)?")
_CODE_GAP = 14.0  # куски одного кода в строке перечня, пт
_SAME_LETTER = 3  # подписанных шкафов того же напряжения, чтобы отнести к ним неподписанный


@dataclass(frozen=True)
class PanelList:
    """Лист «Перечень панелей ОПУ/РЩ»: щит, страница и коды (пусто — перечень вставлен картинкой)."""

    room: str
    page: int
    codes: frozenset[str]


@dataclass
class RoomEvidence:
    """Что PDF говорит о помещениях: перечни панелей, подписи рамок {код: (текст, страница)}, названия РУ."""

    lists: list[PanelList] = field(default_factory=list)
    captions: dict[str, tuple[str, int]] = field(default_factory=dict)
    switchgear: Counter[tuple[str, str]] = field(default_factory=Counter)


@dataclass(frozen=True)
class RoomChoice:
    """Помещение шкафа и откуда оно взято; check — выбрано только по коду, нужно проверить."""

    room: str
    source: str
    check: bool = False


def line_codes(line: Sequence[Word]) -> Iterable[tuple[str, Word, Word]]:
    """Коды шкафов строки перечня с первым и последним словом; код из кусков («=E 0 1 +U1») собирается."""
    for index, word in enumerate(line):
        if not word.text.startswith("="):
            continue
        text, last = clean_code(word.text), word
        for part in line[index + 1 :]:
            longer = text + clean_code(part.text)
            if part.x0 - last.x1 > _CODE_GAP or not (
                _CODE_START_RE.fullmatch(longer) or CABINET_RE.fullmatch(longer)
            ):
                break
            text, last = longer, part
        match = CABINET_RE.match(text)
        if match:
            yield code_key(match.group(0)), word, last


def is_panel_list(page: Page) -> bool:
    """Лист «Перечень панелей …» (узнаётся по названию в штампе)."""
    return page.kind is Kind.OTHER and "ПЕРЕЧЕНЬ ПАНЕЛЕЙ" in page.stamp.title.upper()


def read_lists(pages: Sequence[Page]) -> list[PanelList]:
    """Перечни панелей ОПУ и РЩ: листы узнаются по названию в штампе."""
    result: list[PanelList] = []
    for page in pages:
        match = _LIST_RE.search(page.stamp.title.upper())
        if match and page.kind is Kind.OTHER:
            codes = {code for line in text_lines(page.words) for code, _, _ in line_codes(line)}
            result.append(PanelList(match.group(1), page.number, frozenset(codes)))
    return result


def read_switchgear(pages: Sequence[Page]) -> Counter[tuple[str, str]]:
    """Как проект называет РУ 6 и 10 кВ: {(«ЗРУ», «6»): сколько раз}. КРУН — то же, что КРУ."""
    found: Counter[tuple[str, str]] = Counter()
    for page in pages:
        for line in text_lines(page.words):
            for name, voltage in _SWITCHGEAR_RE.findall(normalize_text(joined(line), full=True)):
                found["ЗРУ" if name == "ЗРУ" else "КРУ", voltage] += 1
    return found


class RoomFinder:
    """Помещения всех шкафов одного проекта."""

    def __init__(self, evidence: RoomEvidence, rules: SurveyRules, codes: Iterable[str]) -> None:
        self._rules = rules
        self._lists = evidence.lists
        self._switchgear = evidence.switchgear
        self._captions = {
            key: (room, page)
            for key, (text, page) in evidence.captions.items()
            if (room := rules.caption_room(text))
        }
        keys = [code_key(code) for code in codes]
        cells = {key[1] for key in keys if re.match(r"=[KL]\d+\+[SQ]", key)}
        self._only_6kv = cells == {"L"}
        # РЩ-110 и РЩ-220 различаются, только если так подписаны шкафы и нет общего перечня «панелей РЩ»
        self._split_relay = any(
            _SPLIT_RELAY_RE.fullmatch(room) for room, _ in self._captions.values()
        ) and not any(item.room == "РЩ" for item in self._lists)

    def _final(self, room: str) -> str:
        """Название помещения, принятое в этом проекте: ЗРУ или КРУ, один РЩ или по напряжениям."""
        if _SPLIT_RELAY_RE.fullmatch(room) and not self._split_relay:
            return self._rules.caption_room("РЩ") or room
        match = _SWITCHGEAR_ROOM_RE.fullmatch(room)
        if match:
            voltage = "6" if self._only_6kv else match.group(1)
            names = {name: n for (name, volts), n in self._switchgear.items() if volts == voltage}
            if names:
                return f"{max(names, key=lambda name: names[name])}-{voltage}кВ"
            return room if voltage == match.group(1) else f"ЗРУ-{voltage}кВ"
        return room

    def _by_neighbours(self, key: str) -> str | None:
        """Помещение по остальным шкафам: не вошёл в читаемый перечень — значит, в другом щите; или так
        подписаны все шкафы того же напряжения. None — подсказки нет."""
        unread = {item.room for item in self._lists if not item.codes}
        if len(unread) == 1:
            return self._rules.caption_room(next(iter(unread)))
        same = [room for code, (room, _) in self._captions.items() if code[:2] == key[:2] and "+U" in code]
        return same[0] if len(same) >= _SAME_LETTER and len(set(same)) == 1 else None

    def find(self, code: str) -> RoomChoice:
        """Помещение шкафа: перечень панелей → подпись на схеме → правило по коду."""
        key = code_key(code)
        rule = self._rules.room_rule(code)
        room = rule.room if rule else None
        if room and _SWITCHGEAR_ROOM_RE.fullmatch(room):
            caption = self._captions.get(key)
            if caption and _SWITCHGEAR_ROOM_RE.fullmatch(caption[0]):
                return RoomChoice(caption[0], f"подпись на схеме, стр. {caption[1]}")
            return RoomChoice(self._final(room), BY_CODE)
        for item in self._lists:
            listed = self._rules.caption_room(item.room)
            if key in item.codes and listed:
                return RoomChoice(listed, f"перечень панелей {item.room}, стр. {item.page}")
        if key in self._captions:
            found, page = self._captions[key]
            return RoomChoice(self._final(found), f"подпись на схеме, стр. {page}")
        if room is None or rule is None:
            return RoomChoice(self._rules.unknown_room, "не определено")
        if not rule.check:
            return RoomChoice(self._final(room), BY_CODE)
        near = self._by_neighbours(key) if _PANEL_CODE_RE.match(key) else None
        return RoomChoice(self._final(near or room), CHECK, check=True)
