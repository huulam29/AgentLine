"""Excel files (spec 039): read back by our own reader, and checked part by part."""

from __future__ import annotations

import io
import re
import zipfile
from xml.etree import ElementTree

from agentline.tables import read_rows
from agentline.xlsxwrite import _names, write_xlsx


def part(data: bytes, name: str = "xl/worksheets/sheet1.xml") -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for n in z.namelist():
            ElementTree.fromstring(z.read(n))
        return z.read(name).decode()


def cell(value: object) -> str:
    sheet = part(write_xlsx([("T", [["Head"], [value]])]))
    m = re.search(r'<c r="A2"( .*?)</c>', sheet)
    return m[1] if m else ""


def test_it_reads_back_as_it_was() -> None:
    rows = [
        ["Date", "Seller", "Amount"],
        ["2026-03-10", "Zoë & <Sons>\nLtd", "78.00"],
        ["", "B", "5"],
    ]
    got = read_rows("t.xlsx", write_xlsx([("Receipts", rows)]))
    assert got.rows[0] == rows[0]
    assert got.rows[1][:2] == ["2026-03-10", "Zoë & <Sons>\nLtd"] and float(got.rows[1][2]) == 78
    assert got.rows[2] == ["", "B", "5"]


def test_numbers_and_dates_only_when_there_is_no_doubt() -> None:
    for value, written in (
        ("12", ' s="4"><v>12</v>'),
        (12.5, ' s="4"><v>12.5</v>'),
        ("-3.50", ' s="3"><v>-3.50</v>'),
        ("2026-03-10", ' s="2"><v>46091</v>'),
        ("1900-03-01", ' s="2"><v>61</v>'),
    ):
        assert cell(value) == written, value
    for value in ("007", "+49 30 1234", "1,234", "1.234.567", "12345678901234567", "2026-02-30",
                  "1899-01-01", "12%", "=1+1", "-", True, float("nan"), "1e5", "٣"):  # fmt: skip
        assert 't="inlineStr"' in cell(value), value
    assert "<f>" not in cell("=HYPERLINK(1)") and ">Yes<" in cell(True)
    assert cell(None) == cell("") == ""


def test_text_excel_would_choke_on_or_change() -> None:
    assert "_x005F_x0041_" in cell("_x0041_")
    assert "ab" in cell("a\x00\x1f\ufffeb")
    assert len(cell("x" * 40_000)) < 33_000


def test_sheet_names() -> None:
    assert _names(["a/b:c", "", "A b c", "x" * 40, "x" * 40, "History", "'q'"]) == [
        "a b c", "Table 2", "A b c (2)", "x" * 31, "x" * 27 + " (2)", "History (2)", "q",
    ]  # fmt: skip


def test_the_same_tables_give_the_same_bytes() -> None:
    sheets = [("A", [["a"], ["1"]]), ("B", [["b"]])]
    assert write_xlsx(sheets) == write_xlsx(sheets)
    assert 'name="B" sheetId="2"' in part(write_xlsx(sheets), "xl/workbook.xml")
    assert part(write_xlsx([])).count("<row") == 0
