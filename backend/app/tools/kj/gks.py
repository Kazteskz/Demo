"""Инструмент «ГКС»: связка логики domain/tools/kj/gks с чтением КЖ (PDF или Excel) и записью DXF и Excel."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from app.core.errors import AppError
from app.core.filenames import safe_name
from app.core.issues import Issue, Severity, has_errors
from app.domain.tools.kj.gks import drawing, logic, spec
from app.domain.tools.kj.gks.pdf import read_pdf
from app.domain.tools.kj.sks_scheme.journal import without_wop
from app.infra.dxf import DxfLayer, DxfLine, DxfText, write_dxf
from app.infra.excel import read_workbook, write_table
from app.tools.base import (
    Outputs,
    ParamOption,
    Params,
    Prepared,
    PreparedTool,
    ToolFile,
    ToolInfo,
    ToolInput,
    ToolParam,
)
from app.tools.kj.input import open_kj, open_kj_pdf

SUFFIX = "ГКС"
EDITED_MARK = f" {SUFFIX} (правка)"  # «<источник> ГКС (правка).xlsx»: источник — до этой отметки
MAX_SOURCE = 80  # знаков источника в имени: длиннее Windows может не открыть


@dataclass(frozen=True)
class _Data:
    """Кабели журнала и источник для имени результата: лист Excel или имя PDF."""

    source: str
    cables: list[logic.SpecCable]
    sheet: str | None = None


def _read_pdf(path: Path) -> tuple[_Data | None, list[Issue]]:
    """Кабели из PDF."""
    pages, issues = open_kj_pdf(path)
    if pages is None:
        return None, issues
    cables, issues = read_pdf(pages)
    if cables is None or has_errors(issues):
        return None, issues
    return _Data(path.stem, cables), issues + logic.check_cables(cables)


def _read_xlsx(file: ToolFile) -> tuple[_Data | None, list[Issue]]:
    """Кабели с выбранного листа Excel. Имя файла не проверяется: результат назван по листу."""
    kj, issues = open_kj(file.path, file.sheet, name_note=None)
    if kj is None:
        return None, issues
    layout, sheet_issues = logic.validate(kj.rows, kj.sheet)
    issues += sheet_issues
    if layout is None or has_errors(issues):
        return None, issues
    cables = logic.read_cables(kj.rows, layout)
    return _Data(kj.sheet, cables, kj.sheet), issues + logic.check_cables(cables, kj.sheet)


def source_name(name: str) -> str:
    """Источник для имён результата (лист или файл), без недопустимых знаков и не слишком длинный."""
    return Path(safe_name(f"{name[:MAX_SOURCE].strip()}.x")).stem


def _flag(key: str, title: str, default: bool, description: str = "") -> ToolParam:
    """Галочка формы."""
    return ToolParam(key=key, title=title, type="flag", default=float(default), description=description)


def _dxf_entity(item: drawing.Line | drawing.Text) -> DxfLine | DxfText:
    """Элемент таблицы → примитив DXF."""
    if isinstance(item, drawing.Line):
        return DxfLine(item.start, item.end, drawing.LAYER, item.lineweight)
    attach = "middle_center" if item.centered else "middle_left"
    return DxfText(item.x, item.y, item.text, item.height, drawing.LAYER, attach)


def _write_drawings(rows: Sequence[spec.SpecRow], source: str, out_dir: Path, params: Params) -> Outputs:
    """Чертёж на каждый лист А3 («… ГКС.dxf» или «… ГКС_лист_1.dxf», …) и справка о числе строк."""
    pages = spec.paginate(rows)
    paths: list[Path] = []
    for number, page in enumerate(pages, start=1):
        sheet = f"_лист_{number}" if len(pages) > 1 else ""
        path = out_dir / safe_name(f"{source} {SUFFIX}{sheet}.dxf")
        items = drawing.draw(page, title=bool(params["title"]), a3_place=bool(params["a3_place"]))
        layer = DxfLayer(drawing.LAYER, drawing.COLOR, drawing.THIN)
        write_dxf(path, [layer], [_dxf_entity(item) for item in items])
        paths.append(path)
    counts = [len(page) + 1 for page in pages]
    if len(pages) == 1:
        note = f"Строк на листе А3: {counts[0]} из {spec.MAX_ROWS}."
    else:
        listed = ", ".join(f"лист {n} — {count}" for n, count in enumerate(counts, start=1))
        note = (
            f"Таблица не помещается на один лист А3 (не больше {spec.MAX_ROWS} строк с шапкой), поэтому "
            f"чертежей несколько. Строк: {listed}."
        )
    return Outputs(paths, notes=[note])


class GksTool(PreparedTool[_Data]):
    """КЖ (PDF или лист Excel) → «<файл или лист> ГКС.xlsx» и «… ГКС.dxf» (таблица 1:1 для EPLAN)."""

    info = ToolInfo(
        id="gks",
        title="ГКС",
        summary="Кабели по типам с общей длиной и количеством",
        icon="list",
        description="Групповая кабельная спецификация по КЖ: кабели по типам с общей длиной, оптика — "
        "поштучно по длинам. Результат — таблица в DXF (1:1, без рамки и штампа) для вставки на лист А3 "
        "в EPLAN или AutoCAD и она же в Excel. Таблицу можно поправить и пересобрать чертёж.",
        inputs=[
            ToolInput(
                key="kj",
                title="Кабельный журнал",
                description="PDF из EPLAN (не скан): кабельный журнал или весь том — или Excel. "
                "У Excel выберите лист с кабелями.",
                accept=[".pdf", ".xlsx"],
                sheet_select=True,
                default_sheet=logic.DEFAULT_SHEET,
            )
        ],
        params=[
            ToolParam(
                key="notes",
                title="Кабели по примечанию",
                type="multi",
                description="В спецификацию войдут кабели с отмеченными примечаниями.",
            ),
            _flag(
                "double_1g", "Одноволоконный кабель (1Г) — вдвое", True, "На линию связи нужно два волокна."
            ),
            _flag("separators", "Пустые строки между группами кабелей", True),
            _flag("hide_509427", "Скрыть кабель 509427", False),
            _flag("title", "Заголовок над таблицей", False),
            _flag(
                "a3_place",
                "Координаты листа А3",
                False,
                "Угол таблицы — в точке X=88, Y=274,6 мм, а не в (0, 0): для вставки сразу на место.",
            ),
        ],
        editable=True,
        rebuild="Пересобрать DXF",
    )

    def prepare(self, files: dict[str, ToolFile]) -> Prepared[_Data]:
        """Кабели, их марки и длины; о кабелях WOP не предупреждаем, как и в «Создании КЖ и СКС схем»."""
        file = files["kj"]
        suffix = file.path.suffix.lower()
        if suffix not in (".pdf", ".xlsx"):
            message = f"Файл «{file.path.name}» не в формате PDF или .xlsx."
            return Prepared([Issue(severity=Severity.ERROR, code="file.format", message=message)])
        data, issues = _read_pdf(file.path) if suffix == ".pdf" else _read_xlsx(file)
        if data is None:
            return Prepared(without_wop(issues))
        groups = logic.note_groups(data.cables)
        return Prepared(
            without_wop(issues),
            data,
            defaults={"notes": "\n".join(g.name for g in groups if g.default)},
            options={"notes": [ParamOption(value=g.name, label=f"{g.name} — {g.count}") for g in groups]},
        )

    def produce(self, data: _Data, files: dict[str, ToolFile], out_dir: Path, params: Params) -> Outputs:
        """Чертежи и таблица; предупреждения — о кабелях, которые инженер включил или не включил."""
        groups = str(params["notes"]).split("\n")
        options = spec.SpecOptions(
            double_single_fiber=bool(params["double_1g"]),
            separators=bool(params["separators"]),
            hide_optional=bool(params["hide_509427"]),
        )
        rows = spec.build(logic.select(data.cables, groups), options)
        if not rows:
            raise AppError("В спецификацию не попал ни один кабель: отметьте другие примечания.")
        source = source_name(data.source)
        table = out_dir / safe_name(f"{source} {SUFFIX}.xlsx")
        write_table(
            table,
            sheet=SUFFIX,
            headers=spec.TABLE_HEADERS,
            rows=spec.table_rows(rows),
            widths=(5, 46, 20, 22, 12, 12),
        )
        drawings = _write_drawings(rows, source, out_dir, params)
        issues = without_wop(logic.selection_issues(data.cables, groups, data.sheet))
        return Outputs([*drawings, table], issues, drawings.notes)

    def rebuild(self, table: Path, out_dir: Path, params: Params) -> Outputs:
        """Чертежи по таблице, которую поправил инженер."""
        rows = spec.read_table(next(iter(read_workbook(table).values())))
        if rows is None:
            raise AppError("В таблице изменена шапка. Верните прежние заголовки столбцов и повторите.")
        if params["separators"]:
            rows.append(spec.BLANK)  # пустой конец листа Excel при чтении теряется; лишнюю уберёт paginate
        if not spec.paginate(rows):
            raise AppError("В таблице не осталось ни одного кабеля: чертёж строить не из чего.")
        return _write_drawings(rows, table.name.split(EDITED_MARK)[0], out_dir, params)
