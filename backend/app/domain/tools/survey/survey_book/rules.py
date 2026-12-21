"""Правила книги обследования из JSON: помещения, автоопределение помещения по коду, служебные коды,
стартовый справочник совместимости EN-100, лимиты сетей и абоненты МЭК-103. Инженер правит файл сам.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass


class RulesError(ValueError):
    """Файл правил не по формату: сообщение для инженера — что и где исправить."""


@dataclass(frozen=True)
class Room:
    """Помещение: короткое имя («ОПУ. РЩ»), расшифровка, код ОУ («=D00+LER», может быть пустым)."""

    name: str
    description: str
    code: str


@dataclass(frozen=True)
class En100Key:
    """Строка справочника EN-100: ключ «7UT613_EE», совместимость «да»/«нет», комментарий."""

    key: str
    value: str
    comment: str


@dataclass(frozen=True)
class Iec103Kind:
    """Прибор МЭК-103: тип сети (103F/103C/103T) и сколько абонентов он занимает."""

    network: str
    subscribers: int


@dataclass(frozen=True)
class Limits:
    """Лимиты абонентов: кольцо EN-100, сегмент МЭК-103, сегмент и вся сеть DIGSI."""

    en100_ring: int
    iec103_segment: int
    digsi_segment: int
    digsi_total: int


@dataclass(frozen=True)
class SurveyRules:
    """Все правила книги обследования."""

    rooms: list[Room]
    room_rules: list[tuple[re.Pattern[str], str]]
    unknown_room: str
    exclude: list[re.Pattern[str]]
    en100: list[En100Key]
    limits: Limits
    iec103: dict[str, Iec103Kind]

    def room_of(self, code: str) -> str | None:
        """Помещение по коду шкафа: первое подходящее правило; None — ни одно не подошло."""
        return next((room for pattern, room in self.room_rules if pattern.search(code)), None)

    def excluded(self, code: str) -> bool:
        """Служебный код раздела, а не шкаф («=D00+COM», «=D00+SKS»)."""
        return any(pattern.search(code) for pattern in self.exclude)


def _text(item: Mapping[str, object], key: str, where: str) -> str:
    """Строковое поле записи; нет или не строка — RulesError."""
    value = item.get(key)
    if not isinstance(value, str):
        raise RulesError(f"Файл правил: в {where} нет текстового поля «{key}».")
    return value


def _list(data: Mapping[str, object], key: str) -> list[Mapping[str, object]]:
    """Список записей раздела; нет или не список — RulesError."""
    value = data.get(key)
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        raise RulesError(f"Файл правил: раздел «{key}» должен быть списком записей.")
    return value


def _pattern(text: str, where: str) -> re.Pattern[str]:
    """Регулярное выражение; ошибка в нём — RulesError с местом."""
    try:
        return re.compile(text)
    except re.error as exc:
        raise RulesError(f"Файл правил: неверное регулярное выражение «{text}» в {where}: {exc}.") from exc


def parse_rules(data: object) -> SurveyRules:
    """Правила из разобранного JSON; RulesError, если чего-то не хватает."""
    if not isinstance(data, dict):
        raise RulesError("Файл правил должен быть JSON-объектом.")
    rooms = [
        Room(_text(r, "name", "rooms"), _text(r, "description", "rooms"), _text(r, "code", "rooms"))
        for r in _list(data, "rooms")
    ]
    room_rules = [
        (_pattern(_text(r, "pattern", "room_rules"), "room_rules"), _text(r, "room", "room_rules"))
        for r in _list(data, "room_rules")
    ]
    exclude_raw = data.get("exclude", [])
    if not isinstance(exclude_raw, list) or not all(isinstance(p, str) for p in exclude_raw):
        raise RulesError("Файл правил: «exclude» должен быть списком регулярных выражений.")
    en100 = [
        En100Key(_text(r, "key", "en100"), _text(r, "value", "en100"), _text(r, "comment", "en100"))
        for r in _list(data, "en100")
    ]
    limits_raw = data.get("limits")
    names = ("en100_ring", "iec103_segment", "digsi_segment", "digsi_total")
    if not isinstance(limits_raw, dict) or not all(isinstance(limits_raw.get(n), int) for n in names):
        raise RulesError(f"Файл правил: в «limits» нужны целые числа {', '.join(names)}.")
    iec_raw = data.get("iec103")
    if not isinstance(iec_raw, dict):
        raise RulesError("Файл правил: «iec103» должен быть объектом {тип прибора: {network, subscribers}}.")
    iec103: dict[str, Iec103Kind] = {}
    for kind, item in iec_raw.items():
        if not isinstance(item, dict) or not isinstance(item.get("subscribers"), int):
            raise RulesError(f"Файл правил: у «{kind}» в «iec103» нужны network и целое subscribers.")
        iec103[kind] = Iec103Kind(_text(item, "network", f"iec103 «{kind}»"), item["subscribers"])
    unknown = data.get("unknown_room", "УТОЧНИТЬ")
    return SurveyRules(
        rooms=rooms,
        room_rules=room_rules,
        unknown_room=unknown if isinstance(unknown, str) else "УТОЧНИТЬ",
        exclude=[_pattern(p, "exclude") for p in exclude_raw],
        en100=en100,
        limits=Limits(*(int(limits_raw[n]) for n in names)),
        iec103=iec103,
    )
