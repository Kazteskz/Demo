"""Раскладка затрат через HTTP: несколько файлов в одном поле, параметры запуска и пересчёт."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import write_kj_sheets
from tests.domain.estimate.test_cost_breakdown import DEMOLITION, ELECTRIC, form4

URL = "/api/tools/cost-breakdown/jobs"


def _upload(client: TestClient, tmp_path: Path):
    """Две сметы в двух файлах в поле «estimates»."""
    a = write_kj_sheets(tmp_path / "a.xlsx", {"1": form4("1", "Электрика", 1600, ELECTRIC)})
    b = write_kj_sheets(tmp_path / "b.xlsx", {"2": form4("2", "Демонтаж", 60, DEMOLITION)})
    return client.post(
        URL,
        files=[("estimates", ("a.xlsx", a.read_bytes())), ("estimates", ("b.xlsx", b.read_bytes()))],
    )


def test_full_flow_with_params(tmp_path: Path) -> None:
    client = TestClient(create_app())
    job = _upload(client, tmp_path).json()
    assert (job["status"], job["issues"]) == ("ready", [])
    assert job["inputs"]["estimates"]["filenames"] == ["a.xlsx", "b.xlsx"]

    missing = client.post(f"/api/jobs/{job['id']}/run")
    assert missing.status_code == 400
    assert "Общеплощадочные затраты" in missing.json()["message"]

    wrong = client.post(f"/api/jobs/{job['id']}/run", json={"params": {"site_overhead": 150}})
    assert wrong.status_code == 400
    assert "не больше 100" in wrong.json()["message"]

    done = client.post(f"/api/jobs/{job['id']}/run", json={"params": {"site_overhead": 8.4}}).json()
    assert done["status"] == "done"
    assert done["outputs"] == ["Раскладка затрат.xlsx"]
    assert done["params"] == {
        "site_overhead": 8.4,
        "profit": 5,
        "contingency": 3,
        "index": 1,
        "vat": 16,
    }

    # Вкладка, открытая до обновления программы, присылает уже удалённый параметр — он пропускается
    stale = {"site_overhead": 7.3, "commissioning": 0}
    again = client.post(f"/api/jobs/{job['id']}/run", json={"params": stale}).json()
    assert "commissioning" not in again["params"]
    assert again["params"]["site_overhead"] == 7.3
    response = client.get(f"/api/jobs/{job['id']}/files/Раскладка затрат.xlsx")
    assert response.status_code == 200


def test_tool_in_estimate_section() -> None:
    client = TestClient(create_app())
    tool = next(t for t in client.get("/api/tools").json() if t["id"] == "cost-breakdown")
    assert tool["section"] == "estimate"
    assert tool["inputs"][0]["multiple"] is True
    assert tool["params"][0]["key"] == "site_overhead"


def test_same_filename_twice_rejected(tmp_path: Path) -> None:
    client = TestClient(create_app())
    a = write_kj_sheets(tmp_path / "a.xlsx", {"1": form4("1", "Электрика", 1600, ELECTRIC)})
    response = client.post(
        URL, files=[("estimates", ("a.xlsx", a.read_bytes())), ("estimates", ("a.xlsx", a.read_bytes()))]
    )
    assert response.status_code == 400
    assert "одинаковым именем" in response.json()["message"]


def test_several_files_in_single_input_rejected(tmp_path: Path) -> None:
    client = TestClient(create_app())
    data = b"x"
    response = client.post(
        "/api/tools/sks-cable/jobs", files=[("kj", ("a.xlsx", data)), ("kj", ("b.xlsx", data))]
    )
    assert response.status_code == 400
    assert "нужен один файл" in response.json()["message"]
