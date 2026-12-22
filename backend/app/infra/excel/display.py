"""Вид значений и цветов Excel на экране: число по формату ячейки, дата, цвет темы с оттенком."""

import colorsys
import re
from datetime import date, datetime, time

from openpyxl.styles.colors import COLOR_INDEX, Color

# Порядок цветов темы в ссылках ячеек: первые две пары в файле темы переставлены
_THEME_ORDER = (1, 0, 3, 2, 4, 5, 6, 7, 8, 9, 10, 11)
_THEME_COLOR = re.compile(r'<a:(?:sysClr[^>]*lastClr|srgbClr val)="([0-9A-Fa-f]{6})"')
_NOT_DIGITS = re.compile(r'"[^"]*"|\\.|\[[^\]]*\]|_.|\*.')  # подписи, цвета и отступы внутри формата числа


def theme_colors(theme: bytes | str | None) -> list[str]:
    """Цвета темы книги («rrggbb») в порядке номеров, на которые ссылаются ячейки; темы нет — пусто."""
    text = theme.decode("utf-8", "ignore") if isinstance(theme, bytes) else theme or ""
    found = _THEME_COLOR.findall(text.split("</a:clrScheme>")[0])
    return [found[i] for i in _THEME_ORDER] if len(found) >= len(_THEME_ORDER) else []


def css_color(color: Color | None, theme: list[str]) -> str | None:
    """Цвет ячейки как «#rrggbb»; автоматический или неизвестный — None."""
    if color is None:
        return None
    if color.type == "rgb" and isinstance(color.rgb, str):
        base = color.rgb[-6:]
    elif color.type == "theme" and color.theme < len(theme):
        base = theme[color.theme]
    elif color.type == "indexed" and color.indexed < len(COLOR_INDEX):
        base = COLOR_INDEX[color.indexed][-6:]
    else:
        return None
    return "#" + (_tinted(base, color.tint) if color.tint else base).lower()


def _tinted(rgb: str, tint: float) -> str:
    """Цвет светлее (tint > 0) или темнее (tint < 0), как его считает Excel."""
    red, green, blue = (int(rgb[i : i + 2], 16) / 255 for i in (0, 2, 4))
    hue, light, saturation = colorsys.rgb_to_hls(red, green, blue)
    light = light * (1 + tint) if tint < 0 else light * (1 - tint) + tint
    return "".join(f"{round(c * 255):02x}" for c in colorsys.hls_to_rgb(hue, light, saturation))


def _general(value: float) -> str:
    """Число без формата: до 11 значащих цифр, без лишних нулей."""
    text = f"{value:.11g}"
    return text.replace(".", ",")


def _number(value: float, number_format: str) -> str:
    """Число по формату: знаки после запятой, разделитель тысяч, проценты; прочее — как без формата."""
    pattern = _NOT_DIGITS.sub("", number_format.split(";")[0])
    if "0" not in pattern or "E" in pattern.upper() or "/" in pattern:
        return _general(value)
    percent = "%" in pattern
    fraction = pattern.split(".", 1)[1] if "." in pattern else ""
    required, allowed = fraction.count("0"), fraction.count("0") + fraction.count("#")
    # Excel округляет половину от нуля, а не к чётному: малая добавка убирает расхождение
    shown = value * 100 if percent else value
    text = f"{shown + (1e-9 if shown >= 0 else -1e-9):,.{allowed}f}"
    whole, _, digits = text.partition(".")
    while len(digits) > required and digits.endswith("0"):
        digits = digits[:-1]
    whole = whole.replace(",", "\u00a0" if "," in pattern.split(".", 1)[0] else "")
    result = f"{whole},{digits}" if digits else whole
    return result + ("%" if percent else "")


def cell_text(value: object, number_format: str) -> str:
    """Текст ячейки как в русском Excel: запятая в дробях, дата ДД.ММ.ГГГГ, «ИСТИНА»/«ЛОЖЬ»."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "ИСТИНА" if value else "ЛОЖЬ"
    if isinstance(value, int | float):
        return _number(value, number_format)
    if isinstance(value, datetime):
        has_time = value.time() != time(0)
        return value.strftime("%d.%m.%Y %H:%M" if has_time else "%d.%m.%Y")
    if isinstance(value, date):
        return value.strftime("%d.%m.%Y")
    return str(value)
