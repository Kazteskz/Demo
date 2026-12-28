"""Выход «Сигналов из SAS»: предупреждения страницы задания и листы книги для проверки инженером."""

from collections.abc import Sequence

from app.core.filenames import safe_name
from app.core.form_book import Fill, FormCell, FormColumn, FormSheet
from app.core.issues import Issue, Severity
from app.domain.tools.signals.sas_signals.extract import SignalProject
from app.domain.tools.signals.sas_signals.model import Channel, Doubt, Kind
from app.domain.tools.signals.sas_signals.transfer import Stay

SIGNALS, EXCLUDED, SUPPLIES, SUMMARY, NOTES = (
    "Сигналы",
    "Исключённые входы",
    "Питание шкафов",
    "Сводка",
    "Замечания",
)
YES, NO = "ДА", "НЕТ"


def output_name(substation: str) -> str:
    """Имя книги: «ПС Боран. Сигналы из SAS.xlsx»."""
    return safe_name(f"ПС {substation}. Сигналы из SAS.xlsx")


def _warning(code: str, message: str, value: str) -> Issue:
    """Предупреждение; code — без приставки инструмента."""
    return Issue(severity=Severity.WARNING, code=f"sas_signals.{code}", message=message, value=value)


def _staying(project: SignalProject, reasons: Sequence[Stay]) -> list[Issue]:
    """Сигналы, которым предложено «НЕТ» в столбце «Переносить», по причинам."""
    return [
        _warning(
            f"stay_{stay.name.lower()}",
            f"{stay.value} В столбце «Переносить» стоит «{NO}»: если сигнал нужен, поставьте «{YES}».",
            f"{channel.text} ({channel.label})",
        )
        for stay in reasons
        for channel in project.of(Kind.SIGNAL)
        if channel.stay == stay
    ]


def issues(project: SignalProject) -> list[Issue]:
    """Всё, что инженеру нужно проверить: сомнения по сигналам и то, что в таблицу не попало."""
    result = [
        _warning(doubt.name.lower(), doubt.value, channel.label)
        for doubt in Doubt
        for channel in project.of(Kind.SIGNAL)
        if doubt in channel.doubts
    ]
    result += _staying(project, (Stay.ON_A8000, Stay.INTERNAL))
    return result + [_warning(lost.code, lost.message, lost.value) for lost in project.lost]


def form_issues(project: SignalProject) -> list[Issue]:
    """Сигналы, отобранные по стоп-словам: известны только при запуске, слова задаются в форме."""
    return _staying(project, (Stay.STOP_WORD, Stay.CABINET))


def _auto(title: str, width: float) -> FormColumn:
    """Столбец с данными из PDF; формат текстовый, чтобы «=D00+W1» не стало формулой."""
    return FormColumn(title, width, Fill.AUTO, text=True)


def _supply(project: SignalProject, cabinet: str) -> str:
    """Клеммы шкафа, на которые подан «плюс» опроса контактов."""
    return ", ".join(dict.fromkeys(s.terminal for s in project.supplies if s.cabinet == cabinet))


def _signals(project: SignalProject) -> FormSheet:
    """Лист сигналов: строки, которые нужно проверить, — жёлтые."""
    columns = [
        FormColumn("№", 5, Fill.AUTO),
        FormColumn("Проверить", 11, Fill.MANUAL, choices=[YES, NO]),
        FormColumn("Что проверить", 48, Fill.AUTO),
        FormColumn("Переносить", 12, Fill.MANUAL, choices=[YES, NO]),
        FormColumn("Почему не переносится", 40, Fill.AUTO),
        _auto("Сигнал", 48),
        _auto("Полевой шкаф", 16),
        _auto("Наименование шкафа", 30),
        _auto("Ряд зажимов", 12),
        _auto("Клемма", 9),
        _auto("Клемма питания", 16),
        _auto("Провод", 13),
        _auto("Контроллер", 17),
        _auto("Вход", 9),
        _auto("Вывод", 8),
        _auto("Второй контроллер", 17),
        _auto("Реле", 11),
        _auto("Контакт реле", 9),
        _auto("Клеммы по пути", 20),
        _auto("Продолжение цепи", 20),
        _auto("Лист проекта", 24),
    ]
    channels = project.of(Kind.SIGNAL)
    rows: list[Sequence[FormCell]] = [
        [
            number,
            YES if c.doubts else NO,
            " ".join(d.value for d in c.doubts),
            NO if c.stay else YES,
            c.stay,
            c.text,
            c.cabinet,
            c.description,
            c.strip,
            c.terminal,
            _supply(project, c.cabinet),
            c.wire,
            c.module,
            c.name,
            c.pin,
            c.twin,
            c.relay,
            c.contact,
            ", ".join(c.passed),
            c.link,
            c.page.label,
        ]
        for number, c in enumerate(channels, start=1)
    ]
    return FormSheet(
        SIGNALS,
        columns,
        rows,
        reserve=0,
        row_fills=[Fill.MANUAL if c.doubts else None for c in channels],
    )


def _reason(channel: Channel) -> str:
    """Почему вход не в сигналах."""
    if channel.kind is Kind.TWIN:
        return f"Дубль: тот же сигнал на листе {channel.link}"
    return "Резерв: к входу ничего не подключено"


def _excluded(project: SignalProject) -> FormSheet:
    """Свободные входы и входы второй стойки."""
    columns = [
        _auto("Контроллер", 17),
        _auto("Вход", 9),
        _auto("Вывод", 8),
        _auto("Второй контроллер", 17),
        _auto("Реле", 11),
        _auto("Причина", 48),
        _auto("Лист проекта", 24),
    ]
    rows = [
        [c.module, c.name, c.pin, c.twin, c.relay, _reason(c), c.page.label]
        for c in project.channels
        if c.kind is not Kind.SIGNAL
    ]
    return FormSheet(EXCLUDED, columns, rows, reserve=0)


def _supplies(project: SignalProject) -> FormSheet:
    """Клеммы полевых шкафов, на которые подан «плюс»."""
    columns = [
        _auto("Полевой шкаф", 16),
        _auto("Наименование шкафа", 30),
        _auto("Клемма питания", 16),
        _auto("Потенциал", 12),
        _auto("Лист проекта", 24),
    ]
    rows = [[s.cabinet, s.description, s.terminal, s.potential, s.page.label] for s in project.supplies]
    return FormSheet(SUPPLIES, columns, rows, reserve=0)


def _summary(project: SignalProject) -> FormSheet:
    """Баланс входов по контроллерам: сигналы + резерв + дубли = всего."""
    titles = ("Всего входов", "Сигналы", "Из них проверить", "Резерв", "Дубли")
    columns = [
        _auto("Контроллер", 17),
        _auto("Марка", 20),
        *(FormColumn(title, 13, Fill.AUTO) for title in titles),
    ]

    def counts(channels: Sequence[Channel]) -> list[FormCell]:
        """Числа строки."""
        by_kind = {kind: sum(c.kind is kind for c in channels) for kind in Kind}
        doubtful = sum(c.kind is Kind.SIGNAL and bool(c.doubts) for c in channels)
        return [len(channels), by_kind[Kind.SIGNAL], doubtful, by_kind[Kind.SPARE], by_kind[Kind.TWIN]]

    rows: list[Sequence[FormCell]] = []
    for module in dict.fromkeys(c.module for c in project.channels):
        channels = [c for c in project.channels if c.module == module]
        rows.append([module, channels[0].model, *counts(channels)])
    rows.append(["Итого", "", *counts(project.channels)])
    return FormSheet(SUMMARY, columns, rows, reserve=0, breaks=frozenset({len(rows) - 1}))


def _notes(project: SignalProject) -> FormSheet:
    """То, что в таблицу не попало."""
    columns = [FormColumn("Замечание", 90, Fill.AUTO), _auto("Где", 70)]
    return FormSheet(NOTES, columns, [[n.message, n.value] for n in project.lost], reserve=0)


def build_book(project: SignalProject) -> list[FormSheet]:
    """Листы книги по порядку."""
    return [_signals(project), _excluded(project), _supplies(project), _summary(project), _notes(project)]
