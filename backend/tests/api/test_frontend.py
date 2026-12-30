"""Раздача собранного фронтенда: типы файлов не зависят от реестра Windows, выйти за пределы dist нельзя."""

import mimetypes
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Приложение с фронтендом из двух файлов; рядом с dist лежит посторонний файл."""
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("главная", encoding="utf-8")
    (dist / "app.js").write_text("1", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("секрет", encoding="utf-8")
    monkeypatch.setenv("APP_FRONTEND_DIST", str(dist))
    get_settings.cache_clear()
    mimetypes.add_type("text/plain", ".js")  # так бывает в реестре Windows
    return TestClient(create_app())


def test_js_type(client: TestClient) -> None:
    assert client.get("/app.js").headers["content-type"].startswith("text/javascript")


@pytest.mark.parametrize("path", ["/tools/sks-cable", "/..%2Fsecret.txt", "/%2F%2Fserver%2Fshare%2Fx"])
def test_other_paths_give_index(client: TestClient, path: str) -> None:
    assert client.get(path).text == "главная"


def test_page_is_not_cached_and_old_script_is_404(client: TestClient) -> None:
    assert client.get("/kj").headers["cache-control"] == "no-cache"
    assert client.get("/assets/index-old.js").status_code == 404
