"""Сквозной сценарий «Перевода сигналов» через HTTP: книга с одним листом → таблица Signal / Eng / Ru."""

import io
from pathlib import Path

from fastapi.testclient import TestClient
from python_calamine import CalamineWorkbook

from app.main import create_app
from tests.conftest import write_kj_sheets


def test_full_flow(tmp_path: Path) -> None:
    client = TestClient(create_app())
    rows = [
        ["Signal", "Eng", "Ru"],
        ["DC_CB_2QS1"],
        ["DC_IEDs_1A9_Unknown", "old", "старый"],
        ["Date", "Date", "Дата"],
    ]
    path = write_kj_sheets(tmp_path / "signals.xlsx", {"Сигналы": rows})

    job = client.post(
        "/api/tools/signals/jobs", files={"signals": ("signals.xlsx", path.read_bytes())}
    ).json()
    # единственный лист выбирается сам
    assert (job["status"], job["inputs"]["signals"]["sheet"]) == ("ready", "Сигналы")
    assert [(i["code"], i["row"]) for i in job["issues"]] == [("signals.unknown", 3)]

    done = client.post(f"/api/jobs/{job['id']}/run").json()
    assert done["outputs"] == ["Сигналы. Перевод сигналов.xlsx"]
    content = client.get(f"/api/jobs/{job['id']}/files/{done['outputs'][0]}").content
    table = CalamineWorkbook.from_filelike(io.BytesIO(content)).get_sheet_by_index(0).to_python()
    assert table == [
        ["Signal", "Eng", "Ru"],
        ["DC_CB_2QS1", "DC\\CB\\2QS1", "ЩПТ\\СВ\\2QS1 отключение"],
        ["DC_IEDs_1A9_Unknown", "old", "старый"],
        ["Date", "Date", "Дата"],
    ]
