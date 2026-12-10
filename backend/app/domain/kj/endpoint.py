"""Разбор ячеек «Откуда» / «Куда» кабельного журнала.

Ячейка содержит необязательное название шкафа и обозначение, например
«ОПУ: Шкаф AT-1\\n=D03+U1-F602-CH1». В обозначении:
  =D03  — функция (=D00 — существующая ПС 220 кВ, =X00 — шкафы проекта PAS),
  +U1   — место установки (вместе с функцией это номер шкафа),
  -F602-CH1 — прибор и порт внутри шкафа.
"""

import re
from dataclasses import dataclass

# Номер начинается с первого «=»; название бывает приклеено без пробела («Шкаф №1=X00+W1»).
# Сокращённый номер без функции («+A_PATCH») — последнее слово, начинающееся с «+».
_DESIGNATION_RE = re.compile(r"(=\S*)\s*$|(?:^|\s)(\+\S*)\s*$")
_INVISIBLE_RE = re.compile(r"[\u200b-\u200f\u2060\ufeff]")
_PARTS_RE = re.compile(r"^(?P<function>=[^+\-\s]*)?(?P<location>\+[^\-\s]*)?(?P<device>-.*)?$")


@dataclass(frozen=True)
class Endpoint:
    """Разобранная ячейка «Откуда»/«Куда»: название шкафа и части обозначения."""

    raw: str
    name: str
    designation: str
    function: str
    location: str
    device: str

    @property
    def cabinet(self) -> str:
        """Номер шкафа: функция + место, например «=D03+U1»."""
        return self.function + self.location


def parse_endpoint(value: object) -> Endpoint | None:
    """Возвращает None, если в ячейке нет обозначения, начинающегося с «=» или «+»."""
    raw = "" if value is None else _INVISIBLE_RE.sub("", str(value)).replace("\xa0", " ").strip()
    match = _DESIGNATION_RE.search(raw)
    if not match:
        return None
    group = 1 if match.group(1) is not None else 2
    designation = match.group(group)
    name = raw[: match.start(group)].strip()
    parts = _PARTS_RE.match(designation)
    if parts is None:  # pragma: no cover - регулярка совпадает с любой строкой
        return None
    return Endpoint(
        raw=raw,
        name=name,
        designation=designation,
        function=parts.group("function") or "",
        location=parts.group("location") or "",
        device=parts.group("device") or "",
    )
