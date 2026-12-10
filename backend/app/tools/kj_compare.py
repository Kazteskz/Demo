"""Инструмент «Проверка КЖ»: связка логики domain/tools/kj_compare с чтением двух КЖ и записью результатов."""

from pathlib import Path

from app.core.issues import Issue, Severity
from app.domain.kj.filename import KjFileName
from app.domain.tools.kj_compare import logic
from app.infra.excel import highlight_cells, merged_ranges, write_table
from app.tools.base import ToolFile, ToolInfo, ToolInput
from app.tools.kj_input import KjInput, open_kj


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


def _output_names(new_path: Path, name: KjFileName | None, sheet: str) -> tuple[str, str]:
    """Имена результатов: КЖ «Ред N+1» и «<ПС>. Шкафы. Ошибки» (с листом, если он не основной).

    Без разобранного имени: КЖ — «<имя нового файла> (проверка)», ошибки — «Шкафы. Ошибки».
    """
    revision = name.revision_number if name else None
    if name is None or revision is None:
        kj = f"{new_path.stem} (проверка).xlsx"
    else:
        kj = f"{name.substation}. {logic.KJ_TITLE}. Ред {revision + 1}.xlsx"
    errors = f"{logic.ERRORS_TITLE}{logic.output_suffix(sheet)}.xlsx"
    return kj, f"{name.substation}. {errors}" if name else errors


def _sheet_input(key: str, title: str, description: str) -> ToolInput:
    """Вход-КЖ с выбором листа; по умолчанию — «Вновь прокладываемый кабель»."""
    return ToolInput(
        key=key, title=title, description=description, sheet_select=True, default_sheet=logic.DEFAULT_SHEET
    )


class KjCompareTool:
    """Старый и новый КЖ (по листу из каждого) → новый КЖ «Ред N+1» с заливкой и «<ПС>. Шкафы. Ошибки»."""

    info = ToolInfo(
        id="kj-compare",
        title="Проверка КЖ",
        description="Сравнивает старую и новую редакции КЖ по номерам кабелей, шкафов и приборов: "
        "изменения в новом КЖ выделяются жёлтым, удалённые и новые кабели — отдельным списком.",
        inputs=[
            _sheet_input(
                "old", logic.OLD_LABEL, "Предыдущая редакция: «<ПС>. Кабельный журнал. Ред <N>.xlsx»."
            ),
            _sheet_input("new", logic.NEW_LABEL, "Редакция, которую проверяем. Результат строится по ней."),
        ],
    )

    def _open(self, files: dict[str, ToolFile]) -> tuple[KjInput | None, KjInput | None, list[Issue]]:
        """Открывает выбранные листы обоих КЖ; проблемы уровня файла помечены, к какому файлу относятся."""
        old, old_issues = open_kj(files["old"].path, files["old"].sheet, name_note="")
        new, new_issues = open_kj(files["new"].path, files["new"].sheet)
        issues = [i.model_copy(update={"file": logic.OLD_LABEL}) for i in old_issues]
        issues += [i.model_copy(update={"file": logic.NEW_LABEL}) for i in new_issues]
        return old, new, issues

    def _sheets(self, files: dict[str, ToolFile], old: KjInput, new: KjInput) -> tuple[logic.KjSheet, ...]:
        """Выбранные листы для сравнения (без объединённых ячеек — они нужны только при запуске)."""
        return (
            logic.KjSheet(files["old"].sheet or "", old.rows),
            logic.KjSheet(files["new"].sheet or "", new.rows),
        )

    def validate(self, files: dict[str, ToolFile]) -> list[Issue]:
        """Проверяет оба файла, выбранные листы, шапки и номера шкафов во всех кабелях."""
        old, new, issues = self._open(files)
        if old is None or new is None:
            return issues
        old_sheet, new_sheet = self._sheets(files, old, new)
        _, plan_issues = logic.plan(old_sheet, new_sheet)
        return issues + _revision_issues(old.name, new.name) + plan_issues

    def run(self, files: dict[str, ToolFile], out_dir: Path) -> list[Path]:
        """Сохраняет новый КЖ с заливкой на выбранном листе и файл ошибок; только после успешной validate."""
        old, new, _ = self._open(files)
        if old is None or new is None:
            raise ValueError("run вызван для непрошедших проверку файлов")
        old_sheet, new_sheet = self._sheets(files, old, new)
        sheet_plan, _ = logic.plan(old_sheet, new_sheet)
        if sheet_plan is None:
            raise ValueError("run вызван для непрошедших проверку файлов")
        old_sheet = logic.KjSheet(
            old_sheet.name, old_sheet.rows, merged_ranges(files["old"].path)[old_sheet.name]
        )
        new_sheet = logic.KjSheet(
            new_sheet.name, new_sheet.rows, merged_ranges(files["new"].path)[new_sheet.name]
        )
        result = logic.compare(sheet_plan, old_sheet, new_sheet)

        kj_name, errors_name = _output_names(files["new"].path, new.name, new_sheet.name)
        kj_path, errors_path = out_dir / kj_name, out_dir / errors_name
        highlight_cells(files["new"].path, kj_path, {new_sheet.name: result.highlights})
        write_table(
            errors_path,
            sheet="Ошибки",
            headers=logic.ERRORS_HEADERS,
            rows=[(str(c.row), c.number, c.error) for c in result.changes],
            widths=(8, 22, 16),
        )
        return [kj_path, errors_path]
