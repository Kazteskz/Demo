"""Помещения и датчики «Книги обследования» на PDF других ПС; без docs/ тест пропускается."""

from collections import Counter
from pathlib import Path

import pytest

from app.domain.tools.survey.survey_book import book
from app.domain.tools.survey.survey_book.extract import Project, extract
from app.tools.survey.common import load_rules
from app.tools.survey.survey_book import read_pages

DOCS = Path(__file__).resolve().parents[4] / "docs" / "генерация файлов обследования"


def _project(name: str) -> tuple[Project, dict[str, book.CabinetRow]]:
    path = DOCS / name
    if not path.exists():
        pytest.skip(f"нет docs/ с {name}")
    pages = read_pages(path)
    rules, _ = load_rules()
    assert pages is not None and rules is not None
    project = extract(pages)
    return project, {row.code: row for row in book.cabinet_rows(project, rules)}


def test_both_panel_lists_readable() -> None:
    project, rows = _project("SAS_C2_Қуат.pdf")  # ПС Строительная-1
    assert len(project.simeas) == 15
    listed = Counter(row.room for row in rows.values() if row.room_source.startswith("перечень"))
    assert listed == {"ОПУ": 7, "ОПУ. РЩ": 22}
    assert rows["=L101+U1"].room == "ОПУ. РЩ" and rows["=E00+U1"].room == "ОПУ"
    assert rows["=L00+W1"].room == rows["=L102+S1"].room == "КРУ-6кВ"


def test_one_panel_list_is_picture() -> None:
    project, rows = _project("SAS_C1.pdf")  # ПС Кульсары: перечень РЩ вставлен картинкой
    assert len(project.simeas) == 20
    assert Counter(s.model[:7] for s in project.simeas) == {"7KG6000": 16, "7KG9661": 4}
    assert rows["=W00+NIV"].room == rows["=D00+P80"].room == "ОПУ"
    assert rows["=K02+U1"].room == "ОПУ. РЩ" and rows["=K02+U1"].check_room
    assert rows["=K00+W1"].room == rows["+D_Patch"].room == "ЗРУ-10кВ"
