"""Tests verifying generalization of field and line item extraction across unseen layouts."""

from datetime import date
from decimal import Decimal
import pytest

from app.services.ocr.field_extractor import FieldExtractor
from app.services.ocr.line_item_extractor import LineItemExtractor
from app.services.ocr.pipeline import DocumentProcessor


def test_diverse_invoice_number_formats():
    """Verify invoice number extraction across distinct vendor formats and label conventions."""
    fe = FieldExtractor()

    cases = [
        ("INVOICE # 98124\nDate: 2026-01-01", "98124"),
        ("Tax Invoice\nInvoice Number: INV/2026/0889\nTotal: 100", "INV/2026/0889"),
        ("Factura No: FAC-990-B\nFecha: 2026-05-10", "FAC-990-B"),
        ("Billing Statement\nBill No.: B-77812.A\nDue: 2026-06-01", "B-77812.A"),
        ("INVOICE\nReference: REF-2026-554\nSubtotal: 200", "REF-2026-554"),
        ("Commercial Invoice\nInv ID: 10042\nTotal: $500", "10042"),
        ("Tech Corp\nINVOICE\nNo: 44219\nDate: 2026-07-15", "44219"),
        ("Document Number: DOC-9901-X\nCustomer: Acme", "DOC-9901-X"),
    ]

    for doc_text, expected_number in cases:
        extracted = fe.extract_fields(doc_text)
        actual = extracted.get_value("invoice_number")
        assert actual == expected_number, f"Failed for text: {doc_text!r}, expected {expected_number}, got {actual}"


def test_diverse_date_formats():
    """Verify invoice date normalization across US, European, and text-based formats."""
    fe = FieldExtractor()

    cases = [
        ("Invoice Date: 2026-10-15", date(2026, 10, 15)),
        ("Date of Invoice: 15/10/2026", date(2026, 10, 15)),
        ("Billing Date: 10/15/2026", date(2026, 10, 15)),
        ("Issue Date: 15-Oct-2026", date(2026, 10, 15)),
        ("Dated: October 15, 2026", date(2026, 10, 15)),
        ("Inv Date: 15.10.2026", date(2026, 10, 15)),
    ]

    for doc_text, expected_date in cases:
        extracted = fe.extract_fields(doc_text)
        actual = extracted.get_value("invoice_date")
        assert actual == expected_date, f"Failed for {doc_text!r}: expected {expected_date}, got {actual}"


def test_diverse_line_item_table_structures():
    """Verify line item extraction handles differing column orders and formatting."""
    lie = LineItemExtractor()

    # Table with Quantity before Description
    table_text = """
    Invoice No: INV-4501
    
    Item   Qty   Unit Price    Amount
    1       5        $20.00   $100.00
    2       2       $150.00   $300.00
    3      10        $15.50   $155.00
    
    Subtotal: $555.00
    """
    items = lie.extract_line_items(table_text)
    assert len(items) == 3
    assert items[0].quantity == Decimal("5")
    assert items[0].unit_price == Decimal("20.00")
    assert items[0].line_total == Decimal("100.00")

    assert items[1].quantity == Decimal("2")
    assert items[1].unit_price == Decimal("150.00")
    assert items[1].line_total == Decimal("300.00")

    assert items[2].quantity == Decimal("10")
    assert items[2].unit_price == Decimal("15.50")
    assert items[2].line_total == Decimal("155.00")
