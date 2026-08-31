"""Pure logic — no DB needed. CSV/XLSX byte generation (spec §59) takes a
plain header+rows list, so it's testable without a database at all."""

import csv
import io
from decimal import Decimal

import openpyxl

from app.services.report_service import ReportService, _serialize


def test_serialize_converts_decimal_to_float():
    assert _serialize(Decimal("100.50")) == 100.50
    assert isinstance(_serialize(Decimal("1")), float)


def test_serialize_passes_through_other_types():
    assert _serialize("hello") == "hello"
    assert _serialize(42) == 42
    assert _serialize(None) is None


def test_write_csv_produces_a_valid_csv_with_header_and_rows():
    service = ReportService.__new__(ReportService)  # no __init__ — pure method under test
    header = ["order_number", "status", "amount"]
    rows = [["ORD-1", "COMPLETED", Decimal("1000")], ["ORD-2", "PENDING", Decimal("2000")]]

    content = service._write_csv(header, rows)
    text = content.decode("utf-8")
    reader = csv.reader(io.StringIO(text))
    parsed = list(reader)

    assert parsed[0] == header
    assert parsed[1] == ["ORD-1", "COMPLETED", "1000.0"]
    assert parsed[2] == ["ORD-2", "PENDING", "2000.0"]


def test_write_xlsx_produces_a_valid_workbook():
    service = ReportService.__new__(ReportService)
    header = ["phone", "role"]
    rows = [["+998901234567", "FARMER"]]

    content = service._write_xlsx(header, rows)
    workbook = openpyxl.load_workbook(io.BytesIO(content))
    sheet = workbook.active

    assert [cell.value for cell in sheet[1]] == header
    assert [cell.value for cell in sheet[2]] == ["+998901234567", "FARMER"]


def test_write_csv_with_no_rows_still_has_a_header():
    service = ReportService.__new__(ReportService)
    content = service._write_csv(["a", "b"], [])
    text = content.decode("utf-8")
    assert text.strip() == "a,b"
