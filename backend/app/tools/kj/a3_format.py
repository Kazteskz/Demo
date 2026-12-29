"""Инструмент «Оформление А3»: КЖ → листы А3 со штампом в Excel и PDF (логика — domain/tools/kj/a3_format)."""

import tempfile
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from datetime import date
from pathlib import Path

from app.core.errors import AppError
from app.core.filenames import FORBIDDEN
from app.core.issues import Issue, Severity
from app.core.print_grid import GridFormat, GridSheet
from app.domain.tools.kj.a3_format.journal import (
    DEFAULT_SHEET,
    DISMANTLED_TITLE,
    NEW_TITLE,
    Journal,
    JournalRow,
    parse,
    select_rows,
)
from app.domain.tools.kj.a3_format.pages import GRID, Person, Stamp, build
from app.infra.excel import write_grid
from app.infra.images import read_signature
from app.infra.pdf import text_width, write_grid_pdf
from app.tools.base import Params, Prepared, PreparedTool, ToolFile, ToolInfo, ToolInput, ToolParam
from app.tools.kj.input import open_kj

_SIGNATURES = Path(__file__).with_name("a3_signatures")
# Подписывающие из шаблона: ключ параметра (он же имя файла росписи) → (должность, фамилия)
_PEOPLE = {
    "developer": ("Разраб.", "Дюсембаев А.З."),
    "checker": ("Пров.", "Бекенов А.У."),
    "gip": ("ГИП", "Даутов С.С."),
    "approver": ("Утв.", "Махатов Б.К."),
}


def _person(key: str, name: str, uploaded: float | None) -> Person:
    """Строка подписи. uploaded — пропорции загруженной росписи (None — не загружена).

    Без загруженной ставится роспись из шаблона, но только если фамилия — её владельца.
    """
    role, owner = _PEOPLE[key]
    if uploaded is not None:
        return Person(role, name, key, uploaded)
    signed = name == owner and (_SIGNATURES / f"{key}.png").is_file()
    return Person(role, name, key if signed else None)


def make_stamp(params: Params, title: str, uploaded: Mapping[str, float] | None = None) -> Stamp:
    """Основная надпись из полей формы и названия документа; uploaded — пропорции загруженных росписей."""
    aspects = uploaded or {}
    people = {key: _person(key, str(params[key]), aspects.get(key)) for key in _PEOPLE}
    empty = Person("", "")
    return Stamp(
        code=str(params["code"]),
        project=str(params["project"]),
        system=str(params["system"]),
        title=title,
        stage=str(params["stage"]),
        organization=f"{params['organization']}\n{params['city']}, {int(params['year'])}г.",
        date=date.fromisoformat(str(params["date"])).strftime("%d.%m.%Y"),
        people=(people["developer"], people["checker"], people["gip"], empty, empty, people["approver"]),
    )


def _person_params(key: str) -> list[ToolParam]:
    """Два поля формы на подписывающего: фамилия и роспись."""
    role, name = _PEOPLE[key]
    return [
        ToolParam(key=key, title=role, type="text", default=name, required=False),
        ToolParam(
            key=f"{key}_signature",
            title=f"Роспись: {role}",
            type="image",
            default="",
            required=False,
            description="Без файла — из шаблона, если фамилия не изменена",
        ),
    ]


_MAX_STEM = 100  # знаков: имя файла на сервере — до 255 байт, русская буква — 2


def output_stem(code: str) -> str:
    """Имя файлов результата — шифр; недопустимые знаки — «-» («1/2-КЖ» → «1-2-КЖ»), длинный обрезан."""
    return FORBIDDEN.sub("-", unicodedata.normalize("NFC", code))[:_MAX_STEM].strip()


# Поля формы с данными штампа: общие для всех инструментов, которые выдают листы А3
STAMP_PARAMS = [
    ToolParam(
        key="code",
        title="Шифр",
        type="text",
        description="Например, 1102796/2025/1-10-СС.КЖ.2. Переносится в малые штампы. "
        "Так же называются файлы результата («/» в имени файла — «-»).",
    ),
    ToolParam(
        key="date",
        title="Дата",
        type="date",
        auto="today",
        description="Подставлена текущая, можно изменить",
    ),
    ToolParam(
        key="year",
        title="Год",
        auto="year",
        min=2000,
        max=2100,
        description="Подставлен текущий, можно изменить",
    ),
    ToolParam(key="stage", title="Стадия", type="text", default="РП"),
    ToolParam(
        key="project",
        title="Наименование объекта",
        type="text",
        multiline=True,
        description="Например, Модернизация Системы мониторинга и управления ПС 220кВ «Макинск»",
    ),
    ToolParam(
        key="system",
        title="Система",
        type="text",
        multiline=True,
        default="Система мониторинга и управления подстанцией SICAM PAS",
    ),
    *(param for key in _PEOPLE for param in _person_params(key)),
    ToolParam(key="organization", title="Организация", type="text", default='ТОО "Construction Base"'),
    ToolParam(key="city", title="Город", type="text", default="г. Караганда"),
]


def file_name_issues(params: Params) -> list[Issue]:
    """Предупреждение, если имя файлов не совпало с шифром буквально (замена знаков, обрезка)."""
    code = unicodedata.normalize("NFC", str(params["code"]))
    reasons = []
    if FORBIDDEN.search(code):
        reasons.append("знаки, недопустимые в имени файла, заменены на «-»")
    if len(code) > _MAX_STEM:
        reasons.append(f"оставлены первые {_MAX_STEM} знаков")
    if not reasons:
        return []
    message = f"Имя файлов отличается от шифра: {', '.join(reasons)}. В штампе шифр без изменений."
    value = output_stem(code)
    return [Issue(severity=Severity.WARNING, code="a3.file_name", message=message, value=value)]


def write_a3(
    grid: GridFormat,
    build_sheets: Callable[[Stamp], list[GridSheet]],
    title: str,
    params: Params,
    out_dir: Path,
) -> list[Path]:
    """Листы А3 со штампом из формы: «<шифр>.xlsx» и такой же PDF. title — название документа.

    Загруженные росписи — во временной папке, рядом с результатом их не остаётся.
    """
    stem = output_stem(str(params["code"]))
    # Не with_suffix: в шифре есть точки
    xlsx, pdf = out_dir / f"{stem}.xlsx", out_dir / f"{stem}.pdf"
    images = {key: _SIGNATURES / f"{key}.png" for key in _PEOPLE}
    aspects: dict[str, float] = {}
    with tempfile.TemporaryDirectory() as folder:
        for key in _PEOPLE:
            picture = str(params.get(f"{key}_signature", ""))
            if picture:
                content, aspects[key] = read_signature(picture)
                images[key] = Path(folder) / f"{key}.png"
                images[key].write_bytes(content)
        sheets = build_sheets(make_stamp(params, title, aspects))
        write_grid(xlsx, grid, sheets, images)
        write_grid_pdf(pdf, f"{params['code']}. {title}", grid, sheets, images)
    return [xlsx, pdf]


def write_sheets(rows: Sequence[JournalRow], title: str, params: Params, out_dir: Path) -> list[Path]:
    """Листы А3 с журналом rows и названием документа title: «<шифр>.xlsx» и такой же PDF."""
    return write_a3(GRID, lambda stamp: build(rows, stamp, text_width), title, params, out_dir)


class A3FormatTool(PreparedTool[Journal]):
    """КЖ (выбранный лист) + данные штампа → «<шифр>.xlsx» и такой же PDF."""

    info = ToolInfo(
        id="a3-format",
        title="Оформление А3",
        summary="Листы А3 с рамкой и штампом в Excel и PDF",
        icon="sheet",
        accent="teal",
        chain="Новый КЖ и схемы",
        description="Раскладывает КЖ по листам А3 с рамкой и штампом: на первом листе большой, дальше малые. "
        "В журнал попадают только вновь прокладываемые кабели (или только демонтируемые — по названию "
        "документа). Результат — Excel и PDF.",
        inputs=[
            ToolInput(
                key="kj",
                title="Кабельный журнал",
                description="Excel такого же вида, как результат «Создание КЖ и СКС схем». "
                "По листу подставляется название документа, его можно изменить.",
                sheet_select=True,
                default_sheet=DEFAULT_SHEET,
            )
        ],
        params=[
            ToolParam(
                key="title",
                title="Название документа",
                type="select",
                options=[DISMANTLED_TITLE, NEW_TITLE],
                description="Подставлено по листу КЖ, можно изменить",
            ),
            *STAMP_PARAMS,
        ],
    )

    def prepare(self, files: dict[str, ToolFile]) -> Prepared[Journal]:
        """Файл, шапка, длины и номера кабелей листа. Имя файла КЖ не проверяется."""
        kj, issues = open_kj(files["kj"].path, files["kj"].sheet, name_note=None)
        if kj is None:
            return Prepared(issues)
        journal, sheet_issues = parse(kj.rows, kj.sheet)
        return Prepared(issues + sheet_issues, journal, {"title": journal.title} if journal else {})

    def param_issues(self, params: Params) -> list[Issue]:
        """Предупреждение, если имя файлов не совпало с шифром."""
        return file_name_issues(params)

    def produce(self, data: Journal, files: dict[str, ToolFile], out_dir: Path, params: Params) -> list[Path]:
        """Excel и PDF с одинаковыми листами: только кабели, подходящие к названию документа (нет ни одного —
        AppError)."""
        title = str(params["title"])
        rows = select_rows(data.rows, title)
        if not rows:
            raise AppError(f"Для документа «{title}» в КЖ нет кабелей. Выберите другое название или лист.")
        return write_sheets(rows, title, params, out_dir)
