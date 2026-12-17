"""Чертёжный шрифт для PDF: ISOCPEUR из data/fonts или из системы (есть с AutoCAD), иначе osifont."""

import os
import struct
from functools import lru_cache
from io import BytesIO
from itertools import groupby
from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFError, TTFont

from app.core.config import get_settings

_BUNDLED = Path(__file__).with_name("fonts") / "osifont-ru.ttf"
_NAME = "isocpeur.ttf"
_FONT = "DrawingFont"
_SPARE = "SpareDrawingFont"


def _folders() -> list[Path]:
    """Где искать ISOCPEUR: data/fonts приложения, папки шрифтов Windows (общая и пользователя) и macOS."""
    return [
        get_settings().data_dir / "fonts",
        Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts",
        Path.home() / "Library" / "Fonts",
        Path("/Library/Fonts"),
    ]


class _FontFile(BytesIO):
    """Содержимое файла шрифта с именем: reportlab показывает его в сообщениях."""

    def __init__(self, path: Path) -> None:
        super().__init__(_without_empty_cmaps(path.read_bytes()))
        self.name = str(path)


def _without_empty_cmaps(data: bytes) -> bytes:
    """Файл шрифта без пустых таблиц соответствия «знак — рисунок».

    В ISOCPEUR от AutoCAD такая есть: остальные программы её пропускают, а reportlab читает вместо неё чужие
    данные и путает «», “”, ° и другие знаки.
    """
    tables = struct.unpack_from(">H", data, 4)[0]
    for table in range(tables):
        tag, _, start, _ = struct.unpack_from(">4sLLL", data, 12 + 16 * table)
        if tag == b"cmap":
            break
    else:
        return data
    count = struct.unpack_from(">H", data, start + 2)[0]
    records = [data[start + 4 + 8 * n : start + 12 + 8 * n] for n in range(count)]
    kept = [r for r in records if _cmap_length(data, start + struct.unpack_from(">L", r, 4)[0])]
    header = struct.pack(">H", len(kept)) + b"".join(kept).ljust(8 * count, b"\0")
    return data[: start + 2] + header + data[start + 2 + len(header) :]


def _cmap_length(data: bytes, start: int) -> int:
    """Длина таблицы соответствия: у форматов с 8-го поле длины четырёхбайтовое."""
    wide = struct.unpack_from(">H", data, start)[0] >= 8
    return (
        struct.unpack_from(">L", data, start + 4)[0] if wide else struct.unpack_from(">H", data, start + 2)[0]
    )


@lru_cache
def drawing_font() -> str:
    """Имя зарегистрированного в reportlab шрифта; нечитаемый файл пропускается.

    Ищется один раз за время работы: после добавления шрифта программу нужно перезапустить.
    """
    found = [
        path
        for folder in _folders()
        if folder.is_dir()
        for path in folder.iterdir()
        if path.name.lower() == _NAME  # в Windows бывает ISOCPEUR.TTF
    ]
    for path in [*found, _BUNDLED]:
        try:
            pdfmetrics.registerFont(TTFont(_FONT, _FontFile(path)))
        except (TTFError, OSError, struct.error):
            continue
        return _FONT
    raise FileNotFoundError(f"Не найден шрифт {_BUNDLED}")


@lru_cache
def _spare_font() -> str:
    """Имя запасного шрифта: в нём есть казахские буквы, которых нет в ISOCPEUR."""
    pdfmetrics.registerFont(TTFont(_SPARE, _FontFile(_BUNDLED)))
    return _SPARE


def font_runs(text: str) -> list[tuple[str, str]]:
    """Текст по частям (шрифт, часть): знаки, которых нет в основном шрифте, — запасным."""
    main = drawing_font()
    known = pdfmetrics.getFont(main).face.charToGlyph  # pyright: ignore[reportAttributeAccessIssue]
    return [
        (main if present else _spare_font(), "".join(part))
        for present, part in groupby(text, key=lambda char: ord(char) in known)
    ]


def text_width(text: str, size: float) -> float:
    """Ширина текста чертёжным шрифтом, пт."""
    return sum(pdfmetrics.stringWidth(part, font, size) for font, part in font_runs(text))
