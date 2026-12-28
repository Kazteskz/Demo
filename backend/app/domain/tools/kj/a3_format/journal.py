"""Разбор листа КЖ (вид — как у результата «Создание КЖ и СКС схем») в строки для листов А3."""

from collections.abc import Sequence
from dataclasses import dataclass

from app.core.issues import Issue, Severity
from app.domain.kj.checks import CellRef, check_length, parse_length
from app.domain.kj.table import HEADER_SCAN_ROWS, Rows, cell, locate_columns, normalize_header
from app.domain.kj.text import clean, normalize, upper_patch

DEFAULT_SHEET = "Вновь прокладываемый кабель"
NEW_TITLE = "Кабельный журнал вновь прокладываемых кабелей и кабелей связи"
DISMANTLED_TITLE = "Кабельный журнал демонтируемых контрольных кабелей и кабелей связи"

# Латинские двойники в шапках из Eplan («Hoмep кaбeля») → буквы кириллицы
_HOMOGLYPHS = str.maketrans("ABCEHKMOPTXaceopxyk", "АВСЕНКМОРТХасеорхук")
_COLUMNS: dict[str, tuple[str, ...]] = {
    "unit": ("монт. единица", "монтажная единица"),
    "number": ("номер кабеля", "№ кабеля"),
    "brand": ("тип кабеля", "марка кабеля"),
    "cores": ("жильность х сечение", "жильность"),
    "used": ("кол-во исп. жил", "кол-во использ. жил"),
    "source": ("откуда", "от куда"),
    "target": ("куда",),
    "length": ("проект",),
    "fact": ("факт",),
    "note": ("примечание",),
}
_TITLES = {
    "unit": "Монт. единица",
    "number": "Номер кабеля",
    "brand": "Тип кабеля",
    "cores": "Жильность X Сечение",
    "used": "Кол-во исп. жил",
    "source": "Откуда",
    "target": "Куда",
    "length": "Длина (м), проект",
    "fact": "Длина (м), факт",
    "note": "Примечание",
}
_HINT = "Нужен КЖ такого же вида, как результат «Создание КЖ и СКС схем»."


@dataclass(frozen=True)
class UnitRow:
    """Строка-заголовок: название монтажной единицы на всю ширину таблицы."""

    name: str


@dataclass(frozen=True)
class CableRow:
    """Строка кабеля; number — в скобках, если начинается с «=»; длины — None, если не указаны."""

    number: str
    brand: str
    cores: str
    used: str
    source: str
    target: str
    length: float | None
    fact: float | None
    note: str


type JournalRow = UnitRow | CableRow


@dataclass(frozen=True)
class Journal:
    """Строки КЖ по порядку (заголовки и кабели) и название документа, подобранное по листу."""

    rows: list[JournalRow]
    title: str


def _number(value: object) -> str:
    """Номер кабеля в скобках, как в шаблоне: «=D00-W1R01» → «(=D00-W1R01)»; уже в скобках — как есть."""
    text = normalize(value)
    return f"({text})" if text.startswith("=") else text


def _endpoint(value: object) -> str:
    """«Откуда»/«Куда»: переносы строк (название и адрес) сохраняются, лишние пробелы убираются,
    Patch в кодах — заглавными."""
    return upper_patch(
        "\n".join(line for line in (normalize(part) for part in clean(value).split("\n")) if line)
    )


def document_title(sheet: str, notes: list[str]) -> tuple[str, bool]:
    """Название документа по имени листа; (название, True). Имя ни о чём не говорит — по примечаниям
    большинства кабелей, (название, False)."""
    name = sheet.lower()
    if "демонт" in name:
        return DISMANTLED_TITLE, True
    if "вновь" in name:
        return NEW_TITLE, True
    dismantled = sum("демонт" in note.lower() for note in notes)
    return (DISMANTLED_TITLE if dismantled * 2 > len(notes) else NEW_TITLE), False


def _is_new(cable: CableRow) -> bool:
    """Вновь прокладываемый: «*» в конце номера или «вновь» в примечании (и не «демонтируемый»)."""
    note = cable.note.lower()
    return "демонт" not in note and (cable.number.rstrip(")").endswith("*") or "вновь" in note)


def _is_unmarked(cable: CableRow) -> bool:
    """Ни по номеру, ни по примечанию не понять, новый кабель, существующий или демонтируемый."""
    note = cable.note.lower()
    return not _is_new(cable) and "существующ" not in note and "демонт" not in note


def select_rows(rows: Sequence[JournalRow], title: str) -> list[JournalRow]:
    """Строки для документа title: в журнале вновь прокладываемых — только новые кабели, в журнале
    демонтируемых — без новых и существующих. Монтажные единицы без кабелей убираются."""
    dismantled = title == DISMANTLED_TITLE
    result: list[JournalRow] = []
    unit: UnitRow | None = None
    for row in rows:
        if isinstance(row, UnitRow):
            unit = row
            continue
        old = not _is_new(row) and "существующ" not in row.note.lower()
        if not (old if dismantled else _is_new(row)):
            continue
        if unit is not None:
            result.append(unit)
            unit = None
        result.append(row)
    return result


def parse(rows: Rows, sheet: str) -> tuple[Journal | None, list[Issue]]:
    """Строки листа и проблемы. Ошибки: нет столбца, длина не числом, нет ни одного кабеля.

    Предупреждения: строка без номера кабеля (в листы не попадёт), название документа не по имени листа,
    кабель без признака нового.
    """
    header = [
        [normalize_header(value).translate(_HOMOGLYPHS) for value in row] for row in rows[:HEADER_SCAN_ROWS]
    ]
    layout, issues = locate_columns(header, sheet, _COLUMNS, _TITLES, _HINT)
    if layout is None:
        return None, issues

    result: list[JournalRow] = []
    notes: list[str] = []
    unit = ""
    for index in range(layout.data_start, len(rows)):
        values = {key: cell(rows[index], column) for key, column in layout.columns.items()}
        name = normalize(values["unit"])
        if name and name != unit:
            unit = name
            result.append(UnitRow(name))
        number = _number(values["number"])
        if not number:
            if any(clean(value) for key, value in values.items() if key != "unit"):
                issues.append(
                    Issue(
                        severity=Severity.WARNING,
                        code="a3.no_number",
                        message="В строке нет номера кабеля: в оформленный журнал она не попадёт.",
                        sheet=sheet,
                        row=index + 1,
                        column=_TITLES["number"],
                    )
                )
            continue
        wrong = [
            issue
            for key in ("length", "fact")
            for issue in check_length(values[key], CellRef(sheet, index + 1, _TITLES[key]))
        ]
        if wrong:
            issues += wrong
            continue
        note = normalize(values["note"])
        notes.append(note)
        result.append(
            CableRow(
                number=number,
                brand=normalize(values["brand"]),
                cores=normalize(values["cores"]),
                used=normalize(values["used"]),
                source=_endpoint(values["source"]),
                target=_endpoint(values["target"]),
                length=parse_length(values["length"]),
                fact=parse_length(values["fact"]),
                note=note,
            )
        )
    if not notes:
        if not issues:
            issues.append(
                Issue(
                    severity=Severity.ERROR,
                    code="a3.no_cables",
                    message=f"На листе «{sheet}» нет ни одного кабеля: оформлять нечего.",
                    sheet=sheet,
                )
            )
        return None, issues

    title, by_sheet = document_title(sheet, notes)
    if not by_sheet:
        issues.append(
            Issue(
                severity=Severity.WARNING,
                code="a3.title",
                message="По имени листа не понять, вновь прокладываемые это кабели или демонтируемые. "
                f"Название документа подставлено по примечаниям: «{title}». Проверьте его в форме.",
                sheet=sheet,
                value=sheet,
            )
        )
    if title == NEW_TITLE:
        issues += [
            Issue(
                severity=Severity.WARNING,
                code="a3.unmarked",
                message="Не понять, новый ли это кабель: нет ни «*» в номере, ни пояснения в «Примечании». "
                "В журнал вновь прокладываемых он не попадёт.",
                sheet=sheet,
                value=row.number,
            )
            for row in result
            if isinstance(row, CableRow) and _is_unmarked(row)
        ]
    return Journal(result, title), issues
