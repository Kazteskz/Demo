"""Сквозной сценарий «КС_материалы» через HTTP: КЖ + Словарь → «<ПС>. Кабельные материалы.xlsx»."""

import io
from pathlib import Path

from fastapi.testclient import TestClient
from python_calamine import CalamineWorkbook

from app.main import create_app
from tests.conftest import NEW_SHEET, write_kj, write_kj_sheets
from tests.domain.kj.test_ks_materials import CABLE_HEADER, CABLES, MATERIAL_HEADER, MATERIALS, kj


def test_full_flow(tmp_path: Path) -> None:
    client = TestClient(create_app())
    kj_path = write_kj(tmp_path / "kj.xlsx", kj(("NYCY", "3x1.5", 10, ""), ("NYCY", "4x1.5", 5, "")))
    dict_path = write_kj_sheets(
        tmp_path / "dict.xlsx", {"Кабель": [CABLE_HEADER, *CABLES], "Словарь": [MATERIAL_HEADER, *MATERIALS]}
    )

    job = client.post(
        "/api/tools/ks-materials/jobs",
        files={
            "kj": ("ПС Тест. Кабельный журнал. Ред 3.xlsx", kj_path.read_bytes()),
            "dict": ("Словарь. Кабельные материалы. Ред 6.5.xlsx", dict_path.read_bytes()),
        },
    ).json()
    assert job["status"] == "ready"
    assert job["inputs"]["kj"]["sheet"] == NEW_SHEET
    assert [(i["code"], i["row"]) for i in job["issues"]] == [("ks.cable_not_found", 4)]

    done = client.post(f"/api/jobs/{job['id']}/run").json()
    assert done["outputs"] == ["ПС Тест. Кабельные материалы.xlsx"]
    content = client.get(f"/api/jobs/{job['id']}/files/{done['outputs'][0]}").content
    rows = CalamineWorkbook.from_filelike(io.BytesIO(content)).get_sheet_by_index(0).to_python()
    assert rows[0] == ["Наименование", "Марка", "Код", "Ед. изм.", "Количество"]
    assert rows[1:4] == [
        ["Кабельная продукция", "", "", "", ""],
        ["Кабель NYCY 3x1,5", "NYCY 3x1,5", "243-1", "м", 10.0],
        ["NYCY 4x1,5", "", "", "", 5.0],
    ]


def test_dash_in_length_is_an_error_not_a_crash(tmp_path: Path) -> None:
    client = TestClient(create_app())
    journal = write_kj(tmp_path / "kj.xlsx", kj(("NYCY", "4x2,5", "-", ""), ("Нет такого", "4x2,5", 5, "")))
    book = write_kj_sheets(
        tmp_path / "dict.xlsx",
        {"Кабель": [CABLE_HEADER, *CABLES], "Словарь": [MATERIAL_HEADER, *MATERIALS]},
    )
    files = {"kj": ("КЖ.xlsx", journal.read_bytes()), "dict": ("Словарь.xlsx", book.read_bytes())}
    job = client.post("/api/tools/ks-materials/jobs", files=files).json()
    assert job["status"] == "invalid"
    assert {"length.not_number", "ks.cable_not_found"} <= {i["code"] for i in job["issues"]}
