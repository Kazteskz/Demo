"""Находка: что один лист SAS говорит об одном кабеле. Из находок разных листов собирается кабель (merge)."""

import re
from dataclasses import dataclass, field

from app.domain.tools.kj.dismantling.page import Kind

_SECTION_RE = re.compile(r"^(?P<brand>.*?)\s*(?P<cores>\d+\s*[xх]\s*[\d.,]+)\s*(?:mm²|мм²)?$", re.IGNORECASE)


@dataclass(frozen=True)
class Found:
    """Данные кабеля с одного листа; чего на листе нет — пусто.

    left/right — адреса «Откуда» и «Куда» полностью, по порядку листа; used — использованных жил;
    strip — шкаф, на рядах зажимов которого считались жилы.
    """

    number: str
    kind: Kind
    page: int
    label: str
    brand: str = ""
    cores: str = ""
    used: int | None = None
    left: tuple[str, ...] = ()
    right: tuple[str, ...] = ()
    length: float | None = None
    strip: str = ""


@dataclass(frozen=True)
class Event:
    """Запись лога: номер кабеля (пусто — о файле в целом), лист, сообщение; warning — нужно внимание.

    message — одинаковый у одинаковых событий (на странице задания они сводятся в одну запись), подробности
    этого кабеля — в detail.
    """

    number: str
    label: str
    message: str
    warning: bool = True
    detail: str = ""


@dataclass
class Findings:
    """Всё, что прочитано с листов SAS: находки, подписи шкафов со схем (ключ → текст), шкафы «в консервации»,
    лог и число листов каждого вида."""

    found: list[Found] = field(default_factory=list)
    captions: dict[str, str] = field(default_factory=dict)
    mothballed: set[str] = field(default_factory=set)
    events: list[Event] = field(default_factory=list)
    pages: dict[Kind, int] = field(default_factory=dict)


def cores_text(count: str, section: str) -> str:
    """Жильность и сечение, как в КЖ: «7», «2.5» → «7x2,5»; без сечения — только число жил."""
    count, section = count.strip(), section.strip().replace(".", ",")
    return f"{count}x{section}" if count and section else count


def split_type(text: str) -> tuple[str, str]:
    """«NYCY 7x2.5mm²» → («NYCY», «7x2,5»); без сечения — весь текст в марку."""
    match = _SECTION_RE.match(text.strip())
    if match is None:
        return text.strip(), ""
    count, section = re.split(r"\s*[xх]\s*", match["cores"], maxsplit=1, flags=re.IGNORECASE)
    return match["brand"], cores_text(count, section)
