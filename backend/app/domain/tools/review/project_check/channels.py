"""Входы и выходы модулей: подписи каналов на листах DI и DO. Судить можно только по словам."""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from app.domain.tools.review.project_check.letters import CYRILLIC_RE, to_cyrillic, to_latin
from app.domain.tools.review.project_check.model import Finding, Level
from app.domain.tools.review.project_check.page import Page, Text

_CHANNEL_RE = re.compile(r"(OUT|IN)\s?D\d+")
_PITCH = 45.0  # подпись стоит правее имени канала не дальше, пт: каналы идут с шагом от 48
_FAULT_RE = re.compile(r"неисправн|неиспр\b|потеря|обрыв|земля в|откл\.?\s+ав", re.IGNORECASE)
# «Шкаф управления» — название, а не команда
_COMMAND_RE = re.compile(r"\b(?:де)?активация|\bуправление\b|\bпуск\b|\bкоманда\b", re.IGNORECASE)
# Коммутационные аппараты: по обозначению («QF1») или по слову
_SWITCH_RE = re.compile(r"\bQ[FSW]\d+(?:\.\d+)?|выключател|разъединител|\bЗН\b", re.IGNORECASE)


@dataclass(frozen=True)
class Channel:
    """Канал модуля: выход или вход, его имя и подпись."""

    page: Page
    output: bool
    name: str
    caption: str
    texts: tuple[Text, ...]


def read_channels(pages: Sequence[Page]) -> Iterator[Channel]:
    """Подписанные каналы. Имя канала («OUT D00») и подпись под ним повёрнуты; провода и адреса — без слов."""
    for page in pages:
        turned = [t for t in page.texts if t.vertical and not page.in_stamp(t)]
        for name in turned:
            match = _CHANNEL_RE.fullmatch(to_latin(name.text))
            if not match:
                continue
            words = [
                t
                for t in turned
                if t.top > name.bottom
                and -10 < t.x0 - name.x0 < _PITCH
                and len(CYRILLIC_RE.findall(t.text)) > 2
            ]
            if words:
                words.sort(key=lambda t: t.x0)
                caption = " ".join(to_cyrillic(t.text) for t in words)
                yield Channel(page, match[1] == "OUT", name.text, caption, (name, *words))


def check_channels(pages: Sequence[Page]) -> list[Finding]:
    """Выход на несколько аппаратов, неисправность на выходе, команда на входе."""
    result = []

    def add(rule: str, level: Level, message: str, advice: str, channel: Channel) -> None:
        """Замечание на канале."""
        page, value = channel.page, f"{channel.name}: {channel.caption}"
        boxes = tuple(t.box for t in channel.texts)
        result.append(Finding(rule, level, message, value, advice, page.ref, page.number, boxes))

    for channel in read_channels(pages):
        if channel.output:
            switches = {match.upper() for match in _SWITCH_RE.findall(channel.caption)}
            if len(switches) > 1:
                message = "Один выход подписан на несколько коммутационных аппаратов"
                advice = "На каждый аппарат нужен свой выход"
                add("Сигналы/общий выход", Level.MAJOR, message, advice, channel)
            if _FAULT_RE.search(channel.caption):
                message = "Сигнал неисправности подписан на выходе модуля"
                advice = "Проверьте: обычно это вход; на сирену или в другой шкаф — может быть и выход"
                add("Сигналы/выход", Level.INFO, message, advice, channel)
        elif _COMMAND_RE.search(channel.caption):
            message = "Команда подписана на входе модуля"
            advice = "Проверьте: обычно это выход"
            add("Сигналы/вход", Level.INFO, message, advice, channel)
    return result
