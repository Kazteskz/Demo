"""Справочник помещений и шкафов («<ПС> Помещения-шкафы.xlsx»): листы «Шкафы» и «Помещения».

Код шкафа сравнивается по ключу (code_key): буквы кириллицы, похожие на латинские, заменяются латинскими,
регистр и пробелы не важны. Русские названия выводятся как в справочнике, без исправлений.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from app.core.issues import Issue, Severity
from app.domain.kj.table import HEADER_SCAN_ROWS, Rows, cell, locate_columns, normalize_header
from app.domain.kj.text import clean

CABINETS_SHEET = "Шкафы"
ROOMS_SHEET = "Помещения"

_CABINET_COLUMNS = {
    "code": ("присоединение",),
    "room": ("помещение",),
    "name": ("экспликация", "объект"),  # «Объект» — формат «Помещения и шкафы» (ПС Боран, Ред 6)
}
_ROOM_COLUMNS = {
    "code": ("шифр",),
    "room": ("помещение",),
    "name": ("расшифровка",),
}
_TITLES = {
    "code": "Присоединение / ШИФР",
    "room": "Помещение",
    "name": "Экспликация (Объект) / Расшифровка",
}
_HINT = "Нужен справочник «Помещения-шкафы» с шапкой в первой строке."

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


def _read_sheet(
    rows: Rows, sheet: str, wanted: dict[str, tuple[str, ...]], target: dict[str, DirectoryEntry]
) -> tuple[list[DirectoryEntry], list[Issue]]:
    """Записи листа в target по ключу кода; строки без кода или с «-» пропускаются, повтор кода с другими
    данными — предупреждение (одинаковые повторы — молча)."""
    layout, issues = locate_columns(rows, sheet, wanted, _TITLES, _HINT)
    if layout is None:
        return [], issues
    entries: list[DirectoryEntry] = []
    for index in range(layout.data_start, len(rows)):
        row = rows[index]
        code = clean(cell(row, layout.columns["code"]))
        if not any(ch.isalnum() for ch in code):  # пусто или заглушка «-»
            continue
        entry = DirectoryEntry(
            code=code,
            room=clean(cell(row, layout.columns["room"])),
            name=clean(cell(row, layout.columns["name"])),
            sheet=sheet,
            row=index + 1,
        )
        key = code_key(code)
        previous = target.get(key)
        if previous is not None:
            if (previous.room, previous.name) != (entry.room, entry.name):
                issues.append(
                    Issue(
                        severity=Severity.WARNING,
                        code="dir.duplicate",
                        message="Код повторяется с другим помещением или названием: на схеме будет первая "
                        "запись. Оставьте в справочнике одну.",
                        sheet=sheet,
                        row=entry.row,
                        column=_TITLES["code"],
                        value=code,
                    )
                )
            continue
        target[key] = entry
        entries.append(entry)
    return entries, issues


def _with_code_header(rows: Rows) -> Rows:
    """Лист «Помещения» без заголовка «ШИФР» (новый формат): им становится безымянный столбец шапки,
    в котором есть коды («=D00+LER»). Есть «ШИФР» или такого столбца нет — строки как есть."""
    if not rows or any(normalize_header(value) == "шифр" for row in rows[:HEADER_SCAN_ROWS] for value in row):
        return rows
    header = list(rows[0])
    for col in range(max(len(row) for row in rows)):
        if clean(cell(header, col)):
            continue
        if any(clean(cell(row, col)).startswith(("=", "+")) for row in rows[1:]):
            header += [""] * (col + 1 - len(header))
            header[col] = "ШИФР"
            return [header, *rows[1:]]
    return rows


def parse_directory(sheets: dict[str, Rows]) -> tuple[Directory | None, list[Issue]]:
    """Справочник «Помещения-шкафы» в двух форматах: «Экспликация» и «ШИФР» (Туркибас) или «Объект» и код
    помещения без заголовка (Боран). Нет листа «Шкафы» или его столбцов — ошибка, нет «Помещений» —
    предупреждение."""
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
    cabinets, issues = _read_sheet(
        sheets[CABINETS_SHEET], CABINETS_SHEET, _CABINET_COLUMNS, directory.cabinets
    )
    if any(i.severity is Severity.ERROR for i in issues):
        return None, issues
    rooms: Sequence[DirectoryEntry] = []
    if ROOMS_SHEET in sheets:
        rooms, room_issues = _read_sheet(
            _with_code_header(sheets[ROOMS_SHEET]), ROOMS_SHEET, _ROOM_COLUMNS, directory.rooms
        )
        issues += [i.model_copy(update={"severity": Severity.WARNING}) for i in room_issues]
    else:
        issues.append(
            Issue(
                severity=Severity.WARNING,
                code="dir.no_rooms",
                message=f"В справочнике нет листа «{ROOMS_SHEET}»: "
                f"шкафы ищутся только на листе «{CABINETS_SHEET}».",
            )
        )
    for entry in [*cabinets, *rooms]:
        key = code_key(entry.code)
        if key.startswith("=+"):
            key = key[1:]
        if key.startswith("+"):
            directory.by_suffix.setdefault(key, entry)
    return directory, issues
