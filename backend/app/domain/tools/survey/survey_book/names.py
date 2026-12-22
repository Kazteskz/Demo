"""Названия шкафов и мест, которых нет на схемах сетей: из перечней панелей и с подписей у кода шкафа.

В проекте три места, где шкаф назван: таблица «Перечень панелей» (столбец «Наименование»), подпись под кодом
на схеме («=D00+OR / Комната дежурного») и текст над кодом в плане расположения («ЩСН 0,4кВ / =D00+N52»).
"""

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.tools.survey.survey_book.page import Kind, Page, Word, cabinet_code, joined, text_lines
from app.domain.tools.survey.survey_book.rooms import is_panel_list, line_codes
from app.domain.tools.survey.survey_book.text import code_key, normalize_text

_RUSSIAN_RE = re.compile(r"[А-Яа-я]{2}")
_LINE_NUMBER_RE = re.compile(r"Л-?\d+")  # «Л-119» — тоже название
_ROOM_PREFIX_RE = re.compile(r"^(?:ОРУ|ЗРУ|КРУН?)[- ]\d+ ?кВ: ")  # помещение в книге и так впереди
# Обозначения приборов и ссылки, а также подписи видов и примечания — не названия
_REFERENCE_RE = re.compile(r"[+\-/]|.*=")
_NOT_NAME_RE = re.compile(
    r"\b(ВИД|СЕЧЕНИЕ|ВЕДОМОСТЬ|ТАБЛИЦА|обозначени[ея]|прим|подключить|установить)\b", re.IGNORECASE
)
_YARD_RE = re.compile(r"(?:ОРУ|ЗРУ|КРУН?)\b")  # заголовок группы ячеек плана, а не строка названия
_WORD_GAP = 7.0  # слова одной подписи, пт
_LEFT_EDGE = 6.0  # подпись под кодом начинается там же, где код
_LINE_EDGE = 12.0  # следующие её строки могут быть сдвинуты
_UNDER_GAP = 6.0  # между строками подписи под кодом
_CENTER = 20.0  # в плане код и строки названия — по центру одной ячейки
_ABOVE_GAP = 18.0  # от кода до ближайшей строки названия в плане
_ABOVE_LINE = 8.0  # между строками названия в плане
_PLAN_CABINETS = 3  # на листе плана названы хотя бы столько шкафов; меньше — случайный текст над кодом
_ROW = 5.0  # код и название одной строки перечня
_COLUMN_GAP = 60.0  # заголовок следующего столбца перечня стоит не ближе
_CELL_GAP = 160.0  # пропуск внутри названия в перечне («Ввод трансформатора        АТ1»)


@dataclass(frozen=True)
class CabinetName:
    """Название шкафа и страница, где оно найдено."""

    text: str
    page: int


@dataclass(frozen=True)
class _Text:
    """Кусок строки: слова подряд."""

    x0: float
    x1: float
    top: float
    bottom: float
    text: str


def _pieces(page: Page) -> list[_Text]:
    """Подписи листа: слова строки, стоящие рядом; куски с обозначениями и ссылками отброшены."""
    result: list[_Text] = []
    for line in text_lines(page.words):
        groups: list[list[Word]] = []
        for word in line:
            if groups and word.x0 - groups[-1][-1].x1 <= _WORD_GAP:
                groups[-1].append(word)
            else:
                groups.append([word])
        for group in groups:
            if not any(_REFERENCE_RE.match(w.text) for w in group):
                result.append(
                    _Text(
                        group[0].x0,
                        group[-1].x1,
                        min(w.top for w in group),
                        max(w.bottom for w in group),
                        joined(group),
                    )
                )
    return result


def _clean(text: str) -> str:
    """Название с русскими буквами («TH - 220 кB» → «ТН-220 кВ»); не похоже на название — пустая строка."""
    text = re.sub(r"\b([A-ZА-Я]) ([A-ZА-Я])(?=\s*-)", r"\1\2", text)  # «C B -6кВ» набрано вразбивку
    name = normalize_text(re.sub(r"\s*-\s*", "-", text), full=True).replace("( ", "(")
    name = _ROOM_PREFIX_RE.sub("", name)
    name = re.sub(r"^[A-Z](?=[А-Я][а-я])", "", name)  # буква сетки листа, слипшаяся с названием
    if name.count("(") != name.count(")") or re.fullmatch(r"\([^()]*\)", name):
        name = name.replace("(", "").replace(")", "")
    return (
        name
        if (_RUSSIAN_RE.search(name) or _LINE_NUMBER_RE.match(name)) and not _NOT_NAME_RE.search(name)
        else ""
    )


def _under(code: Word, pieces: Sequence[_Text], words: Sequence[Word]) -> str:
    """Подпись под кодом: строки с тем же левым краем одна за другой; начало может стоять в строке кода."""
    bottom, lines, edge = code.bottom, list[str](), _LEFT_EDGE
    for piece in sorted(pieces, key=lambda p: p.top):
        if abs(piece.x0 - code.x0) <= edge and -1 <= piece.top - bottom <= _UNDER_GAP:
            lines.append(piece.text)
            bottom, edge = piece.bottom, _LINE_EDGE
    if lines and lines[0][:1].islower():
        beside = [w for w in words if abs(w.cy - code.cy) < 3 and 0 < w.x0 - code.x1 <= _WORD_GAP]
        lines[:0] = [w.text for w in beside]
    return _clean(" ".join(lines))


def _above(code: Word, pieces: Sequence[_Text]) -> str:
    """Название над кодом в ячейке плана расположения: строки по центру ячейки, снизу вверх."""
    top, gap, lines = code.top, _ABOVE_GAP, []
    for piece in sorted(pieces, key=lambda p: -p.top):
        if _YARD_RE.match(normalize_text(piece.text, full=True)):
            continue
        centered = abs((piece.x0 + piece.x1) / 2 - code.cx) <= _CENTER
        if (centered or abs(piece.x0 - code.x0) <= _LEFT_EDGE) and -1 <= top - piece.bottom <= gap:
            lines.insert(0, piece.text)
            top, gap = piece.top, _ABOVE_LINE
    return _clean(" ".join(lines))


def _listed(page: Page) -> dict[str, str]:
    """Названия из таблицы «Перечень панелей»: текст справа от кода до следующего столбца."""
    found: dict[str, str] = {}
    headers = [w for w in page.words if normalize_text(w.text, full=True) == "Наименование"]
    for line in text_lines(page.words):
        for code, first, last in line_codes(line):
            right = [w for w in headers if w.x0 > first.x0 and w.top < first.top]
            if not right:
                continue
            title = min(right, key=lambda w: w.x0)
            limit = min(
                (w.x0 for w in page.words if abs(w.cy - title.cy) < _ROW and w.x0 > title.x1 + _COLUMN_GAP),
                default=page.width,
            )
            cell: list[Word] = []
            for word in sorted(page.words, key=lambda w: w.x0):
                if abs(word.cy - first.cy) > _ROW or word.x0 < last.x1 or word.x0 >= limit:
                    continue
                if cell and word.x0 - cell[-1].x1 > _CELL_GAP:
                    break
                cell.append(word)
            name = _clean(joined(cell))
            if name:
                found.setdefault(code, name)
    return found


def _frequent(names: Counter[str]) -> str:
    """Самое частое название. Поровну — с прописной буквы (не обрывок) и короткое (без соседнего текста), но
    обрезанное («Комната») уступает полному («Комната персонала РЗА»)."""
    best = min(names, key=lambda name: (-names[name], name[:1].islower(), len(name)))
    longer = [name for name in names if names[name] == names[best] and name.startswith(f"{best} ")]
    return max(longer, key=len, default=best)


def read_names(pages: Sequence[Page]) -> dict[str, CabinetName]:
    """Названия по ключу кода: перечень панелей → подпись под кодом → план расположения."""
    listed: dict[str, CabinetName] = {}
    under: dict[str, Counter[str]] = {}
    above: dict[str, Counter[str]] = {}
    first_page: dict[tuple[str, str], int] = {}
    for page in pages:
        if is_panel_list(page):
            for key, name in _listed(page).items():
                listed.setdefault(key, CabinetName(name, page.number))
            continue
        codes = [(w, code_key(code)) for w in page.words if (code := cabinet_code(w.text))]
        if not codes or page.kind is Kind.BOM:
            continue
        pieces = _pieces(page)
        plan: list[tuple[str, str]] = []
        for word, key in codes:
            if name := _under(word, pieces, page.words):
                under.setdefault(key, Counter())[name] += 1
                first_page.setdefault((key, name), page.number)
            if name := _above(word, pieces):
                plan.append((key, name))
        if len({key for key, _ in plan}) >= _PLAN_CABINETS:
            for key, name in plan:
                above.setdefault(key, Counter())[name] += 1
                first_page.setdefault((key, name), page.number)
    best = {key: _frequent(names) for key, names in (above | under).items()}
    return {key: CabinetName(name, first_page[key, name]) for key, name in best.items()} | listed
