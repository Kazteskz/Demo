"""Нарезка заполненной «Книги обследования» на 6 файлов заказного вида и «Соответствие шкафов».

Столбцы книги ищутся по заголовкам, значения формул берутся готовыми (как их сохранил Excel). В файлах
EN-100 и COM формулы совместимости и сводки лимитов остаются живыми.
"""

import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.core.form_book import (
    FIRST_ROW,
    FormCell,
    FormColumn,
    FormSheet,
    Formula,
    PlainCell,
    PlainSheet,
    Summary,
    column_letter,
)
from app.core.issues import Issue, Severity
from app.domain.kj.table import Rows, normalize_header
from app.domain.kj.text import clean
from app.domain.tools.survey.survey_book import book
from app.domain.tools.survey.survey_book.rules import Limits
from app.domain.tools.survey.survey_book.text import code_key

type Record = dict[str, object]
_SUBSTATION_RE = re.compile(r"^ПС\s+(.+)$")


@dataclass(frozen=True)
class OutputFile:
    """Файл нарезки: имя и листы."""

    name: str
    sheets: Sequence[FormSheet | PlainSheet]


@dataclass(frozen=True)
class SurveyBook:
    """Прочитанная книга: название ПС и записи листов {лист: [{заголовок: значение}]}."""

    substation: str
    tables: dict[str, list[Record]]


# Листы книги, которые нужны нарезке, и их обязательные столбцы
_REQUIRED: dict[str, Sequence[FormColumn]] = {
    book.CABINETS: book.CABINET_COLUMNS,
    book.EN100: book.EN100_COLUMNS,
    book.DIGSI: book.DIGSI_COLUMNS,
    book.IEC103: book.IEC103_COLUMNS,
    book.SIMEAS: book.SIMEAS_COLUMNS,
    book.REGDA: book.REGDA_COLUMNS,
}
# Столбцы, которых может не быть (книга построена до их появления)
_OPTIONAL: dict[str, tuple[str, ...]] = {
    book.SIMEAS: (*(c.title for c in book.SENSOR_RINGS), book.SENSOR_CHECK.title)
}
_KEY = "Присоединение"
# По чему узнать строку без кода: первое заполненное
_HINTS = ("Номер устройства", "Номер устр. SAS", "Объект", "Линия", "Наименование в SAS", "Примечание")
_ROOM_TITLES = ("№", "Помещение", "Расшифровка", "Табличка (факт)", "Код ОУ")
_DIRECTORY_TITLES = ("Ключ (Модель_HW)", "EN100-Modul", "Комментарий")


def _value(value: object) -> object:
    """Значение ячейки для записи: пусто — None, целое число из Excel — int, текст — без мусора по краям."""
    if value is None or value == "":
        return None
    if isinstance(value, float):
        return int(value) if value.is_integer() else value
    if isinstance(value, int | bool):
        return value
    text = clean(value)
    return text or None


def _is_summary(row: Sequence[object]) -> bool:
    """Шапка сводки под таблицей («№ кольца», «№ сегмента»): там данные заканчиваются."""
    return bool(row) and clean(row[0]).startswith("№ ") and clean(row[1] if len(row) > 1 else "") == "Сеть"


def _needs_code(record: Record) -> bool:
    """Строка заполнена, а кода шкафа нет. Датчик, которого на объекте нет или который ещё не проверен, не
    считается: о непроверенном предупреждает _unchecked_sensors."""
    filled = any(value is not None for title, value in record.items() if title != "№")
    return filled and not record[_KEY] and record.get(book.SENSOR_CHECK.title) in {None, "есть"}


def _hint(record: Record) -> str | None:
    """По чему узнать строку без кода: шкаф датчика и первое заполненное из _HINTS."""
    found = next((str(record[title]) for title in _HINTS if record.get(title)), "")
    return f"{record.get('Расположение') or ''}{found}" or None


def _records(rows: Rows, sheet: str, titles: Sequence[str]) -> tuple[list[Record] | None, list[Issue]]:
    """Строки таблицы листа как {заголовок: значение}; пустые строки (резерв) пропускаются."""
    header = {normalize_header(v): i for i, v in enumerate(rows[0])} if rows else {}
    missing = [t for t in titles if normalize_header(t) not in header]
    if missing:
        names = ", ".join(f"«{t}»" for t in missing)
        return None, [
            Issue(
                severity=Severity.ERROR,
                code="book.columns",
                sheet=sheet,
                message=f"На листе «{sheet}» нет столбцов {names}. Шапку книги менять нельзя: верните "
                "заголовки или постройте книгу заново.",
            )
        ]
    titles = [*titles, *(t for t in _OPTIONAL.get(sheet, ()) if normalize_header(t) in header)]
    records: list[Record] = []
    issues: list[Issue] = []
    for number, row in enumerate(rows[1:], start=FIRST_ROW):
        if _is_summary(row):
            break
        record = {
            t: _value(row[header[normalize_header(t)]] if header[normalize_header(t)] < len(row) else None)
            for t in titles
        }
        if any(v is not None for v in record.values()):
            records.append(record)
        if _KEY in record and _needs_code(record):
            issues.append(
                Issue(
                    severity=Severity.WARNING,
                    code="book.no_code",
                    sheet=sheet,
                    row=number,
                    column=_KEY,
                    message="Строка заполнена, но в ней нет кода шкафа: линия, объект и название не "
                    "подставятся, а в «Соответствие шкафов» она не попадёт. Впишите код.",
                    value=_hint(record),
                )
            )
    return records, issues


def read_book(sheets: Mapping[str, Rows]) -> tuple[SurveyBook | None, list[Issue]]:
    """Книга обследования: все нужные листы и столбцы на месте; название ПС — из «Пояснений»."""
    missing = [name for name in (*_REQUIRED, book.ROOMS, book.DIRECTORY) if name not in sheets]
    if missing:
        names = ", ".join(f"«{n}»" for n in missing)
        return None, [
            Issue(
                severity=Severity.ERROR,
                code="book.sheets",
                message=f"В книге нет листов {names}. Нужна «Книга обследования», построенная инструментом "
                "«Книга обследования» (листы не переименовывать).",
            )
        ]
    issues: list[Issue] = []
    tables: dict[str, list[Record]] = {}
    for name, columns in (*_REQUIRED.items(), (book.ROOMS, None), (book.DIRECTORY, None)):
        titles = (
            [c.title for c in columns]
            if columns
            else (_ROOM_TITLES if name == book.ROOMS else _DIRECTORY_TITLES)
        )
        records, sheet_issues = _records(sheets[name], name, titles)
        issues += sheet_issues
        if records is not None:
            tables[name] = records
    if any(i.severity is Severity.ERROR for i in issues):
        return None, issues
    notes = sheets.get(book.NOTES, [])
    title = clean(notes[1][0]) if len(notes) > 1 and notes[1] else ""
    match = _SUBSTATION_RE.match(title)
    substation = match.group(1).strip() if match else ""
    if not substation:
        issues.append(
            Issue(
                severity=Severity.WARNING,
                code="book.substation",
                sheet=book.NOTES,
                message=f"Не найдено название ПС в ячейке A2 листа «{book.NOTES}» (вида «ПС Боран»): файлы "
                "получат имена без названия ПС.",
            )
        )
    result = SurveyBook(substation, tables)
    return result, issues + _cross_check(result) + _repeated(result) + _unnamed(result) + _unchecked_sensors(
        result
    )


def _repeated(survey: SurveyBook) -> list[Issue]:
    """Шкафы, записанные в «Шкафы» несколько раз: формулы остальных листов берут первую строку."""
    codes = [str(r[_KEY]) for r in survey.tables[book.CABINETS] if r[_KEY]]
    counts = Counter(map(code_key, codes))
    return [
        Issue(
            severity=Severity.WARNING,
            code="book.repeated_cabinet",
            sheet=book.CABINETS,
            column=_KEY,
            message="Шкаф записан несколько раз: линия и объект для остальных листов берутся из первой "
            "строки. Оставьте одну.",
            value=code,
        )
        for code in {code_key(c): c for c in codes if counts[code_key(c)] > 1}.values()
    ]


def _unnamed(survey: SurveyBook) -> list[Issue]:
    """Шкафы, которым так и не вписали название."""
    return [
        Issue(
            severity=Severity.WARNING,
            code="book.no_name",
            sheet=book.CABINETS,
            column="Объект",
            message=f"У шкафа нет названия, в файлах будет «{book.NO_NAME}»: впишите его в столбец «Объект».",
            value=str(record["Присоединение"]),
        )
        for record in survey.tables[book.CABINETS]
        if book.NO_NAME in str(record["Полное наименование в PAS"] or "")
    ]


def _unchecked_sensors(survey: SurveyBook) -> list[Issue]:
    """Датчики, у которых пометка «проверить» так и осталась: на объекте не решили, есть они или нет."""
    return [
        Issue(
            severity=Severity.WARNING,
            code="book.sensor_check",
            sheet=book.SIMEAS,
            column=book.SENSOR_CHECK.title,
            message="Датчик не проверен на объекте: выберите «есть» или «нет» в столбце "
            f"«{book.SENSOR_CHECK.title}».",
            value=f"{record['Расположение'] or ''}{record['Номер устр. SAS'] or ''}",
        )
        for record in survey.tables[book.SIMEAS]
        if record.get(book.SENSOR_CHECK.title) in book.SENSOR_CHECK.alert
    ]


def _cross_check(survey: SurveyBook) -> list[Issue]:
    """Все присоединения листов сетей есть в «Шкафах»; иначе линия и объект в файлах будут пустыми."""
    known = {code_key(str(r["Присоединение"])) for r in survey.tables[book.CABINETS] if r["Присоединение"]}
    issues: list[Issue] = []
    for sheet, column in (
        (book.EN100, "Присоединение"),
        (book.DIGSI, "Присоединение"),
        (book.IEC103, "Присоединение"),
        (book.SIMEAS, "Расположение"),
        (book.SIMEAS, "Присоединение"),
        (book.REGDA, "Присоединение"),
    ):
        for record in survey.tables[sheet]:
            code = record[column]
            if code and code_key(str(code)) not in known:
                issues.append(
                    Issue(
                        severity=Severity.WARNING,
                        code="book.unknown_cabinet",
                        sheet=sheet,
                        column=column,
                        message=f"Шкафа нет на листе «{book.CABINETS}»: линия и объект не подставятся. "
                        f"Добавьте шкаф в «{book.CABINETS}» или исправьте код.",
                        value=str(code),
                    )
                )
    return issues


def _cell(value: object) -> FormCell:
    """Значение записи → ячейка листа."""
    if value is None or isinstance(value, str | int | float):
        return value
    return str(value)


def _sheet(
    name: str,
    columns: Sequence[FormColumn],
    records: Sequence[Record],
    keep_formulas: bool = False,
    summaries: Sequence[Summary] = (),
    breaks: frozenset[int] = frozenset(),
) -> FormSheet:
    """Лист файла нарезки: значения из книги; keep_formulas — формулы столбцов-проверок остаются живыми,
    формулы подстановок из «Шкафов» (их в файле нет) всегда заменяются значениями."""
    out_columns = [
        FormColumn(
            c.title,
            c.width,
            c.fill,
            c.formula if keep_formulas and c.formula and "'Шкафы'" not in c.formula else None,
            c.text,
            c.choices if isinstance(c.choices, Sequence) and not isinstance(c.choices, str) else None,
            c.alert,
            c.hidden,
            c.alert_text,
        )
        for c in columns
    ]
    rows: list[list[FormCell]] = []
    for index, record in enumerate(records):
        row: list[FormCell] = []
        for column, original in zip(out_columns, columns, strict=True):
            value = index + 1 if original.title == "№" else _cell(record.get(original.title))
            if column.formula:
                value = Formula(
                    column.formula.format(r=FIRST_ROW + index),
                    value if isinstance(value, str | float | int) else "",
                )
            row.append(value)
        rows.append(row)
    return FormSheet(name, out_columns, rows, reserve=0, summaries=summaries, breaks=breaks, colored=False)


def _notes(
    title: str, substation: str, columns: Sequence[tuple[str, str]], extra: Sequence[str] = ()
) -> PlainSheet:
    """«Пояснения» как в файлах заказчика: заголовок, ПС, назначение столбцов."""
    cells = [
        PlainCell(0, 0, title, bold=True, size=12),
        PlainCell(1, 0, f"ПС {substation}".strip(), bold=True),
    ]
    row = 3
    for line in extra:
        cells.append(PlainCell(row, 0, line))
        row += 1
    if extra:
        row += 1
    cells.append(PlainCell(row, 0, "Назначение столбцов:", bold=True))
    for name, description in columns:
        row += 1
        cells += [PlainCell(row, 0, name), PlainCell(row, 1, description, wrap=True)]
    return PlainSheet(book.NOTES, cells, (28, 100))


_CABINET_NOTES = (
    ("Порядковый номер", "номер строки"),
    ("Присоединение", "номер шкафа в системе проекта СМиУ SICAM SAS"),
    ("Линия", "номер или название линии"),
    ("Объект", "объект шкафа — линия, трансформатор и т. д."),
    ("Помещение", "помещение, где располагается шкаф"),
)


def _rooms_sheet(survey: SurveyBook) -> FormSheet:
    """Лист «Помещения» (как в книге)."""
    columns = [FormColumn(t, w, book.A) for t, w in zip(_ROOM_TITLES, (6, 16, 50, 20, 14), strict=True)]
    columns[4] = FormColumn("Код ОУ", 14, book.A, text=True)
    return _sheet(book.ROOMS, columns, survey.tables[book.ROOMS])


def _cabinets_file(survey: SurveyBook, name: str) -> OutputFile:
    """«ПС <Имя>. Помещения и шкафы»: панель, помещение, линия, объект, размер, расстояние."""
    a = book.A
    columns = (
        FormColumn("№", 6, a),
        FormColumn("Номер панели", 9, a),
        FormColumn("Помещение", 14, a),
        FormColumn("Присоединение", 16, a, text=True),
        FormColumn("Линия", 18, a),
        FormColumn("Объект", 22, a),
        FormColumn("Размер, мм Д×Ш×В", 16, a),
        FormColumn("Расстояние до =X00+W1, м", 14, a),
        FormColumn("Примечание", 24, a),
    )
    records = [
        {
            "Номер панели": r["Панель"],
            "Помещение": r["Помещение"],
            "Присоединение": r["Присоединение"],
            "Линия": r["Линия"],
            "Объект": r["Объект"] or r["Наименование в SAS"],
            "Размер, мм Д×Ш×В": r["Размер, мм Д×Ш×В"],
            "Расстояние до =X00+W1, м": r["Расстояние до =X00+W1, м"],
            "Примечание": r["Примечание"],
        }
        for r in survey.tables[book.CABINETS]
    ]
    notes = _notes("Таблица данных шкафов по проекту", survey.substation, _CABINET_NOTES)
    return OutputFile(name, [notes, _rooms_sheet(survey), _sheet(book.CABINETS, columns, records)])


def _names_file(survey: SurveyBook, name: str) -> OutputFile:
    """«ПС <Имя>. Наименование шкафов» — тот же формат читает «Создание КЖ и СКС схем»."""
    a = book.A
    columns = (
        FormColumn("№", 6, a),
        FormColumn("Порядковый номер", 9, a),
        FormColumn("Помещение", 14, a),
        FormColumn("Присоединение", 16, a, text=True),
        FormColumn("Линия", 18, a),
        FormColumn("Обозначение на фото", 22, a),
        FormColumn("Наименование панели в проекте SAS", 26, a),
        FormColumn("Тип панели", 12, a),
        FormColumn("Полное наименование в проекте PAS", 36, a),
        FormColumn("Краткое наименование в проекте PAS", 28, a),
        FormColumn("Примечание", 24, a),
    )
    records = [
        {
            "Порядковый номер": r["Панель"],
            "Помещение": r["Помещение"],
            "Присоединение": r["Присоединение"],
            "Линия": r["Линия"],
            "Обозначение на фото": r["Обозначение на фото"],
            "Наименование панели в проекте SAS": r["Наименование в SAS"],
            "Тип панели": r["Тип панели"],
            "Полное наименование в проекте PAS": r["Полное наименование в PAS"],
            "Краткое наименование в проекте PAS": r["Краткое наименование в PAS"],
            "Примечание": r["Примечание"],
        }
        for r in survey.tables[book.CABINETS]
    ]
    notes = _notes("Таблица наименования шкафов в проекте", survey.substation, _CABINET_NOTES)
    return OutputFile(name, [notes, _rooms_sheet(survey), _sheet(book.CABINETS, columns, records)])


def _limit_rows(
    label: str, numbers: Sequence[int], count: str, limit: int | None, counted: Mapping[int, int]
) -> list[list[FormCell]]:
    """Строки сводки: номер, подпись, формула подсчёта (count с «{n}»), лимит. counted — готовые значения: их
    видно в просмотре на сайте и в защищённом режиме Excel, где формулы не пересчитываются."""
    return [[n, label, Formula(count.format(n=n), counted.get(n, 0)), limit] for n in numbers]


def _count(records: Sequence[Record], column: str, weight: str | None = None) -> Counter[int]:
    """Сколько строк (или сумма столбца weight) приходится на каждый номер кольца или сегмента."""
    result: Counter[int] = Counter()
    for record in records:
        number, value = record.get(column), record.get(weight) if weight else 1
        if isinstance(number, int) and isinstance(value, int):
            result[number] += value
    return result


def _numbers(records: Sequence[Record], column: str) -> list[int]:
    """Номера колец или сегментов, встречающиеся в столбце (целые), по возрастанию; нет — [1]."""
    found = sorted({v for r in records if isinstance(v := r.get(column), int)})
    return found or [1]


def _com_file(survey: SurveyBook, name: str, limits: Limits) -> OutputFile:
    """«ПС <Имя>. COM»: EN-100 проектного вида, DIGSI и 103 со сводками лимитов."""
    a = book.A
    en_columns = (
        FormColumn("№", 6, a),
        FormColumn("Присоединение", 15, a, text=True),
        FormColumn("Линия", 16, a),
        FormColumn("Панель", 8, a),
        FormColumn("Объект", 18, a),
        FormColumn("Номер устройства", 11, a),
        FormColumn("EN100-Modul", 11, a),
        FormColumn("Кольцо", 8, a),
        FormColumn("Порядок в кольце", 9, a),
        FormColumn("Закуп", 11, a),
        FormColumn("Примечание", 24, a),
    )
    en = survey.tables[book.EN100]
    en_records = [r | {"Примечание": r["Примечания"]} for r in en]
    head = ("№", "Сеть", "Абонентов", "Лимит")
    last_en = FIRST_ROW + len(en_records) - 1
    en_summary = Summary(
        head,
        _limit_rows(
            "Кольцо EN-100",
            _numbers(en, "Кольцо"),
            f"=COUNTIF($H${FIRST_ROW}:$H${last_en},{{n}})",
            limits.en100_ring,
            _count(en, "Кольцо"),
        ),
        limit_check=(2, 3),
    )
    digsi = survey.tables[book.DIGSI]
    last_d = FIRST_ROW + len(digsi) - 1
    d_range = f"$I${FIRST_ROW}:$I${last_d}"
    digsi_summary = Summary(
        head,
        [
            *_limit_rows(
                "Сегмент DIGSI",
                _numbers(digsi, "СЕГМЕНТ"),
                f"=COUNTIF({d_range},{{n}})",
                limits.digsi_segment,
                _count(digsi, "СЕГМЕНТ"),
            ),
            [
                None,
                "Всего в сети",
                Formula(f"=COUNT({d_range})", _count(digsi, "СЕГМЕНТ").total()),
                limits.digsi_total,
            ],
        ],
        limit_check=(2, 3),
    )
    iec = survey.tables[book.IEC103]
    last_i = FIRST_ROW + len(iec) - 1
    seg, cnt = f"$J${FIRST_ROW}:$J${last_i}", f"$K${FIRST_ROW}:$K${last_i}"
    total = sum(v for r in iec if isinstance(v := r["Число абонентов"], int))
    iec_summary = Summary(
        head,
        [
            *_limit_rows(
                "Сегмент МЭК-103",
                range(1, max(book.IEC103_SEGMENTS, *_numbers(iec, "СЕГМЕНТ")) + 1),
                f"=SUMIF({seg},{{n}},{cnt})",
                limits.iec103_segment,
                _count(iec, "СЕГМЕНТ", "Число абонентов"),
            ),
            [None, "Всего", Formula(f"=SUM({cnt})", total), None],
        ],
        limit_check=(2, 3),
    )
    notes = _notes(
        "Таблица данных оборудования коммуникационных сетей EN-100, 103, DIGSI",
        survey.substation,
        (
            ("Присоединение", "номер шкафа в системе проекта СМиУ SICAM SAS"),
            ("Номер устройства", "номер устройства внутри шкафа и проекта СМиУ SICAM SAS"),
            ("EN100-Modul", "поддерживает ли прибор модуль EN-100 (МЭК 61850)"),
            ("103F / 103C / 103T", "МЭК 60870-5-103: по оптике / медью / датчики 7KG6000 медью"),
        ),
        (
            f"Сеть EN-100: не более {limits.en100_ring} абонентов на кольцо",
            f"МЭК 60870-5-103: не более {limits.iec103_segment} абонентов на сегмент (7SS522 — 9 абонентов)",
            f"DIGSI: не более {limits.digsi_segment} абонентов на сегмент, "
            f"не более {limits.digsi_total} на сеть",
        ),
    )
    return OutputFile(
        name,
        [
            notes,
            _sheet(book.EN100, en_columns, en_records, summaries=[en_summary]),
            _sheet(book.DIGSI, book.DIGSI_COLUMNS, digsi, summaries=[digsi_summary]),
            _sheet(book.IEC103, book.IEC103_COLUMNS, iec, summaries=[iec_summary]),
        ],
    )


def _en100_file(survey: SurveyBook, name: str) -> OutputFile:
    """«ПС <Имя> EN-100»: полный лист с MLFB, HW и живой проверкой совместимости по справочнику."""
    notes = _notes(
        "Таблица данных SIPROTEC для модулей EN-100",
        survey.substation,
        (
            ("MLFB", "полный код заказа с экрана прибора (этикетка могла не меняться при замене платы)"),
            ("Заводской номер", "заводской номер с экрана прибора"),
            ("HW version", "версия аппаратной конфигурации — только с этикетки"),
            ("EN100-Modul", f"по листу «{book.DIRECTORY}»: ключ 6, затем 5, затем 4 символа MLFB + HW"),
        ),
    )
    directory_columns = (
        FormColumn("Ключ (Модель_HW)", 18, book.A),
        FormColumn("EN100-Modul", 12, book.A),
        FormColumn("Комментарий", 40, book.A),
    )
    return OutputFile(
        name,
        [
            notes,
            _sheet(book.EN100, book.EN100_COLUMNS, survey.tables[book.EN100], keep_formulas=True),
            _sheet(book.DIRECTORY, directory_columns, survey.tables[book.DIRECTORY]),
        ],
    )


def _simeas_file(survey: SurveyBook, name: str, limits: Limits) -> OutputFile:
    """«ПС <Имя> SIMIAS T»: датчики 7KG6000 и титульный лист."""
    notes = _notes(
        "Таблица данных измерительных преобразователей SIMIAS T по проекту",
        survey.substation,
        (
            ("Этикетка", "надпись на этикетке прибора или на приборе"),
            ("Расположение", "шкаф или панель, где расположен прибор"),
            ("Присоединение", "шкаф, параметр которого измеряет прибор (в системе проекта СМиУ SICAM SAS)"),
            ("Номер устр. SAS", "номер устройства по проекту СМиУ SICAM SAS"),
            ("Шина SAS (лист)", "лист проекта SAS со схемой шины"),
            ("Кольцо", "номер кольца датчиков по проекту SAS: датчики, соединённые одной линией RS485"),
            ("Порядок в кольце", "место датчика в кольце от его начала"),
        ),
    )
    title = PlainSheet(
        "Титлист",
        [
            PlainCell(17, 1, f'ПС "{survey.substation}"', last_col=7, bold=True, size=20),
            PlainCell(20, 1, "SIMIAS-T", last_col=7, bold=True, size=20),
        ],
        (4, 12, 12, 12, 12, 12, 12, 12),
    )
    records = survey.tables[book.SIMEAS]
    columns = list(book.SIMEAS_COLUMNS)
    ring = book.SENSOR_RINGS[0].title
    numbers = [n for r in records if isinstance(n := r.get(ring), int)]
    summaries: list[Summary] = []
    breaks: frozenset[int] = frozenset()
    if numbers:
        letter = column_letter(len(columns))
        columns += book.SENSOR_RINGS
        last = FIRST_ROW + len(records) - 1
        summaries = [book.sensor_summary(numbers, letter, last, limits.iec103_segment)]
        breaks = book.ring_breaks([r.get(ring) for r in records])
    if any(record.get(book.SENSOR_CHECK.title) for record in records):
        columns.append(book.SENSOR_CHECK)  # иначе сомнительный датчик не отличить от остальных
    return OutputFile(
        name, [notes, _sheet(book.SIMEAS, columns, records, summaries=summaries, breaks=breaks), title]
    )


def _regda_file(survey: SurveyBook, name: str) -> OutputFile:
    """«ПС <Имя> REG-DA»: паспортные данные регуляторов на листе «Оборудование»."""
    notes = _notes(
        "Таблица данных обследования оборудования REG-DA",
        survey.substation,
        (
            ("Присоединение", "номер шкафа в системе проекта СМиУ SICAM SAS"),
            ("Номер устройства", "номер устройства внутри шкафа и проекта СМиУ SICAM SAS"),
            ("Заводской номер", "заводской номер устройства, с этикетки"),
            ("Art.-Nr.", "артикул"),
            ("Заказной номер", "полный код заказа, с этикетки"),
            ("Software - Version", "версия программного обеспечения"),
        ),
    )
    return OutputFile(name, [notes, _sheet("Оборудование", book.REGDA_COLUMNS, survey.tables[book.REGDA])])


def _mapping_file(survey: SurveyBook, name: str) -> OutputFile:
    """«Соответствие шкафов»: код SAS → код PAS → полное и краткое имя (для EPLAN 2.4 и «Плана системы»)."""
    a = book.A
    columns = (
        FormColumn("Код в SAS", 16, a, text=True),
        FormColumn("Код в PAS", 16, a, text=True),
        FormColumn("Помещение", 14, a),
        FormColumn("Полное наименование в PAS", 40, a),
        FormColumn("Краткое наименование в PAS", 30, a),
    )
    records = [
        {
            "Код в SAS": r["Присоединение"],
            "Код в PAS": r["Обозначение в PAS"] or r["Присоединение"],
            "Помещение": r["Помещение"],
            "Полное наименование в PAS": r["Полное наименование в PAS"],
            "Краткое наименование в PAS": r["Краткое наименование в PAS"],
        }
        for r in survey.tables[book.CABINETS]
        if r["Присоединение"]
    ]
    return OutputFile(name, [_sheet("Соответствие_шкафов", columns, records)])


def split_book(survey: SurveyBook, limits: Limits) -> list[OutputFile]:
    """Все файлы нарезки в порядке ТЗ."""
    ps = f"ПС {survey.substation}" if survey.substation else "ПС"
    return [
        _cabinets_file(survey, f"{ps}. Помещения и шкафы.xlsx"),
        _names_file(survey, f"{ps}. Наименование шкафов.xlsx"),
        _com_file(survey, f"{ps}. COM.xlsx", limits),
        _en100_file(survey, f"{ps} EN-100.xlsx"),
        _simeas_file(survey, f"{ps} SIMIAS T.xlsx", limits),
        _regda_file(survey, f"{ps} REG-DA.xlsx"),
        _mapping_file(survey, f"{ps}. Соответствие шкафов.xlsx"),
    ]


def form_values(sheets: Sequence[FormSheet | PlainSheet]) -> dict[str, list[list[object]]]:
    """Листы книги так, как их прочитает read_book после сохранения в Excel: шапка и значения, у формул —
    посчитанные значения. Нужен, чтобы нарезать книгу сразу после построения, без выезда."""
    result: dict[str, list[list[object]]] = {}
    for sheet in sheets:
        if isinstance(sheet, PlainSheet):
            height = max((c.row for c in sheet.cells), default=-1) + 1
            width = max((c.col for c in sheet.cells), default=-1) + 1
            grid: list[list[object]] = [[""] * width for _ in range(height)]
            for cell in sheet.cells:
                grid[cell.row][cell.col] = cell.text
            result[sheet.name] = grid
            continue
        header: list[object] = [c.title for c in sheet.columns]
        data: list[list[object]] = [
            [v.value if isinstance(v, Formula) else v for v in row] for row in sheet.rows
        ]
        result[sheet.name] = [header, *data]
    return result


def en100_csv(survey: SurveyBook) -> tuple[str, list[list[object]]]:
    """«ПС <Имя> EN-100.csv»: видимые столбцы полного листа EN-100 со значениями (без служебных ключей)."""
    ps = f"ПС {survey.substation}" if survey.substation else "ПС"
    sheet = _sheet(book.EN100, book.EN100_COLUMNS, survey.tables[book.EN100], keep_formulas=True)
    visible = [i for i, column in enumerate(sheet.columns) if not column.hidden]
    header: list[object] = [sheet.columns[i].title for i in visible]
    data: list[list[object]] = [
        [(v.value if isinstance(v, Formula) else v) for i, v in enumerate(row) if i in visible]
        for row in sheet.rows
    ]
    return f"{ps} EN-100.csv", [header, *data]
