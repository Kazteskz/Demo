"""Адреса, по которым приложение открывается с других ПК локальной сети (для вывода при запуске)."""

import contextlib
import socket

ANY_HOST = {"0.0.0.0", "", "::"}


def lan_addresses() -> list[str]:
    """IPv4-адреса этого ПК без 127.x: первым — основной (через который идёт маршрут), затем остальные.

    Пакеты в сеть не отправляются: connect у UDP-сокета только выбирает интерфейс. Нет сети — пустой список.
    """
    found: list[str] = []
    with contextlib.suppress(OSError), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(("10.255.255.255", 1))
        found.append(probe.getsockname()[0])
    with contextlib.suppress(OSError):
        found += [str(info[4][0]) for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    return [ip for ip in dict.fromkeys(found) if not ip.startswith("127.") and ip != "0.0.0.0"]


def server_urls(host: str, port: int, lan: list[str]) -> list[str]:
    """Адреса для браузера: при прослушивании всей сети — по каждому IP и localhost, иначе — сам host."""
    if host not in ANY_HOST:
        return [f"http://{host}:{port}"]
    return [f"http://{ip}:{port}" for ip in lan] + [f"http://localhost:{port}"]
