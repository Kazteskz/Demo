"""Правила ведомостей работ: что из СВС переносится, что нет, и формулировки расчётных работ."""

import re
from collections.abc import Mapping
from dataclasses import dataclass

# Расчётные и строительные работы: без любой из них ведомость не собрать
WORKS = (
    "slabs_oru", "desks", "tray", "pull", "cores", "patch", "slabs_opu", "tn_cabinets", "tn_tray", "tn_cores",
    "siren_mount", "coaxial", "other_mounts", "cover_off", "cover_on", "slabs_oru_off", "slabs_opu_off",
)  # fmt: skip


class RulesError(ValueError):
    """Файл правил не по формату; текст — для пользователя."""


@dataclass(frozen=True)
class Transfer:
    """Изделие СВС, которое переносится в ведомость. with_mark — марка дописывается к наименованию,
    after_cables — строка стоит после кабелей, как в образце."""

    match: re.Pattern[str]
    with_mark: bool
    after_cables: bool


@dataclass(frozen=True)
class WorkName:
    """Формулировка работы: наименование, единица и примечание (к чему относится)."""

    name: str
    unit: str
    note: str


@dataclass(frozen=True)
class Rules:
    """Правила целиком. tn — напряжение в названии шкафа ТН (первая группа); tube_per_core_end — метров
    маркировочной трубки на конец жилы: та же норма, что в расчёте материалов СВС."""

    cabinet: re.Pattern[str]
    tn: re.Pattern[str]
    skip: tuple[re.Pattern[str], ...]
    transfer: tuple[Transfer, ...]
    pipe: re.Pattern[str]
    tube: re.Pattern[str]
    tube_per_core_end: float
    desks: re.Pattern[str]
    coaxial: re.Pattern[str]
    siren_mount: re.Pattern[str]
    other_mounts: re.Pattern[str]
    works: Mapping[str, WorkName]


def parse_rules(raw: Mapping) -> Rules:
    """Правила из прочитанного JSON; RulesError — нет нужного ключа или неверное выражение."""

    def pattern(text: str) -> re.Pattern[str]:
        return re.compile(text, re.IGNORECASE)

    try:
        names = raw["works"]
        return Rules(
            cabinet=pattern(raw["cabinet"]),
            tn=pattern(raw["tn"]),
            skip=tuple(pattern(text) for text in raw["skip"]),
            transfer=tuple(
                Transfer(pattern(r["match"]), r.get("with_mark", False), r.get("after_cables", False))
                for r in raw["transfer"]
            ),
            pipe=pattern(raw["pipe"]),
            tube=pattern(raw["tube"]),
            tube_per_core_end=float(raw["tube_per_core_end"]),
            desks=pattern(raw["desks"]),
            coaxial=pattern(raw["coaxial"]),
            siren_mount=pattern(raw["siren_mount"]),
            other_mounts=pattern(raw["other_mounts"]),
            works={
                key: WorkName(names[key]["name"], names[key]["unit"], names[key].get("note", ""))
                for key in WORKS
            },
        )
    except (KeyError, TypeError, ValueError, AttributeError, re.error) as exc:
        raise RulesError(f"Файл правил ведомостей работ не по формату: {exc!r}.") from exc
