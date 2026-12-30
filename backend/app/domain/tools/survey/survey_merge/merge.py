"""Сверка файлов обследования, заполненных раздельно: коды присоединений есть в «Шкафах», списки шкафов
двух файлов совпадают, линия одного шкафа во всех таблицах названа одинаково.

Таблицы узнаются по имени листа, столбцы — по заголовкам; лишние листы и столбцы не мешают.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.core.issues import Issue, Severity
from app.domain.tools.survey.survey_book.text import clean_code, code_key, normalize_text

CABINETS = "Шкафы"
# Лист → таблица приборов (в книге заказчика REG-DA лежит на листе «Оборудование»)
DEVICE_SHEETS = {
    "EN-100": "EN-100",
    "DIGSI": "DIGSI",
    "103": "103",
    "SIMIAS T": "SIMIAS T",
    "Оборудование": "REG-DA",
}
KEY = "Присоединение"
LINE = "Линия"
_CODE_COLUMNS = (KEY, "Расположение")  # у SIMIAS T шкаф установки — тоже код из «Шкафов»
_NO_SIGN_RE = re.compile(r"[A-Z]\d{2,3}[A-Za-z]?\+[A-Za-z]\w*")  # код шкафа, у которого забыли «=»
_HEADER_ROWS = 5  # шапка ищется в первых строках листа
_SUBSTATION_RE = re.compile(r"^ПС\s+(.+?)(?:\.|\s+(?:EN-100|SIMIAS|REG-DA|COM)\b|$)")


@dataclass(frozen=True)
class Row:
    """Строка таблицы: номер строки Excel и значения по заголовкам."""

    number: int
    values: dict[str, str]


@dataclass(frozen=True)
class Table:
    """Таблица одного листа: подпись файла (для отчёта), лист, вид («Шкафы», «EN-100» …) и строки с кодом."""

    file: str
    sheet: str
    kind: str
    rows: list[Row]
    odd: Sequence[Row] = ()  # строки, где код записан без «=» («D02+U1»): в сверку не идут


def _title(value: object) -> str:
    """Заголовок столбца без переносов и двойных пробелов."""
    return " ".join(str(value).split())


def _text(value: object) -> str:
    """Значение ячейки как текст: число 12.0 → «12», пусто → «»."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def read_tables(file: str, sheets: Mapping[str, Sequence[Sequence[object]]]) -> list[Table]:
    """Таблицы файла: листы «Шкафы», «EN-100», «DIGSI», «103», «SIMIAS T», «Оборудование» со столбцом
    «Присоединение». Берутся строки, где в «Присоединении» код шкафа (= или + в начале): так пропускаются
    пустые строки и сводки под таблицей. Лист без «Присоединения» — пропускается (skipped_sheets).
    """
    tables: list[Table] = []
    for sheet, rows in sheets.items():
        kind = CABINETS if sheet == CABINETS else DEVICE_SHEETS.get(sheet)
        if kind is None:
            continue
        header_index = next(
            (i for i, row in enumerate(rows[:_HEADER_ROWS]) if KEY in [_title(v) for v in row]), None
        )
        if header_index is None:
            continue
        header = [_title(v) for v in rows[header_index]]
        data: list[Row] = []
        odd: list[Row] = []
        for index in range(header_index + 1, len(rows)):
            row = rows[index]
            values = {title: _text(row[col]) for col, title in enumerate(header) if title and col < len(row)}
            if values.get(KEY, "").startswith(("=", "+")):
                data.append(Row(index + 1, values))
            elif _NO_SIGN_RE.fullmatch(clean_code(values.get(KEY, ""))):
                odd.append(Row(index + 1, values))
        tables.append(Table(file, sheet, kind, data, odd))
    return tables


def skipped_sheets(sheets: Mapping[str, Sequence[Sequence[object]]]) -> list[str]:
    """Листы обследования, которые сверить нельзя: в первых строках нет столбца «Присоединение»."""
    return [
        sheet
        for sheet, rows in sheets.items()
        if (sheet == CABINETS or sheet in DEVICE_SHEETS)
        and not any(KEY in [_title(v) for v in row] for row in rows[:_HEADER_ROWS])
    ]


def substation(file_name: str, sheets: Mapping[str, Sequence[Sequence[object]]]) -> str | None:
    """Название ПС: «ПС <Имя>» во второй строке «Пояснений» (так пишет нарезка), иначе из имени файла."""
    notes = sheets.get("Пояснения", [])
    if len(notes) > 1 and notes[1]:
        match = _SUBSTATION_RE.match(_text(notes[1][0]))
        if match:
            return match.group(1).strip()
    match = _SUBSTATION_RE.match(file_name)
    return match.group(1).strip() if match else None


def _line_key(line: str) -> str:
    """Название линии для сравнения: «битая» кириллица исправлена, без кавычек, регистра и лишних пробелов."""
    return " ".join(re.sub(r"[\"«»'“”]", " ", normalize_text(line, full=True)).split()).casefold()


def _where(table: Table) -> str:
    """Подпись таблицы в отчёте: «COM / EN-100»."""
    return f"{table.file} / {table.sheet}"


def check(tables: Sequence[Table]) -> list[Issue]:
    """Перекрёстная проверка таблиц; все расхождения — предупреждения (их разбирает инженер).

    Нет ни одного листа «Шкафы» — ошибка: сверять не с чем.
    """
    cabinet_tables = [t for t in tables if t.kind == CABINETS]
    if not cabinet_tables:
        return [
            Issue(
                severity=Severity.ERROR,
                code="merge.no_cabinets",
                message="Среди файлов нет листа «Шкафы»: загрузите «Помещения и шкафы» или «Наименование "
                "шкафов» — с ними сверяются коды остальных таблиц.",
            )
        ]
    issues: list[Issue] = []
    issues += [
        Issue(
            severity=Severity.WARNING,
            code="merge.no_sign",
            message="Код шкафа записан без «=» в начале: строка не сверена. Исправьте код.",
            file=table.file,
            sheet=table.sheet,
            row=row.number,
            column=KEY,
            value=row.values[KEY],
        )
        for table in tables
        for row in table.odd
    ]
    known = {code_key(clean_code(r.values[KEY])) for t in cabinet_tables for r in t.rows}

    for table in tables:
        if table.kind == CABINETS:
            continue
        for row in table.rows:
            for column in _CODE_COLUMNS:
                code = clean_code(row.values.get(column, ""))
                if code.startswith(("=", "+")) and code_key(code) not in known:
                    issues.append(
                        Issue(
                            severity=Severity.WARNING,
                            code="merge.unknown_cabinet",
                            message="Шкафа нет на листе «Шкафы» ни одного загруженного файла: добавьте его "
                            "в «Помещения и шкафы» и «Наименование шкафов» или исправьте код.",
                            file=table.file,
                            sheet=table.sheet,
                            row=row.number,
                            column=column,
                            value=code,
                        )
                    )

    for table in cabinet_tables:
        own = {code_key(clean_code(r.values[KEY])) for r in table.rows}
        for other in cabinet_tables:
            if other is table or other.file == table.file:
                continue
            for row in other.rows:
                code = clean_code(row.values[KEY])
                if code_key(code) not in own:
                    issues.append(
                        Issue(
                            severity=Severity.WARNING,
                            code="merge.cabinet_missing",
                            message=f"Шкаф есть в «{other.file}», но его нет в «{table.file}»: списки шкафов "
                            "в файлах должны совпадать.",
                            file=table.file,
                            sheet=table.sheet,
                            column=KEY,
                            value=code,
                        )
                    )

    # Линии кода по таблицам; таблица, где у кода несколько линий (лист «103»: несколько приборов
    # в одном шкафу учёта), для этого кода не сравнивается
    lines: dict[str, dict[str, tuple[str, list[str]]]] = {}
    codes: dict[str, str] = {}
    for table in tables:
        per_code: dict[str, dict[str, str]] = {}
        for row in table.rows:
            line = row.values.get(LINE, "")
            if line:
                code = clean_code(row.values[KEY])
                codes.setdefault(code_key(code), code)
                per_code.setdefault(code_key(code), {}).setdefault(_line_key(line), line)
        for key, found in per_code.items():
            if len(found) != 1:
                continue
            [(line_key, line)] = found.items()
            variant = lines.setdefault(key, {}).setdefault(line_key, (line, []))
            variant[1].append(_where(table))
    for key, variants in lines.items():
        if len(variants) < 2:
            continue
        listed = "; ".join(f"«{line}» — {', '.join(places)}" for line, places in variants.values())
        issues.append(
            Issue(
                severity=Severity.WARNING,
                code="merge.line_differs",
                message="Название линии у шкафа различается между таблицами: приведите его к одному виду "
                "во всех файлах.",
                column=LINE,
                value=f"{codes[key]}: {listed}",
            )
        )
    return issues
