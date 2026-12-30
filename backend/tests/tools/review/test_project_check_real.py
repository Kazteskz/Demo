"""«Проверка проекта» на томе ПС Боран: дефекты из ТЗ; без docs/ тест пропускается."""

from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as raw
import pytest

from app.infra.excel import read_workbook
from app.tools.base import Outputs, ToolFile
from app.tools.review.project_check import ProjectCheckTool

PDF = Path(__file__).resolve().parents[4] / "docs" / "Кж демонтаж" / "1199489-2026-1-1-СС.pdf"
pytestmark = pytest.mark.skipif(not PDF.exists(), reason="нет docs/ с томом ПС Боран")
type Row = list[object]


@pytest.fixture(scope="module")
def result(tmp_path_factory: pytest.TempPathFactory) -> Outputs:
    tool = ProjectCheckTool()
    files = {"pdf": ToolFile(PDF)}
    checked = tool.check(files)
    assert checked.issues == []
    assert checked.defaults == {"cipher": "1199489/2026/1-1-СС"}
    outputs = tool.run(files, tmp_path_factory.mktemp("out"), checked.defaults)
    assert isinstance(outputs, Outputs)
    return outputs


@pytest.fixture(scope="module")
def rows(result: Outputs) -> list[Row]:
    return [list(row)[1:] for row in read_workbook(result[0])["Замечания"]][1:]  # без «№»


def found(rows: list[Row], rule: str) -> set[tuple[str, str]]:
    """(лист, что именно) у замечаний правила."""
    return {(str(row[1]), str(row[4])) for row in rows if row[6] == rule}


def test_names(result: Outputs) -> None:
    assert [path.name for path in result] == [
        "1199489-2026-1-1-СС. Замечания.xlsx",
        "1199489-2026-1-1-СС. С пометками.pdf",
    ]
    assert result.notes[0].startswith("Замечаний: ")


def test_critical_is_exactly_reference(rows: list[Row]) -> None:
    critical = {(str(row[1]), str(row[4])) for row in rows if row[0] == "Критическое"}
    foreign = {("=OD/3", f"1102796/2025/1-1-СС.{part}") for part in ("СО", "КЖ.1", "КЖ.2", "ВР")}
    first, second = range(17, 23), range(22, 33)
    clash = {
        (sheet, f"=X00+W1-X300: {', '.join(f'2.{n}' for n in numbers)} — -A302.7, -A302.8")
        for sheet, numbers in (("=X00+W1/112", first), ("=X00+W1/113", second))
    }
    assert critical == foreign | clash | {
        ("=X00+COM/90", "=X00+COM/90"),
        ("=X00+W1/7", "=W00+N2: ЩПТ, шк. №1; ЩПТ, шк. №2"),
        (
            "=X00+W1/81",
            "-A302.6: в ведомости AI-8320, 6MF2832-0AA00, на схеме DI-8113, 6MF2811-3AA00",
        ),
    }


def test_major_is_exactly_reference(rows: list[Row]) -> None:
    major = {(str(row[1]), str(row[4])) for row in rows if row[0] == "Серьёзное"}
    assert major == {
        ("=X00+COM/100", "-A55; -A72: приборов 2, количество 3"),
        ("=X00+EXT/3", "-H502: в ведомости 117 дБ, -50…70 °C, в перечне 123 дБ, -50…55 °C"),
        ("=X00+W1/10", "-U13: в ведомости 2.5 А, в подписи 4 А"),
        ("=X00+W3/4", "-U1: в ведомости 2.5 А, в подписи 4 А"),
        ("=X00+W3/4", "-U2: в ведомости 2.5 А, в подписи 4 А"),
        ("=D00+W12/6", "=W00+NIII"),
        ("=D00+W12/7", "=W00+NII"),
        ("=D00+W12/9", "=W00+NIV"),
    }


def test_doubts_are_not_errors(rows: list[Row]) -> None:
    """№ 10, 11 и 20 из ТЗ: решает инженер."""
    assert found(rows, "Сеть/подсети") == {("=X00+COM/10", "10.5.139.1, 10.5.39.1, 10.5.39.200")}
    assert found(rows, "Спецификация/модель") == {
        ("=X00+W1/80", "-A11: в ведомости AS-7108ULS, в перечне AS-7108ULG")
    }
    shields = found(rows, "Экраны/нет подключения")
    assert shields == {("=SKAB/51", "=D00-W199*: LiYCY 7x1,5+SH")}  # на схеме экран нарисован
    assert not {str(row[6]) for row in rows if str(row[6]).startswith(("Нормативы", "Сигналы"))}
    fewer = {value for _, value in found(rows, "Кабели/меньше жил")}
    assert "=D00-WBT100*: LiYCY 2x0,34+SH, у существующих 3x0,14+SH" in fewer


def test_typos(rows: list[Row]) -> None:
    typos = found(rows, "Текст/опечатка")
    for sheet, word in [
        ("=OD/40", "ОБАЗНАЧЕНИЕ"),
        ("=X00+W1/2", "ОБАЗНАЧЕНИЕ"),
        ("=X00+EXT/2", "модкль"),
        ("=X00+W3/3", "Питиние"),
        ("=X00+W1/33", "Неиправность"),
        ("=D00+W12/6", "Водные фидеры"),
        ("=D00+W12/7", "Водные фидеры"),
        ("=OD/3", "будут подключение"),
        ("=X00+W1/10", "ИНВЕРТЕРА"),
        ("=X00+W1/8", "GSN"),
    ]:
        assert (sheet, word) in typos
    # Этих опечаток в ТЗ нет: их нашёл словарь
    assert {word for _, word in found(rows, "Текст/слово")} == {"метеостаницей", "адатер", "гарантированого"}


def test_article_forms(rows: list[Row]) -> None:
    assert ("=X00+W1/80", "6MF28113AA00") in found(rows, "Артикул/запись")


def test_contents_agree_with_sheets(rows: list[Row]) -> None:
    """Оглавление Борана верное: не нашлись только обложка и титул, они без штампа."""
    assert {value for _, value in found(rows, "Оглавление/лишний")} == {"=OD/1", "=OD/2"}
    assert not found(rows, "Оглавление/пропуск") and not found(rows, "Оглавление/название")


def test_marked_pdf(result: Outputs) -> None:
    with pdfium.PdfDocument(PDF) as source, pdfium.PdfDocument(result[1]) as marked:
        assert len(marked) == len(source) == 348
        # =OD/3: четыре чужих шифра и «будут подключение» на двух строках
        added = [raw.FPDFPage_GetAnnotCount(doc[2]) for doc in (marked, source)]
        assert added[0] - added[1] >= 6
