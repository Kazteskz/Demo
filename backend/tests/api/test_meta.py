"""Тесты служебных HTTP-адресов и списка инструментов."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_meta() -> None:
    response = client.get("/api/meta")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_tools_list() -> None:
    response = client.get("/api/tools")
    assert response.status_code == 200
    assert isinstance(response.json(), list)
