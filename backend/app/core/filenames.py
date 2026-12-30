"""Имена файлов, допустимые на любой системе: Windows запрещает больше знаков, чем macOS и Linux."""

import re
import unicodedata

# Знаки, которых не может быть в имени файла Windows («:» не ошибка, а запись в скрытый поток файла)
FORBIDDEN = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
# Имена устройств Windows: «CON.xlsx» — это не файл
_RESERVED = re.compile(r"^(CON|PRN|AUX|NUL|COM\d|LPT\d)(\.|$)", re.IGNORECASE)


def safe_name(name: str) -> str:
    """Имя файла с «-» вместо недопустимых знаков, без пробелов по краям и точек в конце; бывает пустым.

    В NFC: имена листов из macOS бывают в NFD, и готовый файл не нашёлся бы по имени из адреса.
    """
    name = FORBIDDEN.sub("-", unicodedata.normalize("NFC", name)).strip().rstrip(". ")
    return f"_{name}" if _RESERVED.match(name) else name
