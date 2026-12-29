"""Инструмент «КЖ + шкафы»: связка логики domain/tools/kj/kj_cabinets с чтением КЖ и Словаря и записью."""

from dataclasses import dataclass
from pathlib import Path

from app.core.issues import tag_file
from app.domain.kj.filename import KjFileName
from app.domain.tools.kj.kj_cabinets import logic
from app.infra.excel import edit_workbook, write_table
from app.tools.base import Params, Prepared, PreparedTool, ToolFile, ToolInfo, ToolInput
from app.tools.kj.input import next_kj_name, open_kj_book, open_xlsx, substation_file


@dataclass(frozen=True)
class _Data:
    """Готовые значения ячеек и ненайденные шкафы, имя КЖ (для имён результатов)."""

    result: logic.Result
    name: KjFileName | None


class KjCabinetsTool(PreparedTool[_Data]):
    """КЖ + Словарь → КЖ «Ред N+1» с названиями шкафов и «<ПС>. Шкафы. Ошибки.xlsx» (ненайденные шкафы)."""

    info = ToolInfo(
        id="kj-cabinets",
        title="КЖ + шкафы",
        summary="Названия шкафов из Словаря в «Откуда» и «Куда»",
        icon="cabinet",
        section="archive",
        description="Дописывает в «Откуда» и «Куда» названия шкафов из Словаря (название и номер шкафа в две "
        "строки). Шкафы, которых нет в Словаре, выделяются жёлтым и попадают в файл ошибок.",
        inputs=[
            ToolInput(
                key="kj",
                title="Кабельный журнал",
                description="«<ПС>. Кабельный журнал. Ред <N>.xlsx» с листами «Вновь прокладываемый кабель» "
                "и «Демонтируемый кабель».",
            ),
            ToolInput(
                key="dict",
                title="Словарь",
                description="«<ПС>. Словарь.xlsx»: лист «Словарь», столбцы «Номер шкафа» и «Название шкафа».",
            ),
        ],
    )

    def prepare(self, files: dict[str, ToolFile]) -> Prepared[_Data]:
        """КЖ (листы, шапки, номера шкафов) и Словарь; шкафы, которых нет в Словаре, — предупреждения."""
        kj, kj_issues = open_kj_book(files["kj"].path)
        dictionary, dict_issues = open_xlsx(files["dict"].path)
        issues = tag_file(kj_issues, logic.KJ_LABEL) + tag_file(dict_issues, logic.DICT_LABEL)
        if kj is None or dictionary is None:
            return Prepared(issues)

        issues += logic.check_sheets(kj.sheets, dictionary)
        layouts, kj_check = logic.plan(kj.sheets)
        issues += kj_check
        if logic.DICT_SHEET not in dictionary:
            return Prepared(issues)
        cabinets, dict_check = logic.read_dictionary(dictionary[logic.DICT_SHEET])
        issues += dict_check + logic.missing_cabinets(kj.sheets, layouts, cabinets)
        return Prepared(issues, _Data(logic.fill_names(kj.sheets, layouts, cabinets), kj.name))

    def produce(self, data: _Data, files: dict[str, ToolFile], out_dir: Path, params: Params) -> list[Path]:
        """КЖ следующей редакции с названиями шкафов и файл ненайденных шкафов."""
        result = data.result
        kj_path = out_dir / next_kj_name(files["kj"].path, data.name, "шкафы")
        errors_path = out_dir / substation_file(data.name, logic.ERRORS_TITLE)
        edit_workbook(files["kj"].path, kj_path, values=result.values, highlights=result.highlights)
        write_table(
            errors_path,
            sheet="Ошибки",
            headers=logic.ERRORS_HEADERS,
            rows=[(m.sheet, str(m.row), m.cabinet, m.value) for m in result.misses],
            widths=(28, 14, 20, 40),
        )
        return [kj_path, errors_path]
