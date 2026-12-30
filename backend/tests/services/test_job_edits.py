"""Правка таблицы результата в приложении: копия с правками, защита от чужих изменений, оформление."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.core.form_book import Fill, FormColumn, FormSheet, Formula
from app.infra.excel import read_preview, write_form_book
from app.infra.storage.jobs import JobStorage
from app.main import create_app
from app.services.jobs import Job, JobStatus

NAME, COPY = "ПС Тест. Сигналы из SAS.xlsx", "ПС Тест. Сигналы из SAS (правка).xlsx"


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


def make_job(data_dir: Path, tool_id: str = "sas-signals") -> str:
    """Выполненное задание с таблицей: список «ДА/НЕТ», текст, число и формула."""
    storage = JobStorage(data_dir / "jobs")
    job_id = storage.create()
    columns = [
        FormColumn("Переносить", 12, Fill.MANUAL, choices=["ДА", "НЕТ"]),
        FormColumn("Клемма", 9, Fill.AUTO, text=True),
        FormColumn("Длина", 9, Fill.AUTO),
        FormColumn("Формула", 9, Fill.FORMULA),
    ]
    rows = [["ДА", "=D00+W1", 5, Formula("=C2*2", 10)], ["НЕТ", "7", 1.5, None]]
    write_form_book(storage.output_dir(job_id) / NAME, [FormSheet("Сигналы", columns, rows, reserve=0)])
    job = Job(
        id=job_id,
        tool_id=tool_id,
        status=JobStatus.DONE,
        created_at=datetime.now(UTC),
        inputs={},
        issues=[],
        outputs=[NAME],
    )
    storage.write_state(job_id, job.model_dump(mode="json"))
    return job_id


def edit(row: int, col: int, old: str, text: str) -> dict[str, object]:
    """Правка ячейки листа «Сигналы»."""
    return {"sheet": "Сигналы", "row": row, "col": col, "old": old, "text": text}


def save(client: TestClient, job_id: str, *edits: dict[str, object], name: str = NAME):
    """Отправляет правки файла name."""
    return client.post(f"/api/jobs/{job_id}/files/{name}/cells", json={"edits": list(edits)})


def test_preview_tells_choices_and_formulas(data_dir: Path) -> None:
    path = JobStorage(data_dir / "jobs").output_dir(make_job(data_dir)) / NAME
    sheet = read_preview(path).sheets[0]
    assert [(c.top, c.left, c.bottom, c.right, c.values) for c in sheet.choices] == [
        (2, 1, 3, 1, ["ДА", "НЕТ"])
    ]
    assert [(f.row, f.col) for f in sheet.formulas] == [(2, 4)]


def test_edits_go_to_copy(client: TestClient, data_dir: Path) -> None:
    job_id = make_job(data_dir)
    folder = JobStorage(data_dir / "jobs").output_dir(job_id)
    before = (folder / NAME).read_bytes()
    response = save(
        client,
        job_id,
        edit(2, 1, "ДА", "НЕТ"),
        edit(2, 2, "=D00+W1", "=D00+A_Patch"),
        edit(3, 2, "7", "8"),
        edit(3, 3, "1,5", "2,25"),
        edit(2, 3, "5", ""),
    )
    job = response.json()
    assert (job["outputs"], job["edited"]) == ([NAME, COPY], {NAME: COPY})
    assert (folder / NAME).read_bytes() == before
    assert sorted(p.name for p in folder.iterdir()) == sorted([NAME, COPY])

    sheet = load_workbook(folder / COPY)["Сигналы"]
    assert [c.value for c in sheet[2]] == ["НЕТ", "=D00+A_PATCH", None, "=C2*2"]
    assert [c.data_type for c in sheet[2]][1::2] == ["s", "f"]  # код — текст, формула цела
    assert [c.value for c in sheet[3]] == ["НЕТ", "8", 2.25, None]  # текстовый столбец остаётся текстом
    source = load_workbook(folder / NAME)["Сигналы"]
    assert sheet["A2"].fill.fgColor.rgb == source["A2"].fill.fgColor.rgb
    assert sheet.freeze_panes == source.freeze_panes and sheet.auto_filter.ref == source.auto_filter.ref
    assert len(sheet.data_validations.dataValidation) == 1


def test_later_edits_accumulate(client: TestClient, data_dir: Path) -> None:
    job_id = make_job(data_dir)
    save(client, job_id, edit(2, 1, "ДА", "НЕТ"))
    save(client, job_id, edit(3, 1, "НЕТ", "ДА"), name=COPY)
    job = save(client, job_id, edit(3, 2, "7", "9")).json()  # со страницы, открытой до первой правки
    assert job["outputs"] == [NAME, COPY]
    sheet = load_workbook(JobStorage(data_dir / "jobs").output_dir(job_id) / COPY)["Сигналы"]
    assert [sheet["A2"].value, sheet["A3"].value, sheet["B3"].value] == ["НЕТ", "ДА", "9"]


def test_conflict_saves_nothing(client: TestClient, data_dir: Path) -> None:
    job_id = make_job(data_dir)
    save(client, job_id, edit(3, 2, "7", "8"))
    assert save(client, job_id, edit(3, 2, "7", "8")).status_code == 200  # повтор той же правки
    response = save(client, job_id, edit(2, 1, "ДА", "НЕТ"), edit(3, 2, "7", "9"))
    assert response.status_code == 400
    assert "B3 на листе «Сигналы» изменилась" in response.json()["message"]
    sheet = load_workbook(JobStorage(data_dir / "jobs").output_dir(job_id) / COPY)["Сигналы"]
    assert [sheet["A2"].value, sheet["B3"].value] == ["ДА", "8"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (edit(2, 4, "10", "1"), "формула"),
        (edit(2, 1, "ДА", "НЕТ") | {"sheet": "Другой"}, "нет листа"),
    ],
)
def test_impossible_edit(client: TestClient, data_dir: Path, change: dict[str, object], message: str) -> None:
    job_id = make_job(data_dir)
    response = save(client, job_id, change)
    assert response.status_code == 400 and message in response.json()["message"]
    assert client.get(f"/api/jobs/{job_id}").json()["outputs"] == [NAME]


def test_only_editable_tools(client: TestClient, data_dir: Path) -> None:
    response = save(client, make_job(data_dir, "ks-materials"), edit(2, 1, "ДА", "НЕТ"))
    assert response.status_code == 400 and "не правится" in response.json()["message"]
