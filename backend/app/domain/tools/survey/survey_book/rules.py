"""Правила книги обследования из JSON: помещения, автоопределение помещения по коду, служебные коды,
справочник совместимости EN-100, лимиты сетей и абоненты МЭК-103. Инженер правит файлы сам.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.core.issues import Issue, Severity

DIRECTORY_SHEET = "Справочник_EN100"  # лист справочника в шаблоне и в книге обследования
# Ключи, которые строят формулы книги: 4 или 5 символов MLFB + «__» + HW, 6 символов + «_» + HW (или ANY)
_EN100_KEY_RE = re.compile(r"[0-9A-Z]{4,5}__\S+|[0-9A-Z]{6}_\S+")
_HEADER_ROWS = 5


class RulesError(ValueError):
    """Файл правил не по формату: сообщение для инженера — что и где исправить."""


@dataclass(frozen=True)
class Room:
    """Помещение: короткое имя («ОПУ. РЩ»), расшифровка, код ОУ («=D00+LER», может быть пустым).

    always — есть на любой ПС; остальные попадают в книгу, только если в них есть шкафы проекта.
    """

    name: str
    description: str
    code: str
    always: bool = False


@dataclass(frozen=True)
class RoomRule:
    """Помещение по коду или подписи; check — код не определяет помещение однозначно, нужно проверить."""

    pattern: re.Pattern[str]
    room: str
    check: bool = False


@dataclass(frozen=True)
class NameRule:
    """Название шкафа по коду, если в проекте он не назван; «{1}» в названии — первая скобка шаблона.

    always — название важнее подписи из проекта: инженеры называют шкаф иначе, чем на схемах.
    """

    pattern: re.Pattern[str]
    name: str
    always: bool = False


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
    room_rules: list[RoomRule]
    room_captions: list[RoomRule]
    cabinet_names: list[NameRule]
    unknown_room: str
    exclude: list[re.Pattern[str]]
    en100: list[En100Key]
    limits: Limits
    iec103: dict[str, Iec103Kind]

    def room_rule(self, code: str) -> RoomRule | None:
        """Первое подходящее правило помещения по коду шкафа; None — ни одно не подошло."""
        return next((rule for rule in self.room_rules if rule.pattern.search(code)), None)

    def caption_room(self, text: str) -> str | None:
        """Помещение по подписи из проекта («РЩ-110кВ», «ОПУ-3»); None — это не название помещения."""
        return next((rule.room for rule in self.room_captions if rule.pattern.fullmatch(text)), None)

    def cabinet_name(self, code: str, *, always: bool = False) -> str:
        """Название шкафа по коду («=E40+SV1» → «Шкаф зажимов ТН-110кВ 1СШ (DC2)»); правила нет — «».

        always — только правила, которые важнее подписи из проекта.
        """
        for rule in self.cabinet_names:
            if (rule.always or not always) and (match := rule.pattern.search(code)):
                return rule.name.replace("{1}", match.group(1) if match.re.groups else "")
        return ""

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


def _room_rules(data: Mapping[str, object], section: str) -> list[RoomRule]:
    """Раздел «регулярное выражение → помещение»; «check» необязателен."""
    return [
        RoomRule(
            _pattern(_text(r, "pattern", section), section), _text(r, "room", section), r.get("check") is True
        )
        for r in _list(data, section)
    ]


def parse_rules(data: object) -> SurveyRules:
    """Правила из разобранного JSON; RulesError, если чего-то не хватает."""
    if not isinstance(data, dict):
        raise RulesError("Файл правил должен быть JSON-объектом.")
    rooms = [
        Room(
            _text(r, "name", "rooms"),
            _text(r, "description", "rooms"),
            _text(r, "code", "rooms"),
            r.get("always") is True,
        )
        for r in _list(data, "rooms")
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
        room_rules=_room_rules(data, "room_rules"),
        room_captions=_room_rules(data, "room_captions"),
        cabinet_names=[
            NameRule(
                _pattern(_text(r, "pattern", "cabinet_names"), "cabinet_names"),
                _text(r, "name", "cabinet_names"),
                r.get("always") is True,
            )
            for r in _list(data, "cabinet_names")
        ],
        unknown_room=unknown if isinstance(unknown, str) else "УТОЧНИТЬ",
        exclude=[_pattern(p, "exclude") for p in exclude_raw],
        en100=en100,
        limits=Limits(*(int(limits_raw[n]) for n in names)),
        iec103=iec103,
    )


def _cell(value: object) -> str:
    """Ячейка как текст без пробелов по краям; пусто — «»."""
    return "" if value is None else str(value).strip()


def read_en100_directory(
    sheets: Mapping[str, Sequence[Sequence[object]]],
) -> tuple[list[En100Key] | None, list[Issue]]:
    """Справочник EN-100 из книги инженера: лист «Справочник_EN100» (или первый лист), столбцы «Ключ …»
    и «EN100-Modul», необязательно «Примечание»/«Комментарий». Подходит и вкладка из книги обследования.

    Ошибки (справочник не берётся): нет столбцов, нет ни одной записи, один ключ с разной совместимостью.
    Предупреждения: ключ не по формату (формулы его не найдут), нет ключа или совместимости, повтор ключа.
    """

    def issue(
        severity: Severity, code: str, message: str, row: int | None = None, value: str | None = None
    ) -> Issue:
        return Issue(severity=severity, code=code, message=message, sheet=sheet, row=row, value=value)

    sheet = DIRECTORY_SHEET if DIRECTORY_SHEET in sheets else next(iter(sheets), "")
    rows = sheets.get(sheet, [])
    header_at = next(
        (
            i
            for i, row in enumerate(rows[:_HEADER_ROWS])
            if any(_cell(v).startswith("Ключ") for v in row) and any("EN100" in _cell(v) for v in row)
        ),
        None,
    )
    if header_at is None:
        return None, [
            issue(
                Severity.ERROR,
                "en100.columns",
                "В справочнике EN-100 нет столбцов «Ключ (Модель_HW)» и «EN100-Modul» в первых строках "
                "листа: возьмите за основу шаблон.",
            )
        ]
    header = [_cell(v) for v in rows[header_at]]
    key_col = next(i for i, t in enumerate(header) if t.startswith("Ключ"))
    value_col = next(i for i, t in enumerate(header) if "EN100" in t)
    comment_col = next((i for i, t in enumerate(header) if t in ("Примечание", "Комментарий")), None)

    def at(row: Sequence[object], col: int | None) -> str:
        return _cell(row[col]) if col is not None and col < len(row) else ""

    issues: list[Issue] = []
    entries: dict[str, En100Key] = {}
    for index in range(header_at + 1, len(rows)):
        row, number = rows[index], index + 1
        key = at(row, key_col).replace(" ", "")
        value = at(row, value_col)
        if not key:
            if value:
                message = "Указана совместимость, но нет ключа: строка не учтена. Впишите ключ."
                issues.append(issue(Severity.WARNING, "en100.no_key", message, number, value))
            continue
        if not _EN100_KEY_RE.fullmatch(key):
            issues.append(
                issue(
                    Severity.WARNING,
                    "en100.key_format",
                    "Ключ не по формату «4 или 5 символов MLFB + __ + HW» или «6 символов + _ + HW»: "
                    "формулы книги его не найдут.",
                    number,
                    key,
                )
            )
        if not value:
            issues.append(
                issue(
                    Severity.WARNING,
                    "en100.empty_value",
                    "У ключа не указана совместимость EN100-Modul.",
                    number,
                    key,
                )
            )
        known = entries.get(key)
        if known is not None:
            if known.value != value:
                issues.append(
                    issue(
                        Severity.ERROR,
                        "en100.conflict",
                        "Один ключ указан в справочнике с разной совместимостью: оставьте одну строку.",
                        number,
                        f"{key}: «{known.value}» и «{value}»",
                    )
                )
            else:
                issues.append(
                    issue(Severity.WARNING, "en100.duplicate", "Ключ повторяется в справочнике.", number, key)
                )
            continue
        entries[key] = En100Key(key, value, at(row, comment_col))
    if not entries:
        issues.append(issue(Severity.ERROR, "en100.empty", "В справочнике EN-100 нет ни одной записи."))
    if not entries or any(i.severity is Severity.ERROR for i in issues):
        return None, issues
    return list(entries.values()), issues
