"""Перевод сигналов ЩПТ: по имени сигнала строятся иерархическое Eng (уровни через «\\») и Ru.

Правила восстановлены по docs/primer.xlsx и решениям пользователя (CLAUDE.md, «Решения по Переводу сигналов»):
- «\\» ставится только между уровнями: система, группа или панель, устройство, сигнал;
  внутри уровня «_» остаётся;
- система: DC, DC_OPU (и их IEDs); группа: BB1, BB2, CB; панель: P1, 1P или первая цифра устройства;
- в Ru уровни переводятся по vocabulary.py, обозначения аппаратов (QF, QS, KM, SA, …) не переводятся.
Строки, которые не начинаются с «DC_» (служебные строки интерфейса), переносятся как есть.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.core.filenames import safe_name
from app.core.issues import Issue, Severity
from app.domain.kj.table import Rows, cell
from app.domain.kj.text import clean
from app.domain.tools.signals.signals import vocabulary as voc

OUTPUT_HEADERS = ("Signal", "Eng", "Ru")
OUTPUT_TITLE = "Перевод сигналов"
_HEADER = "signal"

# Устройство в имени сигнала: выпрямитель, EDS460, ISO685, пускатель или ключ (с номером контакта), АВР
# или одно слово
_DEVICE = r"(REC\d+_WAGO(?:_\d+)?|\d+A10_\d+|\d+A9(?:_ISO685)?|\d*(?:KM|SA)\d+(?:_\d+)?|LOGO_Q\d+|[^_]+)"
_SYSTEM_RE = re.compile(r"(DC(?:_OPU)?)_(.+)")
_GROUP_RE = re.compile(r"(BB\d|CB)_(.+)")
_IEDS_RE = re.compile(r"IEDs_" + _DEVICE + r"_(.+)")
_PANEL_RE = re.compile(r"(?:P(\d+)|(\d+)P)_(.+)")
_DEVICE_SIGNAL_RE = re.compile(_DEVICE + r"_(.+)")
_ITEM_RE = re.compile(r"(\d*[A-Z]+)(\d+)")
_PANEL_DIGIT_RE = re.compile(r"\d")
_FEEDER_RE = re.compile(r"(\d+)QF(\d+)")
_INSULATION_RE = re.compile(r"Ins_Fail_D(\d+)_Ch(\d+)")


@dataclass(frozen=True)
class SignalRow:
    """Строка результата; known=False — сигнал не по правилам: Eng/Ru взяты из исходника, строка жёлтая."""

    signal: str
    eng: str
    ru: str
    known: bool


def output_name(sheet: str) -> str:
    """Имя результата: «<лист>. Перевод сигналов.xlsx»."""
    return safe_name(f"{sheet}. {OUTPUT_TITLE}.xlsx")


def _device_eng(device: str, ieds: bool) -> str:
    """Устройство в Eng как в primer: у IEDs «1A9», на панели «1A9_ISO685»; у выпрямителя без «_750»."""
    device = re.sub(r"^(REC\d+_WAGO)_\d+$", r"\1", device)
    iso = re.fullmatch(r"(\d+A9)(?:_ISO685)?", device)
    if iso:
        return iso[1] if ieds else f"{iso[1]}_{voc.ISO_TYPE}"
    return device


def _device_ru(device: str) -> str:
    """Устройство в Ru: «1A9 ISO685», «1A10.2 EDS460», «Выпрямитель 1\\1GR»; остальное — как есть."""
    if iso := re.fullmatch(r"(\d+A9)(?:_ISO685)?", device):
        return f"{iso[1]} {voc.ISO_TYPE}"
    if eds := re.fullmatch(r"(\d+A10)_(\d+)", device):
        return f"{eds[1]}.{eds[2]} {voc.EDS_TYPE}"
    if rec := re.fullmatch(r"REC(\d+)_WAGO(?:_\d+)?", device):
        return f"Выпрямитель {rec[1]}\\{rec[1]}GR"
    return device


def _panel_of(device: str) -> str | None:
    """Номер панели по первой цифре устройства («2PA1» → «2»); None, если устройство не с цифры."""
    match = _PANEL_DIGIT_RE.match(device)
    return match[0] if match else None


def _trip_group(items: str) -> str:
    """«Trip_1FA10_11_1FPA1_1FPV1» → «Аварийное отключение автоматов 1FA10_11, 1FPA1, 1FPV1».

    Номер без обозначения продолжает предыдущий аппарат («1FA10_11»), два аппарата одного типа подряд —
    диапазон («1QF1_1QF15»); разные аппараты — через запятую.
    """
    parts: list[str] = []
    for token in items.split("_"):
        previous = parts[-1] if parts else ""
        prev_item, item = _ITEM_RE.fullmatch(previous), _ITEM_RE.fullmatch(token)
        if (token.isdecimal() and parts) or (prev_item and item and prev_item[1] == item[1]):
            parts[-1] = f"{previous}_{token}"
        else:
            parts.append(token)
    single = len(parts) == 1 and "_" not in parts[0]
    return f"{voc.TRIP_ONE if single else voc.TRIP_MANY} {', '.join(parts)}"


def _switch_ru(name: str) -> str:
    """Сигнал аппарата: «1QF1» → «1QF1 отключение», «1QF1_Trip» → «Аварийное отключение 1QF1», АВР, группы."""
    if name.startswith("Trip_"):
        return _trip_group(name.removeprefix("Trip_"))
    if name.endswith("_Trip"):
        return f"{voc.TRIP} {name.removesuffix('_Trip')}"
    if re.fullmatch(r"LOGO_Q\d+", name):
        return voc.ATS
    return f"{name} {voc.OFF}"


def _device_signal_ru(device: str, signal: str, feeder: str | None = None) -> str | None:
    """Сигнал устройства по словарю; Dev_Fail и Ins_Fail — с номером устройства или фидера.

    feeder — фидер Ins_Fail из исходника (иначе считается по формуле). None — сигнал неизвестен.
    """
    if signal in voc.SIGNALS:
        return voc.SIGNALS[signal]
    panel = _panel_of(device)
    if (fault := re.fullmatch(r"Dev_Fail_D(\d+)", signal)) and panel:
        return f"{voc.DEVICE_FAULT} {panel}A10.{int(fault[1])}"
    if (ins := _INSULATION_RE.fullmatch(signal)) and panel:
        if feeder is None:
            feeder = f"{panel}QF{(int(ins[1]) - 1) * voc.FEEDERS_PER_DEVICE + int(ins[2])}"
        return f"{voc.INSULATION_FAULT} {feeder}"
    return None


def _ieds(
    system: str, ru_system: str, device: str, signal: str, feeder: str | None
) -> tuple[str, str] | None:
    """Сигнал интеллектуального устройства: «<система>_IEDs\\<устройство>\\<сигнал>».

    С фидером из исходника панель в Ru — панель фидера («1QF25» → «Панель 1»), в Eng ничего не меняется.
    """
    ru_signal = _device_signal_ru(device, signal, feeder)
    if ru_signal is None:
        return None
    feeder_match = _FEEDER_RE.fullmatch(feeder) if feeder else None
    panel = feeder_match[1] if feeder_match else _panel_of(device)
    place = [f"{voc.PANEL} {panel}"] if panel else []
    ru = "\\".join([ru_system, *place, _device_ru(device), ru_signal])
    return f"{system}_IEDs\\{_device_eng(device, ieds=True)}\\{signal}", ru


def is_removed(signal: str) -> bool:
    """Измерения устройств (Riso, IBB, IBat, UBB, UBat): в результат не попадают."""
    match = _SYSTEM_RE.fullmatch(signal)
    ieds = _IEDS_RE.fullmatch(match[2]) if match else None
    return bool(ieds and voc.REMOVED_SIGNALS.fullmatch(ieds[2]))


def insulation_device(signal: str) -> str | None:
    """Устройство сигнала снижения изоляции («DC_OPU_IEDs_3A9_ISO685_Ins_Fail_…» → «DC_OPU 3A9_ISO685»)."""
    match = _SYSTEM_RE.fullmatch(signal)
    ieds = _IEDS_RE.fullmatch(match[2]) if match else None
    if match is None or ieds is None or not _INSULATION_RE.fullmatch(ieds[2]):
        return None
    return f"{match[1]} {ieds[1]}"


def translate(signal: str, feeder: str | None = None) -> tuple[str, str] | None:
    """(Eng, Ru) для сигнала ЩПТ; None — имя не подходит ни под одно правило.

    feeder — номер фидера для снижения изоляции («1QF25»), если он задан в исходнике.
    """
    match = _SYSTEM_RE.fullmatch(signal)
    if match is None:
        return None
    system, rest = match[1], match[2]
    ru_system = voc.SYSTEMS[system]

    if group := _GROUP_RE.fullmatch(rest):
        return (
            f"{system}\\{group[1]}\\{group[2]}",
            f"{ru_system}\\{voc.GROUPS[group[1]]}\\{_switch_ru(group[2])}",
        )
    if ieds := _IEDS_RE.fullmatch(rest):
        return _ieds(system, ru_system, ieds[1], ieds[2], feeder)

    if panel_match := _PANEL_RE.fullmatch(rest):
        panel, body = panel_match[1] or panel_match[2], panel_match[3]
    elif panel_digit := _panel_of(rest):
        panel, body = panel_digit, rest
    else:
        return None
    ru_panel = f"{ru_system}\\{voc.PANEL} {panel}"
    if not body.startswith("Trip_") and (device := _DEVICE_SIGNAL_RE.fullmatch(body)):
        ru_signal = _device_signal_ru(device[1], device[2])
        if ru_signal is not None:
            eng = f"{system}\\P{panel}\\{_device_eng(device[1], ieds=False)}\\{device[2]}"
            return eng, f"{ru_panel}\\{_device_ru(device[1])}\\{ru_signal}"
    return f"{system}\\P{panel}\\{body}", f"{ru_panel}\\{_switch_ru(body)}"


def _source_row(signal: str, row: Sequence[object], known: bool) -> SignalRow:
    """Строка как в исходнике: Eng и Ru из второго и третьего столбцов."""
    return SignalRow(signal, clean(cell(row, 1)), clean(cell(row, 2)), known)


class _FeederRuns:
    """Фидеры снижения изоляции из второго столбца: значение начинает диапазон, следующие строки того же
    устройства без значения продолжают нумерацию (1QF1, 1QF2, …). Не номер фидера во втором столбце
    (например, прежний Eng) не учитывается."""

    def __init__(self) -> None:
        self._last: dict[str, tuple[str, int]] = {}

    def next(self, signal: str, second_column: str) -> str | None:
        """Фидер для сигнала или None — считать по формуле (сигнал не Ins_Fail или диапазон не начат)."""
        device = insulation_device(signal)
        if device is None:
            return None
        given = _FEEDER_RE.fullmatch(second_column)
        if given:
            self._last[device] = (given[1], int(given[2]))
        elif device in self._last:
            panel, number = self._last[device]
            self._last[device] = (panel, number + 1)
        else:
            return None
        panel, number = self._last[device]
        return f"{panel}QF{number}"


def build(rows: Rows, sheet: str) -> tuple[list[SignalRow], list[Issue]]:
    """Строки результата по первому столбцу листа (шапка «Signal» необязательна).

    Сигналы «DC_…» переводятся по правилам; измерения удаляются; не подошедшие под правила — предупреждение,
    Eng/Ru из исходника. Фидеры снижения изоляции, заданные во втором столбце, важнее формулы
    (см. _FeederRuns). Остальные строки (служебные) — как есть. Пустой лист — ошибка.
    """
    result: list[SignalRow] = []
    issues: list[Issue] = []
    feeders = _FeederRuns()
    for index, row in enumerate(rows):
        signal = clean(cell(row, 0))
        if not signal or (not result and signal.lower() == _HEADER):
            continue
        if not signal.startswith("DC_"):
            result.append(_source_row(signal, row, known=True))
            continue
        if is_removed(signal):
            continue
        translated = translate(signal, feeders.next(signal, clean(cell(row, 1))))
        if translated is None:
            result.append(_source_row(signal, row, known=False))
            issues.append(
                Issue(
                    severity=Severity.WARNING,
                    code="signals.unknown",
                    message="Имя сигнала не подходит под известные правила: Eng и Ru перенесены "
                    "из исходника, строка выделена жёлтым. Проверьте имя или дополните правила перевода.",
                    sheet=sheet,
                    row=index + 1,
                    value=signal,
                )
            )
            continue
        result.append(SignalRow(signal, *translated, known=True))
    if not result:
        issues.append(
            Issue(
                severity=Severity.ERROR,
                code="signals.empty",
                message=f"На листе «{sheet}» нет сигналов: имена должны быть в первом столбце.",
                sheet=sheet,
            )
        )
    return result, issues
