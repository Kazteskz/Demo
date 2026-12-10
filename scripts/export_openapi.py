"""Сохраняет схему OpenAPI бэкенда в файл (для генерации типов фронтенда).

Запуск: uv run --project backend python scripts/export_openapi.py frontend/openapi.json
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.main import app  # noqa: E402

Path(sys.argv[1]).write_text(json.dumps(app.openapi(), ensure_ascii=False, indent=2), encoding="utf-8")
