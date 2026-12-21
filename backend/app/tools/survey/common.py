"""Общее для инструментов «Обследования»: файл правил и запись файлов нарезки."""

import json
from pathlib import Path

from app.core.issues import Issue, Severity
from app.domain.tools.survey.survey_book.rules import RulesError, SurveyRules, parse_rules
from app.domain.tools.survey.survey_split.split import SurveyBook, en100_csv, split_book
from app.infra.excel import write_csv, write_form_book

# Помещения, служебные коды, справочник EN-100 и лимиты сетей; инженер правит файл без программиста
RULES_PATH = Path(__file__).with_name("survey_rules.json")


def load_rules(path: Path = RULES_PATH) -> tuple[SurveyRules | None, list[Issue]]:
    """Правила из JSON; ошибка, если файл не читается или не по формату."""

    def error(code: str, message: str) -> list[Issue]:
        return [Issue(severity=Severity.ERROR, code=code, message=message)]

    try:
        return parse_rules(json.loads(path.read_text(encoding="utf-8"))), []
    except (OSError, json.JSONDecodeError) as exc:
        return None, error("rules.unreadable", f"Не удалось прочитать файл правил «{path.name}»: {exc}.")
    except RulesError as exc:
        return None, error("rules.format", str(exc))


def write_split(survey: SurveyBook, rules: SurveyRules, out_dir: Path, with_csv: bool = False) -> list[Path]:
    """Семь книг нарезки в out_dir; with_csv — ещё «ПС <Имя> EN-100.csv» (EN-100 в виде таблицы CSV)."""
    paths: list[Path] = []
    for output in split_book(survey, rules.limits):
        path = out_dir / output.name
        write_form_book(path, output.sheets)
        paths.append(path)
    if with_csv:
        name, rows = en100_csv(survey)
        path = out_dir / name
        write_csv(path, rows)
        paths.append(path)
    return paths
