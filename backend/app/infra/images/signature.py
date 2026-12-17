"""Роспись из загруженной картинки: фото или скан на бумаге → прозрачный PNG, обрезанный по росписи."""

import base64
import binascii
import io
import re

from PIL import Image, ImageChops, ImageFilter, ImageOps

MAX_BYTES = 5 * 1024 * 1024
_MAX_PIXELS = 50_000_000
_WORK_SIZE = 900  # большая сторона после уменьшения: в штампе роспись — около сантиметра
_PAPER_NOISE = 18  # насколько точка должна быть темнее бумаги вокруг, чтобы считаться росписью (0–255)
_CONTRAST = 4
_VISIBLE = 60  # непрозрачность, с которой точка учитывается при обрезке
_DATA_URL_RE = re.compile(r"data:image/(?:png|jpeg);base64,(.*)", re.DOTALL)


class SignatureError(Exception):
    """Картинку нельзя использовать как роспись; текст — для пользователя."""


def _open(data_url: str) -> Image.Image:
    """Картинка из data URL; не PNG/JPG, слишком большая или повреждённая — SignatureError."""
    match = _DATA_URL_RE.fullmatch(data_url)
    if match is None:
        raise SignatureError("нужна картинка PNG или JPG.")
    try:
        content = base64.b64decode(match.group(1), validate=True)
    except binascii.Error:
        raise SignatureError("файл повреждён, загрузите его заново.") from None
    if len(content) > MAX_BYTES:
        raise SignatureError(f"картинка больше {MAX_BYTES // 1024 // 1024} МБ.")
    try:
        image = Image.open(io.BytesIO(content), formats=("PNG", "JPEG"))
        if image.width * image.height > _MAX_PIXELS:
            raise SignatureError("слишком большое разрешение, уменьшите картинку.")
        image = ImageOps.exif_transpose(image).convert("RGBA")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise SignatureError("не удалось прочитать картинку, нужен файл PNG или JPG.") from None
    image.thumbnail((_WORK_SIZE, _WORK_SIZE))
    return image


def _without_paper(image: Image.Image) -> Image.Image:
    """Делает бумагу прозрачной: остаётся то, что заметно темнее фона вокруг (тени на фото не мешают)."""
    gray = image.convert("L")
    paper = gray.filter(ImageFilter.GaussianBlur(max(image.size) / 20))
    ink = ImageChops.subtract(paper, gray).filter(ImageFilter.MedianFilter(3))
    result = image.copy()
    result.putalpha(ink.point([min(255, max(0, v - _PAPER_NOISE) * _CONTRAST) for v in range(256)]))
    return result


def read_signature(data_url: str) -> tuple[bytes, float]:
    """Роспись из data URL: (прозрачный PNG, отношение ширины к высоте).

    Картинка с готовой прозрачностью только обрезается. Росписи не видно — SignatureError.
    """
    image = _open(data_url)
    lowest, _ = image.getchannel("A").getextrema()
    if not isinstance(lowest, int | float) or lowest > 250:
        image = _without_paper(image)
    box = image.getchannel("A").point([255 if v >= _VISIBLE else 0 for v in range(256)]).getbbox()
    if box is None:
        raise SignatureError("на картинке не видно росписи, нужна тёмная роспись на светлом фоне.")
    image = image.crop(box)
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue(), image.width / image.height
