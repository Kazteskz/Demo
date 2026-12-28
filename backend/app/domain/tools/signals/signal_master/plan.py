"""Раскладка сигналов по модулям DI-8113: 8 входов на лист, шкафы подряд, резервы, клеммы -X300 и питание -X1.

По ТЗ (5.1): сигналы шкафа стоят подряд; у первого сигнала шкафа — отвод питания с очередной клеммы -X1;
незаполненные места листа — резерв. Клеммы -X300 — «<стойка>.<номер>» и на каждой стойке считаются заново.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING

from app.core.issues import Issue, Severity
from app.domain.tools.signals.signal_master.cabinets import Cabinet, CabinetMap
from app.domain.tools.signals.signal_master.source import Signal
from app.domain.tools.survey.survey_book.text import clean_code

if TYPE_CHECKING:
    from app.domain.tools.signals.signal_master.cables import Cable

SLOTS = 8  # входов на листе: один байт модуля
# Решение инженера: в стойке не больше 11 модулей; дальше — следующая стойка, модули DI-8113 с 5-го места
_RACK_LAST, _RACK_FIRST = 11, 5
_PAGE_RE = re.compile(r"(=[^\s/]+\+[^\s/]+)/(\d+)")
_MODULE_RE = re.compile(r"(-?A(\d+))\.(\d+)(?:\s+(\d+)\.(\d+))?")


class SlotType(StrEnum):
    """Какой макрос вставить в место листа (ТЗ, 5.2)."""

    CONTINUE = "CONTINUE"
    NEW_CABINET = "NEW_CABINET"
    RESERVE = "RESERVE"


class SettingsError(ValueError):
    """Параметр формы не по формату; текст — для пользователя."""


@dataclass(frozen=True)
class Module:
    """Модуль DI-8113: стойка «-A301», номер в ней и первая клемма -X300, если задана вручную."""

    rack: str
    number: int
    terminal: tuple[int, int] | None = None

    @property
    def code(self) -> str:
        """Обозначение: «-A301.9»."""
        return f"{self.rack}.{self.number}"


@dataclass(frozen=True)
class Settings:
    """Начальные номера нового проекта. whole — шкаф до 8 сигналов не разрывать между листами."""

    cabinet: str  # «=X00+W1»
    page: int
    modules: tuple[Module, ...]
    power: int = 1  # первая клемма -X1
    whole: bool = False


def parse_page(text: str) -> tuple[str, int]:
    """«=X00+W1/33» → шкаф и номер листа."""
    match = _PAGE_RE.fullmatch(clean_code(text))
    if match is None:
        raise SettingsError(f"«Первый лист» — «{text}», а нужно в виде «=X00+W1/33».")
    return match[1], int(match[2])


def parse_modules(text: str) -> tuple[Module, ...]:
    """«-A301.9 1.01, -A301.10» → модули по порядку; клемма после модуля необязательна."""
    modules: list[Module] = []
    for part in filter(None, (p.strip() for p in re.split(r"[,;\n]", clean_code(text)))):
        match = _MODULE_RE.fullmatch(part)
        if match is None:
            raise SettingsError(
                f"«Модули DI-8113»: непонятная запись «{part}». Нужно в виде «-A301.9, -A301.10»; первую "
                "клемму -X300 можно указать после модуля: «-A302.7 2.17»."
            )
        terminal = (int(match[4]), int(match[5])) if match[4] else None
        modules.append(Module(f"-{match[1].lstrip('-')}", int(match[3]), terminal))
    if not modules:
        raise SettingsError("«Модули DI-8113»: укажите хотя бы один модуль, например «-A301.9».")
    codes = [m.code for m in modules]
    if twice := next((c for c in codes if codes.count(c) > 1), None):
        raise SettingsError(f"«Модули DI-8113»: модуль «{twice}» указан дважды.")
    return tuple(modules)


@dataclass(frozen=True)
class Slot:
    """Место на листе: вход модуля с сигналом или резерв (signal=None)."""

    page: str
    module: str
    byte: int  # 1 — IN D00…D07, 2 — IN D10…D17
    index: int  # 1…8
    terminal: str  # клемма -X300
    type: SlotType
    signal: Signal | None = None
    cabinet: Cabinet | None = None
    power_terminal: int | None = None  # клемма -X1
    field_power: tuple[str, str] = ("", "")  # ряд и клемма питания в полевом шкафу
    cable: "Cable | None" = None  # заполняет cables.lay_cables
    core: int | None = None  # жила сигнала
    power_core: int | None = None  # жила питания, только у первого входа шкафа


@dataclass
class Plan:
    """Готовая раскладка и предупреждения о ней."""

    slots: list[Slot] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)


@dataclass
class _Group:
    """Сигналы одного шкафа нового проекта (cabinet=None — шкаф не указан)."""

    cabinet: Cabinet | None
    signals: list[tuple[Signal, Cabinet | None]] = field(default_factory=list)


def _warning(code: str, message: str, value: str) -> Issue:
    """Предупреждение о раскладке."""
    return Issue(severity=Severity.WARNING, code=f"signal_master.{code}", message=message, value=value)


def _groups(signals: Sequence[Signal], cabinets: CabinetMap) -> list[_Group]:
    """Сигналы по шкафам в порядке первого появления; без шкафа — в конце."""
    groups: dict[str, _Group] = {}
    for signal in signals:
        cabinet = cabinets.find(signal.cabinet, signal.description) if signal.cabinet else None
        group = groups.setdefault(cabinet.code if cabinet else "", _Group(cabinet))
        group.signals.append((signal, cabinet))
    return sorted(groups.values(), key=lambda g: g.cabinet is None)


def _field_power(group: _Group) -> tuple[tuple[str, str], list[Issue]]:
    """Ряд и клемма питания полевого шкафа: первая из найденных; нет или несколько — предупреждение."""
    assert group.cabinet is not None
    known = list(dict.fromkeys(p for s, _ in group.signals for p in s.power))
    parts = [(strip, pin) for strip, _, pin in (p.rpartition(":") for p in known) if strip and pin]
    if not parts:
        message = (
            "Не указана клемма полевого шкафа, на которую подать питание W1.3+. Впишите её в столбец «Клемма "
            "питания» хотя бы у одного сигнала шкафа, в виде «-X9:1»."
        )
        return ("", ""), [_warning("no_power", message, group.cabinet.code)]
    if len(parts) > 1:
        message = (
            "В шкафу несколько клемм питания: взята первая. Проверьте, хватит ли её для всех сигналов шкафа."
        )
        value = f"{group.cabinet.code}: {', '.join(known)}"
        return parts[0], [_warning("many_powers", message, value)]
    return parts[0], []


def _fill(groups: Sequence[_Group], whole: bool) -> list[tuple[Signal, Cabinet | None, _Group] | None]:
    """Лента мест: сигналы и резервы (None), кратная листу."""
    tape: list[tuple[Signal, Cabinet | None, _Group] | None] = []
    for group in groups:
        free = -len(tape) % SLOTS
        if whole and free < len(group.signals) <= SLOTS:
            tape += [None] * free
        tape += [(signal, cabinet, group) for signal, cabinet in group.signals]
    return tape + [None] * (-len(tape) % SLOTS)


def _next_module(modules: Sequence[Module]) -> Module:
    """Следующее место: в той же стойке до 11-го, затем «-A302.5»; занятые модулями из списка пропускаются."""
    rack, number = modules[-1].rack, modules[-1].number
    used = {(m.rack, m.number) for m in modules}
    while (rack, number) in used:
        number += 1
        if number > _RACK_LAST:
            rack, number = f"-A{int(rack.lstrip('-A')) + 1}", _RACK_FIRST
    return Module(rack, number)


def _modules(settings: Settings, count: int) -> tuple[list[Module], list[Issue]]:
    """Модули на count штук: указанные в форме, затем следующие свободные номера с предупреждением."""
    modules = list(settings.modules[:count])
    issues: list[Issue] = []
    while len(modules) < count:
        modules.append(_next_module(modules))
        message = (
            "Указанных модулей не хватило, номер модуля продолжен по порядку: в стойке до 11 модулей, на "
            "следующей — с 5-го места. Проверьте, что это место и клеммы -X300 на нём свободны, или "
            "допишите модули в форме."
        )
        issues.append(_warning("extra_module", message, modules[-1].code))
    return modules, issues


def _terminals(modules: Sequence[Module]) -> tuple[list[list[str]], list[Issue]]:
    """Клеммы -X300 каждого модуля (по 16): подряд в пределах стойки, если первая не задана вручную."""
    following: dict[str, tuple[int, int]] = {}
    result: list[list[str]] = []
    for module in modules:
        default = (int(module.rack.lstrip("-A")) % 100, 1)
        row, first = module.terminal or following.get(module.rack, default)
        result.append([f"{row}.{number:02d}" for number in range(first, first + 2 * SLOTS)])
        following[module.rack] = (row, first + 2 * SLOTS)
    every = [t for terminals in result for t in terminals]
    twice = [t for t in dict.fromkeys(every) if every.count(t) > 1]
    message = "Клеммы ряда -X300 повторяются у разных модулей. Проверьте первые клеммы в «Модулях DI-8113»."
    return result, [_warning("same_x300", message, t) for t in twice]


def build_plan(signals: Sequence[Signal], cabinets: CabinetMap, settings: Settings) -> Plan:
    """Раскладка всех сигналов по листам; каждый сигнал — ровно в одном месте."""
    tape = _fill(_groups(signals, cabinets), settings.whole)
    pages = len(tape) // SLOTS
    modules, module_issues = _modules(settings, (pages + 1) // 2)
    terminals, terminal_issues = _terminals(modules)
    plan = Plan(issues=module_issues + terminal_issues)
    power = settings.power
    started: set[int] = set()
    for position, item in enumerate(tape):
        page, index = divmod(position, SLOTS)
        unit, byte = divmod(page, 2)
        place = (
            f"{settings.cabinet}/{settings.page + page}",
            modules[unit].code,
            byte + 1,
            index + 1,
            terminals[unit][byte * SLOTS + index],
        )
        if item is None:
            plan.slots.append(Slot(*place, SlotType.RESERVE))
            continue
        signal, cabinet, group = item
        if cabinet is None or id(group) in started:
            plan.slots.append(Slot(*place, SlotType.CONTINUE, signal, cabinet))
            continue
        started.add(id(group))
        field_power, issues = _field_power(group)
        plan.issues += issues
        plan.slots.append(Slot(*place, SlotType.NEW_CABINET, signal, cabinet, power, field_power))
        power += 1
    return plan
