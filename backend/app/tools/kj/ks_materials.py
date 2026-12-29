"""Инструмент «КС_материалы»: связка логики domain/tools/kj/ks_materials с чтением КЖ и Словаря и записью."""

from dataclasses import dataclass
from pathlib import Path

from app.core.issues import tag_file
from app.domain.tools.kj.gks import logic as gks
from app.domain.tools.kj.ks_materials import dictionary as dict_logic
from app.domain.tools.kj.ks_materials import logic
from app.infra.excel import write_table
from app.tools.base import Params, Prepared, PreparedTool, ToolFile, ToolInfo, ToolInput
from app.tools.kj.input import KjInput, open_kj, open_xlsx


@dataclass(frozen=True)
class _Data:
    """Проверенный лист КЖ, его разметка и Словарь."""

    kj: KjInput
    layout: gks.GksLayout
    dictionary: dict_logic.Dictionary


class KsMaterialsTool(PreparedTool[_Data]):
    """КЖ (выбранный лист) + Словарь кабельных материалов → «<ПС>. Кабельные материалы.xlsx»."""

    info = ToolInfo(
        id="ks-materials",
        title="КС материалы",
        summary="Кабельная продукция, наконечники, трубки, бирки, стяжки",
        icon="materials",
        description="Кабельная продукция и монтажные материалы по листу КЖ: кабели с наименованиями и кодами "
        "из Словаря, наконечники, трубки, бирки, стяжки. Существующие кабели не учитываются.",
        inputs=[
            ToolInput(
                key="kj",
                title="Кабельный журнал",
                description="Шаблонный КЖ: шапка в две строки. Лист выбирается после загрузки.",
                sheet_select=True,
                default_sheet=logic.DEFAULT_SHEET,
            ),
            ToolInput(
                key="dict",
                title="Словарь кабельных материалов",
                description="«Словарь. Кабельные материалы. Ред N.xlsx» с листами «Кабель» и «Словарь».",
            ),
        ],
    )

    def prepare(self, files: dict[str, ToolFile]) -> Prepared[_Data]:
        """КЖ (шапка, длины, марки), Словарь (листы, столбцы, материалы) и сверка кабелей КЖ со Словарём."""
        kj, kj_issues = open_kj(files["kj"].path, files["kj"].sheet)
        book, dict_issues = open_xlsx(files["dict"].path)
        issues = tag_file(kj_issues, logic.KJ_LABEL) + tag_file(dict_issues, dict_logic.DICT_LABEL)
        if kj is None or book is None:
            return Prepared(issues)

        layout, sheet_issues = gks.validate(kj.rows, kj.sheet)
        dictionary, read_issues = dict_logic.read_dictionary(book)
        issues += tag_file(sheet_issues, logic.KJ_LABEL) + read_issues
        if layout is None or dictionary is None:
            return Prepared(issues)
        issues += logic.check_cables(kj.rows, layout, kj.sheet, dictionary)
        issues += logic.unused_conflicts(dictionary, logic.used_keys(kj.rows, layout))
        return Prepared(issues, _Data(kj, layout, dictionary))

    def produce(self, data: _Data, files: dict[str, ToolFile], out_dir: Path, params: Params) -> list[Path]:
        """Одна таблица: разделы жирным, кабели, которых нет в Словаре, — жёлтым."""
        lines = logic.build(data.kj.rows, data.layout, data.dictionary)
        substation = data.kj.name.substation if data.kj.name else None
        path = out_dir / logic.output_name(substation, data.kj.sheet)
        write_table(
            path,
            sheet="Материалы",
            headers=logic.OUTPUT_HEADERS,
            rows=logic.rows_for_excel(lines),
            widths=(90, 25, 20, 10, 14),
            bold_rows={i for i, line in enumerate(lines) if line.section},
            highlight_rows={i for i, line in enumerate(lines) if line.missing},
            wrap=True,
        )
        return [path]
