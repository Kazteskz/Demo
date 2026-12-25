"""Сквозной сценарий через HTTP: загрузка КЖ → проверка → запуск → скачивание результата."""

import io
import unicodedata
from pathlib import Path

from fastapi.testclient import TestClient
from python_calamine import CalamineWorkbook

from app.main import create_app
from tests.conftest import NEW_SHEET, kj_rows, write_kj, write_kj_sheets

KJ_NAME = "ПС Тест. Кабельный журнал. Ред 3.xlsx"


def upload(client: TestClient, path: Path, name: str = KJ_NAME):
    """Загружает файл как вход «kj» инструмента sks-cable."""
    return client.post("/api/tools/sks-cable/jobs", files={"kj": (name, path.read_bytes())})


def test_full_flow(tmp_path: Path) -> None:
    client = TestClient(create_app())
    path = write_kj(tmp_path / KJ_NAME, kj_rows(("(=D00-W1*)", "Шкаф №1\n=D03+U1-F1", "=X00+W1-B1")))

    job = upload(client, path).json()
    assert (job["status"], job["issues"]) == ("ready", [])

    done = client.post(f"/api/jobs/{job['id']}/run").json()
    assert done["outputs"] == ["ПС Тест. Кабель для СКС. Ред 3.xlsx"]

    response = client.get(f"/api/jobs/{job['id']}/files/{done['outputs'][0]}")
    assert response.status_code == 200
    rows = CalamineWorkbook.from_filelike(io.BytesIO(response.content)).get_sheet_by_index(0).to_python()
    assert rows == [["№ кабеля", "Откуда", "Куда"], ["=D00-W1*", "=X00+W1", "=D03+U1"]]


def test_job_with_files_in_common_folder_still_runs(tmp_path: Path, data_dir: Path) -> None:
    client = TestClient(create_app())
    path = write_kj(tmp_path / KJ_NAME, kj_rows(("=A1", "=D03+U1", "=X00+W1")))
    job = upload(client, path).json()
    # Задание прежней версии: файлы лежали прямо в input/, без папки входа
    folder = data_dir / "jobs" / job["id"] / "input"
    (folder / "kj" / KJ_NAME).rename(folder / KJ_NAME)
    (folder / "kj").rmdir()

    assert client.post(f"/api/jobs/{job['id']}/run").json()["status"] == "done"


def test_errors_block_run(tmp_path: Path) -> None:
    client = TestClient(create_app())
    path = write_kj(tmp_path / KJ_NAME, kj_rows(("=A1", "=Е10+U1", "=X00+W1")))  # русская «Е»

    job = upload(client, path).json()
    assert job["status"] == "invalid"
    assert [i["code"] for i in job["issues"]] == ["endpoint.cyrillic"]

    response = client.post(f"/api/jobs/{job['id']}/run")
    assert response.status_code == 400
    assert "исправьте ошибки" in response.json()["message"]


def test_wrong_format(tmp_path: Path) -> None:
    client = TestClient(create_app())
    path = tmp_path / "журнал.xls"
    path.write_bytes(b"old excel")
    job = upload(client, path, name="журнал.xls").json()
    assert [i["code"] for i in job["issues"]] == ["file.format"]


def test_missing_file() -> None:
    client = TestClient(create_app())
    response = client.post("/api/tools/sks-cable/jobs", files={"other": ("a.xlsx", b"x")})
    assert response.status_code == 400
    assert "Кабельный журнал" in response.json()["message"]


def test_bad_job_id_and_path_traversal() -> None:
    client = TestClient(create_app())
    assert client.get("/api/jobs/not-a-job").status_code == 404
    assert client.get("/api/jobs/..%2F..%2Fetc").status_code == 404
    assert client.get("/api/jobs/" + "0" * 32 + "/files/..%2F..%2Fjob.json").status_code == 404


def test_nfd_upload_name(tmp_path: Path) -> None:
    """Загрузка из браузера на macOS: имя в NFD не должно давать предупреждение об имени."""
    client = TestClient(create_app())
    path = write_kj(tmp_path / KJ_NAME, kj_rows(("=A1", "=X00+W1", "=D01+U1")))
    job = upload(client, path, name=unicodedata.normalize("NFD", KJ_NAME)).json()
    assert job["issues"] == []
    assert unicodedata.is_normalized("NFC", job["inputs"]["kj"]["filename"])


OLD_SHEET = "Демонтируемый кабель"


def test_default_sheet_selected_and_switch(tmp_path: Path) -> None:
    """Сразу выбран «Вновь прокладываемый кабель»; смена листа перепроверяет файл."""
    client = TestClient(create_app())
    path = write_kj_sheets(
        tmp_path / KJ_NAME,
        {
            NEW_SHEET: kj_rows(("=N1", "=X00+W1", "=D01+U1")),
            OLD_SHEET: kj_rows(("=O1", "=Е10+U1", "=D01+U1")),  # русская «Е»
        },
    )
    job = upload(client, path).json()
    assert job["inputs"]["kj"]["sheets"] == [NEW_SHEET, OLD_SHEET]
    assert (job["inputs"]["kj"]["sheet"], job["status"]) == (NEW_SHEET, "ready")

    job = client.post(f"/api/jobs/{job['id']}/sheets", json={"sheets": {"kj": OLD_SHEET}}).json()
    assert (job["inputs"]["kj"]["sheet"], job["status"]) == (OLD_SHEET, "invalid")
    assert job["issues"][0]["sheet"] == OLD_SHEET

    job = client.post(f"/api/jobs/{job['id']}/sheets", json={"sheets": {"kj": NEW_SHEET}}).json()
    assert job["status"] == "ready"
    done = client.post(f"/api/jobs/{job['id']}/run").json()
    assert done["outputs"] == ["ПС Тест. Кабель для СКС. Ред 3.xlsx"]


def test_other_sheet_output_name(tmp_path: Path) -> None:
    """Результат по не основному листу содержит имя листа."""
    client = TestClient(create_app())
    path = write_kj_sheets(
        tmp_path / KJ_NAME,
        {NEW_SHEET: kj_rows(), OLD_SHEET: kj_rows(("=O1", "=X00+W1", "=D01+U1"))},
    )
    job = upload(client, path).json()
    client.post(f"/api/jobs/{job['id']}/sheets", json={"sheets": {"kj": OLD_SHEET}})
    done = client.post(f"/api/jobs/{job['id']}/run").json()
    assert done["outputs"] == [f"ПС Тест. Кабель для СКС ({OLD_SHEET}). Ред 3.xlsx"]


def test_no_default_sheet_asks_to_choose(tmp_path: Path) -> None:
    """Нет листа по умолчанию и листов несколько — лист не выбран, ошибка просит выбрать; после выбора
    всё работает."""
    client = TestClient(create_app())
    rows = kj_rows(("=A1", "=X00+W1", "=D01+U1"))
    path = write_kj_sheets(tmp_path / KJ_NAME, {"Кабели": rows, "Прочее": rows})
    job = upload(client, path).json()
    assert job["inputs"]["kj"]["sheet"] is None
    assert [i["code"] for i in job["issues"]] == ["file.no_sheet"]

    job = client.post(f"/api/jobs/{job['id']}/sheets", json={"sheets": {"kj": "Кабели"}}).json()
    assert (job["status"], job["issues"]) == ("ready", [])


def test_single_sheet_is_selected(tmp_path: Path) -> None:
    client = TestClient(create_app())
    path = write_kj(tmp_path / KJ_NAME, kj_rows(("=A1", "=X00+W1", "=D01+U1")), sheet="Кабели")
    job = upload(client, path).json()
    assert (job["inputs"]["kj"]["sheet"], job["status"]) == ("Кабели", "ready")


def test_unknown_sheet_rejected(tmp_path: Path) -> None:
    client = TestClient(create_app())
    job = upload(client, write_kj(tmp_path / KJ_NAME, kj_rows())).json()
    response = client.post(f"/api/jobs/{job['id']}/sheets", json={"sheets": {"kj": "Нет такого"}})
    assert response.status_code == 400
    assert "нет листа" in response.json()["message"]


def test_preview_and_inline(tmp_path: Path) -> None:
    client = TestClient(create_app())
    path = write_kj(tmp_path / KJ_NAME, kj_rows(("=D00-W1*", "=D03+U1", "=X00+W1")))
    job = upload(client, path).json()
    name = client.post(f"/api/jobs/{job['id']}/run").json()["outputs"][0]
    url = f"/api/jobs/{job['id']}/files/{name}"

    sheet = client.get(f"{url}/preview").json()["sheets"][0]
    assert [[c["text"] for c in r["cells"]] for r in sheet["rows"]] == [
        ["№ кабеля", "Откуда", "Куда"],
        ["=D00-W1*", "=X00+W1", "=D03+U1"],
    ]
    assert sheet["header_row"] == 1
    assert client.get(url).headers["content-disposition"].startswith("attachment")
    assert client.get(url, params={"inline": True}).headers["content-disposition"].startswith("inline")
    assert client.get(f"/api/jobs/{job['id']}/files/нет.xlsx/preview").status_code == 404


def test_same_name_in_other_case(tmp_path: Path) -> None:
    """В Windows «А.xlsx» и «а.xlsx» — один файл: второй молча затёр бы первый."""
    content = write_kj(tmp_path / KJ_NAME, kj_rows(("=D00-W1*", "=D03+U1", "=X00+W1"))).read_bytes()
    files = [("estimates", ("Смета.xlsx", content)), ("estimates", ("смета.xlsx", content))]
    response = TestClient(create_app()).post("/api/tools/cost-breakdown/jobs", files=files)
    assert response.status_code == 400
    assert "одинаковым именем" in response.json()["message"]
