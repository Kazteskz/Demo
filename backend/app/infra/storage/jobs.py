"""Хранилище заданий на диске: data/jobs/<id>/{input/<вход>/, output/, job.json}. БД для заданий не нужна."""

import json
import logging
import re
import shutil
import unicodedata
import uuid
from datetime import datetime
from pathlib import Path
from threading import Lock
from typing import Any

from app.core.filenames import safe_name

log = logging.getLogger(__name__)

_JOB_ID_RE = re.compile(r"^[0-9a-f]{32}$")
# Запись job.json начинается с очистки файла: чтение в этот миг из другого потока увидело бы пустой
_state_lock = Lock()
_DELETED = ".deleted"  # окончание имени папки, которую начали удалять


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

    def input_dir(self, job_id: str, key: str) -> Path:
        """Папка файлов входа key (ToolInput.key): своя у каждого, чтобы одинаковые имена не затирались.

        У заданий прежних версий папок входов нет — файлы лежат прямо в input/.
        """
        root = self._job_dir(job_id) / "input"
        folder = root / key
        return folder if folder.is_dir() else root

    def output_dir(self, job_id: str) -> Path:
        """Папка результатов задания."""
        return self._job_dir(job_id) / "output"

    def save_input(self, job_id: str, key: str, filename: str, content: bytes) -> Path:
        """Сохраняет файл входа key под его исходным именем (без пути); возвращает путь."""
        folder = self._job_dir(job_id) / "input" / key
        folder.mkdir(exist_ok=True)
        path = folder / safe_filename(filename)
        path.write_bytes(content)
        return path

    def output_file(self, job_id: str, filename: str) -> Path | None:
        """Путь к готовому файлу задания или None, если такого нет."""
        path = self.output_dir(job_id) / safe_filename(filename)
        return path if path.is_file() else None

    def write_state(self, job_id: str, state: dict[str, Any]) -> None:
        """Сохраняет состояние задания в job.json."""
        text = json.dumps(state, ensure_ascii=False, indent=2)
        with _state_lock:
            (self._job_dir(job_id) / "job.json").write_text(text, encoding="utf-8")

    def read_state(self, job_id: str) -> dict[str, Any]:
        """Читает состояние задания из job.json; испорчен (ПК отключился при записи) — ValueError."""
        with _state_lock:
            text = (self._job_dir(job_id) / "job.json").read_text(encoding="utf-8")
        return json.loads(text)

    def remove_older_than(self, moment: datetime) -> int:
        """Удаляет задания, последний раз изменённые раньше moment; возвращает, сколько удалено.

        Возраст — по job.json (он переписывается при каждой проверке, запуске и правке), без него — по папке.
        Сначала папка переименовывается: если файл открыт (Windows), она остаётся целой до следующего раза.
        Недоудалённое в прошлый раз удаляется, посторонние папки не трогаются.
        """
        if not self.root.is_dir():
            return 0
        removed = 0
        for folder in list(self.root.iterdir()):
            try:
                if _JOB_ID_RE.match(folder.name):
                    state = folder / "job.json"
                    changed = (state if state.is_file() else folder).stat().st_mtime
                    if changed >= moment.timestamp():
                        continue
                    folder = folder.rename(folder.with_name(folder.name + _DELETED))
                    removed += 1
                elif not _JOB_ID_RE.match(folder.name.removesuffix(_DELETED)):
                    continue
                shutil.rmtree(folder)
            except OSError as exc:
                log.warning("Старое задание %s пока не удалено: %s", folder.name, exc)
        return removed

    def _job_dir(self, job_id: str) -> Path:
        """Папка задания; некорректный id — ValueError (защита от путей вида ../..)."""
        if not _JOB_ID_RE.match(job_id):
            raise ValueError(f"Некорректный id задания: {job_id!r}")
        return self.root / job_id


def safe_filename(filename: str) -> str:
    """Только имя файла без каталогов, допустимое и в Windows (safe_name), в NFC (macOS присылает NFD);
    пустое — «file»."""
    name = unicodedata.normalize("NFC", filename).replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
    return safe_name(re.sub(r"[\x00-\x1f]", "", name)) or "file"
