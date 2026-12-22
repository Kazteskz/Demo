"""Сквозной сценарий «Проверка КЖ» через HTTP: два файла → проверка → запуск → два результата."""

import io
from pathlib import Path

import openpyxl
from fastapi.testclient import TestClient
from python_calamine import CalamineWorkbook

from app.main import create_app
from tests.conftest import NEW_SHEET, kj_rows, write_kj, write_kj_sheets

OLD_NAME = "ПС Тест. Кабельный журнал. Ред 3.xlsx"
NEW_NAME = "ПС Тест. Кабельный журнал. Ред 4.xlsx"


def upload(client: TestClient, old: Path, new: Path, names: tuple[str, str] = (OLD_NAME, NEW_NAME)):
    """Создаёт задание kj-compare из старого и нового КЖ."""
    files = {"old": (names[0], old.read_bytes()), "new": (names[1], new.read_bytes())}
    return client.post("/api/tools/kj-compare/jobs", files=files)


def test_full_flow(tmp_path: Path) -> None:
    client = TestClient(create_app())
    old = write_kj(
        tmp_path / "old.xlsx", kj_rows(("=K1", "=D01+U1", "=X00+W1"), ("=K2", "=D02+U1", "=X00+W1"))
    )
    new = write_kj(
        tmp_path / "new.xlsx", kj_rows(("=K1", "=D01+U2", "=X00+W1"), ("=K3", "=D03+U1", "=X00+W1"))
    )

    job = upload(client, old, new).json()
    assert (job["status"], job["issues"]) == ("ready", [])

    done = client.post(f"/api/jobs/{job['id']}/run").json()
    assert done["outputs"] == ["ПС Тест. Кабельный журнал. Ред 5.xlsx", "ПС Тест. Шкафы. Ошибки.xlsx"]

    kj = client.get(f"/api/jobs/{job['id']}/files/{done['outputs'][0]}")
    ws = openpyxl.load_workbook(io.BytesIO(kj.content))[NEW_SHEET]
    filled = {c.coordinate for row in ws.iter_rows() for c in row if c.fill.fill_type == "solid"}
    assert filled == {"F3", "B4"}  # изменённый «Откуда» у K1 и номер нового кабеля K3

    errors = client.get(f"/api/jobs/{job['id']}/files/{done['outputs'][1]}")
    rows = CalamineWorkbook.from_filelike(io.BytesIO(errors.content)).get_sheet_by_index(0).to_python()
    assert rows == [
        ["Строка", "№ кабеля", "Ошибка"],
        ["4", "=K2", "Кабель удален"],
        ["4", "=K3", "Новый кабель"],
    ]


def test_same_file_names_are_not_mixed(tmp_path: Path) -> None:
    client = TestClient(create_app())
    old = write_kj(tmp_path / "old.xlsx", kj_rows(("=K1", "=D01+U1", "=X00+W1")))
    new = write_kj(tmp_path / "new.xlsx", kj_rows(("=K2", "=D01+U1", "=X00+W1")))

    job = upload(client, old, new, names=(NEW_NAME, NEW_NAME)).json()
    done = client.post(f"/api/jobs/{job['id']}/run").json()

    errors = client.get(f"/api/jobs/{job['id']}/files/{done['outputs'][1]}")
    rows = CalamineWorkbook.from_filelike(io.BytesIO(errors.content)).get_sheet_by_index(0).to_python()
    assert rows[1:] == [["3", "=K1", "Кабель удален"], ["3", "=K2", "Новый кабель"]]


def test_errors_are_tagged_with_file(tmp_path: Path) -> None:
    client = TestClient(create_app())
    old = write_kj(tmp_path / "old.xlsx", kj_rows(("=K1", "=Е01+U1", "=X00+W1")))  # кириллическая «Е»
    new = write_kj(tmp_path / "new.xlsx", kj_rows(("=K1", "=D01+U1", "=X00+W1")))

    job = upload(client, old, new).json()
    assert job["status"] == "invalid"
    assert [(i["file"], i["code"]) for i in job["issues"]] == [("Старый КЖ", "endpoint.cyrillic")]


def test_swapped_files_warn(tmp_path: Path) -> None:
    client = TestClient(create_app())
    kj = write_kj(tmp_path / "kj.xlsx", kj_rows(("=K1", "=D01+U1", "=X00+W1")))

    job = upload(client, kj, kj, names=(NEW_NAME, OLD_NAME)).json()
    assert job["status"] == "ready"
    assert [i["code"] for i in job["issues"]] == ["compare.revision_order"]


def test_sheets_are_chosen_per_file(tmp_path: Path) -> None:
    client = TestClient(create_app())
    removed = "Демонтируемый кабель"
    rows = kj_rows(("=K1", "=D01+U1", "=X00+W1"))
    old = write_kj_sheets(
        tmp_path / "old.xlsx", {NEW_SHEET: rows, removed: kj_rows(("=K7", "=D07+U1", "=X00+W1"))}
    )
    new = write_kj_sheets(tmp_path / "new.xlsx", {NEW_SHEET: rows, removed: rows})

    job = upload(client, old, new).json()
    assert {k: v["sheet"] for k, v in job["inputs"].items()} == {"old": NEW_SHEET, "new": NEW_SHEET}
    assert job["inputs"]["old"]["sheets"] == [NEW_SHEET, removed]

    job = client.post(
        f"/api/jobs/{job['id']}/sheets", json={"sheets": {"old": removed, "new": removed}}
    ).json()
    assert job["status"] == "ready"
    done = client.post(f"/api/jobs/{job['id']}/run").json()
    assert done["outputs"][1] == f"ПС Тест. Шкафы. Ошибки ({removed}).xlsx"

    errors = client.get(f"/api/jobs/{job['id']}/files/{done['outputs'][1]}")
    rows_out = CalamineWorkbook.from_filelike(io.BytesIO(errors.content)).get_sheet_by_index(0).to_python()
    assert rows_out[1:] == [["3", "=K7", "Кабель удален"], ["3", "=K1", "Новый кабель"]]
