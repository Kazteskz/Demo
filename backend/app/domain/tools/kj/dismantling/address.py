"""Адреса концов кабеля: полный вид, деление на «Откуда» и «Куда» по шкафам, короткая запись зажимов."""

import itertools
import re
from collections.abc import Iterable, Sequence

from app.domain.tools.kj.sks_scheme.directory import code_key
from app.domain.tools.kj.sks_scheme.links import natural_key, node_code
from app.domain.tools.survey.survey_book.text import clean_code

_NUMBERED_RE = re.compile(r"^(.*?)(\d+)$")
_MIN_RUN = 3  # с трёх подряд — «-K24.01..-K24.05»


def cable_key(number: str) -> str:
    """Ключ сравнения номеров: без скобок и «*», латиницей, в верхнем регистре."""
    text = number.strip().replace(" ", "")
    if text.startswith("(") and text.endswith(")"):  # не strip: в «=AC-(N-1)» скобка — часть номера
        text = text[1:-1]
    return clean_code(text.rstrip("*")).upper()


def cable_tail(number: str) -> str:
    """Номер без установки: «=D00-W1R04» → «W1R04», «=WOP100**» → «WOP100»."""
    return cable_key(number).rpartition("-")[2].lstrip("=")


def full_address(text: str, function: str, location: str) -> str:
    """Адрес с функцией и шкафом: «+W2-A306» → «=D00+W2-A306», «-A106-X1» на листе +W1 → «=D00+W1-A106-X1».

    Не адрес («PE-bar») — пустая строка.
    """
    text = text.strip()
    if text.startswith("="):
        return text
    if text.startswith("+"):
        return function + text
    if text.startswith("-") and len(text) > 1:
        return function + location + text
    return ""


def cabinet_key(address: str) -> str:
    """Ключ шкафа адреса («=D00+W2-X10» → «=D00+W2»)."""
    return code_key(node_code(address))


def _kind(device: str) -> str:
    """Вид зажима или прибора — буквы в начале: «-K24.01» → «K»."""
    return "".join(itertools.takewhile(str.isalpha, device.lstrip("-")))


def _short(items: Sequence[str]) -> list[str]:
    """Подряд идущие номера — диапазоном: -K24.01, -K24.02, -K24.03 → «-K24.01..-K24.03»."""
    result: list[str] = []
    run: list[str] = []

    def flush() -> None:
        """Записать накопленный ряд."""
        result.extend([f"{run[0]}..{run[-1]}"] if len(run) >= _MIN_RUN else run)
        run.clear()

    for item in items:
        match, last = _NUMBERED_RE.match(item), _NUMBERED_RE.match(run[-1]) if run else None
        follows = match and last and match[1] == last[1] and int(match[2]) == int(last[2]) + 1
        if run and not follows:
            flush()
        run.append(item)
    flush()
    return result


def join_addresses(addresses: Iterable[str]) -> str:
    """Адреса одного конца строкой: шкаф пишется один раз — «=D00+W2-X10; -K24.01..-K24.05».

    Зажимы одного вида (X, K, A…) — по возрастанию; сначала клеммные ряды X, остальные виды — в порядке
    появления.
    """
    cabinets: dict[str, tuple[str, list[str]]] = {}
    for address in dict.fromkeys(a for a in addresses if a):
        code = node_code(address)
        device = address[len(code) :]
        devices = cabinets.setdefault(code_key(code), (code, []))[1]
        if device and device not in devices:
            devices.append(device)
    parts: list[str] = []
    for code, devices in cabinets.values():
        kinds = sorted(dict.fromkeys(_kind(d) for d in devices), key=lambda kind: kind != "X")
        ordered = sorted(devices, key=lambda d: (kinds.index(_kind(d)), natural_key(d)))
        short = _short(ordered)
        parts.append(code + (short[0] if short else ""))
        parts += short[1:]
    return "; ".join(parts)


def split_ends(left: Sequence[str], right: Sequence[str]) -> tuple[str, str]:
    """«Откуда» и «Куда»: адреса одного шкафа — всегда на одном конце.

    В журналах SAS «Откуда» и «Куда» перечислены по жилам, и шкафы в них перемешаны. Два шкафа — по концу
    на каждый, первый в «Откуда». Больше двух — отдельным концом тот, что один в своём столбце (или первый).
    Один шкаф — концы как есть.
    """
    everything = [a for a in (*left, *right) if a]
    keys = list(dict.fromkeys(cabinet_key(a) for a in everything))
    if len(keys) <= 1:
        return join_addresses(left), join_addresses(right)
    left_keys = {cabinet_key(a) for a in left if a}
    right_keys = {cabinet_key(a) for a in right if a}
    if len(keys) > 2 and len(left_keys) != 1 and len(right_keys) == 1:
        hub = next(iter(right_keys))
        rest = [a for a in everything if cabinet_key(a) != hub]
        return join_addresses(rest), join_addresses(a for a in everything if cabinet_key(a) == hub)
    hub = keys[0]
    return (
        join_addresses(a for a in everything if cabinet_key(a) == hub),
        join_addresses(a for a in everything if cabinet_key(a) != hub),
    )
