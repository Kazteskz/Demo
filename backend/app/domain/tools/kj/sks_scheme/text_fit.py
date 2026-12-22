"""Ширина текста и перенос по словам: чтобы надписи схемы строго помещались в рамки шкафов.

Переносы делаются здесь, а не программой просмотра: EPLAN и другие САПР могут не учитывать ширину абзаца DXF.
"""

# Ширина знаков Arial в долях высоты прописной буквы (так задаётся высота текста в DXF); считано из arial.ttf
_WIDTHS = {
    0.267: "'",
    0.31: "ijlі",
    0.363: "|",
    0.388: " !,./:;I[\\]ftІ",
    0.465: "()-`r“”·",
    0.466: "{}",
    0.496: '"',
    0.509: "гғ",
    0.543: "*",
    0.558: "°",
    0.611: "кқ",
    0.639: "т",
    0.64: "з",
    0.655: "^",
    0.698: "Jcksvxyzсухұү",
    0.712: "э",
    0.727: "чь",
    0.742: "в",
    0.756: "ГпяҒ",
    0.766: "±",
    0.771: "нң",
    0.776: "#$0123456789?L_abdeghnopquаеорёәөҰҮһ«»–",
    0.78: "ий",
    0.8: "бц",
    0.813: "КҚ",
    0.815: "+<=>~дл×",
    0.843: "З",
    0.853: "FTZТ",
    0.873: "ъ",
    0.887: "У",
    0.916: "БЛЬ",
    0.93: "ЧҺ",
    0.931: "&ABEKPSVXYАВЕРХ",
    0.932: "Ё",
    0.934: "ж",
    0.945: "Д",
    0.96: "м",
    1.003: "ИЙПЭы",
    1.008: "CDHNRUwНСЯҢ",
    1.033: "Ц",
    1.047: "ю",
    1.05: "Ә",
    1.061: "Ф",
    1.086: "GOQОӨ",
    1.105: "Ъ",
    1.12: "ш",
    1.149: "фщ",
    1.163: "MmМ",
    1.236: "Ы",
    1.241: "%",
    1.279: "Ш",
    1.289: "Ж",
    1.309: "Щ",
    1.318: "W",
    1.396: "—…",
    1.41: "Ю",
    1.417: "@",
    1.498: "№",
}
_WIDTH = {char: width for width, chars in _WIDTHS.items() for char in chars}
_UNKNOWN = max(_WIDTHS)  # знака нет в таблице — самый широкий: лучше запас, чем выход за рамку

RESERVE = 1.08  # запас на другой шрифт вместо Arial
PAD_X = 1.5  # от текста до рамки сбоку, мм
PAD_Y = 1.0  # от текста до рамки сверху и снизу, мм
LINE_STEP = 1.6  # шаг строк в высотах букв
_DESCENT = 0.3  # хвосты букв «у», «р», «щ» под строкой, в высотах букв


def text_width(text: str, height: float) -> float:
    """Ширина строки шрифтом Arial, мм."""
    return sum(_WIDTH.get(char, _UNKNOWN) for char in text) * height


def _need(text: str, height: float) -> float:
    """Ширина секции рамки под строку: с запасом и полями."""
    return text_width(text, height) * RESERVE + 2 * PAD_X


def min_width(text: str, height: float) -> float:
    """Наименьшая ширина рамки: под самое длинное слово (слова не разрываются)."""
    return max((_need(word, height) for word in text.split()), default=0.0)


def wrap(text: str, height: float, width: float) -> list[str]:
    """Строки текста, каждая помещается в рамку шириной width (не меньше min_width); пустой текст — []."""
    lines: list[str] = []
    for word in text.split():
        if lines and _need(f"{lines[-1]} {word}", height) <= width:
            lines[-1] += f" {word}"
        else:
            lines.append(word)
    return lines


def lines_height(count: int, height: float) -> float:
    """Высота секции рамки под count строк, с полями; текст ставится по середине секции."""
    if not count:
        return 0.0
    return height * (1 + (count - 1) * LINE_STEP + 2 * _DESCENT) + 2 * PAD_Y
