"""Кабели от полевых шкафов к шкафу контроллеров: номер, жильность с запасом и жила каждого провода.

Решение инженера: номера — подряд от заданного, чтобы не совпасть с кабелями нового проекта; жил — на 10 %
больше занятых, до ближайшей стандартной; сечение 1,5–2,5. Первая жила — питание шкафа W1.3+.
"""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace

from app.domain.tools.signals.signal_master.plan import SettingsError, Slot, SlotType
from app.domain.tools.survey.survey_book.text import clean_code

BRAND = "NYCY"
SECTIONS = ("1,5", "2,5")
_CORES = (3, 4, 5, 7, 10, 14, 19, 24)  # жильности NYCY, которые есть в проектах
_NUMBER_RE = re.compile(r"\(?(\S*?\D)(\d+)\*?\)?")


@dataclass(frozen=True)
class Cable:
    """Новый кабель: number — без скобок, «=D00-W212*»; used — сколько жил занято."""

    number: str
    cores: int
    section: str
    used: int

    @property
    def type(self) -> str:
        """Тип, как в изделиях EPLAN: «NYCY (24x1,5)»."""
        return f"{BRAND} ({self.cores}x{self.section})"


def parse_cable(text: str) -> tuple[str, int]:
    """«=D00-W212» → «=D00-W» и 212; «*» и скобки не обязательны."""
    match = _NUMBER_RE.fullmatch(clean_code(text))
    if match is None:
        raise SettingsError(f"«Первый кабель» — «{text}», а нужно в виде «=D00-W212».")
    return match[1], int(match[2])


def _with_reserve(used: int) -> int:
    """Занятые жилы и 10 % запаса, с округлением вверх: 20 → 22, 6 → 7."""
    return (used * 11 + 9) // 10


def _capacity() -> int:
    """Сколько жил можно занять в самом большом кабеле, чтобы остался запас."""
    return max(used for used in range(1, _CORES[-1] + 1) if _with_reserve(used) <= _CORES[-1])


def _cable_groups(slots: Sequence[Slot]) -> Iterator[list[tuple[int, bool]]]:
    """Провода каждого кабеля: (место, питание ли это). Большому шкафу — несколько кабелей."""
    cabinets: dict[str, list[tuple[int, bool]]] = {}
    for index, slot in enumerate(slots):
        if slot.signal is None or slot.cabinet is None:
            continue
        wires = cabinets.setdefault(slot.cabinet.code, [])
        if slot.type is SlotType.NEW_CABINET:
            wires.append((index, True))
        wires.append((index, False))
    size = _capacity()
    for wires in cabinets.values():
        yield from (wires[i : i + size] for i in range(0, len(wires), size))


def lay_cables(slots: Sequence[Slot], first: str, section: str) -> list[Slot]:
    """Места с назначенными кабелями и жилами; сигнал без шкафа остаётся без кабеля."""
    prefix, number = parse_cable(first)
    result = list(slots)
    for offset, wires in enumerate(_cable_groups(slots)):
        cores = next(size for size in _CORES if size >= _with_reserve(len(wires)))
        cable = Cable(f"{prefix}{number + offset}*", cores, section, len(wires))
        for core, (index, is_power) in enumerate(wires, start=1):
            if is_power:
                result[index] = replace(result[index], power_core=core)
            else:
                result[index] = replace(result[index], cable=cable, core=core)
    return result
