"""Инструмент «Проверка КЖ»: связка логики domain/tools/kj/kj_compare с чтением двух КЖ и записью."""

from dataclasses import dataclass, replace
from pathlib import Path

from app.core.filenames import safe_name
from app.core.issues import Issue, Severity, tag_file
from app.domain.kj.filename import KjFileName
from app.domain.tools.kj.kj_compare import logic
from app.infra.excel import highlight_cells, merged_ranges, write_table
from app.tools.base import Params, Prepared, PreparedTool, ToolFile, ToolInfo, ToolInput
from app.tools.kj.input import next_kj_name, open_kj, substation_file


@dataclass(frozen=True)
class _Data:
    """Проверенные листы обоих КЖ, план сравнения и имя нового КЖ (для имён результатов)."""

    old: logic.KjSheet
    new: logic.KjSheet
    plan: logic.SheetPlan
    name: KjFileName | None


def _revision_issues(old: KjFileName | None, new: KjFileName | None) -> list[Issue]:
    """Предупреждения, если файлы, похоже, перепутаны или относятся к разным ПС."""
    if old is None or new is None:
        return []
    issues: list[Issue] = []
    if old.substation.lower() != new.substation.lower():
        issues.append(
            Issue(
                severity=Severity.WARNING,
                code="compare.substation",
                message=f"Журналы разных ПС: старый — «{old.substation}», новый — «{new.substation}». "
                "Проверьте, что выбраны нужные файлы.",
            )
        )
    old_rev, new_rev = old.revision_number, new.revision_number
    if old_rev is not None and new_rev is not None and new_rev <= old_rev:
        issues.append(
            Issue(
                severity=Severity.WARNING,
                code="compare.revision_order",
                message=f"Новый КЖ (Ред {new_rev}) не новее старого (Ред {old_rev}). "
                "Проверьте, не перепутаны ли файлы местами.",
            )
        )
    return issues


def _sheet_input(key: str, title: str, description: str) -> ToolInput:
    """Вход-КЖ с выбором листа; по умолчанию — «Вновь прокладываемый кабель»."""
    return ToolInput(
        key=key, title=title, description=description, sheet_select=True, default_sheet=logic.DEFAULT_SHEET
    )


class KjCompareTool(PreparedTool[_Data]):
    """Старый и новый КЖ (по листу из каждого) → новый КЖ «Ред N+1» с заливкой и «<ПС>. Шкафы. Ошибки»."""

    info = ToolInfo(
        id="kj-compare",
        title="Проверка КЖ",
        summary="Отличия новой редакции КЖ от старой",
        icon="compare",
        section="archive",
        description="Сравнивает старую и новую редакции КЖ по номерам кабелей, шкафов и приборов: "
        "изменения в новом КЖ выделяются жёлтым, удалённые и новые кабели — отдельным списком.",
        inputs=[
            _sheet_input(
                "old", logic.OLD_LABEL, "Предыдущая редакция: «<ПС>. Кабельный журнал. Ред <N>.xlsx»."
            ),
            _sheet_input("new", logic.NEW_LABEL, "Редакция, которую проверяем. Результат строится по ней."),
        ],
    )

    def prepare(self, files: dict[str, ToolFile]) -> Prepared[_Data]:
        """Оба файла, выбранные листы, шапки и номера шкафов во всех кабелях; проблемы помечены файлом."""
        old, old_issues = open_kj(files["old"].path, files["old"].sheet, name_note="")
        new, new_issues = open_kj(files["new"].path, files["new"].sheet)
        issues = tag_file(old_issues, logic.OLD_LABEL) + tag_file(new_issues, logic.NEW_LABEL)
        if old is None or new is None:
            return Prepared(issues)
        sheets = logic.KjSheet(old.sheet, old.rows), logic.KjSheet(new.sheet, new.rows)
        sheet_plan, plan_issues = logic.plan(*sheets)
        issues += _revision_issues(old.name, new.name) + plan_issues
        return Prepared(issues, _Data(*sheets, sheet_plan, new.name) if sheet_plan else None)

    def produce(self, data: _Data, files: dict[str, ToolFile], out_dir: Path, params: Params) -> list[Path]:
        """Новый КЖ с заливкой на выбранном листе и файл удалённых и новых кабелей."""
        old = replace(data.old, merged=merged_ranges(files["old"].path)[data.old.name])
        new = replace(data.new, merged=merged_ranges(files["new"].path)[data.new.name])
        result = logic.compare(data.plan, old, new)

        kj_path = out_dir / next_kj_name(files["new"].path, data.name, "проверка")
        errors_path = out_dir / safe_name(
            substation_file(data.name, logic.ERRORS_TITLE + logic.output_suffix(new.name))
        )
        highlight_cells(files["new"].path, kj_path, {new.name: result.highlights})
        write_table(
            errors_path,
            sheet="Ошибки",
            headers=logic.ERRORS_HEADERS,
            rows=[(str(c.row), c.number, c.error) for c in result.changes],
            widths=(8, 22, 16),
        )
        return [kj_path, errors_path]
