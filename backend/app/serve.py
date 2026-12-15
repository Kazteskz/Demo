"""Рабочий запуск на сервере: uvicorn + вывод точных адресов в локальной сети после старта.

Запуск из папки backend: uv run python -m app.serve [--host 0.0.0.0] [--port 8000]
"""

import argparse
import socket

import uvicorn

from app.core.config import get_settings
from app.core.network import ANY_HOST, lan_addresses, server_urls


def banner(app_name: str, host: str, port: int) -> str:
    """Текст для терминала: адреса для пользователей сети и подсказка про брандмауэр."""
    lan = lan_addresses()
    urls = server_urls(host, port, lan)
    lines = ["", f"  Приложение «{app_name}» запущено. Откройте в браузере:"]
    lines += [f"    {url}" for url in urls]
    if host in ANY_HOST:
        lines.append(f"    http://{socket.gethostname()}:{port}  (по имени ПК, если работает в вашей сети)")
        if not lan:
            lines.append("  Сетевой адрес не найден: ПК не подключён к сети?")
        lines.append(f"  Если с других ПК не открывается — откройте в брандмауэре входящий TCP-порт {port}.")
    else:
        lines.append("  Доступ только по этому адресу. Для всей сети запустите с --host 0.0.0.0.")
    return "\n".join([*lines, ""])


class _Server(uvicorn.Server):
    """Сервер uvicorn, печатающий адреса, только когда порт действительно занят нами."""

    def __init__(self, config: uvicorn.Config, app_name: str) -> None:
        super().__init__(config)
        self._app_name = app_name

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        """После успешного старта печатает адреса; при ошибке (порт занят) — ничего."""
        await super().startup(sockets)
        if self.started:
            print(banner(self._app_name, self.config.host, self.config.port), flush=True)


def main() -> None:
    """Разбирает --host/--port (по умолчанию из настроек APP_HOST/APP_PORT) и запускает сервер."""
    settings = get_settings()
    parser = argparse.ArgumentParser(description=f"Запуск «{settings.app_name}» в локальной сети")
    parser.add_argument("--host", default=settings.host, help="адрес прослушивания (0.0.0.0 — вся сеть)")
    parser.add_argument("--port", type=int, default=settings.port, help="порт")
    args = parser.parse_args()
    config = uvicorn.Config("app.main:app", host=args.host, port=args.port)
    _Server(config, settings.app_name).run()


if __name__ == "__main__":
    main()
