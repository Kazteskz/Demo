"""Скачивание пустых шаблонов входных файлов."""

import io
from urllib.parse import quote

import openpyxl
from fastapi.testclient import TestClient

from app.main import create_app
from app.tools.kj.sks_scheme import DIRECTORY_TEMPLATE


def test_download_directory_template() -> None:
    response = TestClient(create_app()).get("/api/tools/sks-scheme/templates/directory")
    assert response.status_code == 200
    assert quote(DIRECTORY_TEMPLATE) in response.headers["content-disposition"]
    workbook = openpyxl.load_workbook(io.BytesIO(response.content))
    assert workbook.sheetnames == ["Пояснения", "Помещения", "Шкафы"]


def test_input_without_template_is_404() -> None:
    client = TestClient(create_app())
    assert client.get("/api/tools/sks-scheme/templates/kj").status_code == 404
    assert client.get("/api/tools/nope/templates/kj").status_code == 404
