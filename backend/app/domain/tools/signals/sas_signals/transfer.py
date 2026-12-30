"""Какие сигналы старого проекта не идут в новый: внутренние сигналы SAS и входы, которые уже на A8000.

Это только предложение: в таблице стоит «НЕТ» с причиной, решает инженер.
"""

import re
from collections.abc import Sequence
from enum import StrEnum

from app.domain.tools.signals.sas_signals.model import Channel, Kind
from app.domain.tools.survey.survey_book.text import code_key

_A8000_RE = re.compile(r"^DI-\d")  # модуль ввода SICAM A8000: «DI-8113»
# «ТН 220кВ 1-СШ Потеря опер. тока управ.» — контроль питания управления ТН
_CONTROL_SUPPLY_RE = re.compile(r"потер\w+ о[пи]\w+\.? тока упр", re.IGNORECASE)
_WORD_RE = re.compile(r"\w+")
# Подставляются в форму: приборы и шкафы старого SAS по ТЗ (5.1) и проекту ПС Боран
# Решения инженера: шкафы ТН на ОРУ — ТН управляются из нового шкафа ТН, а не из центрального;
# =D00+W3 всегда демонтируется или остаётся на консервации
DEFAULT_CABINETS = "+S0_VT, =D00+W3"
DEFAULT_STOP_WORDS = "OLM, OSM, ЦК1, ЦК2, W1, W2, U101, U102, U103, U203, A611, A632, A633, A634"


class Stay(StrEnum):
    """Почему сигнал не переносится. Значение — причина в таблице, код проблемы — имя."""

    ON_A8000 = "Вход уже на контроллере SICAM A8000 и остаётся на нём."
    INTERNAL = "Внутренний сигнал старых шкафов SAS: приходит из шкафа, который демонтируется."
    STOP_WORD = "Внутренний сигнал старого SAS (по списку стоп-слов)."
    CABINET = "Шкаф в новом проекте не подключается к центральному шкафу (по списку шкафов)."


def _cabinet(module: str) -> str:
    """Шкаф контроллера: «=D00+W2-A404» → «=D00+W2»; без шкафа («-A404») — «»."""
    return module.rpartition("-")[0]


def racks_of(channels: Sequence[Channel]) -> set[str]:
    """Шкафы старых контроллеров SAS: их клеммы — не полевые."""
    return {_cabinet(c.module) for c in channels if not _A8000_RE.match(c.model)} - {""}


def suggest_cabinets(channels: Sequence[Channel]) -> str:
    """Шкафы без переноса для формы: шкафы старых контроллеров из проекта («=D00+W1») и общие для всех ПС."""
    common = [part.strip() for part in DEFAULT_CABINETS.split(",")]
    return ", ".join(dict.fromkeys([*sorted(racks_of(channels)), *common]))


def is_control_supply(text: str) -> bool:
    """Сигнал «Потеря опер. тока управ.»."""
    return bool(_CONTROL_SUPPLY_RE.search(text))


def mark_staying(channels: Sequence[Channel]) -> None:
    """Заполнить stay по самой схеме: вход уже на A8000 или провод из шкафа старых контроллеров."""
    racks = racks_of(channels)
    for channel in channels:
        if channel.kind is not Kind.SIGNAL:
            continue
        if _A8000_RE.match(channel.model):
            channel.stay = Stay.ON_A8000
        elif channel.cabinet in racks:
            channel.stay = Stay.INTERNAL


def _words(text: str) -> list[str]:
    """Слова текста для сравнения: «-A611» → «A611», регистр и буквы-двойники не важны."""
    return [code_key(word) for word in _WORD_RE.findall(text)]


def parse_stop_words(text: str) -> list[str]:
    """Стоп-слова из поля формы: через запятую, точку с запятой или с новой строки; может быть пусто."""
    return [part.strip() for part in re.split(r"[,;\n]", text) if _words(part)]


def mark_stop_words(channels: Sequence[Channel], stop_words: Sequence[str]) -> None:
    """Заполнить stay у сигналов, в названии которых есть стоп-слово (целиком) или фраза (слова подряд).

    Другие причины не меняются; прежние отметки по стоп-словам снимаются."""
    stops = [words for words in map(_words, stop_words) if words]
    for channel in channels:
        if channel.kind is not Kind.SIGNAL or channel.stay not in {"", Stay.STOP_WORD}:
            continue
        words = _words(channel.text)
        found = any(
            words[i : i + len(stop)] == stop for stop in stops for i in range(len(words) - len(stop) + 1)
        )
        channel.stay = Stay.STOP_WORD if found else ""


def mark_by_form(channels: Sequence[Channel], stop_words: str, cabinets: str) -> None:
    """Отметки по полям формы: шкафы («=D00+W3» — код целиком, «+S0_VT» — часть), стоп-слова."""
    masks = [code_key(part.strip()) for part in re.split(r"[,;\n]", cabinets) if part.strip()]
    for channel in channels:
        if channel.stay in {Stay.STOP_WORD, Stay.CABINET}:
            channel.stay = ""
        code = code_key(channel.cabinet)
        listed = any(code == mask if mask.startswith("=") else mask in code for mask in masks)
        # Питание управления ТН остаётся в центральном шкафу (решение инженера), хотя его провод и приходит в
        # шкаф ТН: эта клемма найдена на листе питания, по ссылке
        listed = listed and not (channel.followed and is_control_supply(channel.text))
        if channel.kind is Kind.SIGNAL and not channel.stay and listed:
            channel.stay = Stay.CABINET
    mark_stop_words(channels, parse_stop_words(stop_words))
