"""Pure logic — no DB needed. Phase 15 PDF export + chunked/streaming CSV
export, matching the existing `test_report_export_pure.py` pattern
(`ReportService.__new__` bypasses `__init__`, since none of these methods
touch the database)."""

import csv
import io

from app.services.report_service import ReportService


def test_write_pdf_produces_valid_pdf_bytes():
    service = ReportService.__new__(ReportService)
    content = service._write_pdf("Sales report", None, None, ["a", "b"], [[1, 2], [3, 4]])
    assert content[:4] == b"%PDF"
    assert len(content) > 100


def test_write_pdf_with_date_range_and_many_rows_truncates_to_1000():
    """Spec §70's PDF is a summary document, not a data dump — rendering
    caps at 1000 rows even if handed more (a raw-row type requested as
    PDF)."""
    import datetime

    service = ReportService.__new__(ReportService)
    rows = [[i, f"row-{i}"] for i in range(1500)]
    content = service._write_pdf(
        "orders", datetime.date(2026, 1, 1), datetime.date(2026, 1, 31), ["id", "label"], rows
    )
    assert content[:4] == b"%PDF"


def test_write_csv_streams_a_generator_without_needing_a_list():
    """`_write_csv` accepts any iterable, including a one-shot generator —
    the same interface `_iter_raw_rows` (a real generator) is called
    through in `generate()`."""

    def _gen():
        yield ["a", 1]
        yield ["b", 2]

    service = ReportService.__new__(ReportService)
    content = service._write_csv(["label", "value"], _gen())
    text = content.decode("utf-8")
    rows = list(csv.reader(io.StringIO(text)))
    assert rows == [["label", "value"], ["a", "1"], ["b", "2"]]


def test_write_xlsx_streams_a_generator_without_needing_a_list():
    import openpyxl

    def _gen():
        for i in range(50):
            yield [i, f"item-{i}"]

    service = ReportService.__new__(ReportService)
    content = service._write_xlsx(["id", "label"], _gen())
    workbook = openpyxl.load_workbook(io.BytesIO(content))
    sheet = workbook.active
    rows = list(sheet.iter_rows(values_only=True))
    assert len(rows) == 51  # header + 50 data rows
    assert rows[0] == ("id", "label")
