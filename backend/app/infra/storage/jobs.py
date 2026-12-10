"""Хранилище заданий на диске: data/jobs/<id>/{input/, output/, job.json}. БД для заданий не нужна."""

import json
import re
import unicodedata
import uuid
from pathlib import Path
from typing import Any

_JOB_ID_RE = re.compile(r"^[0-9a-f]{32}$")


class JobStorage:
    """Папки заданий внутри root. id — uuid4.hex; всё, что приходит снаружи, проверяется."""

    def __init__(self, root: Path) -> None:
        """root — data/jobs; создаётся при первом задании."""
        self.root = root

    def create(self) -> str:
        """Создаёт пустое задание с папками input/ и output/; возвращает id."""
        job_id = uuid.uuid4().hex
        for sub in ("input", "output"):
            (self.root / job_id / sub).mkdir(parents=True)
        return job_id

    def exists(self, job_id: str) -> bool:
        """Есть ли задание; некорректный id (попытка выйти из папки и т.п.) — False."""
        return bool(_JOB_ID_RE.match(job_id)) and (self.root / job_id / "job.json").is_file()

    def input_dir(self, job_id: str) -> Path:
        """Папка входных файлов задания."""
        return self._job_dir(job_id) / "input"

    def output_dir(self, job_id: str) -> Path:
        """Папка результатов задания."""
        return self._job_dir(job_id) / "output"

    def save_input(self, job_id: str, filename: str, content: bytes) -> Path:
        """Сохраняет загруженный файл под его исходным именем (без пути); возвращает путь."""
        path = self.input_dir(job_id) / safe_filename(filename)
        path.write_bytes(content)
        return path

    def output_file(self, job_id: str, filename: str) -> Path | None:
        """Путь к готовому файлу задания или None, если такого нет."""
        path = self.output_dir(job_id) / safe_filename(filename)
        return path if path.is_file() else None

    def write_state(self, job_id: str, state: dict[str, Any]) -> None:
        """Сохраняет состояние задания в job.json."""
        (self._job_dir(job_id) / "job.json").write_text(
            json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def read_state(self, job_id: str) -> dict[str, Any]:
        """Читает состояние задания из job.json."""
        return json.loads((self._job_dir(job_id) / "job.json").read_text(encoding="utf-8"))

    def _job_dir(self, job_id: str) -> Path:
        """Папка задания; некорректный id — ValueError (защита от путей вида ../..)."""
        if not _JOB_ID_RE.match(job_id):
            raise ValueError(f"Некорректный id задания: {job_id!r}")
        return self.root / job_id


def safe_filename(filename: str) -> str:
    """Только имя файла без каталогов и управляющих символов, в NFC (macOS присылает NFD); пустое — «file»."""
    name = Path(unicodedata.normalize("NFC", filename).replace("\\", "/")).name
    name = re.sub(r"[\x00-\x1f]", "", name).strip()
    return name if name not in ("", ".", "..") else "file"
