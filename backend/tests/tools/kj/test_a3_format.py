"""«Оформление А3» целиком: Excel и PDF из файла КЖ; сверка с эталоном из docs/ (локально, иначе пропуск)."""

import base64
import io
import struct
from datetime import date
from pathlib import Path

import pdfplumber
import pytest
from fastapi.testclient import TestClient
from fontTools.ttLib import TTFont
from openpyxl import load_workbook
from pdfplumber.page import Page
from PIL import Image, ImageDraw
from reportlab.pdfbase import pdfmetrics

from app.core.print_grid import GridCell
from app.domain.tools.kj.a3_format.journal import DISMANTLED_TITLE, NEW_TITLE, parse, select_rows
from app.domain.tools.kj.a3_format.pages import build
from app.domain.tools.kj.sks_scheme.journal import OUTPUT_HEADER
from app.infra.images import read_signature
from app.infra.pdf import drawing_font, text_width
from app.main import create_app
from app.tools.base import ToolFile
from app.tools.kj.a3_format import A3FormatTool, make_stamp
from tests.conftest import write_kj_sheets
from tests.domain.kj.test_a3_format import cable

DOCS = Path(__file__).resolve().parents[4] / "docs" / "оформление А3"
FONTS = Path(drawing_font.__file__).with_name("fonts")
TEMPLATE = DOCS / "штамп, листы эксель.xlsm"
NEW = "Вновь прокладываемый кабель"
DISMANTLED = "Демонтируемый кабель"
PROJECT = (
    "Модернизация Системы мониторинга и управления ПС 220кВ “Макинск” (ПС 220кВ Биржан сал) "
    'в филиале "Акмолинские МЭС"'
)
PARAMS = {p.key: p.with_auto_default(date(2026, 3, 16)).default or "" for p in A3FormatTool.info.params} | {
    "code": "1102796/2025/1-10-СС.КЖ.2",
    "project": PROJECT,
    "title": NEW_TITLE,
}


def _run(tmp_path: Path, sheet: str = NEW, count: int = 30, **params: str) -> tuple[Path, Path]:
    note = "Демонтируемый кабель" if sheet == DISMANTLED else "Вновь"
    numbers = ["=D00-W1" + ("" if sheet == DISMANTLED else "*"), *[f"=D00-W{n}" for n in range(count - 1)]]
    cables = [cable("" if i else "Питание", number, note=note) for i, number in enumerate(numbers)]
    rows = [*OUTPUT_HEADER, *cables]
    path = write_kj_sheets(tmp_path / "1-CC. КЖ. Ред 2.xlsx", {sheet: rows})
    xlsx, pdf = A3FormatTool().run({"kj": ToolFile(path, sheet)}, tmp_path, PARAMS | params)
    return xlsx, pdf


def test_excel_is_ready_to_print(tmp_path: Path) -> None:
    xlsx, _ = _run(tmp_path)
    assert xlsx.name == "1102796-2025-1-10-СС.КЖ.2.xlsx"
    book = load_workbook(xlsx)
    assert book.sheetnames == ["Лист 1", "Лист 2"]
    first, second = book["Лист 1"], book["Лист 2"]
    assert (first.page_setup.paperSize, first.page_setup.orientation) == (8, "landscape")
    assert first.page_setup.fitToHeight in (None, 1)
    assert (first["D7"].value, first["D7"].data_type) == ("(=D00-W1*)", "s")
    assert (first["P7"].value, first["P7"].number_format) == (9.5, "0")
    assert (first["T54"].value, first["U54"].value, second["U57"].value) == (1, 2, 2)
    assert (first["N53"].value, first["S56"].value) == (
        "16.03.2026",
        'ТОО "Construction Base"\nг. Караганда, 2026г.',
    )
    assert second["O56"].value == PARAMS["code"]


def test_pdf_pages_and_rounding(tmp_path: Path) -> None:
    _, path = _run(tmp_path)
    with pdfplumber.open(path) as pdf:
        assert [(round(p.width), round(p.height)) for p in pdf.pages] == [(1191, 842)] * 2
        words = [w["text"] for w in pdf.pages[0].extract_words()]
        # 9,5 м → 10; адрес шкафа под названием виден
        assert "10" in words and "9.5" not in words and "=X00+W1" in words
        assert len(pdf.pages[0].images) == 4 and pdf.pages[1].images == []


def test_signature_only_for_its_owner(tmp_path: Path) -> None:
    _, path = _run(tmp_path, checker="Иванов И.И.", gip="")
    with pdfplumber.open(path) as pdf:
        assert len(pdf.pages[0].images) == 2


def test_dismantled_sheet(tmp_path: Path) -> None:
    xlsx, pdf = _run(tmp_path, DISMANTLED, 5, title=DISMANTLED_TITLE)
    assert (xlsx.name, pdf.name) == ("1102796-2025-1-10-СС.КЖ.2.xlsx", "1102796-2025-1-10-СС.КЖ.2.pdf")
    assert load_workbook(xlsx)["Лист 1"]["O56"].value == DISMANTLED_TITLE


def test_api_text_and_date_params(tmp_path: Path) -> None:
    client = TestClient(create_app())
    info = next(t for t in client.get("/api/tools").json() if t["id"] == "a3-format")
    defaults = {p["key"]: p["default"] for p in info["params"]}
    assert (defaults["date"], defaults["year"]) == (date.today().isoformat(), date.today().year)

    path = write_kj_sheets(tmp_path / "КЖ.xlsx", {NEW: [*OUTPUT_HEADER, cable("Питание")]})
    job = client.post("/api/tools/a3-format/jobs", files={"kj": ("КЖ.xlsx", path.read_bytes())}).json()
    assert job["status"] == "ready"
    url = f"/api/jobs/{job['id']}/run"
    good = {"code": " 1/2 ", "project": "Объект", "gip": ""}
    for wrong, message in (
        ({"code": "  "}, "Укажите «Шифр»"),
        ({"title": "Журнал"}, "«Название документа»: выберите"),
        ({"date": "вчера"}, "«Дата»: укажите дату"),
        ({"year": "много"}, "«Год»: введите число"),
    ):
        response = client.post(url, json={"params": good | wrong})
        assert response.status_code == 400 and message in response.json()["message"]
    done = client.post(url, json={"params": good | {"date": "2025-02-01", "year": 2025}}).json()
    assert done["outputs"] == ["1-2.xlsx", "1-2.pdf"]
    assert (done["params"]["code"], done["params"]["gip"], done["params"]["year"]) == ("1/2", "", 2025)
    pdf = client.get(f"/api/jobs/{job['id']}/files/1-2.pdf")
    with pdfplumber.open(io.BytesIO(pdf.content)) as opened:
        assert "01.02.2025" in (opened.pages[0].extract_text() or "")


@pytest.mark.parametrize(
    ("code", "stem", "reason"),
    [
        ("1102796-СС.КЖ.2", "1102796-СС.КЖ.2", None),
        ("1/2\\3:4*КЖ?", "1-2-3-4-КЖ-", "заменены на «-»"),
        ("Ж" * 300, "Ж" * 100, "первые 100 знаков"),
    ],
)
def test_file_name_is_code(tmp_path: Path, code: str, stem: str, reason: str | None) -> None:
    client = TestClient(create_app())
    path = write_kj_sheets(tmp_path / "КЖ.xlsx", {NEW: [*OUTPUT_HEADER, cable("Питание")]})
    job = client.post("/api/tools/a3-format/jobs", files={"kj": ("КЖ.xlsx", path.read_bytes())}).json()
    url = f"/api/jobs/{job['id']}/run"
    done = client.post(url, json={"params": {"code": code, "project": "П"}}).json()
    assert done["outputs"] == [f"{stem}.xlsx", f"{stem}.pdf"]
    assert [i["value"] for i in done["run_issues"]] == ([stem] if reason else [])
    assert reason is None or reason in done["run_issues"][0]["message"]
    for name in done["outputs"]:
        assert client.get(f"/api/jobs/{job['id']}/files/{name}").status_code == 200
    # Пересчёт с обычным шифром убирает прежнее предупреждение
    again = client.post(url, json={"params": {"code": "КЖ.1", "project": "П"}}).json()
    assert (again["outputs"], again["run_issues"]) == (["КЖ.1.xlsx", "КЖ.1.pdf"], [])


def test_no_cables_for_chosen_document(tmp_path: Path) -> None:
    client = TestClient(create_app())
    path = write_kj_sheets(tmp_path / "КЖ.xlsx", {NEW: [*OUTPUT_HEADER, cable("Питание")]})
    job = client.post("/api/tools/a3-format/jobs", files={"kj": ("КЖ.xlsx", path.read_bytes())}).json()
    url, good = f"/api/jobs/{job['id']}/run", {"code": "1", "project": "П"}
    response = client.post(url, json={"params": good | {"title": DISMANTLED_TITLE}})
    assert response.status_code == 400 and "в КЖ нет кабелей" in response.json()["message"]
    assert client.post(url, json={"params": good}).json()["status"] == "done"  # задание не испорчено


def test_title_is_suggested_by_sheet_and_can_be_changed(tmp_path: Path) -> None:
    client = TestClient(create_app())
    rows = [*OUTPUT_HEADER, cable("Питание"), cable(number="=D00-W9", note="Демонтируемый кабель")]
    path = write_kj_sheets(tmp_path / "КЖ.xlsx", {NEW: rows, DISMANTLED: rows})
    job = client.post("/api/tools/a3-format/jobs", files={"kj": ("КЖ.xlsx", path.read_bytes())}).json()
    assert job["defaults"] == {"title": NEW_TITLE}
    job = client.post(f"/api/jobs/{job['id']}/sheets", json={"sheets": {"kj": DISMANTLED}}).json()
    assert job["defaults"] == {"title": DISMANTLED_TITLE}

    def stamp(params: dict[str, str]) -> object:
        done = client.post(
            f"/api/jobs/{job['id']}/run", json={"params": {"code": "1", "project": "П"} | params}
        ).json()
        xlsx = client.get(f"/api/jobs/{job['id']}/files/{done['outputs'][0]}")
        return load_workbook(io.BytesIO(xlsx.content))["Лист 1"]["O56"].value

    assert stamp({}) == DISMANTLED_TITLE  # не прислано — по листу
    assert stamp({"title": NEW_TITLE}) == NEW_TITLE


@pytest.mark.skipif(not TEMPLATE.exists(), reason="нет docs/ с шаблоном штампа")
def test_matches_template_macro() -> None:
    """Лист Listing шаблона даёт те же листы CS 1…CS 7, что построил макрос (кроме опечаток)."""
    book = load_workbook(TEMPLATE)
    listing = [list(row) for row in book["Listing"].iter_rows(min_row=8, max_col=10, values_only=True)]
    journal, issues = parse([*OUTPUT_HEADER, *listing], DISMANTLED)
    assert issues == [] and journal is not None
    assert select_rows(journal.rows, journal.title) == journal.rows
    sheets = build(journal.rows, make_stamp(PARAMS, journal.title), text_width)
    reference = [book[name] for name in book.sheetnames if name.startswith("CS ") and "0" not in name]
    assert len(sheets) == len(reference) == 7

    def same(value: object) -> str:
        """Сравнение без пробелов, регистра и разницы «число или текст»."""
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        return "".join(str("" if value is None else value).split()).lower()

    fixed = {"попроекту"}  # в шаблоне «По пректу»
    for sheet, expected in zip(sheets, reference, strict=True):
        for cell in sheet.cells:
            if not isinstance(cell, GridCell) or same(cell.text) in fixed:
                continue
            value = expected.cell(cell.row + 1, cell.col + 1).value
            if hasattr(value, "strftime"):
                value = value.strftime("%d.%m.%Y")  # pyright: ignore[reportOptionalMemberAccess, reportAttributeAccessIssue]
            assert same(cell.text) == same(value), (sheet.name, cell.row + 1, cell.col + 1)


def test_bundled_font_has_all_letters() -> None:
    """В исходном osifont «Ё», «ё», «Э» — закрашенные прямоугольники: такая версия не должна вернуться."""
    font = TTFont(str(FONTS / "osifont-ru.ttf"))
    cmap, glyphs = font.getBestCmap() or {}, font["glyf"]
    for char in "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯабвгдеёжзийклмнопрстуфхцчшщъыьэюяӘәҒғҚқҢңӨөҰұҮүҺһІі№«»“”„":
        assert ord(char) in cmap, char
    for char in "ЁёЭ":
        assert len(glyphs[cmap[ord(char)]].getCoordinates(glyphs)[0]) > 10, char


def picture(*, transparent: bool = False, ink: bool = True, kind: str = "PNG") -> str:
    """Data URL картинки 800×600: роспись на бумаге с тенью (или на прозрачном фоне)."""
    if transparent:
        image = Image.new("RGBA", (800, 600), (0, 0, 0, 0))
    else:
        image = Image.linear_gradient("L").resize((800, 600)).point([170 + v // 4 for v in range(256)])
        image = image.convert("RGB")
    if ink:
        ImageDraw.Draw(image).line([(200, 300), (350, 200), (450, 350), (600, 250)], (20, 40, 140), 8)
    buffer = io.BytesIO()
    image.save(buffer, kind)
    return f"data:image/{kind.lower()};base64,{base64.b64encode(buffer.getvalue()).decode()}"


@pytest.mark.parametrize("url", [picture(), picture(kind="JPEG"), picture(transparent=True)])
def test_signature_background_removed_and_cropped(url: str) -> None:
    content, aspect = read_signature(url)
    image = Image.open(io.BytesIO(content))
    assert image.mode == "RGBA" and 2 < aspect < 3.2  # роспись 400×150 без полей листа
    assert image.getpixel((image.width // 2, image.height - 1))[3] < 60  # pyright: ignore[reportIndexIssue, reportOptionalSubscript]


def test_uploaded_signature_used_for_any_name(tmp_path: Path) -> None:
    xlsx, path = _run(tmp_path, checker="Иванов И.И.", checker_signature=picture(), gip="Петров П.П.")
    with pdfplumber.open(path) as pdf:
        assert len(pdf.pages[0].images) == 3
        uploaded = min(pdf.pages[0].images, key=lambda i: abs((i["top"] + i["bottom"]) / 2 - 758.9))
        # Графа «Подпись» строки «Пров.»: столбец M, 54-я строка шаблона
        assert 764 <= uploaded["x0"] < uploaded["x1"] <= 806
    assert len(load_workbook(xlsx)["Лист 1"]._images) == 3  # pyright: ignore[reportAttributeAccessIssue]
    assert not list(tmp_path.glob("*.png"))


def test_api_rejects_bad_signature(tmp_path: Path) -> None:
    client = TestClient(create_app())
    path = write_kj_sheets(tmp_path / "КЖ.xlsx", {NEW: [*OUTPUT_HEADER, cable("Питание")]})
    job = client.post("/api/tools/a3-format/jobs", files={"kj": ("КЖ.xlsx", path.read_bytes())}).json()
    good = {"code": "1", "project": "Объект"}
    for bad, message in (
        ("data:application/pdf;base64,AAAA", "PNG или JPG"),
        ("data:image/png;base64,AAAA", "не удалось прочитать"),
        (picture(ink=False), "не видно росписи"),
    ):
        response = client.post(f"/api/jobs/{job['id']}/run", json={"params": good | {"gip_signature": bad}})
        assert response.status_code == 400 and message in response.json()["message"]
    # После отказа задание не испорчено
    assert client.post(f"/api/jobs/{job['id']}/run", json={"params": good}).json()["status"] == "done"


def test_own_font_file_has_priority(data_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Файл из data/fonts берётся раньше остальных, битый — пропускается."""
    (data_dir / "fonts").mkdir(parents=True)
    own = data_dir / "fonts" / "ISOCPEUR.TTF"
    for content, chosen in ((b"broken", False), ((FONTS / "osifont-ru.ttf").read_bytes(), True)):
        own.write_bytes(content)
        # В одном процессе reportlab отдаёт уже загруженный шрифт: начинаем как после запуска программы
        monkeypatch.setattr(pdfmetrics, "_dynFaceNames", {})
        monkeypatch.setattr(drawing_font, "_FONT", f"TestFont{chosen}")
        drawing_font.drawing_font.cache_clear()
        assert drawing_font.text_width("Лист", 12) > 0
        used = pdfmetrics.getFont(drawing_font.drawing_font()).face.filename  # pyright: ignore[reportAttributeAccessIssue]
        assert (str(used) == str(own)) is chosen
    drawing_font.drawing_font.cache_clear()


def test_empty_cmap_table_is_dropped() -> None:
    """В ISOCPEUR от AutoCAD есть пустая таблица знаков: из-за неё reportlab путал «», “” и °."""
    data = (FONTS / "osifont-ru.ttf").read_bytes()
    count = struct.unpack_from(">H", data, 4)[0]
    directory = [struct.unpack_from(">4sLLL", data, 12 + 16 * n) for n in range(count)]
    start = next(offset for tag, _, offset, _ in directory if tag == b"cmap")
    tables = struct.unpack_from(">H", data, start + 2)[0]
    assert tables > 1 and drawing_font._without_empty_cmaps(data) == data
    # Обнуляем длину последней таблицы
    place = start + struct.unpack_from(">L", data, start + 4 + 8 * (tables - 1) + 4)[0]
    wide = struct.unpack_from(">H", data, place)[0] >= 8
    broken = bytearray(data)
    struct.pack_into(">L" if wide else ">H", broken, place + (4 if wide else 2), 0)
    fixed = drawing_font._without_empty_cmaps(bytes(broken))
    # На одну таблицу могут ссылаться несколько записей: уходят все
    offsets = [struct.unpack_from(">L", data, start + 4 + 8 * n + 4)[0] for n in range(tables)]
    left = tables - offsets.count(offsets[-1])
    assert len(fixed) == len(data) and struct.unpack_from(">H", fixed, start + 2)[0] == left


def test_every_character_is_drawn_with_its_own_font() -> None:
    """Казахские буквы не пропадают, даже если в основном шрифте их нет."""
    runs = drawing_font.font_runs("ПС «Қарағанды» №1")
    assert "".join(part for _, part in runs) == "ПС «Қарағанды» №1"
    for font, part in runs:
        glyphs = pdfmetrics.getFont(font).face.charToGlyph  # pyright: ignore[reportAttributeAccessIssue]
        assert all(ord(char) in glyphs for char in part)


def test_pdf_borders_are_solid_bars(tmp_path: Path) -> None:
    """Линии — закрашенные полосы одной толщины без повторов: отрезки по ячейкам выглядели размытыми."""
    _, path = _run(tmp_path)
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            assert page.lines == []
            bars = [tuple(round(r[k], 1) for k in ("x0", "top", "x1", "bottom")) for r in page.rects]
            assert len(bars) == len(set(bars))
            assert {round(min(r["width"], r["height"]), 2) for r in page.rects} == {0.5}
        # Верх штампа (48-я строка шаблона) — одна полоса на всю его ширину
        top = [
            r
            for r in pdf.pages[0].rects
            if abs((r["top"] + r["bottom"]) / 2 - 671.8) < 1 and r["width"] > 100
        ]
        assert [(round(r["x0"]), round(r["x1"])) for r in top] == [(654, 1169)]


@pytest.mark.skipif(not TEMPLATE.exists(), reason="нет docs/ с шаблоном штампа")
def test_lines_match_reference_pdf(tmp_path: Path) -> None:
    """Линии PDF лежат там же, где в эталоне, допуск около 1 пт; толщина в эталоне разная, у нас одна."""
    _, path = _run(tmp_path)
    step = 4

    def points(page: Page) -> set[tuple[str, int, int]]:
        """Точки вдоль линий с шагом step: (направление, положение, шаг вдоль линии)."""
        found: set[tuple[str, int, int]] = set()
        for r in page.rects:
            flat = r["width"] > r["height"]
            across = (r["top"] + r["bottom"]) / 2 if flat else (r["x0"] + r["x1"]) / 2
            start, end = (r["x0"], r["x1"]) if flat else (r["top"], r["bottom"])
            along = range(round(start / step), round(end / step))
            found |= {("H" if flat else "V", round(across), s) for s in along}
        return found

    def missing(of: set[tuple[str, int, int]], among: set[tuple[str, int, int]]) -> set[tuple[str, int, int]]:
        near = range(-1, 2)
        return {p for p in of if not any((p[0], p[1] + a, p[2] + b) in among for a in near for b in near)}

    with pdfplumber.open(DOCS / "эталон (как должно получиться).pdf") as ref, pdfplumber.open(path) as our:
        for number in (0, 1):
            expected, actual = points(ref.pages[number]), points(our.pages[number])
            # «Хвост» над «Взам. Инв. №» малого штампа в эталоне торчит влево — у нас его нет
            lost = missing(expected, actual)
            assert all(number == 1 and p[0] == "H" and p[2] * step < 35 for p in lost)
            # На листе 2 в эталоне разрыв правой линии над штампом и заголовок группы там, где у нас кабель
            extra = missing(actual, expected)
            unit_row = range(round(279 / step), round(306 / step) + 1)
            assert all(number == 1 and p[0] == "V" and (p[1] > 1160 or p[2] in unit_row) for p in extra)
