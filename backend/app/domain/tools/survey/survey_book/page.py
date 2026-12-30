"""Страница PDF-проекта SAS: слова, рамки шкафов (штрихпунктир EPLAN), штамп и вид листа.

Координаты — в пунктах от левого верхнего угла страницы. Номера страниц и координаты конкретной ПС
не используются: листы узнаются по названию в штампе, шкафы — по рамкам.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from app.domain.tools.survey.survey_book.text import clean_code, normalize_text

# Код шкафа: функция + место («=D02+U1», «=D01a+U1», «=W00+N52», «=K101+S1»); оптическая коробка «+A_Patch»
CABINET_RE = re.compile(r"=[A-Z]\d{2,3}[A-Za-z]?\+[A-Za-z][A-Za-z0-9_]*|\+[A-Za-z]\d*_(?:Patch|PATCH)")
# Штамп — нижняя полоса листа: ниже этой доли высоты страницы
_STAMP_TOP = 0.92
_LINE_GAP = 3.5  # слова одной строки текста расходятся по высоте не больше, пт
_FRAME_EDGE = 12.0  # подпись рамки может стоять снаружи у самой линии, пт
_SAME_EDGE = 1.5  # допуск совпадения концов отрезков, пт


@dataclass(frozen=True)
class Word:
    """Слово: текст как в PDF, рамка и кегль."""

    text: str
    x0: float
    x1: float
    top: float
    bottom: float
    size: float = 0.0

    @property
    def cx(self) -> float:
        """Середина по горизонтали."""
        return (self.x0 + self.x1) / 2

    @property
    def cy(self) -> float:
        """Середина по вертикали."""
        return (self.top + self.bottom) / 2


@dataclass(frozen=True)
class Segment:
    """Отрезок линии; dash — рисунок штриха (пусто — сплошная)."""

    x0: float
    x1: float
    top: float
    bottom: float
    dash: tuple[float, ...] = ()

    @property
    def dash_dot(self) -> bool:
        """Штрихпунктир (штрих, пробел, точка, пробел): так EPLAN рисует рамку места установки."""
        return len(self.dash) == 4


@dataclass(frozen=True)
class Frame:
    """Рамка шкафа на схеме: прямоугольник и код шкафа (None — кода у рамки нет)."""

    x0: float
    top: float
    x1: float
    bottom: float
    code: str | None = None
    code_word: Word | None = None

    def contains(self, word: Word, margin: float = 0.0) -> bool:
        """Середина слова внутри рамки (margin — запас наружу)."""
        return (
            self.x0 - margin <= word.cx <= self.x1 + margin
            and self.top - margin <= word.cy <= self.bottom + margin
        )

    @property
    def area(self) -> float:
        """Площадь: из вложенных рамок прибор относится к меньшей."""
        return (self.x1 - self.x0) * (self.bottom - self.top)


class Kind(StrEnum):
    """Вид листа по названию в штампе."""

    RING = "PROFIBUS_RING"
    DIGSI = "DIGSI_BUS"
    SIMEAS = "SIMEAS_T"
    IEC103 = "IEC103_MAIN"
    PATCH = "PATCH_BOX"
    BOM = "BOM_COM"
    OTHER = "OTHER"


@dataclass(frozen=True)
class Stamp:
    """Штамп листа: название (кириллица очищена), обозначение «=D00+COM/21», ПС из штампа."""

    title: str
    ref: str
    substation: str | None


@dataclass
class Page:
    """Страница: номер в PDF (с 1), размер, слова чертежа (без штампа), штамп, рамки и вид листа."""

    number: int
    width: float
    height: float
    words: list[Word]
    stamp_words: list[Word]
    segments: list[Segment] = field(default_factory=list)
    stamp: Stamp = field(default_factory=lambda: Stamp("", "", None))
    kind: Kind = Kind.OTHER
    index: int | None = None  # номер кольца или шины из названия листа
    frames: list[Frame] = field(default_factory=list)

    @property
    def label(self) -> str:
        """Страница для лога: «стр. 29 (=D00+COM/21)»."""
        return f"стр. {self.number}" + (f" ({self.stamp.ref})" if self.stamp.ref else "")

    def frame_of(self, word: Word) -> Frame | None:
        """Самая маленькая рамка с кодом, в которой стоит слово; None — вне рамок."""
        frames = [f for f in self.frames if f.code and f.contains(word)]
        return min(frames, key=lambda f: f.area) if frames else None


def text_lines(words: Iterable[Word]) -> list[list[Word]]:
    """Слова, сгруппированные в строки текста (сверху вниз), внутри строки — слева направо."""
    lines: list[list[Word]] = []
    for word in sorted(words, key=lambda w: (w.top, w.x0)):
        if lines and abs(word.top - lines[-1][0].top) <= _LINE_GAP:
            lines[-1].append(word)
        else:
            lines.append([word])
    return [sorted(line, key=lambda w: w.x0) for line in lines]


def joined(line: Sequence[Word]) -> str:
    """Текст строки через пробел."""
    return " ".join(w.text for w in line)


def cabinet_code(text: str) -> str | None:
    """Код шкафа, если слово целиком им является («=D02+U1»; кириллица в коде → латиница), иначе None."""
    code = clean_code(text)
    return code if CABINET_RE.fullmatch(code) else None


def cabinet_prefix(text: str) -> str | None:
    """Код шкафа в начале слова: «=D00+LER-A950» → «=D00+LER», «(=E40+VT1-W1185)» → «=E40+VT1»."""
    match = CABINET_RE.match(clean_code(text).lstrip("("))
    return match.group(0) if match else None


def _frames(segments: Sequence[Segment], words: Sequence[Word]) -> list[Frame]:
    """Рамки из горизонталей штрихпунктира с одинаковыми концами: верх и низ попарно сверху вниз.

    Код рамки — код шкафа внутри или у самой линии: крупнее остальных, ближе к верхней или нижней кромке.
    """
    groups: list[list[Segment]] = []
    for seg in sorted((s for s in segments if s.dash_dot and abs(s.top - s.bottom) < 1), key=lambda s: s.top):
        group = next(
            (
                g
                for g in groups
                if abs(g[0].x0 - seg.x0) <= _SAME_EDGE and abs(g[0].x1 - seg.x1) <= _SAME_EDGE
            ),
            None,
        )
        if group is None:
            groups.append([seg])
        else:
            group.append(seg)
    codes = [(w, code) for w in words if (code := cabinet_code(w.text))]
    frames: list[Frame] = []
    for group in groups:
        for upper, lower in zip(group[::2], group[1::2], strict=False):
            box = Frame(upper.x0, upper.top, upper.x1, lower.top)
            inside = [(w, c) for w, c in codes if box.contains(w, _FRAME_EDGE)]
            if inside:
                word, code = min(
                    inside,
                    key=lambda item: (
                        -round(item[0].size, 1),
                        min(abs(item[0].top - box.top), abs(item[0].bottom - box.bottom)),
                    ),
                )
                box = Frame(box.x0, box.top, box.x1, box.bottom, code, word)
            frames.append(box)
    return frames


_REF_LOCATION_RE = re.compile(r"\+[A-Za-zА-Яа-я0-9_]*")
_REF_FUNCTION_RE = re.compile(r"=[A-Z]\d{2}")
SUBSTATION_RE = re.compile(r"ПС[-\s0-9кВ]*\"([^\"]+)\"")
_INDEX_RE = re.compile(r"(?:КОЛЬЦО|ШИНА)\s*(?:N|№)?\s*(\d+)", re.IGNORECASE)


def _stamp(words: Sequence[Word]) -> Stamp:
    """Штамп: всё его содержимое как название (для поиска маркеров), обозначение листа и ПС."""
    text = normalize_text(" ".join(joined(line) for line in text_lines(words)), full=True)
    function = next((clean_code(w.text) for w in words if _REF_FUNCTION_RE.fullmatch(clean_code(w.text))), "")
    location = next(
        (
            w.text
            for w in sorted(words, key=lambda w: w.top)
            if _REF_LOCATION_RE.fullmatch(w.text) and w.text != "+"
        ),
        "",
    )
    sheet = ""
    sheet_words = [w for w in words if normalize_text(w.text, full=True) == "Лист"]
    if sheet_words:
        mark = max(sheet_words, key=lambda w: w.x0)
        numbers = [
            w for w in words if w.x0 > mark.x1 and abs(w.cy - mark.cy) < 5 and re.fullmatch(r"[\d.]+", w.text)
        ]
        if numbers:
            sheet = min(numbers, key=lambda w: w.x0).text
    ref = f"{function}{location}" + (f"/{sheet}" if sheet else "") if function or location else ""
    match = SUBSTATION_RE.search(text)
    return Stamp(text, ref, match.group(1).strip() if match else None)


def _kind(title: str) -> tuple[Kind, int | None]:
    """Вид листа по маркерам в штампе (после очистки кириллицы) и номер кольца или шины."""
    upper = title.upper()
    index_match = _INDEX_RE.search(upper)
    index = int(index_match.group(1)) if index_match else None
    if "PROFIBUS" in upper and "КОЛЬЦО" in upper:
        return Kind.RING, index
    if "DIGSI" in upper and "ШИНА" in upper:
        return Kind.DIGSI, index
    if "7KG6000" in upper or "SIMEAS" in upper:  # датчики подписаны маркой или серией «SIMEAS T»
        return Kind.SIMEAS, None
    if "60870-5-103" in upper:
        return Kind.IEC103, None
    if "ВЕДОМОСТЬ ОБОРУДОВАНИЯ" in upper and "КОММУНИКАЦИОННЫХ СЕТЕЙ" in upper:
        return Kind.BOM, None
    if "РАЗВЕТВИТЕЛЬНЫЕ КОРОБКИ" in upper:
        return Kind.PATCH, None
    return Kind.OTHER, None


def build_page(
    number: int, width: float, height: float, words: Sequence[Word], segments: Sequence[Segment]
) -> Page:
    """Страница из слов и линий PDF: штамп отделён от чертежа, вид листа определён, рамки найдены."""
    limit = height * _STAMP_TOP
    drawing = [w for w in words if w.top < limit]
    stamp_words = [w for w in words if w.top >= limit]
    stamp = _stamp(stamp_words)
    kind, index = _kind(stamp.title)
    page = Page(number, width, height, drawing, stamp_words, list(segments), stamp, kind, index)
    if kind is not Kind.OTHER:
        page.frames = _frames(segments, drawing)
    return page
