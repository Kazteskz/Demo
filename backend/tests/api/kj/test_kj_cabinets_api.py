"""Сквозной сценарий «КЖ + шкафы» через HTTP: КЖ и Словарь → КЖ следующей редакции и файл ошибок."""

import io
from pathlib import Path

import openpyxl
from fastapi.testclient import TestClient
from python_calamine import CalamineWorkbook

from app.domain.tools.kj.kj_cabinets.logic import KJ_SHEETS
from app.main import create_app
from tests.conftest import kj_rows, write_kj_sheets

NEW, OLD = KJ_SHEETS
KJ_NAME = "ПС Тест. Кабельный журнал. Ред 3.xlsx"


def test_full_flow(tmp_path: Path) -> None:
    client = TestClient(create_app())
    kj = write_kj_sheets(
        tmp_path / "kj.xlsx",
        {NEW: kj_rows(("=K1", "=D01+U1-F1", "=X00+W1")), OLD: kj_rows(("=K2", "=D02+U1", "=X00+W1"))},
    )
    dictionary = write_kj_sheets(
        tmp_path / "dict.xlsx",
        {
            "Словарь": [
                ["Номер шкафа", "Название шкафа"],
                ["=D01+U1", "ОПУ: Шкаф 1"],
                ["=X00+W1", "ОПУ: СМиУ"],
            ]
        },
    )
    files = {"kj": (KJ_NAME, kj.read_bytes()), "dict": ("ПС Тест. Словарь.xlsx", dictionary.read_bytes())}

    job = client.post("/api/tools/kj-cabinets/jobs", files=files).json()
    assert job["status"] == "ready"
    assert [(i["code"], i["sheet"], i["row"]) for i in job["issues"]] == [("dict.missing", OLD, 3)]

    done = client.post(f"/api/jobs/{job['id']}/run").json()
    assert done["outputs"] == ["ПС Тест. Кабельный журнал. Ред 4.xlsx", "ПС Тест. Шкафы. Ошибки.xlsx"]

    content = client.get(f"/api/jobs/{job['id']}/files/{done['outputs'][0]}").content
    book = openpyxl.load_workbook(io.BytesIO(content))
    assert (book[NEW]["F3"].value, book[NEW]["G3"].value) == ("ОПУ: Шкаф 1\n=D01+U1", "ОПУ: СМиУ\n=X00+W1")
    assert book[OLD]["F3"].value == "=D02+U1"
    assert book[OLD]["F3"].data_type == "s"  # не формула
    assert book[OLD]["F3"].fill.fill_type == "solid"

    errors = client.get(f"/api/jobs/{job['id']}/files/{done['outputs'][1]}").content
    rows = CalamineWorkbook.from_filelike(io.BytesIO(errors)).get_sheet_by_index(0).to_python()
    assert rows == [
        ["Лист", "Номер строки", "Номер шкафа", "Значение ячейки"],
        [OLD, "3", "=D02+U1", "=D02+U1"],
    ]
