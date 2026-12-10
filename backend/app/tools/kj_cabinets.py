"""Инструмент «КЖ + шкафы»: связка логики domain/tools/kj_cabinets с чтением КЖ и Словаря и записью."""

from dataclasses import dataclass, field
from pathlib import Path

from app.core.issues import Issue
from app.domain.kj.filename import KjFileName
from app.domain.tools.kj_cabinets import logic
from app.infra.excel import edit_workbook, write_table
from app.tools.base import ToolFile, ToolInfo, ToolInput
from app.tools.kj_input import next_kj_name, open_kj_book, open_xlsx


def _tag(issues: list[Issue], label: str) -> list[Issue]:
    """Помечает проблемы именем входного файла."""
    return [issue.model_copy(update={"file": label}) for issue in issues]


@dataclass
class _Prepared:
    """Итог чтения и проверки: проблемы, имя КЖ и готовый результат (None, если файлы не прочитаны)."""

    issues: list[Issue] = field(default_factory=list)
    name: KjFileName | None = None
    result: logic.Result | None = None


class KjCabinetsTool:
    """КЖ + Словарь → КЖ «Ред N+1» с названиями шкафов и «<ПС>. Шкафы. Ошибки.xlsx» (ненайденные шкафы)."""

    info = ToolInfo(
        id="kj-cabinets",
        title="КЖ + шкафы",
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

    def _prepare(self, files: dict[str, ToolFile]) -> _Prepared:
        """Читает и проверяет оба файла; если оба прочитаны и в Словаре есть лист — сразу строит результат."""
        kj, kj_issues = open_kj_book(files["kj"].path)
        dictionary, dict_issues = open_xlsx(files["dict"].path)
        prepared = _Prepared(issues=_tag(kj_issues, logic.KJ_LABEL) + _tag(dict_issues, logic.DICT_LABEL))
        if kj is None or dictionary is None:
            return prepared

        prepared.name = kj.name
        prepared.issues += logic.check_sheets(kj.sheets, dictionary)
        layouts, kj_check = logic.plan(kj.sheets)
        prepared.issues += kj_check
        if logic.DICT_SHEET not in dictionary:
            return prepared
        cabinets, dict_check = logic.read_dictionary(dictionary[logic.DICT_SHEET])
        prepared.issues += dict_check + logic.missing_cabinets(kj.sheets, layouts, cabinets)
        prepared.result = logic.fill_names(kj.sheets, layouts, cabinets)
        return prepared

    def validate(self, files: dict[str, ToolFile]) -> list[Issue]:
        """Проверяет КЖ (листы, шапки, номера шкафов) и Словарь; шкафов нет в Словаре — предупреждения."""
        return self._prepare(files).issues

    def run(self, files: dict[str, ToolFile], out_dir: Path) -> list[Path]:
        """Сохраняет КЖ следующей редакции и файл ошибок; вызывается только после validate без ошибок."""
        prepared = self._prepare(files)
        result, name = prepared.result, prepared.name
        if result is None:
            raise ValueError("run вызван для непрошедших проверку файлов")
        kj_path = out_dir / next_kj_name(files["kj"].path, name, "шкафы")
        prefix = f"{name.substation}. " if name else ""
        errors_path = out_dir / f"{prefix}{logic.ERRORS_TITLE}.xlsx"

        edit_workbook(files["kj"].path, kj_path, values=result.values, highlights=result.highlights)
        write_table(
            errors_path,
            sheet="Ошибки",
            headers=logic.ERRORS_HEADERS,
            rows=[(m.sheet, str(m.row), m.cabinet, m.value) for m in result.misses],
            widths=(28, 14, 20, 40),
        )
        return [kj_path, errors_path]
