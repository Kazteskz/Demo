"""Состояние задания на диске: чтение во время записи, испорченный файл, длинные имена, сбой пересборки."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.infra.storage.jobs import JobStorage
from app.main import create_app
from app.services import jobs
from app.tools.kj.gks import GksTool
from tests.conftest import write_kj
from tests.domain.kj.test_gks import gks_rows


def test_state_is_read_while_written(tmp_path: Path) -> None:
    storage = JobStorage(tmp_path)
    job_id = storage.create()
    state = {"issues": ["строка"] * 2000}
    storage.write_state(job_id, state)
    with ThreadPoolExecutor(4) as pool:
        writes = [pool.submit(storage.write_state, job_id, state) for _ in range(200)]
        reads = [pool.submit(storage.read_state, job_id) for _ in range(200)]
        assert all(read.result() == state for read in reads)
        for write in writes:
            write.result()


def test_broken_state_is_explained(data_dir: Path) -> None:
    storage = JobStorage(data_dir / "jobs")
    job_id = storage.create()
    (storage.root / job_id / "job.json").write_text("", encoding="utf-8")
    response = TestClient(create_app()).get(f"/api/jobs/{job_id}")
    assert response.status_code == 404
    assert "повреждены" in response.json()["message"]


def test_too_long_name_is_explained(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*_: object) -> None:
        raise FileNotFoundError  # так Windows отвечает на путь длиннее 260 знаков

    monkeypatch.setattr(JobStorage, "save_input", fail)
    files = {"kj": ("Я" * 240 + ".xlsx", b"1")}
    response = TestClient(create_app()).post("/api/tools/gks/jobs", files=files)
    assert response.status_code == 400
    assert "Слишком длинное имя" in response.json()["message"]


def test_failed_rebuild_keeps_result(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client = TestClient(create_app())
    path = write_kj(tmp_path / "kj.xlsx", gks_rows(("NYCY", "3x1.5", 10, "")))
    job = client.post("/api/tools/gks/jobs", files={"kj": ("КЖ.xlsx", path.read_bytes())}).json()
    url = f"/api/jobs/{job['id']}"
    table = client.post(f"{url}/run").json()["outputs"][-1]
    edits = [{"sheet": "ГКС", "row": 2, "col": 4, "old": "", "text": "Завод"}]
    edited = client.post(f"{url}/files/{table}/cells", json={"edits": edits}).json()

    def fail(*_: object) -> None:
        raise RuntimeError

    monkeypatch.setattr(GksTool, "rebuild", fail)
    assert client.post(f"{url}/rebuild").status_code == 400
    assert client.get(url).json() == edited


def test_total_size_is_limited(monkeypatch: pytest.MonkeyPatch, data_dir: Path) -> None:
    monkeypatch.setattr(jobs, "MAX_TOTAL_BYTES", 10)
    files = [("estimates", (f"{n}.xlsx", b"123456")) for n in range(2)]
    response = TestClient(create_app()).post("/api/tools/cost-breakdown/jobs", files=files)
    assert response.status_code == 400
    assert "вместе больше 500 МБ" in response.json()["message"]
    assert not (data_dir / "jobs").exists()  # задание не создано
