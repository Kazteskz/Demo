"""Книга «Мастер сигналов»: раскладка по местам, исключённые входы, шкафы, кабели, сводка и пояснения.

Листы EPLAN (.emp) собираются из самой раскладки (macro.py), а не из этой книги.
"""

from collections import Counter

from app.core.filenames import safe_name
from app.core.form_book import Fill, FormCell, FormColumn, FormSheet
from app.domain.tools.signals.sas_signals.report import NO, YES
from app.domain.tools.signals.signal_master.cabinets import Cabinet, CabinetMap
from app.domain.tools.signals.signal_master.plan import Plan, Slot, SlotType
from app.domain.tools.signals.signal_master.source import Source

MASTER, EXCLUDED, CABINETS, CABLES, SUMMARY, NOTES = (
    "Мастер_сигналов",
    "Исключённые",
    "Шкафы",
    "Кабели",
    "Сводка",
    "Пояснения",
)
RESERVE_TEXT = "РЕЗЕРВ"

# Столбец, ширина, что в нём
_COLUMNS: tuple[tuple[str, float, str], ...] = (
    (
        "Тип места",
        14,
        "CONTINUE — обычный вход, NEW_CABINET — первый вход шкафа, с питанием, RESERVE — резерв",
    ),
    ("Клемма -X300", 9, "Клемма ряда -X300"),
    ("Сигнал", 46, "Название сигнала"),
    ("Провод", 13, "Номер провода от -X300 до полевой клеммы"),
    ("Клемма -X1", 8, "Клемма ряда -X1, с которой подаётся W1.3+ (только NEW_CABINET)"),
    ("Ряд питания", 12, "Ряд зажимов полевого шкафа, куда приходит W1.3+"),
    ("Клемма питания", 11, "Полевая клемма, куда приходит W1.3+"),
    ("Новый шкаф", 16, "Код полевого шкафа в новом проекте"),
    ("Название шкафа", 38, "Подпись полевого шкафа"),
    ("Ряд зажимов", 11, "Ряд зажимов (или прибор) полевого шкафа"),
    ("Клемма", 10, "Полевая клемма"),
    ("Проверить", 11, "ДА — строку нужно проверить (жёлтая)"),
    ("Что проверить", 50, "Почему строку нужно проверить"),
    ("Старый шкаф", 16, "Код полевого шкафа в старом проекте"),
    ("Старый вход", 24, "Вход старого контроллера"),
    ("Старое реле", 11, "Промежуточное реле, которое убирается"),
    ("Лист старого проекта", 24, "Лист старого проекта"),
    ("Номер кабеля", 14, "Номер нового кабеля от полевого шкафа"),
    ("Тип кабеля", 15, "Марка, жильность и сечение кабеля"),
    ("Жила сигнала", 10, "Жила сигнала"),
    ("Жила питания", 10, "Жила питания W1.3+ (только NEW_CABINET)"),
)
_NUMBERS = {"Клемма -X1", "Жила сигнала", "Жила питания"}


def output_name(substation: str) -> str:
    """Имя книги: «ПС Боран. Мастер сигналов.xlsx»."""
    return safe_name(f"ПС {substation}. Мастер сигналов.xlsx")


def _auto(title: str, width: float, text: bool = True) -> FormColumn:
    """Столбец без цвета происхождения; текстовый, чтобы «=X00+W1» не стало формулой."""
    return FormColumn(title, width, Fill.AUTO, text=text)


def _review(slot: Slot, loaded: bool) -> str:
    """Что проверить в строке; «» — ничего. loaded — соответствие шкафов загружено."""
    if slot.signal is None:
        return ""
    reasons = [slot.signal.doubt]
    if loaded and slot.cabinet and not slot.cabinet.known:
        reasons.append("Шкафа нет в соответствии шкафов.")
    if slot.type is SlotType.NEW_CABINET and not slot.field_power[1]:
        reasons.append("Не указана клемма питания полевого шкафа.")
    return " ".join(r for r in reasons if r)


def _row(slot: Slot, reason: str) -> list[FormCell]:
    """Строка мастера; у резерва заполнено только место."""
    head: list[FormCell] = [slot.type.value, slot.terminal]
    signal, cabinet = slot.signal, slot.cabinet
    if signal is None:
        return [*head, RESERVE_TEXT, "", None, *[""] * 6, NO, *[""] * 7, None, None]
    return [
        *head,
        signal.text,
        signal.wire,
        slot.power_terminal,
        *slot.field_power,
        cabinet.code if cabinet else "",
        cabinet.name if cabinet else "",
        signal.strip,
        signal.pin,
        YES if reason else NO,
        reason,
        signal.cabinet,
        f"{signal.module} {signal.channel}".strip(),
        signal.relay,
        signal.page,
        slot.cable.number if slot.cable else "",
        slot.cable.type if slot.cable else "",
        slot.core,
        slot.power_core,
    ]


def _master(plan: Plan, loaded: bool) -> FormSheet:
    """Главный лист: строка на каждое место, толстая линия над новым листом, резерв серый, сомнения жёлтые."""
    reasons = [_review(slot, loaded) for slot in plan.slots]
    fills = [
        Fill.MANUAL if reason else Fill.AUTO if slot.type is SlotType.RESERVE else None
        for slot, reason in zip(plan.slots, reasons, strict=True)
    ]
    return FormSheet(
        MASTER,
        [_auto(title, width, title not in _NUMBERS) for title, width, _ in _COLUMNS],
        [_row(slot, reason) for slot, reason in zip(plan.slots, reasons, strict=True)],
        reserve=0,
        breaks=frozenset(i for i, slot in enumerate(plan.slots) if slot.index == 1 and i),
        row_fills=fills,
        colored=False,
    )


def _excluded(source: Source) -> FormSheet:
    """Входы старого проекта, которых в новом нет: сигналы с «НЕТ», затем свободные входы."""
    columns = [
        _auto("Контроллер", 17),
        _auto("Вход", 9),
        _auto("Сигнал", 48),
        _auto("Причина", 70),
        _auto("Лист проекта", 24),
    ]
    rows = [[e.module, e.channel, e.text, e.reason, e.page] for e in source.kept + source.spare]
    return FormSheet(EXCLUDED, columns, rows, reserve=0, colored=False)


def _cabinets(plan: Plan, loaded: bool) -> FormSheet:
    """Полевые шкафы: старый и новый код, откуда питание, на каких листах."""
    slots: dict[Cabinet, list[Slot]] = {}
    for slot in plan.slots:
        if slot.cabinet:
            slots.setdefault(slot.cabinet, []).append(slot)
    power = {s.cabinet.code: s for s in plan.slots if s.cabinet and s.type is SlotType.NEW_CABINET}
    columns = [
        _auto("Код в SAS", 16),
        _auto("Код в PAS", 16),
        _auto("Название", 42),
        _auto("Сигналов", 10, text=False),
        _auto("Клемма -X1", 11, text=False),
        _auto("Клемма питания в шкафу", 16),
        _auto("Листы", 34),
    ]
    rows: list[list[FormCell]] = [
        [
            cabinet.old,
            cabinet.code,
            cabinet.name,
            len(items),
            power[cabinet.code].power_terminal,
            ":".join(part for part in power[cabinet.code].field_power if part),
            ", ".join(dict.fromkeys(s.page for s in items)),
        ]
        for cabinet, items in slots.items()
    ]
    fills = [Fill.MANUAL if loaded and not c.known else None for c in slots]
    return FormSheet(CABINETS, columns, rows, reserve=0, row_fills=fills, colored=False)


def _cables(plan: Plan) -> FormSheet:
    """Новые кабели: сколько жил занято и в запасе, от какого шкафа, на каких листах."""
    slots: dict[str, list[Slot]] = {}
    for slot in plan.slots:
        if slot.cable:
            slots.setdefault(slot.cable.number, []).append(slot)
    columns = [
        _auto("Номер кабеля", 16),
        _auto("Тип", 16),
        _auto("Жил занято", 11, text=False),
        _auto("Жил в запасе", 12, text=False),
        _auto("Шкаф", 16),
        _auto("Название шкафа", 42),
        _auto("Листы", 34),
    ]
    rows: list[list[FormCell]] = []
    for number, items in slots.items():
        cable, cabinet = items[0].cable, items[0].cabinet
        assert cable is not None and cabinet is not None
        pages = ", ".join(dict.fromkeys(s.page for s in items))
        spare = cable.cores - cable.used
        rows.append([number, cable.type, cable.used, spare, cabinet.code, cabinet.name, pages])
    return FormSheet(CABLES, columns, rows, reserve=0, colored=False)


def _summary(source: Source, plan: Plan) -> FormSheet:
    """Баланс: перенесено + не переносится + свободные входы = всего; и сколько занято в новом проекте."""
    kept = Counter(e.reason for e in source.kept)
    spare = Counter(e.reason.partition(":")[0] for e in source.spare)
    total = len(source.signals) + len(source.kept) + len(source.spare)
    types = Counter(s.type for s in plan.slots)
    rows: list[list[FormCell]] = [
        ["Входов старого проекта", total],
        ["Перенесено в мастер", len(source.signals)],
        *(["Не переносится: " + reason, count] for reason, count in kept.items()),
        *(["Свободный вход: " + reason, count] for reason, count in spare.items()),
        ["Листов нового проекта", len({s.page for s in plan.slots})],
        ["Модулей DI-8113", len({s.module for s in plan.slots})],
        ["Полевых шкафов (отводов питания -X1)", types[SlotType.NEW_CABINET]],
        ["Резервных мест на листах", types[SlotType.RESERVE]],
    ]
    columns = [_auto("Показатель", 90), _auto("Количество", 12, text=False)]
    first_new = 2 + len(kept) + len(spare)
    return FormSheet(SUMMARY, columns, rows, reserve=0, breaks=frozenset({first_new}), colored=False)


def _notes() -> FormSheet:
    """Что в столбцах первого листа."""
    columns = [_auto("Столбец", 20), _auto("Что в нём", 110)]
    rows = [[title, note] for title, _, note in _COLUMNS]
    return FormSheet(NOTES, columns, rows, reserve=0, colored=False)


def build_book(source: Source, cabinets: CabinetMap, plan: Plan) -> list[FormSheet]:
    """Листы книги по порядку."""
    return [
        _master(plan, cabinets.loaded),
        _excluded(source),
        _cabinets(plan, cabinets.loaded),
        _cables(plan),
        _summary(source, plan),
        _notes(),
    ]
