"""Имя файла кабельного журнала: «<ПС>. Кабельный журнал. Ред <N>» — из него берутся ПС и редакция."""

import re
import unicodedata
from dataclasses import dataclass

_KJ_NAME_RE = re.compile(
    r"^(?P<substation>.+?)\.\s*Кабельный журнал\.\s*Ред\.?\s*(?P<revision>[\w.]+?)(?:\.xlsx)?$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class KjFileName:
    """Части имени файла КЖ: substation — «ПС Жетысу», revision — «14»."""

    substation: str
    revision: str

    def derived(self, title: str) -> str:
        """Имя выходного файла той же ПС и редакции, например «ПС Жетысу. Кабель для СКС. Ред 14.xlsx»."""
        return f"{self.substation}. {title}. Ред {self.revision}.xlsx"

    @property
    def revision_number(self) -> int | None:
        """Редакция числом; None, если она не целое число (например «14.1»)."""
        return int(self.revision) if self.revision.isdecimal() else None


def parse_kj_filename(name: str) -> KjFileName | None:
    """Разбирает имя файла (с расширением или без); None, если имя не по шаблону.

    Имя приводится к NFC: macOS отдаёт имена в NFD («й» = «и» + знак краткой), и без этого
    «Кабельный» не совпал бы с шаблоном.
    """
    match = _KJ_NAME_RE.match(unicodedata.normalize("NFC", name).strip())
    if not match:
        return None
    return KjFileName(substation=match["substation"].strip(), revision=match["revision"])
