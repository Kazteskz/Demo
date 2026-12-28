"""Чтение проверенной инженером книги «Сигналы из SAS»: что переносится, что нет и сходится ли баланс."""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from app.core.issues import Issue, Severity
from app.domain.kj.table import Rows, cell, locate_columns
from app.domain.kj.text import clean, normalize
from app.domain.tools.signals.sas_signals.report import EXCLUDED, NO, SIGNALS, SUMMARY, YES

_HINT = "Нужна книга из инструмента «Сигналы из SAS»; если она старая, соберите её заново."
_TITLES = (
    "Проверить",
    "Что проверить",
    "Переносить",
    "Почему не переносится",
    "Сигнал",
    "Полевой шкаф",
    "Наименование шкафа",
    "Ряд зажимов",
    "Клемма",
    "Клемма питания",
    "Провод",
    "Контроллер",
    "Вход",
    "Реле",
    "Лист проекта",
)
_EXCLUDED_TITLES = ("Контроллер", "Вход", "Причина", "Лист проекта")
_SUMMARY_TITLES = ("Контроллер", "Всего входов")
# Незаполненный столбец переносимого сигнала → код проблемы и сообщение
_EMPTY = {
    "Сигнал": ("no_text", "Не заполнено название сигнала: на схеме надпись будет пустой."),
    "Полевой шкаф": (
        "no_cabinet",
        "Не указан полевой шкаф: сигнал поставлен в конец, рамки шкафа и питания у него не будет.",
    ),
    "Ряд зажимов": ("no_strip", "Не указан ряд зажимов полевого шкафа: на схеме он будет пустым."),
    "Клемма": ("no_pin", "Не указана полевая клемма: на схеме она будет пустой."),
    "Провод": ("no_wire", "Не указан номер провода: на схеме он будет пустым."),
}


@dataclass(frozen=True)
class Signal:
    """Переносимый сигнал: как в проверенной таблице. doubt — что осталось проверить (пусто — ничего)."""

    row: int
    text: str
    cabinet: str
    description: str
    strip: str
    pin: str
    power: tuple[str, ...]  # клеммы питания шкафа: («-X10:1», «-X10:17»)
    wire: str
    module: str
    channel: str
    relay: str
    page: str
    doubt: str = ""


@dataclass(frozen=True)
class Excluded:
    """Вход, который в новый проект не идёт, и почему."""

    module: str
    channel: str
    text: str
    reason: str
    page: str


@dataclass
class Source:
    """Прочитанная книга."""

    signals: list[Signal] = field(default_factory=list)
    kept: list[Excluded] = field(default_factory=list)  # сигналы с «НЕТ»
    spare: list[Excluded] = field(default_factory=list)  # свободные входы и дубли


def _table(
    rows: Rows, sheet: str, titles: Sequence[str]
) -> tuple[list[tuple[int, dict[str, str]]], list[Issue]]:
    """Строки листа по заголовкам: (номер строки Excel, значения); пустые пропускаются."""
    names = {title: title for title in titles}
    layout, issues = locate_columns(rows, sheet, {t: (t.lower(),) for t in titles}, names, _HINT)
    if layout is None:
        return [], issues
    result = []
    for index in range(layout.data_start, len(rows)):
        values = {title: normalize(cell(rows[index], col)) for title, col in layout.columns.items()}
        if any(values.values()):
            result.append((index + 1, values))
    return result, issues


def _signal(row: int, values: Mapping[str, str], doubt: str) -> Signal:
    """Сигнал из строки таблицы."""
    power = tuple(p.strip() for p in values["Клемма питания"].split(",") if p.strip())
    return Signal(
        row=row,
        text=values["Сигнал"],
        cabinet=values["Полевой шкаф"],
        description=values["Наименование шкафа"],
        strip=values["Ряд зажимов"],
        pin=values["Клемма"],
        power=power,
        wire=values["Провод"],
        module=values["Контроллер"],
        channel=values["Вход"],
        relay=values["Реле"],
        page=values["Лист проекта"],
        doubt=doubt,
    )


def _read_signals(rows: Rows, source: Source) -> list[Issue]:
    """Лист «Сигналы» → signals и kept. Ошибка — нет столбца или в «Переносить» не «ДА»/«НЕТ»."""
    table, issues = _table(rows, SIGNALS, _TITLES)

    def add(severity: Severity, code: str, message: str, column: str, row: int, value: str) -> None:
        issues.append(
            Issue(
                severity=severity,
                code=f"signal_master.{code}",
                message=message,
                sheet=SIGNALS,
                row=row,
                column=column,
                value=value,
            )
        )

    for row, values in table:
        if not any(value for title, value in values.items() if title not in {"Проверить", "Переносить"}):
            continue  # остался только ответ в пустой строке
        label = f"{values['Сигнал'] or 'без названия'} ({values['Контроллер']} {values['Вход']})"
        answer = values["Переносить"].upper()
        if answer not in {YES, NO}:
            message = f"В столбце «Переносить» нужно «{YES}» или «{NO}»."
            add(Severity.ERROR, "answer", message, "Переносить", row, label)
            continue
        if answer == NO:
            reason = (
                values["Почему не переносится"] or "Решение инженера: в столбце «Переносить» стоит «НЕТ»."
            )
            source.kept.append(
                Excluded(
                    values["Контроллер"], values["Вход"], values["Сигнал"], reason, values["Лист проекта"]
                )
            )
            continue
        reasons: list[str] = []
        if values["Проверить"].upper() == YES:
            reasons.append(values["Что проверить"] or "Отмечен «ДА» в столбце «Проверить».")
            message = (
                "Сигнал не проверен: в столбце «Проверить» стоит «ДА». Исправьте данные и поставьте «НЕТ»."
            )
            add(Severity.WARNING, "unchecked", message, "Проверить", row, label)
        for title, (code, message) in _EMPTY.items():
            if not values[title]:
                add(Severity.WARNING, code, message, title, row, label)
                reasons.append(message)
        if values["Клемма"] == "?":
            message = "Вместо номера полевой клеммы стоит «?»: так он и попадёт на схему."
            add(Severity.WARNING, "unknown_pin", message, "Клемма", row, label)
            reasons.append(message)
        source.signals.append(_signal(row, values, " ".join(dict.fromkeys(reasons))))

    places = Counter((s.cabinet, s.strip, s.pin) for s in source.signals)
    for s in source.signals:
        if s.cabinet and s.strip and s.pin not in {"", "?"} and places[s.cabinet, s.strip, s.pin] > 1:
            message = "Одна и та же полевая клемма указана у нескольких сигналов."
            value = f"{s.cabinet} {s.strip}:{s.pin}, {s.text}"
            add(Severity.WARNING, "same_terminal", message, "Клемма", s.row, value)
    return issues


def _warning(code: str, message: str, value: str | None = None) -> Issue:
    """Предупреждение о книге."""
    return Issue(severity=Severity.WARNING, code=f"signal_master.{code}", message=message, value=value)


def _read_spare(sheets: Mapping[str, Rows], source: Source) -> list[Issue]:
    """Лист «Исключённые входы» → spare; нет листа или его столбцов — предупреждение."""
    table, issues = _table(sheets.get(EXCLUDED, []), EXCLUDED, _EXCLUDED_TITLES)
    if issues:
        message = f"Лист «{EXCLUDED}» не прочитан: свободных входов старого проекта в сводке не будет."
        return [_warning("no_excluded", message)]
    source.spare = [
        Excluded(v["Контроллер"], v["Вход"], "", v["Причина"], v["Лист проекта"]) for _, v in table
    ]
    return []


def _check_balance(sheets: Mapping[str, Rows], source: Source) -> list[Issue]:
    """Сходится ли число строк с числом входов старого проекта («Сводка», строка «Итого»)."""
    table, issues = _table(sheets.get(SUMMARY, []), SUMMARY, _SUMMARY_TITLES)
    total = next((v["Всего входов"] for _, v in table if v["Контроллер"] == "Итого"), "")
    if issues or not total.isdigit():
        message = f"Лист «{SUMMARY}» не прочитан: не проверить, все ли входы старого проекта на месте."
        return [_warning("no_summary", message)]
    found = len(source.signals) + len(source.kept) + len(source.spare)
    if found == int(total):
        return []
    message = (
        "Число строк в книге не равно числу входов старого проекта: строки удалены или добавлены. Чтобы не "
        f"переносить сигнал, не удаляйте строку, а поставьте «{NO}» в столбце «Переносить»."
    )
    return [_warning("balance", message, f"входов {total}, строк {found}")]


def read_source(sheets: Mapping[str, Rows]) -> tuple[Source | None, list[Issue]]:
    """Книга «Сигналы из SAS». None — ошибки: нет листа или столбца, нет ответа, переносить нечего."""
    if SIGNALS not in sheets:
        found = ", ".join(f"«{clean(name)}»" for name in sheets)
        message = f"В книге нет листа «{SIGNALS}». {_HINT} В файле есть листы: {found}."
        return None, [Issue(severity=Severity.ERROR, code="signal_master.no_sheet", message=message)]
    source = Source()
    issues = _read_signals(sheets[SIGNALS], source)
    if any(i.severity is Severity.ERROR for i in issues):
        return None, issues
    if not source.signals:
        message = f"Ни у одного сигнала нет «{YES}» в столбце «Переносить»: раскладывать нечего."
        return None, [*issues, Issue(severity=Severity.ERROR, code="signal_master.empty", message=message)]
    issues += _read_spare(sheets, source)
    return source, issues + (_check_balance(sheets, source) if source.spare else [])
