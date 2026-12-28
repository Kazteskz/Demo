"""Инструмент «Создание КЖ и СКС схем»: связка логики domain/tools/kj/sks_scheme с файлами PDF, Excel и DXF.

Этап 1 (вход — PDF): КЖ → Excel по монтажным единицам. Этап 2: шкафы по справочнику, деление на схемы,
чертёж DXF на каждую схему и отчёт проверки.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from app.core.issues import Issue, Severity, has_errors, tag_file
from app.domain.tools.kj.sks_scheme import drawing, journal, layout, links, report, sheets
from app.domain.tools.kj.sks_scheme.directory import Directory, parse_directory
from app.domain.tools.kj.sks_scheme.groups import MountGroups, RulesError, parse_groups
from app.domain.tools.kj.sks_scheme.schemes import SchemeRules, parse_schemes
from app.domain.tools.kj.sks_scheme.sheet import from_journal, read_sheet
from app.domain.tools.kj.sks_scheme.text_fit import LINE_STEP
from app.infra.dxf import DxfGroup, DxfLayer, DxfPolyline, DxfText, write_dxf
from app.infra.excel import TableSheet, write_grouped_table, write_tables
from app.infra.pdf import PdfReadError, read_pdf_tables
from app.tools.base import Params, Prepared, PreparedTool, ToolFile, ToolInfo, ToolInput
from app.tools.kj.input import open_xlsx

# Правила монтажных единиц и схем по умолчанию; инженер правит этот файл без программиста
RULES_PATH = Path(__file__).with_name("sks_scheme_rules.json")
KJ_LABEL = "Кабельный журнал"
DIRECTORY_LABEL = "Справочник"
# Пустой справочник по образцу «ПС Боран. Наименование шкафов. Ред 5» (шапки, оформление, список помещений)
DIRECTORY_TEMPLATE = "Наименование шкафов. Шаблон.xlsx"


@dataclass(frozen=True)
class Rules:
    """Правила из файла: монтажные единицы (этап 1) и схемы (этап 2)."""

    groups: MountGroups
    schemes: SchemeRules


@dataclass(frozen=True)
class SchemeData:
    """Проверенные данные: журнал и разбор связей для схем."""

    journal: journal.Journal
    analysis: links.Analysis
    directory: Directory
    drawings: list[tuple[str, drawing.Drawing]]  # имя файла без расширения и чертёж схемы или её листа


def _error(code: str, message: str) -> Issue:
    """Ошибка уровня файла."""
    return Issue(severity=Severity.ERROR, code=code, message=message)


def load_rules(path: Path = RULES_PATH) -> tuple[Rules | None, list[Issue]]:
    """Правила из JSON; ошибка, если файл не читается или не по формату."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return Rules(parse_groups(data), parse_schemes(data)), []
    except (OSError, json.JSONDecodeError) as exc:
        return None, [_error("rules.unreadable", f"Не удалось прочитать файл правил «{path.name}»: {exc}.")]
    except RulesError as exc:
        return None, [_error("rules.format", str(exc))]


def _read_pdf(path: Path, rules: Rules) -> tuple[journal.Journal | None, list[Issue]]:
    """Этап 1: журнал из PDF."""
    try:
        pages = read_pdf_tables(path)
    except PdfReadError:
        return None, [
            _error(
                "file.unreadable",
                f"Не удалось открыть «{path.name}» как PDF. Проверьте, что файл не повреждён "
                "и не защищён паролем.",
            )
        ]
    return journal.build([journal.PageTables(p.number, p.has_text, p.tables) for p in pages], rules.groups)


def _read_kj(file: ToolFile, rules: Rules) -> tuple[journal.Journal | None, list[Issue]]:
    """Журнал из PDF или с выбранного листа Excel."""
    path = file.path
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _read_pdf(path, rules)
    if suffix != ".xlsx":
        return None, [_error("file.format", f"Файл «{path.name}» не в формате PDF или .xlsx.")]
    sheets, issues = open_xlsx(path)
    if sheets is None:
        return None, issues
    if file.sheet is None or file.sheet not in sheets:
        found = ", ".join(f"«{name}»" for name in sheets)
        return (
            None,
            [
                _error(
                    "file.no_sheet", f"Выберите лист с кабелями в списке «Лист». В файле есть листы: {found}."
                )
            ],
        )
    result, sheet_issues = read_sheet(sheets[file.sheet], file.sheet, rules.groups)
    return result, issues + sheet_issues


def _read_directory(path: Path) -> tuple[Directory | None, list[Issue]]:
    """Справочник «Наименование шкафов»."""
    sheets, issues = open_xlsx(path)
    if sheets is None:
        return None, issues
    directory, dir_issues = parse_directory(sheets)
    return directory, issues + dir_issues


def _draw(analysis: links.Analysis) -> tuple[list[tuple[str, drawing.Drawing]], list[Issue]]:
    """Чертежи всех схем с именами файлов; схема, разделённая на листы, — «…_лист_1», «…_лист_2» и
    предупреждение."""
    drawings: list[tuple[str, drawing.Drawing]] = []
    issues: list[Issue] = []
    for scheme in analysis.schemes:
        plans = sheets.split(scheme, analysis.nodes)
        if len(plans) == 1:
            drawings.append((scheme.file, plans[0]))
            continue
        drawings += [(f"{scheme.file}_лист_{n}", plan) for n, plan in enumerate(plans, 1)]
        issues.append(
            Issue(
                severity=Severity.WARNING,
                code="sks.sheets",
                message=f"Схема не помещается в {layout.FRAME_W:g} × {layout.FRAME_H:g} мм с читаемым "
                "текстом и разделена на листы, у каждого свой файл. Каждый кабель — на одном листе; шкафы, "
                "связи которых попали на разные листы, повторяются: под схемой написано, где продолжение.",
                value=f"{scheme.file}, листов: {len(plans)}",
            )
        )
    return drawings, issues


def _small_text(drawings: list[tuple[str, drawing.Drawing]]) -> list[Issue]:
    """Предупреждения о схемах, которые пришлось уменьшить до мелкого текста."""
    return [
        Issue(
            severity=Severity.WARNING,
            code="sks.small_text",
            value=f"{name}: {layout.TEXT_H * plan.scale:.1f} мм".replace(".", ","),
            message=f"Схема помещается в {layout.FRAME_W:g} × {layout.FRAME_H:g} мм только с мелким текстом: "
            "на листе А3 его трудно прочитать.",
        )
        for name, plan in drawings
        if layout.TEXT_H * plan.scale < layout.MIN_TEXT
    ]


def _dxf_entity(entity: drawing.Entity) -> DxfPolyline | DxfText | DxfGroup:
    """Примитив модели чертежа → примитив записи DXF; линия существующего кабеля — блок из штрихов."""
    match entity:
        case drawing.Text(x, y, text, height, layer, attach, rotation):
            return DxfText(x, y, text, height, layer, attach, rotation, LINE_STEP)
        case drawing.Polyline(layer=drawing.CABLES_EXIST.name):
            parts = tuple(DxfPolyline(dash.points, dash.layer) for dash in drawing.dashes(entity))
            return DxfGroup(f"CABLE_{entity.cable}", parts)
        case drawing.Polyline():
            return DxfPolyline(entity.points, entity.layer, entity.closed)


def write_scheme(path: Path, plan: drawing.Drawing) -> None:
    """Сохраняет чертёж схемы в DXF со всеми слоями ТЗ."""
    write_dxf(
        path,
        [DxfLayer(layer.name, layer.color, layer.lineweight) for layer in drawing.LAYERS],
        [_dxf_entity(entity) for entity in plan.entities],
    )


class SksSchemeTool(PreparedTool[SchemeData]):
    """КЖ (PDF или Excel) + справочник → КЖ в Excel, DXF на каждую схему, отчёт проверки."""

    info = ToolInfo(
        id="sks-scheme",
        title="Создание КЖ и СКС схем",
        accent="teal",
        chain="kj-scheme",
        description="Схемы кабельных связей по кабельному журналу: новые кабели (со «*») — сплошной линией, "
        "существующие — пунктиром. "
        "И полный КЖ в Excel: с названиями шкафов, по монтажным единицам. "
        "Шкафы — по справочнику «Наименование шкафов».",
        inputs=[
            ToolInput(
                key="kj",
                title=KJ_LABEL,
                description="PDF из САПР (не скан) или Excel — например, полученный здесь же из PDF. "
                "У Excel выберите лист с кабелями.",
                accept=[".pdf", ".xlsx"],
                sheet_select=True,
                default_sheet=journal.OUTPUT_SHEET,
            ),
            ToolInput(
                key="directory",
                title="Справочник шкафов",
                description="«<ПС>. Наименование шкафов. Ред N.xlsx» с листами «Шкафы» и «Помещения»: "
                "помещения и названия — из столбца «Полное наименование в проекте PAS».",
                template=DIRECTORY_TEMPLATE,
            ),
        ],
    )

    def prepare(self, files: dict[str, ToolFile]) -> Prepared[SchemeData]:
        """Правила, КЖ и справочник; данные — если всё прочитано без ошибок."""
        rules, issues = load_rules()
        if rules is None:
            return Prepared(issues)
        result, kj_issues = _read_kj(files["kj"], rules)
        directory, dir_issues = _read_directory(files["directory"].path)
        issues += tag_file(journal.without_wop(kj_issues), KJ_LABEL) + tag_file(dir_issues, DIRECTORY_LABEL)
        if result is None or directory is None or has_errors(issues):
            return Prepared(issues)
        result, room_issues = journal.name_by_room(result, rules.groups, directory)
        issues += tag_file(room_issues, KJ_LABEL)
        cables = [from_journal(c) for _, group in result.groups for c in group]
        analysis = links.analyze(cables, directory, rules.schemes)
        drawings, sheet_issues = _draw(analysis)
        issues += journal.without_wop(links.issues(analysis)) + sheet_issues + _small_text(drawings)
        return Prepared(issues, SchemeData(result, analysis, directory, drawings))

    def produce(
        self, data: SchemeData, files: dict[str, ToolFile], out_dir: Path, params: Params
    ) -> list[Path]:
        """КЖ в Excel (все кабели журнала; имя — как у входного файла),
        «Схема_<…>.dxf» на каждую схему с кабелями (большая — по листам) и «Отчет_проверки.xlsx»."""
        outputs: list[Path] = []

        def describe(address: str) -> str:
            return links.with_name(address, data.directory)

        path = out_dir / f"{files['kj'].path.stem}.xlsx"
        write_grouped_table(
            path,
            sheet=journal.OUTPUT_SHEET,
            header=journal.OUTPUT_HEADER,
            header_merges=journal.OUTPUT_HEADER_MERGES,
            groups=[
                (name, [journal.output_rows(c, describe) for c in cables])
                for name, cables in data.journal.groups
            ],
            widths=journal.OUTPUT_WIDTHS,
        )
        outputs.append(path)
        for name, plan in data.drawings:
            path = out_dir / f"{name}.dxf"
            write_scheme(path, plan)
            outputs.append(path)
        report_path = out_dir / report.OUTPUT_NAME
        write_tables(
            report_path,
            [
                TableSheet(s.sheet, s.headers, s.rows, s.widths, s.bold_rows, wrap=True)
                for s in report.build_report(data.analysis)
            ],
        )
        outputs.append(report_path)
        return outputs
