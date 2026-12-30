"""Лист старого проекта SAS: строки, линии, вид листа и место из штампа.

Вид листа узнаётся по надписям, номера страниц не используются. Текст очищается от латинских двойников
(survey_book.text), коды остаются латиницей. Координаты — пункты от левого верхнего угла.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from app.domain.tools.survey.survey_book.text import clean_code, normalize_text

_STAMP_TOP = 0.92  # штамп — нижняя полоса листа
_LONE_O_RE = re.compile(r"(?<=[а-яё] )o(?= [а-яё])", re.IGNORECASE)  # «Информация o кабеле» с латинской «o»


@dataclass(frozen=True)
class Text:
    """Строка листа: очищенный текст и рамка; vertical — повёрнута (читается снизу вверх)."""

    text: str
    x0: float
    x1: float
    top: float
    bottom: float
    vertical: bool = False

    @property
    def cx(self) -> float:
        """Середина по горизонтали."""
        return (self.x0 + self.x1) / 2

    @property
    def cy(self) -> float:
        """Середина по вертикали."""
        return (self.top + self.bottom) / 2


@dataclass(frozen=True)
class Line:
    """Отрезок линии; dashed — штриховой или штрихпунктирный."""

    x0: float
    x1: float
    top: float
    bottom: float
    dashed: bool = False


class Kind(StrEnum):
    """Вид листа SAS — источник кабелей."""

    JOURNAL = "Кабельный журнал"
    SPEC = "Информация о кабеле"
    STRIP = "Ряды зажимов"
    SCHEME = "Схема кабельных связей"
    BOM = "Ведомость оборудования"
    RING = "Кольцо PROFIBUS"
    PATCH = "Оптические коробки"
    OTHER = ""


@dataclass(frozen=True)
class Page:
    """Лист: номер в PDF (с 1), размер, надписи чертежа и штампа, линии, вид, функция («=D00»), место («+W1»)
    и номер листа в разделе из штампа (пустые — не найдены)."""

    number: int
    width: float
    height: float
    texts: Sequence[Text]
    stamp: Sequence[Text]
    lines: Sequence[Line]
    kind: Kind = Kind.OTHER
    function: str = ""
    location: str = ""
    sheet: str = ""
    titles: frozenset[str] = field(default_factory=frozenset)

    @property
    def label(self) -> str:
        """Лист для сообщений: «стр. 80 (=D00+W1/150)»."""
        ref = f"{self.function}{self.location}" + (f"/{self.sheet}" if self.sheet else "")
        return f"стр. {self.number}" + (f" ({ref})" if ref else "")


def is_code(text: str) -> bool:
    """Обозначение EPLAN: «=D00-W270», «+W2-X1», «-A106-X1»."""
    return len(text) > 1 and text[0] in "=+-(" and any(ch.isalnum() for ch in text)


def clean_string(text: str) -> str:
    """Надпись для сравнения и вывода: коды — латиницей и без пробелов, слова — буквами кириллицы."""
    if is_code(text.strip()):
        return clean_code(text).replace(" ", "")
    return _LONE_O_RE.sub("о", normalize_text(text, full=True))


def _after(stamp: Sequence[Text], mark: str) -> str:
    """Значение в штампе справа от знака «=» или «+»: «=» и «D00» рядом или одной строкой «= D00»."""
    for text in sorted(stamp, key=lambda t: -t.x0):
        value = text.text.replace(" ", "")
        if value == mark:
            right = [t for t in stamp if t.x0 >= text.x1 - 1 and abs(t.cy - text.cy) < 4]
            if right:
                return mark + clean_code(min(right, key=lambda t: t.x0).text)
        elif value.startswith(mark) and "-" not in value and len(value) <= 8:
            return clean_code(value)
    return ""


def _sheet(stamp: Sequence[Text]) -> str:
    """Номер листа: число справа от самой правой надписи «Лист»."""
    marks = [t for t in stamp if t.text == "Лист"]
    if not marks:
        return ""
    mark = max(marks, key=lambda t: t.x0)
    right = [t for t in stamp if t.x0 > mark.x1 and abs(t.cy - mark.cy) < 8 and t.text[:1].isdecimal()]
    return min(right, key=lambda t: t.x0).text if right else ""


def _kind(titles: frozenset[str], stamp: str) -> Kind:
    """Вид листа по надписям (в верхнем регистре); titles — все надписи листа, stamp — текст штампа."""
    if "ИНФОРМАЦИЯ О КАБЕЛЕ" in titles:
        return Kind.SPEC
    if {"ОБОЗНАЧЕНИЕ КАБЕЛЯ", "ОТКУДА", "КУДА"} <= titles:
        return Kind.JOURNAL
    if ("РЯДЫ ЗАЖИМОВ" in titles or "РЯДЫ ЗАЖИМОВ" in stamp) and any(
        t.startswith("КАБЕЛЬ NO") for t in titles
    ):
        return Kind.STRIP
    if "PROFIBUS" in stamp and "КОЛЬЦО" in stamp:
        return Kind.RING
    if "РАЗВЕТВИТЕЛЬНЫЕ КОРОБКИ" in stamp:
        return Kind.PATCH
    if "ВЕДОМОСТЬ ОБОРУДОВАНИЯ" in stamp or "ВЕДОМОСТЬ ОБОРУДОВАНИЯ" in titles:
        return Kind.BOM
    if "КАБЕЛЬНЫЕ СВЯЗИ" in stamp or "КАБЕЛЬНЫХ СВЯЗЕЙ" in stamp:
        return Kind.SCHEME
    return Kind.OTHER


def build_page(
    number: int, width: float, height: float, texts: Sequence[Text], lines: Sequence[Line]
) -> Page:
    """Лист из строк и линий PDF: текст очищен, штамп отделён, вид листа определён."""
    cleaned = [
        Text(clean_string(t.text), t.x0, t.x1, t.top, t.bottom, t.vertical) for t in texts if t.text.strip()
    ]
    limit = height * _STAMP_TOP
    drawing = [t for t in cleaned if t.top < limit]
    stamp = [t for t in cleaned if t.top >= limit]
    titles = frozenset(t.text.upper() for t in drawing)
    title = " ".join(t.text for t in sorted(stamp, key=lambda t: (round(t.x0 / 8), t.top))).upper()
    return Page(
        number,
        width,
        height,
        drawing,
        stamp,
        lines,
        _kind(titles, title),
        _after(stamp, "="),
        _after(stamp, "+"),
        _sheet(stamp),
        titles,
    )
