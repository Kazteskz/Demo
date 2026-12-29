"""Обновление АГСК-3: проверка сайта, загрузка, ошибки. Сайт подменён, в интернет тесты не ходят."""

import gzip
import time
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.domain.tools.estimate.smeta_task.agsk import find_releases
from app.infra.web import WebError
from app.main import create_app
from app.services import agsk3 as service
from app.tools.estimate.agsk3 import (
    CODES_FILE,
    GROUPS_FILE,
    Edition,
    GroupList,
    current_agsk,
    current_codes_edition,
    current_groups,
    save_codes,
    save_groups,
)
from app.tools.estimate.smeta_task import load_catalogue

LINK = '<li><a href="https://drive.google.com/file/d/{id}/view?usp=drive_link">{text}</a></li>'
NEW = LINK.format(id="new-1", text="<b>АГСК-3</b> на&nbsp;15.01.2027 (январь)")
MIDDLE = LINK.format(id="mid", text="АГСК-3 на 05.01.2027")
OLD = LINK.format(id="old_1", text="АГСК-3 на 29.10.2026 (октябрь)")


class Site:
    """Поддельный сайт: страница, текст PDF, сколько раз спрашивали; error — сайт недоступен.

    full — файлы полных выпусков (по 20 кодов на группу), missing — файлы, которые не скачиваются.
    """

    def __init__(self) -> None:
        self.html = OLD
        self.groups = 1100
        self.pages = 0
        self.urls: list[str] = []
        self.error = False
        self.full: set[str] = set()
        self.missing: set[str] = set()

    def fetch_text(self, _: str) -> str:
        self.pages += 1
        if self.error:
            raise WebError("нет сети")
        return self.html

    def download(self, url: str, path: Path, _: int) -> None:
        self.urls.append(url)
        file_id = url.split("id=")[1].split("&")[0]
        if file_id in self.missing:
            raise WebError("нет файла")
        path.write_text(file_id)

    def read_text(self, path: Path) -> list[str]:
        file_id = path.read_text()
        day = "15 января" if file_id == "new-1" else "5 января"
        pages = [f"(по состоянию на {day} 2027 года)"]
        for i in range(self.groups):
            group = f"{100 + i // 900}-{100 + i % 900}"
            codes = (f"{group}-{n:04} Изделие {file_id}" for n in range(20 if file_id in self.full else 1))
            pages.append("\n".join([f"Группа {group}. Изделие", *codes]))
        return pages


@pytest.fixture
def site(monkeypatch: pytest.MonkeyPatch) -> Iterator[Site]:
    fake = Site()
    monkeypatch.setattr(service, "_state", service._State())
    monkeypatch.setattr(service, "fetch_text", fake.fetch_text)
    monkeypatch.setattr(service, "download", fake.download)
    monkeypatch.setattr(service, "read_pdf_text", fake.read_text)
    yield fake


def _finished() -> service.AgskStatus:
    """Состояние после окончания фоновой загрузки."""
    deadline = time.monotonic() + 10
    while (status := service.get_status()).updating:
        assert time.monotonic() < deadline
        time.sleep(0.01)
    return status


def test_latest_release_ignores_other_links_and_wrong_dates() -> None:
    other = LINK.format(id="x", text="Письмо на 01.02.2028")
    wrong = LINK.format(id="y", text="АГСК-3 на 32.13.2028")
    found = [(r.released, r.file_id) for r in find_releases(OLD + other + wrong + NEW)]
    assert found == [(date(2027, 1, 15), "new-1"), (date(2026, 10, 29), "old_1")]
    assert find_releases("<p>АГСК-3 на 15.01.2027</p>") == []


def test_site_is_asked_once_a_day(site: Site) -> None:
    first = service.get_status()
    service.get_status()
    assert (first.update_available, first.released, site.pages) == (False, date(2026, 10, 29), 1)
    site.html = NEW + OLD
    assert service.get_status(refresh=True).update_available
    assert site.pages == 2


def test_update_replaces_groups_used_by_tool(site: Site) -> None:
    site.html = NEW + OLD
    service.start_update()
    status = _finished()
    assert (status.released, status.groups, status.update_available) == (date(2027, 1, 15), 1100, False)
    assert "id=new-1&" in site.urls[0]
    catalogue, issues = load_catalogue(None)
    assert catalogue is not None
    assert (catalogue.edition, issues) == ("15 января 2027", [])
    assert catalogue.codes_edition == "7 сентября 2026"  # выпуск краткий: полные коды — прежние
    assert {"243-121-0606", "100-100-0000"} <= catalogue.codes.keys()
    service.start_update()  # нового нет — второй раз не скачивается
    assert len(site.urls) == 1


@pytest.mark.parametrize("groups", [0, 10])
def test_wrong_pdf_keeps_previous_catalogue(site: Site, groups: int) -> None:
    site.html, site.groups = NEW, groups
    service.start_update()
    status = _finished()
    assert status.error and "не распознаны" in status.error
    assert (status.released, status.update_available) == (date(2026, 10, 29), True)
    assert service.get_status(refresh=True).error is None


def test_unexpected_failure_is_reported(site: Site, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*_: object) -> None:
        raise RuntimeError("диск заполнен")

    site.html = NEW
    monkeypatch.setattr(service, "save_groups", broken)
    service.start_update()
    status = _finished()
    assert status.error and "Не удалось скачать" in status.error


def test_api_without_internet(site: Site) -> None:
    client = TestClient(create_app())
    site.error = True
    status = client.get("/api/agsk3").json()
    assert "sana2015.kz" in status["error"]
    assert (status["latest"], status["update_available"]) == (None, False)
    response = client.post("/api/agsk3/update")
    assert response.status_code == 502
    assert "sana2015.kz" in response.json()["message"]


def test_changed_site_is_reported(site: Site) -> None:
    site.html = "<p>Новый сайт</p>"
    status = service.get_status()
    assert status.error and "сайт изменился" in status.error


def test_full_issue_replaces_codes(site: Site) -> None:
    site.html, site.full = NEW + OLD, {"new-1"}
    service.start_update()
    assert _finished().codes_released == date(2027, 1, 15)
    assert "243-121-0606" not in current_agsk().codes  # кода нет в новом полном выпуске


def test_full_issue_between_brief_ones_is_found(site: Site) -> None:
    site.html, site.full = NEW + MIDDLE + OLD, {"mid"}
    service.start_update()
    status = _finished()
    assert (status.released, status.codes_released) == (date(2027, 1, 15), date(2027, 1, 5))
    codes = current_agsk().codes
    assert (codes["100-100-0000"], codes["100-100-0019"]) == ("Изделие new-1", "Изделие mid")


def test_missing_issue_between_is_reported(site: Site) -> None:
    site.html, site.missing = NEW + MIDDLE + OLD, {"mid"}
    service.start_update()
    status = _finished()
    assert status.released == date(2027, 1, 15)
    assert status.error and "05.01.2027" in status.error


def test_builtin_used_when_newer_or_file_broken(data_dir: Path) -> None:
    old = Edition("1 января 2020", date(2020, 1, 1))
    save_groups(GroupList(old, {"243-121": "Старое"}), "")
    save_codes(old, {}, "")
    assert current_groups().edition.released == date(2026, 10, 29)
    assert current_codes_edition().released == date(2026, 9, 7)
    folder = data_dir / "catalogues"
    (folder / GROUPS_FILE).write_text("{", encoding="utf-8")
    (folder / CODES_FILE).write_bytes(b"not gzip")
    assert current_agsk().check("243-121-0606").name.startswith("Кабель силовой")


def test_broken_codes_after_good_header(data_dir: Path) -> None:
    folder = data_dir / "catalogues"
    folder.mkdir(parents=True)
    header = '{"edition": "x", "released": "2030-01-01"}\n{'
    (folder / CODES_FILE).write_bytes(gzip.compress(header.encode()))
    assert current_agsk().codes_edition == "7 сентября 2026"
