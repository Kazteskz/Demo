"""Общее для инструментов «Обследования»: файлы правил и справочника EN-100, запись файлов нарезки."""

import json
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from app.core.filenames import safe_name
from app.core.form_book import FormSheet, PlainSheet, map_text
from app.core.issues import Issue, Severity, has_errors, tag_file
from app.domain.kj.text import upper_patch
from app.domain.tools.survey.survey_book.rules import (
    RulesError,
    SurveyRules,
    parse_rules,
    read_en100_directory,
)
from app.domain.tools.survey.survey_split.split import SurveyBook, en100_csv, split_book
from app.infra.excel import write_csv, write_form_book
from app.tools.base import ToolFile
from app.tools.kj.input import open_xlsx

# Помещения, служебные коды и лимиты сетей; инженер правит файл без программиста
RULES_PATH = Path(__file__).with_name("survey_rules.json")
# Константы: совместимость терминалов SIPROTEC с модулем EN-100 (модель + HW), одинаковы для всех ПС
EN100_PATH = Path(__file__).with_name("en100_directory.json")


def load_rules() -> tuple[SurveyRules | None, list[Issue]]:
    """Правила и справочник EN-100 из файлов проекта; ошибка, если файл не читается или не по формату."""

    def error(code: str, message: str) -> list[Issue]:
        return [Issue(severity=Severity.ERROR, code=code, message=message)]

    data: dict[str, object] = {}
    for path in (RULES_PATH, EN100_PATH):
        try:
            data |= json.loads(path.read_text(encoding="utf-8"))
        except (OSError, TypeError, ValueError) as exc:
            return None, error("rules.unreadable", f"Не удалось прочитать файл правил «{path.name}»: {exc}.")
    try:
        return parse_rules(data), []
    except RulesError as exc:
        return None, error("rules.format", str(exc))


def with_en100(rules: SurveyRules, file: ToolFile | None) -> tuple[SurveyRules | None, list[Issue]]:
    """Правила со справочником EN-100 инженера вместо встроенного; file None — встроенный как есть.

    Справочник заменяет встроенный целиком (берите за основу шаблон). Ошибки в нём — None и проблемы
    с пометкой «Справочник EN-100».
    """
    if file is None:
        return rules, []
    sheets, issues = open_xlsx(file.path)
    if sheets is None:
        return None, tag_file(issues, "Справочник EN-100")
    entries, issues = read_en100_directory(sheets)
    issues = tag_file(issues, "Справочник EN-100")
    if entries is None or has_errors(issues):
        return None, issues
    return replace(rules, en100=entries), issues


def write_book(path: Path, sheets: Sequence[FormSheet | PlainSheet]) -> None:
    """Книга обследования или нарезки; коды оптических боксов — «_PATCH» заглавными."""
    write_form_book(path, [map_text(sheet, upper_patch) for sheet in sheets])


def write_split(survey: SurveyBook, rules: SurveyRules, out_dir: Path, with_csv: bool = False) -> list[Path]:
    """Семь книг нарезки в out_dir; with_csv — ещё «ПС <Имя> EN-100.csv» (EN-100 в виде таблицы CSV)."""
    paths: list[Path] = []
    for output in split_book(survey, rules.limits):
        path = out_dir / safe_name(output.name)
        write_book(path, output.sheets)
        paths.append(path)
    if with_csv:
        name, rows = en100_csv(survey)
        path = out_dir / safe_name(name)
        write_csv(path, [[upper_patch(v) if isinstance(v, str) else v for v in row] for row in rows])
        paths.append(path)
    return paths
