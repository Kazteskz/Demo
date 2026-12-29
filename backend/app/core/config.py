"""Настройки приложения из переменных окружения APP_* и файла .env в корне репозитория."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Настройки; любое поле переопределяется переменной APP_<ИМЯ>, например APP_APP_NAME."""

    model_config = SettingsConfigDict(env_file=ROOT_DIR / ".env", env_prefix="APP_", extra="ignore")

    app_name: str = "Инструменты"
    data_dir: Path = ROOT_DIR / "data"
    frontend_dist: Path = ROOT_DIR / "frontend" / "dist"
    # Для рабочего запуска python -m app.serve: 0.0.0.0 — доступ со всей локальной сети
    host: str = "0.0.0.0"
    port: int = 8000

    @property
    def jobs_dir(self) -> Path:
        """Папка с файлами заданий: data/jobs/<id>/."""
        return self.data_dir / "jobs"

    @property
    def catalogues_dir(self) -> Path:
        """Папка справочников, скачанных программой: data/catalogues/."""
        return self.data_dir / "catalogues"

    @property
    def database_url(self) -> str:
        """Адрес SQLite-базы data/app.db для SQLAlchemy."""
        return f"sqlite:///{self.data_dir / 'app.db'}"


@lru_cache
def get_settings() -> Settings:
    """Настройки, прочитанные один раз за время работы процесса."""
    return Settings()
