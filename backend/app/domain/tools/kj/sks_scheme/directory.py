"""Справочник шкафов («<ПС>. Наименование шкафов.xlsx»): листы «Шкафы» и «Помещения».

Формат — как «ПС Боран. Наименование шкафов. Ред 5»: помещение и название берутся из столбца «Полное
наименование в проекте PAS» листа «Шкафы» вида «Помещение: название». Лист «Помещения» — для кодов, которых
нет на «Шкафах» («=D00+RR»).

Код шкафа сравнивается по ключу (code_key): буквы кириллицы, похожие на латинские, заменяются латинскими,
регистр и пробелы не важны. Русские названия выводятся как в справочнике, без исправлений.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum

from app.core.issues import Issue, Severity
from app.domain.kj.table import HEADER_SCAN_ROWS, Rows, cell, locate_columns, normalize_header
from app.domain.kj.text import clean

CABINETS_SHEET = "Шкафы"
ROOMS_SHEET = "Помещения"

_FULL_NAME = "полное наименование"  # начало заголовка столбца с помещением и названием шкафа
_CABINET_COLUMNS = {"code": ("присоединение",), "full": (_FULL_NAME,)}
_ROOM_COLUMNS = {"room": ("помещение",), "name": ("расшифровка",)}
_TITLES = {
    "code": "Присоединение",
    "full": "Полное наименование в проекте PAS",
    "room": "Помещение",
    "name": "Расшифровка",
}
_HINT = "Нужен справочник «<ПС>. Наименование шкафов» с шапкой в первой строке."

# Кириллица → похожая латиница (только для кодов: «+В_Patch» = «+B_PATCH»)
_CODE_HOMOGLYPHS = str.maketrans("АВЕКМНОРСТХаеорсухкм", "ABEKMHOPCTXaeopcyxkm")
_SPACES_RE = re.compile(r"\s+")


def code_key(code: str) -> str:
    """Ключ для сравнения кодов: латиница вместо двойников, верхний регистр, пробелы внутри → «_»."""
    return _SPACES_RE.sub("_", clean(code).translate(_CODE_HOMOGLYPHS).strip()).upper()


def suffix_key(key: str) -> str | None:
    """Часть ключа с «+» («=X00+A_PATCH» → «+A_PATCH»); None, если «+» нет."""
    index = key.find("+")
    return key[index:] if index >= 0 else None


class MatchKind(StrEnum):
    """Как найден шкаф в справочнике."""

    CABINETS = "лист «Шкафы»"
    ROOMS = "лист «Помещения»"
    SUFFIX = "по части после «+»"


@dataclass(frozen=True)
class DirectoryEntry:
    """Запись справочника: код как записан, помещение и наименование (как есть), лист и строка Excel."""

    code: str
    room: str
    name: str
    sheet: str
    row: int


@dataclass(frozen=True)
class Match:
    """Найденная запись и способ поиска."""

    entry: DirectoryEntry
    kind: MatchKind


@dataclass
class Directory:
    """Справочник: записи листов по ключу кода и записи без установки («+A_Patch») по части после «+»."""

    cabinets: dict[str, DirectoryEntry] = field(default_factory=dict)
    rooms: dict[str, DirectoryEntry] = field(default_factory=dict)
    by_suffix: dict[str, DirectoryEntry] = field(default_factory=dict)

    def find(self, code: str) -> Match | None:
        """Ищет шкаф: точно на «Шкафах», точно на «Помещениях», затем по части после «+».

        По части после «+» ищутся только записи справочника без установки («+A_Patch», «=+SC»): иначе
        «=X00+W1» совпал бы с другим шкафом «=D00+W1».
        """
        key = code_key(code)
        if key in self.cabinets:
            return Match(self.cabinets[key], MatchKind.CABINETS)
        if key in self.rooms:
            return Match(self.rooms[key], MatchKind.ROOMS)
        suffix = suffix_key(key)
        if suffix is not None and suffix in self.by_suffix:
            return Match(self.by_suffix[suffix], MatchKind.SUFFIX)
        return None

    def room_names(self) -> list[str]:
        """Помещения справочника без повторов, в порядке листов."""
        entries = [*self.cabinets.values(), *self.rooms.values()]
        return list(dict.fromkeys(entry.room for entry in entries if entry.room))


_TRAILING_CODE_RE = re.compile(r"\s+=\S*\+\S+$")  # «+A_Patch» остаётся: так в справочнике заказчика


def _split_full_name(full: str) -> tuple[str, str]:
    """Помещение и название из полного наименования: «КРУ: Шкаф СВ-10» → («КРУ», «Шкаф СВ-10»); без «:» —
    помещение пустое. Код шкафа в конце («… СВ-10 =K08+Q1», так в книге обследования) отбрасывается: в КЖ и
    на схеме он выводится отдельно."""
    full = _TRAILING_CODE_RE.sub("", full)
    room, colon, name = full.partition(":")
    return (room.strip(), name.strip()) if colon else ("", full)


def _store(
    entries: Iterable[DirectoryEntry], target: dict[str, DirectoryEntry], column: str | None
) -> list[Issue]:
    """Записи в target по ключу кода. Строки без кода или с «-» пропускаются; повтор кода с другими данными —
    предупреждение (одинаковые повторы — молча), остаётся первая запись."""
    issues: list[Issue] = []
    for entry in entries:
        if not any(ch.isalnum() for ch in entry.code):  # пусто или заглушка «-»
            continue
        previous = target.setdefault(code_key(entry.code), entry)
        if (previous.room, previous.name) != (entry.room, entry.name):
            issues.append(
                Issue(
                    severity=Severity.WARNING,
                    code="dir.duplicate",
                    message="Код повторяется с другим помещением или названием: в КЖ и на схеме будет первая "
                    "запись. Оставьте в справочнике одну.",
                    sheet=entry.sheet,
                    row=entry.row,
                    column=column,
                    value=entry.code,
                )
            )
    return issues


def _read_cabinets(rows: Rows, target: dict[str, DirectoryEntry]) -> list[Issue]:
    """Лист «Шкафы»: код и «Полное наименование …»; нет столбца — ошибка."""
    headers = [normalize_header(value) for row in rows[:HEADER_SCAN_ROWS] for value in row]
    full = next((header for header in headers if header.startswith(_FULL_NAME)), _FULL_NAME)
    layout, issues = locate_columns(
        rows, CABINETS_SHEET, _CABINET_COLUMNS | {"full": (full,)}, _TITLES, _HINT
    )
    if layout is None:
        return issues
    entries = [
        DirectoryEntry(
            clean(cell(row, layout.columns["code"])),
            *_split_full_name(clean(cell(row, layout.columns["full"]))),
            CABINETS_SHEET,
            number,
        )
        for number, row in enumerate(rows[layout.data_start :], layout.data_start + 1)
    ]
    return _store(entries, target, _TITLES["code"])


def _read_rooms(rows: Rows, target: dict[str, DirectoryEntry]) -> list[Issue]:
    """Лист «Помещения»: столбец кодов — без заголовка, узнаётся по значениям («=D00+LER»). Нет столбцов —
    предупреждение, нет кодов — записей не будет."""
    layout, issues = locate_columns(rows, ROOMS_SHEET, _ROOM_COLUMNS, _TITLES, _HINT)
    if layout is None:
        return [i.model_copy(update={"severity": Severity.WARNING}) for i in issues]
    data = rows[layout.data_start :]
    width = max((len(row) for row in data), default=0)
    codes = next(
        (col for col in range(width) if any(clean(cell(r, col)).startswith(("=", "+")) for r in data)), None
    )
    if codes is None:
        return []
    entries = [
        DirectoryEntry(
            clean(cell(row, codes)),
            clean(cell(row, layout.columns["room"])),
            clean(cell(row, layout.columns["name"])),
            ROOMS_SHEET,
            number,
        )
        for number, row in enumerate(data, layout.data_start + 1)
    ]
    return _store(entries, target, None)


def parse_directory(sheets: dict[str, Rows]) -> tuple[Directory | None, list[Issue]]:
    """Справочник «Наименование шкафов». Нет листа «Шкафы» или его столбцов — ошибка; лист «Помещения»
    необязательный."""
    directory = Directory()
    if CABINETS_SHEET not in sheets:
        found = ", ".join(f"«{name}»" for name in sheets)
        return None, [
            Issue(
                severity=Severity.ERROR,
                code="dir.no_sheet",
                message=f"В справочнике нет листа «{CABINETS_SHEET}». В файле есть листы: {found}.",
            )
        ]
    issues = _read_cabinets(sheets[CABINETS_SHEET], directory.cabinets)
    if any(i.severity is Severity.ERROR for i in issues):
        return None, issues
    if ROOMS_SHEET in sheets:
        issues += _read_rooms(sheets[ROOMS_SHEET], directory.rooms)
    for entry in [*directory.cabinets.values(), *directory.rooms.values()]:
        key = code_key(entry.code)
        if key.startswith("=+"):
            key = key[1:]
        if key.startswith("+"):
            directory.by_suffix.setdefault(key, entry)
    return directory, issues
