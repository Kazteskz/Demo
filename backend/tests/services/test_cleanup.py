"""Автоочистка заданий: что удаляется через две недели, а что остаётся."""

import os
import time
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.infra.storage.jobs import JobStorage
from app.main import create_app
from app.services import cleanup
from app.services.cleanup import remove_old_jobs


def make_job(data_dir: Path, days: float, state: bool = True) -> Path:
    """Задание с файлом, которое последний раз меняли days дней назад; state=False — без job.json."""
    storage = JobStorage(data_dir / "jobs")
    job_id = storage.create()
    storage.save_input(job_id, "kj", "КЖ.xlsx", b"x")
    folder = data_dir / "jobs" / job_id
    if state:
        storage.write_state(job_id, {"id": job_id})
    changed = time.time() - timedelta(days=days).total_seconds()
    os.utime(folder / "job.json" if state else folder, (changed, changed))
    return folder


def test_only_old_jobs_removed(data_dir: Path) -> None:
    old, fresh = make_job(data_dir, 14.1), make_job(data_dir, 13.9)
    abandoned, uploading = make_job(data_dir, 15, state=False), make_job(data_dir, 0, state=False)
    assert remove_old_jobs() == 2
    assert not old.exists() and not abandoned.exists()
    assert (fresh / "input" / "kj" / "КЖ.xlsx").is_file() and uploading.is_dir()


def test_foreign_folders_untouched(data_dir: Path) -> None:
    foreign = data_dir / "jobs" / "мои файлы"
    foreign.mkdir(parents=True)
    os.utime(foreign, (0, 0))
    assert remove_old_jobs() == 0
    assert foreign.is_dir()


def test_no_jobs_folder_yet() -> None:
    assert remove_old_jobs() == 0


def test_busy_job_kept_whole_until_next_time(data_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    busy, other = make_job(data_dir, 20), make_job(data_dir, 20)
    rename = Path.rename

    def refuse(self: Path, target: Path) -> Path:
        if self == busy:
            raise PermissionError("файл открыт")
        return rename(self, target)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "rename", refuse)
        assert remove_old_jobs() == 1
    assert (busy / "input" / "kj" / "КЖ.xlsx").is_file() and not other.exists()
    assert remove_old_jobs() == 1


def test_leftovers_of_interrupted_removal_removed(data_dir: Path) -> None:
    folder = make_job(data_dir, 0)
    leftover = folder.rename(folder.with_name(folder.name + ".deleted"))
    remove_old_jobs()
    assert not leftover.exists()


def test_server_cleans_on_start(data_dir: Path) -> None:
    old = make_job(data_dir, 30)
    with TestClient(create_app()):
        deadline = time.monotonic() + 5
        while old.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
    assert not old.exists()


def test_failure_does_not_stop_server(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail() -> int:
        raise OSError("диск недоступен")

    monkeypatch.setattr(cleanup, "remove_old_jobs", fail)
    with TestClient(create_app()) as client:
        assert client.get("/api/meta").status_code == 200
