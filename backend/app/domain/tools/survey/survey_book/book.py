"""«Книга обследования» из разобранного PDF SAS: листы, столбцы, формулы и сводки лимитов.

Лист «Шкафы» — единый справочник: линия, панель и объект на остальных листах подтягиваются формулой по
коду присоединения, поэтому переименование линии в одном месте меняет все листы. Цвет столбца: серый —
из PDF, жёлтый — заполняет инженер, зелёный — формула.
"""

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from app.core.filenames import safe_name
from app.core.form_book import (
    FIRST_ROW,
    RESERVE_ROWS,
    Fill,
    FormCell,
    FormColumn,
    FormSheet,
    Formula,
    PlainCell,
    PlainSheet,
    Summary,
    column_letter,
)
from app.domain.tools.survey.survey_book.extract import (
    CHECK_BOM_ONLY,
    CHECK_SCHEME_ONLY,
    CabinetInfo,
    Event,
    Project,
    Simeas,
)
from app.domain.tools.survey.survey_book.page import Kind
from app.domain.tools.survey.survey_book.rooms import RoomFinder
from app.domain.tools.survey.survey_book.rules import Room, SurveyRules
from app.domain.tools.survey.survey_book.text import code_key

NOTES = "Пояснения"
ROOMS = "Помещения"
CABINETS = "Шкафы"
EN100 = "EN-100"
DIGSI = "DIGSI"
IEC103 = "103"
SIMEAS = "SIMIAS T"
REGDA = "REG-DA"
DIRECTORY = "Справочник_EN100"
LOG = "Лог_парсинга"
SHEETS = (NOTES, ROOMS, CABINETS, EN100, DIGSI, IEC103, SIMEAS, REGDA, DIRECTORY, LOG)
TITLE = "Книга обследования"
PROTOCOL_103 = "IEC 60870-5-103"
DEFAULT_STATUS = "существующая"
PURCHASE = ("закуп", "без закупа")
STATUSES = ("существующая", "новая", "демонтаж")
REGDA_RESERVE = 5  # ТЗ: пять пустых строк под новые автотрансформаторы
PATCH_OBJECT = "Оптический бокс"  # объект оптической коробки «+A_Patch», если в PDF подписи нет

A, M, F = Fill.AUTO, Fill.MANUAL, Fill.FORMULA
_CAB = f"'{CABINETS}'"
_DIR = f"'{DIRECTORY}'"


def _match(key: str) -> str:
    """Номер строки шкафа в «Шкафах» по коду в столбце key текущей строки."""
    return f"MATCH(${key}{{r}},{_CAB}!$D:$D,0)"


def lookup(key: str, field: str) -> str:
    """Шаблон формулы: значение столбца field листа «Шкафы» для кода из столбца key; нет шкафа — пусто."""
    return f'=IFERROR(INDEX({_CAB}!${field}:${field},{_match(key)})&"","")'


def lookup_object(key: str) -> str:
    """Шаблон формулы: объект шкафа, а если он пуст — наименование в SAS."""
    obj, sas = f'INDEX({_CAB}!$E:$E,{_match(key)})&""', f'INDEX({_CAB}!$H:$H,{_match(key)})&""'
    return f'=IFERROR(IF({obj}<>"",{obj},{sas}),"")'


NO_NAME = "ВПИСАТЬ НАЗВАНИЕ"  # в проекте шкаф не назван: инженер вписывает название в «Объект»
_OBJECT_NAME = f'IF($E{{r}}="",IF($H{{r}}="","{NO_NAME}",$H{{r}}),$E{{r}})'
_PAS_CODE = 'IF($L{r}="",""," "&$L{r})'

# Шкафы: столбцы A…O; D — ключ для формул других листов
CABINET_COLUMNS = (
    FormColumn("№", 6, A),
    FormColumn("Панель", 9, A),
    FormColumn("Помещение", 14, A),  # список и подсветка — в cabinets_sheet
    FormColumn("Присоединение", 16, A, text=True),
    FormColumn("Объект", 18, A),
    FormColumn("Линия", 18, A),
    FormColumn("Обозначение на фото", 22, M),
    FormColumn("Наименование в SAS", 26, A),
    FormColumn("Тип панели", 12, M),
    FormColumn(
        "Полное наименование в PAS",
        36,
        F,
        f'=IF($D{{r}}="","",$C{{r}}&": "&IF($F{{r}}="",{_OBJECT_NAME},'
        f'IF($E{{r}}="",$F{{r}},$E{{r}}&" """&$F{{r}}&""""))&{_PAS_CODE})',
        alert_text=NO_NAME,
    ),
    FormColumn(
        "Краткое наименование в PAS",
        28,
        F,
        f'=IF($D{{r}}="","",$C{{r}}&": "&IF($F{{r}}="",{_OBJECT_NAME},$F{{r}})&{_PAS_CODE})',
        alert_text=NO_NAME,
    ),
    FormColumn("Обозначение в PAS", 16, F, '=IF($D{r}="","",$D{r})', text=True),
    FormColumn("Размер, мм Д×Ш×В", 16, M),
    FormColumn("Расстояние до =X00+W1, м", 14, M),
    FormColumn("Примечание", 24, M),
)


@dataclass(frozen=True)
class CabinetRow:
    """Строка листа «Шкафы» со значениями формул (их видно и без пересчёта в Excel)."""

    panel: str
    room: str
    code: str
    object: str
    line: str
    sas_name: str
    room_source: str = ""
    check_room: bool = False

    @property
    def full_name(self) -> str:
        """Как формула «Полное наименование в PAS»: помещение, название и код."""
        name = f'{self.object} "{self.line}"' if self.object and self.line else self.name
        return f"{self.room}: {name} {self.code}"

    @property
    def short_name(self) -> str:
        """Как формула «Краткое наименование в PAS»."""
        return f"{self.room}: {self.name} {self.code}"

    @property
    def name(self) -> str:
        """Краткое название: линия, объект или наименование в SAS; нет ничего — «ВПИСАТЬ НАЗВАНИЕ»."""
        return self.line or self.object or self.sas_name or NO_NAME


def _natural(code: str) -> tuple[object, ...]:
    """Ключ сортировки кодов: коробки «+…» первыми, числа внутри кода — по величине (=K2 < =K10)."""
    parts = re.split(r"(\d+)", code.upper())
    return (not code.startswith("+"), *(int(p) if p.isdecimal() else p for p in parts))


def _sas_name(info: CabinetInfo, project: Project, rules: SurveyRules) -> str:
    """Наименование в SAS: со схем сетей (кроме подписи-помещения), у безымянных — из перечней и подписей,
    затем по коду из файла правил; правило с always важнее схем."""
    if fixed := rules.cabinet_name(info.code, always=True):
        return fixed
    if info.sas_name and not rules.caption_room(info.sas_name):
        return info.sas_name
    if info.object or info.line:
        return ""
    found = project.names.get(code_key(info.code))
    return found.text if found else rules.cabinet_name(info.code)


def cabinet_rows(project: Project, rules: SurveyRules) -> list[CabinetRow]:
    """Шкафы из PDF без служебных кодов, по коду; помещение — RoomFinder (не нашёл — «УТОЧНИТЬ»)."""
    infos = [info for info in project.cabinets.values() if not rules.excluded(info.code)]
    finder = RoomFinder(project.rooms, rules, [info.code for info in infos])
    rows: list[CabinetRow] = []
    for info in infos:
        choice = finder.find(info.code)
        rows.append(
            CabinetRow(
                info.panel,
                choice.room,
                info.code,
                info.object or (PATCH_OBJECT if "_PATCH" in info.code.upper() else ""),
                info.line,
                _sas_name(info, project, rules),
                choice.source,
                choice.check,
            )
        )
    return sorted(rows, key=lambda row: _natural(row.code))


def _last(rows: Sequence[object], reserve: int = RESERVE_ROWS) -> int:
    """Последняя строка таблицы (с резервом) — для формул сводок."""
    return FIRST_ROW + len(rows) + reserve - 1


class _Lookup:
    """Значения формул-подстановок из «Шкафов» по коду: то же, что посчитает Excel."""

    def __init__(self, cabinets: Sequence[CabinetRow]) -> None:
        self._rows = {code_key(row.code): row for row in cabinets}

    def get(self, code: str) -> CabinetRow | None:
        """Строка шкафа по коду (без учёта регистра, как MATCH)."""
        return self._rows.get(code_key(code))

    def line(self, code: str, key: str) -> Formula:
        """Формула «Линия» и её значение."""
        row = self.get(code)
        return Formula(lookup(key, "F"), row.line if row else "")

    def panel(self, code: str, key: str) -> Formula:
        """Формула «Панель» и её значение."""
        row = self.get(code)
        return Formula(lookup(key, "B"), row.panel if row else "")

    def object(self, code: str, key: str) -> Formula:
        """Формула «Объект» (или наименование в SAS) и её значение."""
        row = self.get(code)
        return Formula(lookup_object(key), (row.object or row.sas_name) if row else "")


def _rowed(cells: Sequence[FormCell], row: int) -> list[FormCell]:
    """Ячейки строки с номером строки в шаблонах формул."""
    return [Formula(c.expr.format(r=row), c.value) if isinstance(c, Formula) else c for c in cells]


def _numbered(rows: Sequence[Sequence[FormCell]]) -> list[list[FormCell]]:
    """Строки с подставленным номером строки Excel в формулах."""
    return [_rowed(cells, FIRST_ROW + index) for index, cells in enumerate(rows)]


def _notes(substation: str) -> PlainSheet:
    """Пояснения: название ПС (его читает нарезка) и легенда цветов."""
    cells = [
        PlainCell(0, 0, TITLE, bold=True, size=14),
        PlainCell(1, 0, f"ПС {substation}", bold=True, size=12),
        PlainCell(3, 0, "Цвет столбца", bold=True),
        PlainCell(4, 0, "Серый", fill=Fill.AUTO),
        PlainCell(4, 1, "Данные из PDF-проекта SAS — база для сверки на объекте"),
        PlainCell(5, 0, "Жёлтый", fill=Fill.MANUAL),
        PlainCell(5, 1, "Заполняет инженер на подстанции по факту"),
        PlainCell(6, 0, "Зелёный", fill=Fill.FORMULA),
        PlainCell(6, 1, "Формула (подстановка из «Шкафов», проверка EN-100, лимиты) — руками не править"),
        PlainCell(7, 0, "Красная строка", fill=Fill.QUESTION),
        PlainCell(7, 1, "Вопрос: найдите датчик на объекте и выберите «есть» или «нет» в «Проверить»"),
        PlainCell(9, 0, "Листы", bold=True),
        PlainCell(10, 0, CABINETS),
        PlainCell(
            10, 1, "Главный справочник: линия, панель и объект остальных листов берутся отсюда по коду"
        ),
        PlainCell(11, 0, EN100),
        PlainCell(11, 1, "Терминалы колец PROFIBUS: MLFB и HW version с прибора → совместимость с EN-100"),
        PlainCell(12, 0, DIGSI),
        PlainCell(12, 1, "Приборы шин DIGSI в порядке подключения; лимит 30 на сегмент, 230 на сеть"),
        PlainCell(13, 0, IEC103),
        PlainCell(
            13,
            1,
            "Сеть МЭК 60870-5-103 и лимит 25 абонентов на сегмент. Сегмент датчиков 7KG6000 — их кольцо "
            "с листа «SIMIAS T», остальным приборам номер сегмента ставит инженер",
        ),
        PlainCell(14, 0, LOG),
        PlainCell(14, 1, "Что программа не смогла разобрать однозначно: проверьте эти места в PDF"),
        PlainCell(16, 0, "Под каждой таблицей — 10 пустых строк для новых шкафов и приборов."),
    ]
    return PlainSheet(NOTES, cells, (22, 100))


def _rooms(rooms: Sequence[Room]) -> FormSheet:
    """Помещения этой ПС — источник списка «Помещение»."""
    columns = (
        FormColumn("№", 6, A),
        FormColumn("Помещение", 16, A),
        FormColumn("Расшифровка", 50, A),
        FormColumn("Табличка (факт)", 20, M),
        FormColumn("Код ОУ", 14, A, text=True),
    )
    rows = [[i, room.name, room.description, None, room.code] for i, room in enumerate(rooms, start=1)]
    return FormSheet(ROOMS, columns, rows)


def _cabinets(cabinets: Sequence[CabinetRow], rules: SurveyRules, rooms: Sequence[Room]) -> FormSheet:
    """Главный справочник шкафов; последний столбец — откуда взято помещение (нарезке он не нужен)."""
    rooms_last = _last(rooms)
    columns = list(CABINET_COLUMNS)
    columns[2] = FormColumn(
        "Помещение", 14, A, choices=f"='{ROOMS}'!$B${FIRST_ROW}:$B${rooms_last}", alert=(rules.unknown_room,)
    )
    rows = [
        [
            i,
            c.panel,
            c.room,
            c.code,
            c.object,
            c.line,
            None,
            c.sas_name,
            None,
            Formula(CABINET_COLUMNS[9].formula or "", c.full_name),
            Formula(CABINET_COLUMNS[10].formula or "", c.short_name),
            Formula(CABINET_COLUMNS[11].formula or "", c.code),
            None,
            None,
            None,
            c.room_source,
        ]
        for i, c in enumerate(cabinets, start=1)
    ]
    columns.append(FormColumn("Откуда помещение", 30, A))
    return FormSheet(CABINETS, columns, _numbered(rows))


EN100_COLUMNS = (
    FormColumn("№", 6, A),
    FormColumn("Линия", 16, F, lookup("C", "F")),
    FormColumn("Присоединение", 15, A, text=True),
    FormColumn("Панель", 8, F, lookup("C", "B")),
    FormColumn("Объект", 18, F, lookup_object("C")),
    FormColumn("Номер устройства", 11, A),
    FormColumn("Серия (PDF)", 10, A),
    FormColumn("MLFB (с экрана!)", 22, M),
    FormColumn("Заводской номер (с экрана!)", 16, M, text=True),
    FormColumn("FIRMWARE", 11, M),
    FormColumn("HW version (с этикетки!)", 10, M),
    FormColumn("Порт FMS", 8, M),
    FormColumn("Кольцо", 8, A),
    FormColumn("Порядок в кольце", 9, A),
    FormColumn("Ключ_4", 11, F, '=IF(OR($H{r}="",$K{r}=""),"",LEFT($H{r},4)&"__"&TRIM($K{r}))', hidden=True),
    FormColumn("Ключ_5", 11, F, '=IF(OR($H{r}="",$K{r}=""),"",LEFT($H{r},5)&"__"&TRIM($K{r}))', hidden=True),
    FormColumn("Ключ_6", 11, F, '=IF(OR($H{r}="",$K{r}=""),"",LEFT($H{r},6)&"_"&TRIM($K{r}))', hidden=True),
    FormColumn(
        "EN100-Modul",
        11,
        F,
        '=IF(OR($H{r}="",$K{r}=""),"",'
        f"IFERROR(VLOOKUP($Q{{r}},{_DIR}!$A:$B,2,FALSE),"
        f'IFERROR(VLOOKUP(LEFT($H{{r}},6)&"_ANY",{_DIR}!$A:$B,2,FALSE),'
        f"IFERROR(VLOOKUP($P{{r}},{_DIR}!$A:$B,2,FALSE),"
        f'IFERROR(VLOOKUP($O{{r}},{_DIR}!$A:$B,2,FALSE),"проверить")))))',
        alert=("нет", "проверить", "уточнить"),
    ),
    FormColumn("Закуп", 11, M, choices=PURCHASE),
    FormColumn("Примечания", 24, M),
)


def _en100(project: Project, look: _Lookup, rules: SurveyRules) -> FormSheet:
    """Терминалы колец PROFIBUS: кандидаты на модуль EN-100."""
    rows: list[list[FormCell]] = []
    for i, t in enumerate(project.rings, start=1):
        rows.append(
            [
                i,
                look.line(t.cabinet, "C"),
                t.cabinet,
                look.panel(t.cabinet, "C"),
                look.object(t.cabinet, "C"),
                t.device,
                t.series,
                None,
                None,
                None,
                None,
                None,
                t.network,
                t.order,
            ]
        )
    last = _last(rows)
    rings = sorted({t.network for t in project.rings}) or [1]
    summary = Summary(
        ("№ кольца", "Сеть", "Абонентов", "Лимит"),
        [
            [
                n,
                "Кольцо EN-100",
                Formula(
                    f"=COUNTIF($M${FIRST_ROW}:$M${last},{n})", sum(t.network == n for t in project.rings)
                ),
                rules.limits.en100_ring,
            ]
            for n in rings
        ],
        limit_check=(2, 3),
    )
    return FormSheet(EN100, EN100_COLUMNS, _numbered(rows), summaries=[summary])


DIGSI_COLUMNS = (
    FormColumn("№", 6, A),
    FormColumn("Присоединение", 15, A, text=True),
    FormColumn("Линия", 16, F, lookup("B", "F")),
    FormColumn("Панель", 8, F, lookup("B", "B")),
    FormColumn("Объект", 18, F, lookup_object("B")),
    FormColumn("Номер устройства", 11, A),
    FormColumn("Серия (PDF)", 10, A),
    FormColumn("Прибор сегмента", 18, M, text=True),
    FormColumn("СЕГМЕНТ", 9, A),
    FormColumn("Порядок в сегменте", 10, A),
    FormColumn("Статус", 14, A, choices=STATUSES),
    FormColumn("Примечание", 24, M),
)


def _digsi(project: Project, look: _Lookup, rules: SurveyRules) -> FormSheet:
    """Приборы шин DIGSI в собственном порядке шины (он может отличаться от кольца PROFIBUS)."""
    rows: list[list[FormCell]] = []
    for i, t in enumerate(project.digsi, start=1):
        rows.append(
            [
                i,
                t.cabinet,
                look.line(t.cabinet, "B"),
                look.panel(t.cabinet, "B"),
                look.object(t.cabinet, "B"),
                t.device,
                t.series,
                None,
                t.network,
                t.order,
                DEFAULT_STATUS,
            ]
        )
    last = _last(rows)
    segments = sorted({t.network for t in project.digsi}) or [1]
    rng = f"$I${FIRST_ROW}:$I${last}"
    summary = Summary(
        ("№ сегмента", "Сеть", "Абонентов", "Лимит"),
        [
            *(
                [
                    n,
                    "Сегмент DIGSI",
                    Formula(f"=COUNTIF({rng},{n})", sum(t.network == n for t in project.digsi)),
                    rules.limits.digsi_segment,
                ]
                for n in segments
            ),
            [None, "Всего в сети", Formula(f"=COUNT({rng})", len(project.digsi)), rules.limits.digsi_total],
        ],
        limit_check=(2, 3),
    )
    return FormSheet(DIGSI, DIGSI_COLUMNS, _numbered(rows), summaries=[summary])


IEC103_COLUMNS = (
    FormColumn("№", 6, A),
    FormColumn("Присоединение", 15, A, text=True),
    FormColumn("Линия", 16, F, lookup("B", "F")),
    FormColumn("Панель", 8, F, lookup("B", "B")),
    FormColumn("Объект", 20, F, lookup_object("B")),
    FormColumn("Номер устройства", 11, A),
    FormColumn("Тип прибора", 16, A),
    FormColumn("Тип сети", 9, A, choices=("103F", "103C", "103T")),
    FormColumn("Прибор сегмента", 18, M, text=True),
    FormColumn("СЕГМЕНТ", 9, M),
    FormColumn("Число абонентов", 10, A),
    FormColumn("Закуп 103F", 11, M, choices=PURCHASE),
    FormColumn("Примечание", 24, M),
)
IEC103_SEGMENTS = 5  # строк в сводке; колец датчиков больше — строк столько же, сколько колец


def _sensor_segment(sensor: Simeas, project: Project) -> FormCell:
    """Сегмент датчика — его кольцо с листа «SIMIAS T» (меняется вместе с ним); кольца нет — пусто.

    Датчик ищется по расположению и номеру устройства; у двух с одинаковым номером — просто номер кольца.
    """
    same = [s for s in project.simeas if (s.location, s.device) == (sensor.location, sensor.device)]
    if len(same) > 1:
        return sensor.ring
    last = _last([*project.simeas, *project.bom_only])
    place, device, ring = (
        f"'{SIMEAS}'!${column}${FIRST_ROW}:${column}${last}"
        for column in ("C", "I", column_letter(len(SIMEAS_COLUMNS)))
    )
    found = f"SUMPRODUCT(({place}=$B{{r}})*({device}=$F{{r}}),{ring})"
    return Formula(f'=IF({found}=0,"",{found})', "" if sensor.ring is None else sensor.ring)


def _iec103(project: Project, look: _Lookup, rules: SurveyRules) -> FormSheet:
    """Сеть МЭК-103: сначала оптика (ДЗШ, REG-DA), затем датчики 7KG6000, затем контроллеры.

    Сегмент датчиков подставлен по кольцу, остальным приборам его ставит инженер.
    """
    # код, устройство, тип прибора, вид для правил, сегмент
    entries: list[tuple[str, str, str, str, FormCell]] = []
    optical = [
        d for d in project.iec103 if rules.iec103.get(d.kind, None) and rules.iec103[d.kind].network == "103F"
    ]
    other = [d for d in project.iec103 if d not in optical]
    entries += [(d.cabinet, d.device, d.model, d.kind, None) for d in optical]
    entries += [
        (s.location, s.device, s.model, "7KG6000", _sensor_segment(s, project)) for s in project.simeas
    ]
    entries += [(d.cabinet, d.device, d.model, d.kind, None) for d in other]
    rows: list[list[FormCell]] = []
    for i, (code, device, model, kind, segment) in enumerate(entries, start=1):
        spec = rules.iec103.get(kind)
        rows.append(
            [
                i,
                code,
                look.line(code, "B"),
                look.panel(code, "B"),
                look.object(code, "B"),
                device,
                model,
                spec.network if spec else None,
                None,
                segment,
                spec.subscribers if spec else None,
            ]
        )
    filled: Counter[object] = Counter()  # абоненты сегментов, уже известных по кольцам датчиков
    for r in rows:
        if isinstance(r[9], Formula | int) and isinstance(r[10], int):
            filled[r[9].value if isinstance(r[9], Formula) else r[9]] += r[10]
    last = _last(rows)
    segments, counts = f"$J${FIRST_ROW}:$J${last}", f"$K${FIRST_ROW}:$K${last}"
    used = [n for n in filled if isinstance(n, int)]
    summary = Summary(
        ("№ сегмента", "Сеть", "Абонентов", "Лимит"),
        [
            *(
                [
                    n,
                    "Сегмент МЭК-103",
                    Formula(f"=SUMIF({segments},{n},{counts})", filled[n]),
                    rules.limits.iec103_segment,
                ]
                for n in range(1, max(IEC103_SEGMENTS, *used, 0) + 1)
            ),
            [
                None,
                "Всего",
                Formula(f"=SUM({counts})", sum(r[10] for r in rows if isinstance(r[10], int))),
                None,
            ],
        ],
        limit_check=(2, 3),
    )
    return FormSheet(IEC103, IEC103_COLUMNS, _numbered(rows), summaries=[summary])


SIMEAS_COLUMNS = (
    FormColumn("№", 6, A),
    FormColumn("Этикетка (факт)", 26, M),
    FormColumn("Расположение", 15, A, text=True),
    FormColumn("Объект", 20, F, lookup_object("C")),
    FormColumn("Номер устр. факт", 10, M),
    FormColumn("Номер устр. PAS", 10, M),
    FormColumn("Присоединение", 15, A, text=True),
    FormColumn("Линия", 16, F, lookup("G", "F")),
    FormColumn("Номер устр. SAS", 10, A),
    FormColumn("Тип оборудования", 16, A),
    FormColumn("Протокол", 16, A),
    FormColumn("Порт", 9, A),
    FormColumn("Шина SAS (лист)", 16, A, text=True),
)


# Кольца датчиков и пометка «Проверить»: в книгах, построенных раньше, их нет — нарезка их не требует
SENSOR_RINGS = (FormColumn("Кольцо", 8, A), FormColumn("Порядок в кольце", 9, A))
SENSOR_CHECK = FormColumn(
    "Проверить",
    56,
    M,
    choices=("есть", "нет"),
    alert=(CHECK_BOM_ONLY, CHECK_SCHEME_ONLY),
    alert_row=True,
)


def sensor_summary(numbers: Sequence[int], column: str, last: int, limit: int) -> Summary:
    """Сводка датчиков по кольцам: номера колец — в столбце column до строки last, лимит — сегмент МЭК-103."""
    count = f"=COUNTIF(${column}${FIRST_ROW}:${column}${last},{{n}})"
    return Summary(
        ("№ кольца", "Сеть", "Датчиков", "Лимит"),
        [
            [n, "Кольцо 7KG6000", Formula(count.format(n=n), numbers.count(n)), limit]
            for n in sorted(set(numbers))
        ],
        limit_check=(2, 3),
    )


def ring_breaks(rings: Sequence[object]) -> frozenset[int]:
    """Строки, с которых начинается другое кольцо: над ними — толстая линия."""
    return frozenset(i for i in range(1, len(rings)) if rings[i] != rings[i - 1])


def _simeas(project: Project, look: _Lookup, rules: SurveyRules) -> FormSheet:
    """Датчики 7KG6000 по кольцам проекта: где стоят и что измеряют; в конце — те, что есть только в ведомости
    оборудования (кольца у них нет)."""

    def row(i: int, s: Simeas) -> list[FormCell]:
        feeder = look.get(s.feeder)
        line: FormCell = Formula(lookup("G", "F"), feeder.line if feeder else "")
        if s.feeder == s.location and s.line and not (feeder and feeder.line):
            line = s.line  # шкаф линии не найден: подпись датчика из PDF, а не линия шкафа учёта
        return [
            i,
            None,
            s.location,
            look.object(s.location, "C"),
            None,
            None,
            s.feeder,
            line,
            s.device,
            s.model,
            PROTOCOL_103,
            s.port,
            s.sheet,
            s.ring,
            s.order,
            s.check or None,
        ]

    placed = sorted(project.simeas, key=lambda s: (s.ring is None, s.ring or 0, s.order or 0))
    sensors = [*placed, *project.bom_only]
    rows = [row(i, s) for i, s in enumerate(sensors, start=1)]
    columns = (*SIMEAS_COLUMNS, *SENSOR_RINGS, SENSOR_CHECK)
    numbers = [s.ring for s in sensors if s.ring is not None]
    letter = column_letter(len(SIMEAS_COLUMNS))
    summary = sensor_summary(numbers, letter, _last(rows), rules.limits.iec103_segment)
    return FormSheet(
        SIMEAS,
        columns,
        _numbered(rows),
        summaries=[summary] if numbers else [],
        breaks=ring_breaks([s.ring for s in sensors]),
    )


REGDA_COLUMNS = (
    FormColumn("№", 6, A),
    FormColumn("Присоединение", 15, A, text=True),
    FormColumn("Объект", 18, F, lookup_object("B")),
    FormColumn("Номер устройства", 11, A),
    FormColumn("Заводской номер", 16, M, text=True),
    FormColumn("Art.-Nr.", 16, M, text=True),
    FormColumn("Заказной номер", 30, M),
    FormColumn("Software - Version", 12, M, text=True),
    FormColumn("Примечание", 24, M),
)


def _regda(project: Project, look: _Lookup) -> FormSheet:
    """Регуляторы REG-DA с листа МЭК-103 и пять пустых строк под новые."""
    devices = [d for d in project.iec103 if d.kind == "REG-DA"]
    rows = [[i, d.cabinet, look.object(d.cabinet, "B"), d.device] for i, d in enumerate(devices, start=1)]
    return FormSheet(REGDA, REGDA_COLUMNS, _numbered(rows), reserve=REGDA_RESERVE)


def _directory(rules: SurveyRules) -> FormSheet:
    """Справочник совместимости EN-100 — на нём работают формулы листа EN-100; пополняется в книге."""
    columns = (
        FormColumn("Ключ (Модель_HW)", 18, A),
        FormColumn("EN100-Modul", 12, A, choices=("да", "нет")),
        FormColumn("Комментарий", 40, A),
    )
    return FormSheet(DIRECTORY, columns, [[k.key, k.value, k.comment] for k in rules.en100])


def _statistics(project: Project, cabinets: Sequence[CabinetRow]) -> list[Event]:
    """Итоги разбора — в конец лога."""
    kinds = project.kinds
    rings = sorted({t.network for t in project.rings})
    buses = sorted({t.network for t in project.digsi})
    facts = [
        ("Листов PDF", str(sum(kinds.values()))),
        (
            "Листов колец PROFIBUS / шин DIGSI / МЭК-103 / 7KG6000",
            f"{kinds[Kind.RING]} / {kinds[Kind.DIGSI]} / {kinds[Kind.IEC103]} / {kinds[Kind.SIMEAS]}",
        ),
        ("Шкафов", str(len(cabinets))),
        *((f"Кольцо №{n}, терминалов", str(sum(t.network == n for t in project.rings))) for n in rings),
        *((f"Шина DIGSI №{n}, приборов", str(sum(t.network == n for t in project.digsi))) for n in buses),
        ("Датчиков 7KG6000", str(len(project.simeas))),
        *(
            (f"Кольцо датчиков №{n}, датчиков", str(sum(s.ring == n for s in project.simeas)))
            for n in sorted({s.ring for s in project.simeas if s.ring is not None})
        ),
        (
            "REG-DA / 7SS522 / контроллеров",
            " / ".join(
                str(sum(d.kind in kinds_ for d in project.iec103))
                for kinds_ in (("REG-DA",), ("7SS522",), ("A8000", "miniRTU"))
            ),
        ),
    ]
    return [Event("", "Статистика", value, name) for name, value in facts]


def _log(project: Project, cabinets: Sequence[CabinetRow], rules: SurveyRules) -> FormSheet:
    """Лог разбора: дубли, расхождения, шкафы без помещения, нераспознанное и статистика."""
    events = list(project.log)
    events += [
        Event("", "Нет помещения", c.code, f"Помещение не определено по коду: выберите его в «{CABINETS}».")
        for c in cabinets
        if c.room == rules.unknown_room
    ]
    events += _statistics(project, cabinets)
    columns = (
        FormColumn("Страница PDF", 26, A),
        FormColumn("Тип события", 24, A),
        FormColumn("Код / Текст", 26, A, text=True),
        FormColumn("Описание", 90, A),
    )
    return FormSheet(LOG, columns, [[e.page, e.kind, e.value, e.message] for e in events], reserve=0)


def build_book(project: Project, rules: SurveyRules, substation: str) -> list[FormSheet | PlainSheet]:
    """Все листы книги в порядке ТЗ: пояснения, помещения, шкафы, сети, справочник EN-100, лог."""
    cabinets = cabinet_rows(project, rules)
    used = {row.room for row in cabinets}
    rooms = [room for room in rules.rooms if room.always or room.name in used]
    look = _Lookup(cabinets)
    return [
        _notes(substation),
        _rooms(rooms),
        _cabinets(cabinets, rules, rooms),
        _en100(project, look, rules),
        _digsi(project, look, rules),
        _iec103(project, look, rules),
        _simeas(project, look, rules),
        _regda(project, look),
        _directory(rules),
        _log(project, cabinets, rules),
    ]


def output_name(substation: str) -> str:
    """Имя книги: «ПС Боран. Обследование.xlsx»."""
    return safe_name(f"ПС {substation}. Обследование.xlsx")
