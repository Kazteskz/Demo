"""Страница тома: надписи, линии и штамп. Обозначение листа — из штампа, а не по номеру страницы."""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.domain.tools.review.project_check.model import Box

# Штамп — правый нижний угол: доли ширины и высоты листа (большой штамп начинается выше малого)
_STAMP_LEFT, _STAMP_TOP = 0.54, 0.79
_REF_LEFT = 0.86  # графа «Лист» — у правого края
_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?[a-zа-я]?")
_FUNCTION_RE = re.compile(r"=[\w.]+")
_PLACE_RE = re.compile(r"\+[\w.]+")
_BROKEN = "(cid:"  # шрифт без таблицы символов: вместо букв — номера знаков


@dataclass(frozen=True)
class Text:
    """Надпись: одна строка, как её записал EPLAN; vertical — повёрнута."""

    text: str
    x0: float
    x1: float
    top: float
    bottom: float
    vertical: bool = False

    @property
    def box(self) -> Box:
        """Рамка надписи."""
        return (self.x0, self.top, self.x1, self.bottom)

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
    """Отрезок линии."""

    x0: float
    x1: float
    top: float
    bottom: float


@dataclass
class Page:
    """Страница PDF: номер (с 1), размер, надписи в порядке файла и линии. ref — обозначение листа из штампа
    («=X00+W1/81»), пусто — штампа нет; total — графа «Листов» (есть только в большом штампе)."""

    number: int
    width: float
    height: float
    texts: list[Text]
    lines: list[Line] = field(default_factory=list)
    ref: str = ""
    total: str = ""

    def __post_init__(self) -> None:
        """Читает обозначение листа из штампа."""
        self.ref, self.total = _read_stamp(self)

    def in_stamp(self, text: Text) -> bool:
        """Стоит ли надпись в штампе (правый нижний угол)."""
        return text.x0 > self.width * _STAMP_LEFT and text.top > self.height * _STAMP_TOP

    @property
    def stamp(self) -> list[Text]:
        """Надписи штампа."""
        return [t for t in self.texts if self.in_stamp(t)]

    @property
    def broken(self) -> bool:
        """Текст не читается: в PDF испорчен шрифт."""
        return sum(_BROKEN in t.text for t in self.texts) > len(self.texts) / 5


def _read_stamp(page: Page) -> tuple[str, str]:
    """(обозначение листа, «Листов»). Число относится к той графе («Лист», «Листов»), под которой стоит."""
    corner = [t for t in page.stamp if t.x0 > page.width * _REF_LEFT and not t.vertical]
    heads = [t for t in corner if t.text in ("Лист", "Листов")]
    found: dict[str, str] = {}
    for text in corner:
        above = [h for h in heads if 0 < text.top - h.top < page.height * 0.06]
        if above and _NUMBER_RE.fullmatch(text.text):
            nearest = min(above, key=lambda h: abs(h.cx - text.cx))
            if abs(nearest.cx - text.cx) < page.width * 0.035:
                found.setdefault(nearest.text, text.text)
    function = next((t.text for t in corner if _FUNCTION_RE.fullmatch(t.text)), "")
    place = next((t.text for t in corner if _PLACE_RE.fullmatch(t.text)), "")
    number = found.get("Лист")
    return (f"{function}{place}/{number}" if number and function else "", found.get("Листов", ""))


def rows(texts: Sequence[Text], gap: float = 4.0) -> list[list[Text]]:
    """Надписи по строкам сверху вниз, внутри строки — слева направо."""
    result: list[list[Text]] = []
    for text in sorted(texts, key=lambda t: t.cy):
        if result and abs(text.cy - result[-1][0].cy) <= gap:
            result[-1].append(text)
        else:
            result.append([text])
    return [sorted(row, key=lambda t: t.x0) for row in result]
