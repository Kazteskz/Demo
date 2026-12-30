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

    note = job["options"]["notes"][0]
    assert note == {"value": "Без примечания", "label": "Без примечания — 2"}
    assert job["defaults"] == {"notes": "Без примечания"}

    done = client.post(f"/api/jobs/{job['id']}/run").json()
    drawing, table = f"{NEW_SHEET} ГКС.dxf", f"{NEW_SHEET} ГКС.xlsx"
    assert (done["outputs"], done["notes"]) == ([drawing, table], ["Строк на листе А3: 3 из 31."])
    content = client.get(f"/api/jobs/{job['id']}/files/{table}").content
    rows = CalamineWorkbook.from_filelike(io.BytesIO(content)).get_sheet_by_index(0).to_python()
    assert rows[1] == [1.0, "NYCY 3x1,5", "", "", 12.5, ""]

    # Правка таблицы → чертёж устарел → пересборка
    url = f"/api/jobs/{job['id']}"
    assert client.post(f"{url}/rebuild").status_code == 400  # правок ещё нет
    edits = [{"sheet": "ГКС", "row": 2, "col": 4, "old": "", "text": "Завод"}]
    edited = client.post(f"{url}/files/{table}/cells", json={"edits": edits}).json()
    copy = f"{NEW_SHEET} ГКС (правка).xlsx"
    assert (edited["stale"], edited["outputs"]) == (True, [drawing, table, copy])
    rebuilt = client.post(f"{url}/rebuild").json()
    assert (rebuilt["stale"], rebuilt["outputs"]) == (False, [table, copy, drawing])
    assert rebuilt["notes"] == done["notes"]
    assert "\nЗавод\n" in client.get(f"{url}/files/{drawing}").content.decode().replace("\r", "")
    assert client.get(f"{url}/files/{drawing}/drawing").status_code == 200

    # Пересчёт с другими параметрами сбрасывает правки
    again = client.post(f"{url}/run", json={"params": {"title": 1}}).json()
    assert (again["stale"], again["outputs"], again["edited"]) == (False, [drawing, table], {})


def test_choice_is_checked(tmp_path: Path) -> None:
    client = TestClient(create_app())
    path = write_kj(tmp_path / "kj.xlsx", gks_rows(("NYCY", "3x1.5", 10, "")))
    job = client.post("/api/tools/gks/jobs", files={"kj": ("kj.xlsx", path.read_bytes())}).json()
    for params in ({"notes": ""}, {"notes": "Другое"}, {"title": 5}, {"hide_509427": 1, "notes": "Нет"}):
        response = client.post(f"/api/jobs/{job['id']}/run", json={"params": params})
        assert response.status_code == 400
