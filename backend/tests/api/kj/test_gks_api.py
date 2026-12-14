"""Сквозной сценарий «ГКС» через HTTP: КЖ → спецификация «<лист> ГСИКБ.xlsx»."""

import io
from pathlib import Path

from fastapi.testclient import TestClient
from python_calamine import CalamineWorkbook

from app.main import create_app
from tests.conftest import NEW_SHEET, write_kj
from tests.domain.kj.test_gks import gks_rows


def test_full_flow(tmp_path: Path) -> None:
    client = TestClient(create_app())
    path = write_kj(tmp_path / "kj.xlsx", gks_rows(("NYCY", "3x1.5", 10, ""), ("NYCY", "3x1.5", 2.5, "")))

    job = client.post("/api/tools/gks/jobs", files={"kj": ("Любое имя.xlsx", path.read_bytes())}).json()
    assert (job["status"], job["issues"], job["inputs"]["kj"]["sheet"]) == ("ready", [], NEW_SHEET)

    done = client.post(f"/api/jobs/{job['id']}/run").json()
    assert done["outputs"] == [f"{NEW_SHEET} ГСИКБ.xlsx"]
    content = client.get(f"/api/jobs/{job['id']}/files/{done['outputs'][0]}").content
    rows = CalamineWorkbook.from_filelike(io.BytesIO(content)).get_sheet_by_index(0).to_python()
    assert rows[1] == [1.0, "NYCY 3x1,5", "", "", 12.5, 1.0]
