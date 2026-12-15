"""Адреса сервера для вывода в терминале при запуске."""

from app.core.network import lan_addresses, server_urls


def test_all_interfaces_lists_each_lan_ip_and_localhost():
    assert server_urls("0.0.0.0", 8000, ["192.168.1.20", "10.0.0.5"]) == [
        "http://192.168.1.20:8000",
        "http://10.0.0.5:8000",
        "http://localhost:8000",
    ]


def test_specific_host_is_shown_as_is():
    assert server_urls("192.168.1.20", 9000, ["10.0.0.5"]) == ["http://192.168.1.20:9000"]


def test_lan_addresses_skip_loopback_and_duplicates():
    addresses = lan_addresses()
    assert len(addresses) == len(set(addresses))
    assert not any(ip.startswith("127.") for ip in addresses)
