"""Тесты разбора ячеек «Откуда»/«Куда» на название и номер шкафа, в т.ч. примеры из реальных КЖ."""

import pytest

from app.domain.kj.endpoint import parse_endpoint


@pytest.mark.parametrize(
    ("raw", "name", "cabinet", "device"),
    [
        ("ОПУ: Шкаф AT-1\n=D03+U1-F602-CH1", "ОПУ: Шкаф AT-1", "=D03+U1", "-F602-CH1"),
        ("=X00+W1-B1-17", "", "=X00+W1", "-B1-17"),
        ("Шкaф зaщит\nAT-1, AT-2 =K50+U1", "Шкaф зaщит\nAT-1, AT-2", "=K50+U1", ""),
        ("=D00+A_PATCH", "", "=D00+A_PATCH", ""),
        ("+FirePanel", "", "+FirePanel", ""),
        ("ОПУ: Шкаф СМиУ №1=X00+W1-B1-18", "ОПУ: Шкаф СМиУ №1", "=X00+W1", "-B1-18"),
        ("\u200b=W00+NX", "", "=W00+NX", ""),
        ("Шкаф\xa0+A_PATCH", "Шкаф", "+A_PATCH", ""),
    ],
)
def test_parse_endpoint(raw: str, name: str, cabinet: str, device: str) -> None:
    endpoint = parse_endpoint(raw)
    assert endpoint is not None
    assert (endpoint.name, endpoint.cabinet, endpoint.device) == (name, cabinet, device)


@pytest.mark.parametrize("raw", [None, "", "ОПУ: Шкаф без номера"])
def test_parse_endpoint_without_designation(raw: str | None) -> None:
    assert parse_endpoint(raw) is None
