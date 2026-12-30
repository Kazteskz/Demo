"""Разбор листов SAS: кольца PROFIBUS, шины DIGSI, сеть МЭК-103 (REG-DA, 7SS522, A8000), датчики 7KG6000,
ведомость оборудования и реестр всех шкафов. Всё, что не удалось разобрать, — в лог.
"""

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from app.domain.tools.survey.survey_book.buses import Bus, page_buses
from app.domain.tools.survey.survey_book.names import CabinetName, read_names
from app.domain.tools.survey.survey_book.page import (
    Frame,
    Kind,
    Page,
    Word,
    cabinet_code,
    cabinet_prefix,
    joined,
    text_lines,
)
from app.domain.tools.survey.survey_book.rooms import RoomEvidence, read_lists, read_switchgear
from app.domain.tools.survey.survey_book.text import clean_code, code_key, normalize_text

DESIGNATION_RE = re.compile(r"-F\d+")
SERIES_RE = re.compile(r"(?:7UT|7SA|7SJ|6MD|7SS|7UM|7SD|7VE|7VK|7SK|7RW)\d+[A-Z]?")
SIMEAS_RE = re.compile(r"7KG(?:6\d{3}|9661)\S*")  # SIMEAS T и его замена SICAM T на тех же листах
_P_RE = re.compile(r"-P\d+")
_DEVICE_RE = re.compile(r"-[A-Z]\d+")
_PANEL_RE = re.compile(r"\d+[PРП]|[IVX]+|п\.\s*№?\d+")
_VOLTAGE_OBJECT_RE = re.compile(r"(?:ВЛ|КЛ|Л)(?:[-\s]?\d+\s*кВ)?$", re.IGNORECASE)
_QUOTED_RE = re.compile(r"[\"«]([^\"»]+)[\"»]")
# Слова на схемах колец и шин, которые не относятся к подписи шкафа: клеммы, жилы, порты
_PIN_RE = re.compile(r"\d{1,2}|SH|BN|GN|Tx|Rx|A|B|C|F|-X\d+|-R\d+|\d+/\d+.*|.*/\d+\.\d+")
_SERIES_GAP = 22.0  # серия прибора — под обозначением, не дальше, пт
_COLUMN = 30.0  # допуск по горизонтали между обозначением и серией, пт
_CAPTION_GAP = 14.0  # строки подписи шкафа идут подряд, пт
# Код шкафа, который не подходит под CABINET_RE: «=PA01+R1», «=PLC+TK04»
_OTHER_CODE_RE = re.compile(r"\(?(=[A-Z][A-Z0-9]*\+[A-Z][A-Z0-9_]*)")
# Знаки, которыми выходит русский текст, если в PDF нет таблицы символов шрифта
_BROKEN_RE = re.compile(r"[\ue000-\uf8ff¦§¤¢¥©¨¬®¯]|\(cid:")
_BROKEN_SHARE = 0.2  # доля таких слов в штампах, начиная с которой текст считается испорченным
_SWITCHGEAR_NAME_RE = re.compile(r"\b(ЗРУ|КРУ)Н?\b")
_CHECK_NOTE = (
    "На листе «SIMIAS T» его строка выделена красным: уточните на объекте, есть он или нет, "
    "и выберите ответ в столбце «Проверить»."
)
CHECK_BOM_ONLY = "проверить, есть ли датчик: в ведомости есть, на схемах нет"
CHECK_SCHEME_ONLY = "проверить, есть ли датчик: на схемах есть, в ведомости нет"
_SENSOR_ROW = 10.0  # датчики одного ряда, пт
_LINE_NAME_RE = re.compile(r"\bЛ-\d+\b")  # номер линии: «Л-2507»
_FEEDER_GAP = 50.0  # подпись присоединения под датчиком 7KG6000, пт
# Подпись шкафа на листах входов/выходов: «=D40+U1» / «Шкаф ТН-220кВ» / «п. 18Р» (п. — панель)
_PANEL_MARK_RE = re.compile(r"[пn]\.\s*(?P<panel>\S*)")
_PANEL_VALUE_RE = re.compile(r"№?\d+[PРП]?|[IVX]+")
_PANEL_BLOCK = 30.0  # код шкафа — не выше строки «п. …» на столько, пт
_PANEL_COLUMN = 15.0  # код и «п.» начинаются в одном столбце, пт


@dataclass(frozen=True)
class Event:
    """Запись лога разбора: страница, тип события, код или текст, описание для инженера.

    resolved — программа исправила сама, инженеру делать нечего: только в лог книги, без предупреждения.
    """

    page: str
    kind: str
    value: str
    message: str
    resolved: bool = False


@dataclass
class CabinetInfo:
    """Что известно о шкафе из PDF: панель, объект, линия, наименование в SAS, страницы."""

    code: str
    panel: str = ""
    object: str = ""
    line: str = ""
    sas_name: str = ""
    pages: set[int] = field(default_factory=set)


@dataclass(frozen=True)
class Terminal:
    """Терминал SIPROTEC на кольце или шине: шкаф, обозначение, серия, номер кольца/шины, порядок."""

    cabinet: str
    device: str
    series: str
    network: int
    order: int
    page: int


@dataclass(frozen=True)
class Iec103Device:
    """Прибор сети МЭК-103 с листа IEC 60870-5-103: тип «REG-DA», «7SS522», «A8000», «miniRTU»."""

    cabinet: str
    device: str
    kind: str
    model: str
    object: str
    page: int


@dataclass(frozen=True)
class Simeas:
    """Датчик 7KG6000: шкаф установки, обозначение, тип, присоединение (что измеряет) и подпись линии."""

    location: str
    device: str
    model: str
    feeder: str
    line: str
    port: str
    sheet: str
    page: int
    check: str = ""  # что проверить на объекте: датчик есть не во всех листах проекта
    ring: int | None = None  # номер кольца RS485 по проводам схемы; None — не определено
    order: int | None = None  # место в кольце от его начала


@dataclass
class Project:
    """Всё, что извлечено из PDF SAS."""

    substation: str | None
    cabinets: dict[str, CabinetInfo]
    rings: list[Terminal]
    digsi: list[Terminal]
    iec103: list[Iec103Device]
    simeas: list[Simeas]
    log: list[Event]
    kinds: Counter[Kind]
    rooms: RoomEvidence = field(default_factory=RoomEvidence)
    bom_only: list[Simeas] = field(default_factory=list)  # датчики, которые есть только в ведомости
    names: dict[str, CabinetName] = field(default_factory=dict)  # из перечней и подписей, по ключу кода
    broken_text: bool = False  # русский текст PDF не читается: листы по штампам не узнать


def _split_caption(text: str) -> tuple[str, str]:
    """Подпись шкафа → (объект, линия): «ВЛ-220кВ Янко» → («ВЛ-220кВ», «Янко»), «СВ-220» → («СВ-220», «»)."""
    words = text.split()
    if len(words) > 1 and _VOLTAGE_OBJECT_RE.match(words[0]):
        return words[0], " ".join(words[1:])
    return text, ""


def _bottom_caption(page: Page, frame: Frame) -> tuple[str, str, str]:
    """Панель и подпись внизу рамки кольца или шины: строка «N 32P» и до двух строк над ней.

    Возвращает (панель, объект, линия); пустые строки — если подписи нет.
    """
    inside = [w for w in page.words if frame.contains(w, 4) and not _PIN_RE.fullmatch(w.text)]
    lines = text_lines(inside)
    for index in range(len(lines) - 1, -1, -1):
        line = lines[index]
        texts = [w.text for w in line]
        if "N" in texts and texts.index("N") + 1 < len(texts):
            panel = texts[texts.index("N") + 1]
        elif texts[0].startswith("N") and _PANEL_RE.fullmatch(texts[0][1:]):
            panel = texts[0][1:]
        else:
            continue
        caption: list[list[Word]] = []
        top = line[0].top
        for upper in reversed(lines[max(0, index - 2) : index]):
            if top - upper[0].top > _CAPTION_GAP:
                break
            caption.insert(0, upper)
            top = upper[0].top
        text = normalize_text(" ".join(joined(c) for c in caption), full=True)
        return _panel_name(normalize_text(panel, full=False)), *_split_caption(text)
    return "", "", ""


def _devices(page: Page) -> tuple[list[tuple[Frame, Word, str]], list[str], list[str]]:
    """Терминалы листа: (рамка шкафа, обозначение -F…, серия под ним) и отдельно — стоящие вне рамок
    («-F601 7SJ622») и обозначения, под которыми нет известной серии."""
    found: list[tuple[Frame, Word, str]] = []
    outside: list[str] = []
    unknown: list[str] = []
    for word in page.words:
        if not DESIGNATION_RE.fullmatch(word.text):
            continue
        series = [
            w
            for w in page.words
            if SERIES_RE.match(w.text)
            and 0 < w.top - word.top <= _SERIES_GAP
            and abs(w.x0 - word.x0) <= _COLUMN
        ]
        frame = page.frame_of(word)
        if not series:
            unknown.append(f"{frame.code} {word.text}" if frame else word.text)
            continue
        name = min(series, key=lambda w: w.top).text
        if frame:
            found.append((frame, word, name))
        else:
            outside.append(f"{word.text} {name}")
    return found, outside, unknown


def _info(project: Project, code: str) -> CabinetInfo:
    """Сведения о шкафе по коду (одна запись на ключ кода); создаётся при первом обращении."""
    key = code_key(code)
    if key not in project.cabinets:
        project.cabinets[key] = CabinetInfo(code)
    return project.cabinets[key]


def _fill(info: CabinetInfo, panel: str = "", obj: str = "", line: str = "", sas_name: str = "") -> None:
    """Дополняет сведения о шкафе: первое найденное значение не перезаписывается."""
    info.panel = info.panel or panel
    info.object = info.object or obj
    info.line = info.line or line
    info.sas_name = info.sas_name or sas_name


def _network(project: Project, pages: Sequence[Page], kind: Kind) -> list[Terminal]:
    """Кольца PROFIBUS или шины DIGSI: рамки слева направо, внутри — сверху вниз; номер — из названия листа.

    Кольцо на нескольких листах продолжает нумерацию. Лист без номера в названии — в лог, номер 0.
    """
    result: list[Terminal] = []
    order: Counter[int] = Counter()
    name = "Кольцо" if kind is Kind.RING else "Шина"
    for page in pages:
        if page.kind is not kind:
            continue
        network = page.index or 0
        if page.index is None:
            project.log.append(
                Event(
                    page.label,
                    "Нет номера",
                    name,
                    f"В названии листа нет номера ({name.lower()} №N): "
                    "номер не определён, укажите его вручную.",
                )
            )
        found, outside, unknown = _devices(page)
        devices = sorted(found, key=lambda d: (d[0].x0, d[1].top))
        project.log += [
            Event(
                page.label,
                "Вне рамки",
                value,
                f"Терминал на листе «{name} №{network}» стоит вне рамки шкафа с кодом и в книгу не попал: "
                "внесите его вручную.",
            )
            for value in outside
        ]
        project.log += [
            Event(
                page.label,
                "Нет серии",
                value,
                "Под обозначением прибора нет известной серии SIPROTEC (7SJ…, 7UT…), в книгу он не попал: "
                "проверьте его в PDF и внесите вручную.",
            )
            for value in unknown
        ]
        if not devices:
            project.log.append(
                Event(
                    page.label, "Пустой лист", name, "На листе не найдено терминалов SIPROTEC (-F… с серией)."
                )
            )
        for frame in sorted({id(d[0]): d[0] for d in devices}.values(), key=lambda f: f.x0):
            assert frame.code is not None
            info = _info(project, frame.code)
            info.pages.add(page.number)
            panel, obj, line = _bottom_caption(page, frame)
            _fill(info, panel, obj, line)
        for frame, word, series in devices:
            assert frame.code is not None
            order[network] += 1
            result.append(
                Terminal(
                    _info(project, frame.code).code, word.text, series, network, order[network], page.number
                )
            )
    return result


def _iec103(project: Project, pages: Sequence[Page]) -> list[Iec103Device]:
    """Приборы листов IEC 60870-5-103: REG-DA, ДЗШ 7SS522, контроллеры A8000 и miniRTU.

    Контроллер бывает и на листе датчиков SIMEAS T: к нему они подключены.
    """
    result: list[Iec103Device] = []
    seen: set[tuple[str, str]] = set()
    lost: dict[tuple[str, str], Page] = {}  # (шкаф, тип) приборов без обозначения или вне рамки
    for page in pages:
        if page.kind not in {Kind.IEC103, Kind.SIMEAS}:
            continue
        for word in page.words:
            text = word.text.upper()
            if text == "REG-DA":
                kind = "REG-DA"
            elif text.startswith("7SS52"):
                kind = "7SS522"
            elif re.fullmatch(r"CP-\d{4}|A8000", text):
                kind = "A8000"
            elif text == "MINIRTU":
                kind = "miniRTU"
            else:
                continue
            above = [
                w
                for w in page.words
                if _DEVICE_RE.fullmatch(w.text)
                and 0 < word.top - w.top <= 25
                and abs(w.x0 - word.x0) <= _COLUMN
            ]
            frame = page.frame_of(word)
            if not above or frame is None or frame.code is None:
                lost.setdefault((frame.code if frame and frame.code else "", kind), page)
                continue
            device = max(above, key=lambda w: w.top).text
            if (code_key(frame.code), device) in seen:
                continue
            seen.add((code_key(frame.code), device))
            caption = [
                w
                for w in page.words
                if 0 < w.top - word.bottom <= _FEEDER_GAP
                and abs(w.x0 - word.x0) <= _COLUMN
                and not cabinet_code(w.text)
                and not w.text.upper().startswith("RS")
            ]
            obj = normalize_text(" ".join(joined(line) for line in text_lines(caption)), full=True)
            info = _info(project, frame.code)
            info.pages.add(page.number)
            result.append(Iec103Device(info.code, device, kind, word.text, obj, page.number))
    known = {(code_key(d.cabinet), d.kind) for d in result}
    project.log += [
        Event(
            page.label,
            "Не распознан",
            f"{code} {kind}".strip(),
            "Прибор сети МЭК-103 без обозначения или вне рамки шкафа, в книгу не попал: внесите его вручную.",
        )
        for (code, kind), page in lost.items()
        if (code_key(code), kind) not in known
    ]
    return result


def _top_caption(page: Page, frame: Frame) -> str:
    """Наименование рамки в SAS: строки рядом с кодом рамки («Шкаф учета 220 кВ», «ТН-220 кВ (4.2D)»)."""
    if frame.code_word is None:
        return ""
    code = frame.code_word
    near = [
        w
        for w in page.words
        if frame.contains(w, 4)
        and w is not code
        and abs(w.top - code.top) <= _CAPTION_GAP
        and not cabinet_code(w.text)
        and not _DEVICE_RE.fullmatch(w.text)
        and not _PIN_RE.fullmatch(w.text)
    ]
    return normalize_text(" ".join(joined(line) for line in text_lines(near)), full=True)


def _sensor_caption(page: Page, frame: Frame, sensor: Word) -> tuple[str, bool]:
    """Подпись линии под датчиком без кода присоединения и признак «датчик в рамке один».

    Датчиков в шкафу учёта несколько: слово подписи относится к ближайшему по горизонтали датчику ряда.
    """
    row = [
        w
        for w in page.words
        if SIMEAS_RE.fullmatch(w.text) and frame.contains(w) and abs(w.top - sensor.top) <= _SENSOR_ROW
    ]
    words = [
        w
        for w in page.words
        if frame.contains(w, 4)
        and w.top > sensor.bottom
        and (len(row) > 1 or frame.bottom - w.bottom <= 30)
        and min(row, key=lambda s: abs(s.cx - w.cx)) is sensor
        and not cabinet_code(w.text)
    ]
    text = " ".join(joined(line) for line in text_lines(words))
    return normalize_text(text, full=True), len(row) == 1


def _feeder_by_line(project: Project, caption: str) -> CabinetInfo | None:
    """Шкаф защит линии по её номеру или названию («Л-2507», «Тенгиз») в подписи; None — нет или не один."""
    names = {name.upper() for name in _LINE_NAME_RE.findall(caption)}
    names |= {name.strip().upper() for name in _QUOTED_RE.findall(caption)}
    found = [
        info
        for info in project.cabinets.values()
        if "+U" in info.code.upper()
        and names
        & {
            *(n.upper() for n in _LINE_NAME_RE.findall(f"{info.object} {info.line}")),
            info.line.strip('"«» ').upper(),
        }
    ]
    return found[0] if len(found) == 1 else None


class _SensorRings:
    """Нумерация колец датчиков по всему проекту: в порядке листов, продолжение на следующем листе — то же
    кольцо. Что не удалось определить — в лог."""

    def __init__(self, project: Project) -> None:
        self._log = project.log
        self._count = 0
        self._open: tuple[int, Bus] | None = None  # кольцо без резистора с прошлого листа датчиков

    def of_page(self, page: Page) -> list[tuple[Word, int | None]]:
        """Марки датчиков листа с номером кольца (None — не соединён ни с чем) по порядку в кольце."""
        words = [w for w in page.words if SIMEAS_RE.fullmatch(w.text)]
        framed = [w for w in words if page.frame_of(w)]
        result: list[tuple[Word, int | None]] = []
        previous, self._open = self._open, None
        for bus in page_buses(page, framed):
            if len(bus.sensors) == 1 and not bus.source and not bus.ended:
                result.append((bus.sensors[0], None))
                continue
            if previous and bus.source and bus.source != previous[1].source:
                number, previous = previous[0], None
            else:
                self._count += 1
                number = self._count
            if not bus.ended:
                self._open = (number, bus)
            result += [(word, number) for word in bus.sensors]
            if not bus.ordered:
                self._log.append(
                    Event(
                        page.label,
                        "Порядок в кольце",
                        f"датчики 7KG6000, кольцо №{number}",
                        "Начало кольца на схеме не распознано: датчики стоят сверху вниз и слева направо, "
                        "проверьте порядок.",
                    )
                )
        lost = sum(ring is None for _, ring in result)
        if lost:
            self._log.append(
                Event(
                    page.label,
                    "Кольцо не определено",
                    f"датчиков 7KG6000: {lost}",
                    "Соединение датчика с другими на схеме не распознано: впишите номер кольца на листе "
                    "«SIMIAS T».",
                )
            )
        return result + [(w, None) for w in words if not page.frame_of(w)]


def _simeas(project: Project, pages: Sequence[Page]) -> list[Simeas]:
    """Датчики 7KG6000: шкаф установки — рамка, присоединение — код под датчиком или шкаф линии из подписи
    (нет ни того ни другого — шкаф установки). Порядок — по кольцам и месту в кольце."""
    result: list[Simeas] = []
    rings = _SensorRings(project)
    for page in pages:
        if page.kind is not Kind.SIMEAS:
            continue
        for word, ring in rings.of_page(page):
            above = [
                w
                for w in page.words
                if _P_RE.fullmatch(w.text) and 0 < word.top - w.top <= 20 and abs(w.cx - word.cx) <= _COLUMN
            ]
            frame = page.frame_of(word)
            if not above and frame is None:
                continue  # марка в примечании к листу, а не датчик
            if not above or frame is None or frame.code is None:
                project.log.append(
                    Event(
                        page.label,
                        "Не распознан",
                        f"{max(above, key=lambda w: w.top).text} {word.text}" if above else word.text,
                        "Датчик без обозначения -P… или вне рамки шкафа: внесите его вручную.",
                    )
                )
                continue
            location = _info(project, frame.code)
            location.pages.add(page.number)
            frame_name = _top_caption(page, frame)
            _fill(location, sas_name=frame_name)
            below = [
                w
                for w in page.words
                if 0 < w.top - word.bottom <= _FEEDER_GAP
                and abs(w.cx - word.cx) <= 45
                and frame.contains(w, 4)
            ]
            lines = text_lines(below)
            feeder = next((code for w in below if (code := cabinet_code(w.text))), None)
            port = next(
                (
                    w.text.rstrip(",")
                    for w in page.words
                    if w.text.startswith("RS") and 0 < word.top - w.top <= 70 and abs(w.cx - word.cx) <= 30
                ),
                "",
            )
            line = ""
            if feeder:
                caption = normalize_text(" ".join(joined(ln) for ln in lines), full=True)
                quoted = _QUOTED_RE.search(caption)
                line = quoted.group(1).strip() if quoted else ""
                feeder_info = _info(project, feeder)
                feeder_info.pages.add(page.number)
                rest = [joined(ln) for ln in lines if not any(cabinet_code(w.text) for w in ln)]
                obj = normalize_text(_QUOTED_RE.sub("", rest[0]) if rest else "", full=True)
                _fill(feeder_info, obj=obj.strip(), line=line)
            else:
                line, alone = _sensor_caption(page, frame, word)
                match = None if alone else _feeder_by_line(project, line)
                feeder = match.code if match else None
                if line and not alone and not feeder:
                    device = max(above, key=lambda w: w.top).text
                    project.log.append(
                        Event(
                            page.label,
                            "Нет присоединения",
                            f"{location.code}{device}: {line}",
                            "Шкаф защит линии датчика не найден по подписи: в «Присоединении» указан шкаф, "
                            "где датчик стоит. Впишите код присоединения.",
                        )
                    )
                if alone:  # один датчик в ячейке: его подпись — линия самой ячейки
                    _fill(location, line=line)
            result.append(
                Simeas(
                    location.code,
                    max(above, key=lambda w: w.top).text,
                    word.text,
                    _info(project, feeder).code if feeder else location.code,
                    line,
                    port,
                    page.stamp.ref,
                    page.number,
                    ring=ring,
                )
            )
    counts: Counter[int] = Counter()
    for index, sensor in enumerate(result):
        if sensor.ring is not None:
            counts[sensor.ring] += 1
            result[index] = replace(sensor, order=counts[sensor.ring])
    return result


def _panel_name(panel: str) -> str:
    """Панель как в книгах заказчика: «18Р» → «18P» (латиница), «№2» → «п. №2»."""
    if panel.startswith("№"):
        return f"п. {panel}"
    return panel.replace("Р", "P").replace("П", "P")


def _panels(project: Project, pages: Sequence[Page]) -> None:
    """Панели шкафов вне сетей — с подписей «код / наименование / п. N» (листы входов и выходов +W1, +W2).

    Разные написания панели одного шкафа (2П и №2) — берётся частое; панель со схем сетей не перезаписывается.
    Строки между кодом и «п.» — наименование в SAS.
    """
    found: dict[str, Counter[str]] = {}
    names: dict[str, str] = {}
    unread: dict[str, tuple[str, str, Page]] = {}  # панель есть, но записана необычно: «п. П-1»
    for page in pages:
        for word in page.words:
            mark = _PANEL_MARK_RE.fullmatch(word.text)
            if mark is None:
                continue
            panel = mark.group("panel")
            if not panel:
                after = [w for w in page.words if abs(w.cy - word.cy) < 2 and 0 < w.x0 - word.x1 <= 8]
                panel = min(after, key=lambda w: w.x0).text if after else ""
            codes = [
                (w, code)
                for w in page.words
                if 0 < word.top - w.top <= _PANEL_BLOCK
                and abs(w.x0 - word.x0) <= _PANEL_COLUMN
                and (code := cabinet_code(w.text))
            ]
            if not codes:
                continue
            code_word, code = max(codes, key=lambda c: c[0].top)
            if not _PANEL_VALUE_RE.fullmatch(panel):
                if panel:
                    unread.setdefault(code_key(code), (code, panel, page))
                continue
            info = _info(project, code)
            info.pages.add(page.number)
            found.setdefault(code_key(code), Counter())[_panel_name(panel)] += 1
            between = [
                w
                for w in page.words
                if code_word.bottom - 2 <= w.top < word.top - 2
                and word.x0 - 2 <= w.x0 <= word.x0 + 120
                and "/" not in w.text
                and not cabinet_prefix(w.text)
                and not _DEVICE_RE.fullmatch(w.text)
            ]
            names.setdefault(
                code_key(code), normalize_text(" ".join(joined(ln) for ln in text_lines(between)), full=True)
            )
    for key, counter in found.items():
        _fill(project.cabinets[key], panel=counter.most_common(1)[0][0], sas_name=names.get(key, ""))
    project.log += [
        Event(
            page.label,
            "Панель не распознана",
            f"{code}: «{panel}»",
            "Номер панели записан необычно и в книгу не попал: впишите его в «Шкафы».",
        )
        for key, (code, panel, page) in unread.items()
        if key not in project.cabinets or not project.cabinets[key].panel
    ]


def _bom_check(project: Project, pages: Sequence[Page]) -> None:
    """Сверка датчиков 7KG6000 с ведомостью оборудования коммуникационных сетей.

    Датчик, который есть только с одной стороны, попадает в книгу с пометкой «проверить» и в лог.
    """
    bom: dict[str, tuple[str, str, Page]] = {}
    for page in pages:
        if page.kind is not Kind.BOM:
            continue
        for word in page.words:
            if not SIMEAS_RE.fullmatch(word.text):
                continue
            row = [w for w in page.words if abs(w.cy - word.cy) < 4 and w.x0 > word.x1]
            ref = next((clean_code(w.text) for w in row if cabinet_prefix(w.text) and "-P" in w.text), None)
            if ref:
                bom[code_key(ref)] = (ref, word.text, page)
            else:
                project.log.append(
                    Event(
                        page.label,
                        "Не распознан",
                        word.text,
                        "В строке ведомости оборудования нет обозначения датчика (=D00+N52-P1), со схемами "
                        "она не сверена: проверьте этот датчик вручную.",
                    )
                )
    if not bom:
        return
    schemes = {code_key(f"{s.location}{s.device}"): s for s in project.simeas}
    for key, (ref, model, page) in bom.items():
        if key not in schemes:
            code = cabinet_prefix(ref) or ref
            location, device = _info(project, code).code, ref[len(code) :]
            project.bom_only.append(
                Simeas(location, device, model, "", "", "", page.stamp.ref, page.number, CHECK_BOM_ONLY)
            )
            project.log.append(
                Event(
                    page.label,
                    "Расхождение с ведомостью",
                    ref,
                    f"Датчик есть в ведомости оборудования, но не найден на схемах. {_CHECK_NOTE}",
                )
            )
    project.simeas = [
        s if code_key(f"{s.location}{s.device}") in bom else replace(s, check=CHECK_SCHEME_ONLY)
        for s in project.simeas
    ]
    for key, sensor in schemes.items():
        if key not in bom:
            project.log.append(
                Event(
                    f"стр. {sensor.page}",
                    "Расхождение с ведомостью",
                    f"{sensor.location}{sensor.device}",
                    f"Датчик есть на схеме, но не найден в ведомости оборудования. {_CHECK_NOTE}",
                )
            )


def _registry(project: Project, pages: Sequence[Page]) -> None:
    """Все коды шкафов со всех листов; регистровые дубли («=D01a+U1» / «=D01A+U1») — один шкаф с кодом в
    верхнем регистре (решение инженера). Идёт до разбора сетей: дальше шкаф везде под этим кодом."""
    spellings: dict[str, Counter[str]] = {}
    first_page: dict[str, int] = {}
    for page in pages:
        for word in page.words:
            code = cabinet_prefix(word.text)
            if code is None:
                continue
            spellings.setdefault(code_key(code), Counter())[code] += 1
            first_page.setdefault(code_key(code), page.number)
    for key, counter in spellings.items():
        best = key if len(counter) > 1 else next(iter(counter))
        project.cabinets[key] = CabinetInfo(best, pages={first_page[key]})
        if len(counter) > 1:
            variants = ", ".join(sorted(counter))
            project.log.append(
                Event(
                    f"стр. {first_page[key]}",
                    "Дубль кода",
                    variants,
                    f"Один шкаф записан по-разному ({variants}): в книге — «{best}».",
                    resolved=True,
                )
            )


def _other_codes(project: Project, pages: Sequence[Page]) -> None:
    """Коды необычного вида («=PA01+R1»): в «Шкафы» они не попадают — в лог, чтобы инженер решил сам."""
    found: dict[str, Page] = {}
    for page in pages:
        for word in page.words:
            match = _OTHER_CODE_RE.match(clean_code(word.text))
            if match and cabinet_prefix(word.text) is None:
                found.setdefault(match.group(1), page)
    project.log += [
        Event(
            page.label,
            "Другой код",
            code,
            "Код не похож на обычный код шкафа (=D02+U1), в «Шкафы» он не внесён: если это шкаф, "
            "добавьте его вручную.",
        )
        for code, page in found.items()
    ]


def _switchgear_names(project: Project) -> None:
    """РУ одного напряжения названо в проекте и ЗРУ, и КРУ: в книге — частое название, выбор — в лог."""
    names = project.rooms.switchgear
    for voltage in ("6", "10"):
        closed, modular = names["ЗРУ", voltage], names["КРУ", voltage]
        if closed and modular:
            project.log.append(
                Event(
                    "",
                    "Разные названия РУ",
                    f"ЗРУ-{voltage}кВ — {closed} раз, КРУ-{voltage}кВ — {modular} раз",
                    "Одно РУ названо в проекте по-разному, в книге — частое название: проверьте помещение "
                    "его шкафов.",
                )
            )


def _broken_text(pages: Sequence[Page]) -> bool:
    """Русский текст штампов вышел знаками («Ko¦¦y§…»): в PDF нет таблицы символов шрифта."""
    words = [w for page in pages for w in page.stamp_words]
    return sum(bool(_BROKEN_RE.search(w.text)) for w in words) > _BROKEN_SHARE * max(len(words), 1)


def extract(pages: Sequence[Page]) -> Project:
    """Разбор всего PDF: реестр шкафов, затем схемы сетей (дают панели и подписи) и сверки."""
    substations = Counter(p.stamp.substation for p in pages if p.stamp.substation)
    project = Project(
        substation=substations.most_common(1)[0][0] if substations else None,
        cabinets={},
        rings=[],
        digsi=[],
        iec103=[],
        simeas=[],
        log=[],
        kinds=Counter(p.kind for p in pages),
        broken_text=_broken_text(pages),
    )
    _registry(project, pages)
    project.rings = _network(project, pages, Kind.RING)
    project.digsi = _network(project, pages, Kind.DIGSI)
    project.iec103 = _iec103(project, pages)
    project.simeas = _simeas(project, pages)
    _panels(project, pages)
    project.rooms.lists = read_lists(pages)
    project.names = read_names(pages)
    project.rooms.switchgear = read_switchgear(pages)
    for page in pages:
        if page.kind in {Kind.PATCH, Kind.SIMEAS, Kind.IEC103, Kind.DIGSI}:
            for frame in page.frames:
                if frame.code:
                    caption = _top_caption(page, frame)
                    _fill(_info(project, frame.code), sas_name=caption)
                    if caption:
                        key = code_key(frame.code)
                        project.rooms.captions.setdefault(key, (caption, page.number))
    for key, name in project.names.items():  # «Яч. №104 КРУН» — шкаф с кодом =K104+U1 стоит в РУ, а не в щите
        match = _SWITCHGEAR_NAME_RE.search(name.text)
        voltage = {"K": "10", "L": "6"}.get(key[1:2])
        if match and voltage and "+U" in key:
            project.rooms.captions.setdefault(key, (f"{match.group(1)}-{voltage}кВ", name.page))
    _bom_check(project, pages)
    _other_codes(project, pages)
    _switchgear_names(project)
    return project
