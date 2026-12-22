"""Чертёж DXF картинкой SVG для просмотра в браузере: цвета и толщины слоёв, белый фон, тексты — контурами."""

from pathlib import Path

from ezdxf.addons.drawing.config import BackgroundPolicy, ColorPolicy, Configuration
from ezdxf.addons.drawing.frontend import Frontend
from ezdxf.addons.drawing.layout import Margins, Page, Units
from ezdxf.addons.drawing.properties import RenderContext
from ezdxf.addons.drawing.svg import SVGBackend
from ezdxf.filemanagement import readfile
from ezdxf.fonts.fonts import font_manager
from ezdxf.lldxf.const import DXFError

_MARGIN = 5  # поле вокруг чертежа, мм
# Шрифт на случай, когда в системе (образ Docker) нет ни одного: без него ezdxf рисует вместо букв рамки
_BUNDLED = Path(__file__).parents[1] / "pdf" / "fonts" / "osifont-ru.ttf"


class DxfReadError(Exception):
    """Файл не удалось прочитать как DXF."""


def _ensure_font() -> None:
    """Подставляет вложенный шрифт вместо Arial, если нет ни его, ни похожих системных."""
    if not font_manager.has_font(font_manager.fallback_font_name()):
        font_manager.scan_folder(_BUNDLED.parent)
        font_manager.add_synonyms({_BUNDLED.name: "arial.ttf"}, reverse=False)


def dxf_to_svg(path: Path) -> str:
    """Пространство модели целиком, размер страницы — по чертежу; не читается — DxfReadError."""
    try:
        document = readfile(path)
    except (OSError, DXFError) as exc:
        raise DxfReadError(str(exc)) from exc
    _ensure_font()
    backend = SVGBackend()
    # Цвет 7 («белый/чёрный») на белом фоне ezdxf сам делает чёрным
    config = Configuration(background_policy=BackgroundPolicy.WHITE, color_policy=ColorPolicy.COLOR)
    Frontend(RenderContext(document), backend, config=config).draw_layout(document.modelspace())
    return backend.get_string(Page(0, 0, Units.mm, Margins.all(_MARGIN)))
