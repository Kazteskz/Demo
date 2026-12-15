"""Инструмент «Создание КЖ и СКС схем»: связка логики domain/tools/kj/sks_scheme с файлами PDF, Excel и DXF.

Этап 1 (вход — PDF): КЖ → Excel по монтажным единицам. Этап 2: шкафы по справочнику, деление на схемы,
чертёж DXF на каждую схему и отчёт проверки.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from app.core.issues import Issue, Severity, has_errors, tag_file
from app.domain.tools.kj.sks_scheme import drawing, journal, layout, links, report
from app.domain.tools.kj.sks_scheme.directory import Directory, parse_directory
from app.domain.tools.kj.sks_scheme.groups import MountGroups, RulesError, parse_groups
from app.domain.tools.kj.sks_scheme.schemes import SchemeRules, parse_schemes
from app.domain.tools.kj.sks_scheme.sheet import from_journal, read_sheet
from app.infra.dxf import DxfInsert, DxfLayer, DxfPolyline, DxfText, write_dxf
from app.infra.excel import TableSheet, write_grouped_table, write_tables
from app.infra.pdf import PdfReadError, read_pdf_tables
from app.tools.base import Params, Prepared, PreparedTool, ToolFile, ToolInfo, ToolInput
from app.tools.kj.input import open_xlsx

# Правила монтажных единиц и схем по умолчанию; инженер правит этот файл без программиста
RULES_PATH = Path(__file__).with_name("sks_scheme_rules.json")
KJ_LABEL = "Кабельный журнал"
DIRECTORY_LABEL = "Справочник"


@dataclass(frozen=True)
class Rules:
    """Правила из файла: монтажные единицы (этап 1) и схемы (этап 2)."""

    groups: MountGroups
    schemes: SchemeRules


@dataclass(frozen=True)
class SchemeData:
    """Проверенные данные: журнал из PDF (None — вход Excel) и разбор связей для схем."""

    journal: journal.Journal | None
    analysis: links.Analysis
    directory: Directory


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


def _read_kj(
    file: ToolFile, rules: Rules
) -> tuple[journal.Journal | None, list[links.Cable] | None, list[Issue]]:
    """Кабели КЖ: из PDF (с журналом этапа 1) или с выбранного листа Excel."""
    path = file.path
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        result, issues = _read_pdf(path, rules)
        if result is None:
            return None, None, issues
        return result, [from_journal(c) for _, cables in result.groups for c in cables], issues
    if suffix != ".xlsx":
        return None, None, [_error("file.format", f"Файл «{path.name}» не в формате PDF или .xlsx.")]
    sheets, issues = open_xlsx(path)
    if sheets is None:
        return None, None, issues
    if file.sheet is None or file.sheet not in sheets:
        found = ", ".join(f"«{name}»" for name in sheets)
        return (
            None,
            None,
            [
                _error(
                    "file.no_sheet", f"Выберите лист с кабелями в списке «Лист». В файле есть листы: {found}."
                )
            ],
        )
    cables, sheet_issues = read_sheet(sheets[file.sheet], file.sheet)
    return None, cables, issues + sheet_issues


def _read_directory(path: Path) -> tuple[Directory | None, list[Issue]]:
    """Справочник «Помещения-шкафы»."""
    sheets, issues = open_xlsx(path)
    if sheets is None:
        return None, issues
    directory, dir_issues = parse_directory(sheets)
    return directory, issues + dir_issues


def _dxf_entity(entity: drawing.Entity | drawing.BlockRef) -> DxfPolyline | DxfText | DxfInsert:
    """Примитив модели чертежа → примитив записи DXF."""
    match entity:
        case drawing.Polyline():
            return DxfPolyline(entity.points, entity.layer, entity.closed)
        case drawing.Text():
            return DxfText(
                entity.x,
                entity.y,
                entity.text,
                entity.height,
                entity.layer,
                entity.attach,
                entity.width,
                entity.rotation,
            )
        case drawing.BlockRef():
            return DxfInsert(entity.name, entity.x, entity.y, entity.layer)


def write_scheme(path: Path, plan: drawing.Drawing) -> None:
    """Сохраняет чертёж схемы в DXF со всеми слоями ТЗ."""
    write_dxf(
        path,
        [DxfLayer(layer.name, layer.color, layer.lineweight, layer.linetype) for layer in drawing.LAYERS],
        {name: [_dxf_entity(e) for e in entities] for name, entities in plan.blocks.items()},
        [_dxf_entity(e) for e in plan.entities],
    )


class SksSchemeTool(PreparedTool[SchemeData]):
    """КЖ (PDF или Excel) + справочник → КЖ в Excel (для PDF), DXF на каждую схему, отчёт проверки."""

    info = ToolInfo(
        id="sks-scheme",
        title="Создание КЖ и СКС схем",
        accent="teal",
        description="Схемы кабельных связей по кабельному журналу: только вновь прокладываемые кабели "
        "(со «*»). "
        "Из PDF — ещё и КЖ в Excel по монтажным единицам. Шкафы — по справочнику «Помещения-шкафы».",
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
                title="Справочник помещений и шкафов",
                description="«<ПС> Помещения-шкафы.xlsx» с листами «Шкафы» и «Помещения».",
            ),
        ],
    )

    def prepare(self, files: dict[str, ToolFile]) -> Prepared[SchemeData]:
        """Правила, КЖ и справочник; данные — если всё прочитано без ошибок."""
        rules, issues = load_rules()
        if rules is None:
            return Prepared(issues)
        result, cables, kj_issues = _read_kj(files["kj"], rules)
        directory, dir_issues = _read_directory(files["directory"].path)
        issues += tag_file(kj_issues, KJ_LABEL) + tag_file(dir_issues, DIRECTORY_LABEL)
        if cables is None or directory is None or has_errors(issues):
            return Prepared(issues)
        analysis = links.analyze(cables, directory, rules.schemes)
        return Prepared(issues + links.issues(analysis), SchemeData(result, analysis, directory))

    def produce(
        self, data: SchemeData, files: dict[str, ToolFile], out_dir: Path, params: Params
    ) -> list[Path]:
        """КЖ в Excel (только для PDF; без кабелей внутри шкафа и коротких — они есть в отчёте),
        «Схема_<…>.dxf» на каждую схему с кабелями и «Отчет_проверки.xlsx»."""
        outputs: list[Path] = []
        if data.journal is not None:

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
                    for name, cables in journal.without(data.journal.groups, data.analysis.not_drawn())
                ],
                widths=journal.OUTPUT_WIDTHS,
            )
            outputs.append(path)
        for scheme in data.analysis.schemes:
            path = out_dir / f"{scheme.file}.dxf"
            write_scheme(path, layout.build(scheme, data.analysis.nodes))
            outputs.append(path)
        skipped = data.journal.skipped_existing if data.journal is not None else None
        report_path = out_dir / report.OUTPUT_NAME
        write_tables(
            report_path,
            [
                TableSheet(s.sheet, s.headers, s.rows, s.widths, s.bold_rows, wrap=True)
                for s in report.build_report(data.analysis, skipped)
            ],
        )
        outputs.append(report_path)
        return outputs
