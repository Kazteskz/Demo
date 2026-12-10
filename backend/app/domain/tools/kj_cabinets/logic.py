"""Дописывание названий шкафов из Словаря в «Откуда»/«Куда» кабельного журнала.

Правила по ТЗ и эталону в docs/03 (Ред 15 = Ред 14 + Словарь):
- в ячейку пишется «<Название из Словаря>», а со следующей строки — номер шкафа из Словаря: прибор и порт
  («-F602-CH1») отбрасываются, прежнее название в ячейке заменяется;
- шкаф, которого нет в Словаре, оставляется как был, ячейка выделяется жёлтым и попадает в файл ошибок;
- обрабатываются сразу оба листа: «Вновь прокладываемый кабель» и «Демонтируемый кабель».
"""

from collections.abc import Mapping
from dataclasses import dataclass

from app.core.issues import Issue, Severity
from app.domain.kj.checks import CellRef, check_endpoint
from app.domain.kj.endpoint import parse_endpoint
from app.domain.kj.table import COLUMN_TITLES, Rows, TableLayout, cell, locate_columns

KJ_SHEETS = ("Вновь прокладываемый кабель", "Демонтируемый кабель")
DICT_SHEET = "Словарь"
KJ_LABEL = "КЖ"
DICT_LABEL = "Словарь"
KJ_TITLE = "Кабельный журнал"
ERRORS_TITLE = "Шкафы. Ошибки"
ERRORS_HEADERS = ("Лист", "Номер строки", "Номер шкафа", "Значение ячейки")

DICT_COLUMNS: dict[str, tuple[str, ...]] = {
    "number": ("номер шкафа",),
    "name": ("название шкафа", "наименование шкафа"),
}
_DICT_TITLES = {"number": "Номер шкафа", "name": "Название шкафа"}
_MISSING_HINT = (
    "Ячейки останутся без названия и будут выделены жёлтым. Чтобы этого избежать, добавьте шкаф в Словарь."
)


@dataclass(frozen=True)
class Cabinet:
    """Запись Словаря: номер шкафа (как в Словаре, без невидимых символов) и название."""

    number: str
    name: str


@dataclass(frozen=True)
class Miss:
    """Строка файла ошибок: ячейка, в которую не удалось дописать название."""

    sheet: str
    row: int
    cabinet: str
    value: str


@dataclass(frozen=True)
class Result:
    """Новые значения ячеек и ячейки для заливки по листам (строка, столбец; с 0), и список ошибок."""

    values: dict[str, dict[tuple[int, int], str]]
    highlights: dict[str, set[tuple[int, int]]]
    misses: list[Miss]


def _tag(issues: list[Issue], label: str) -> list[Issue]:
    """Помечает проблемы именем входного файла."""
    return [issue.model_copy(update={"file": label}) for issue in issues]


def _error(code: str, message: str, sheet: str | None = None, row: int | None = None) -> Issue:
    """Ошибка без привязки к столбцу."""
    return Issue(severity=Severity.ERROR, code=code, message=message, sheet=sheet, row=row)


def read_dictionary(rows: Rows) -> tuple[dict[str, Cabinet], list[Issue]]:
    """Словарь {номер шкафа: запись} и проблемы в нём (помечены файлом «Словарь»).

    Номер проверяется по тем же правилам, что в КЖ. Ошибки: нет столбцов, пустое название, один номер
    с разными названиями. Номер с прибором («=D03+U1-F1») — предупреждение: в КЖ ищется только номер шкафа.
    """
    layout, issues = locate_columns(rows, DICT_SHEET, DICT_COLUMNS)
    if layout is None:
        return {}, _tag(
            [i.model_copy(update={"message": _dict_column_message(i.message)}) for i in issues], DICT_LABEL
        )

    cabinets: dict[str, Cabinet] = {}
    first_row: dict[str, int] = {}
    for index in range(layout.data_start, len(rows)):
        row = rows[index]
        excel_row = index + 1
        raw_number, raw_name = cell(row, layout.columns["number"]), cell(row, layout.columns["name"])
        name = str(raw_name or "").strip()
        if not str(raw_number or "").strip() and not name:
            continue
        ref = CellRef(sheet=DICT_SHEET, row=excel_row, column=_DICT_TITLES["number"])
        number_issues = check_endpoint(raw_number, ref)
        issues += number_issues
        endpoint = parse_endpoint(raw_number)
        if endpoint is None or number_issues:
            continue
        if not name:
            issues.append(
                _error(
                    "dict.no_name",
                    f"У шкафа «{endpoint.designation}» не заполнено «Название шкафа».",
                    DICT_SHEET,
                    excel_row,
                )
            )
            continue
        if endpoint.device:
            issues.append(
                Issue(
                    severity=Severity.WARNING,
                    code="dict.device",
                    message=f"«{endpoint.designation}» — номер прибора, а не шкафа. В КЖ будет искаться "
                    f"шкаф «{endpoint.cabinet}».",
                    sheet=DICT_SHEET,
                    row=excel_row,
                    column=_DICT_TITLES["number"],
                )
            )
        key = endpoint.cabinet
        known = cabinets.get(key)
        if known is not None and known.name != name:
            issues.append(
                _error(
                    "dict.conflict",
                    f"Шкаф «{key}» уже есть в строке {first_row[key]} с названием «{known.name}», "
                    f"здесь — «{name}». Оставьте одно название.",
                    DICT_SHEET,
                    excel_row,
                )
            )
            continue
        cabinets.setdefault(key, Cabinet(number=key, name=name))
        first_row.setdefault(key, excel_row)
    return cabinets, _tag(issues, DICT_LABEL)


def _dict_column_message(message: str) -> str:
    """Сообщение о ненайденном столбце Словаря (вместо общего текста про шапку КЖ)."""
    return (
        message.split(". Проверьте")[0] + ". В Словаре должны быть столбцы «Номер шкафа» и «Название шкафа»."
    )


def check_sheets(kj: Mapping[str, Rows], dictionary: Mapping[str, Rows]) -> list[Issue]:
    """Листы по ТЗ: в КЖ ровно «Вновь прокладываемый кабель» и «Демонтируемый кабель», в Словаре — «Словарь».

    Нет нужного листа — ошибка, лишний лист в КЖ — предупреждение (он не обрабатывается).
    """
    issues: list[Issue] = []
    for sheet in KJ_SHEETS:
        if sheet not in kj:
            issues.append(
                _error("file.no_sheet", f"В КЖ нет листа «{sheet}». Нужны оба листа: {_quoted(KJ_SHEETS)}.")
            )
    for sheet in kj:
        if sheet not in KJ_SHEETS:
            issues.append(
                Issue(
                    severity=Severity.WARNING,
                    code="kj.extra_sheet",
                    message=f"Лист «{sheet}» не обрабатывается: в КЖ должны быть только листы "
                    f"{_quoted(KJ_SHEETS)}.",
                    sheet=sheet,
                )
            )
    issues = _tag(issues, KJ_LABEL)
    if DICT_SHEET not in dictionary:
        found = _quoted(tuple(dictionary))
        issues += _tag(
            [_error("file.no_sheet", f"В Словаре нет листа «{DICT_SHEET}». В файле есть листы: {found}.")],
            DICT_LABEL,
        )
    return issues


def _quoted(names: tuple[str, ...]) -> str:
    """«А», «Б» — для сообщений."""
    return ", ".join(f"«{name}»" for name in names)


def plan(kj: Mapping[str, Rows]) -> tuple[dict[str, TableLayout], list[Issue]]:
    """Разметка обоих листов КЖ и проверка номеров шкафов во всех кабелях (проблемы помечены «КЖ»)."""
    layouts: dict[str, TableLayout] = {}
    issues: list[Issue] = []
    for sheet in KJ_SHEETS:
        if sheet not in kj:
            continue
        layout, sheet_issues = locate_columns(kj[sheet], sheet)
        issues += sheet_issues
        if layout is None:
            continue
        layouts[sheet] = layout
        for index, row in _cable_rows(kj[sheet], layout):
            for key in ("from", "to"):
                ref = CellRef(sheet=sheet, row=index + 1, column=COLUMN_TITLES[key])
                issues += check_endpoint(cell(row, layout.columns[key]), ref)
    return layouts, _tag(issues, KJ_LABEL)


def _cable_rows(rows: Rows, layout: TableLayout) -> list[tuple[int, list[object]]]:
    """Строки данных с заполненным номером кабеля: (индекс с 0, строка)."""
    result: list[tuple[int, list[object]]] = []
    for index in range(layout.data_start, len(rows)):
        row = list(rows[index])
        if str(cell(row, layout.columns["number"]) or "").strip():
            result.append((index, row))
    return result


def missing_cabinets(
    kj: Mapping[str, Rows], layouts: Mapping[str, TableLayout], cabinets: Mapping[str, Cabinet]
) -> list[Issue]:
    """Предупреждения о шкафах КЖ, которых нет в Словаре: такие ячейки будут выделены жёлтым.

    Показываются и для ячеек с ошибкой в номере (например, кириллица): инженер сразу видит обе проблемы.
    """
    issues: list[Issue] = []
    for sheet, layout in layouts.items():
        for index, row in _cable_rows(kj[sheet], layout):
            for key in ("from", "to"):
                endpoint = parse_endpoint(cell(row, layout.columns[key]))
                if endpoint is not None and endpoint.cabinet not in cabinets:
                    issues.append(
                        Issue(
                            severity=Severity.WARNING,
                            code="dict.missing",
                            message=f"Шкафа «{endpoint.cabinet}» нет в Словаре. {_MISSING_HINT}",
                            file=KJ_LABEL,
                            sheet=sheet,
                            row=index + 1,
                            column=COLUMN_TITLES[key],
                        )
                    )
    return issues


def fill_names(
    kj: Mapping[str, Rows], layouts: Mapping[str, TableLayout], cabinets: Mapping[str, Cabinet]
) -> Result:
    """Новые значения «Откуда»/«Куда»; ненайденные шкафы — в заливку и в список ошибок по листам и строкам."""
    result = Result(values={}, highlights={}, misses=[])
    for sheet, layout in layouts.items():
        values = result.values.setdefault(sheet, {})
        marks = result.highlights.setdefault(sheet, set())
        for index, row in _cable_rows(kj[sheet], layout):
            for key in ("from", "to"):
                col = layout.columns[key]
                raw = cell(row, col)
                endpoint = parse_endpoint(raw)
                cabinet = cabinets.get(endpoint.cabinet) if endpoint else None
                if cabinet is None:
                    marks.add((index, col))
                    text = "" if raw is None else str(raw)
                    result.misses.append(Miss(sheet, index + 1, endpoint.cabinet if endpoint else "", text))
                else:
                    values[(index, col)] = f"{cabinet.name}\n{cabinet.number}"
    return result
