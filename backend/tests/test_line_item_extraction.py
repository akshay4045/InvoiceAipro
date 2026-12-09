"""Focused test suite for line item extraction on invoices and purchase orders."""

from decimal import Decimal
from pathlib import Path
import pytest

from app.services.ocr.line_item_extractor import LineItemExtractor
from app.services.ocr.pipeline import DocumentProcessor


def find_user_pdf(pattern: str) -> Path:
    """Helper to locate user test PDFs in uploads or test-data directories."""
    search_dirs = [
        Path(r"C:\Users\ASUS\.gemini\antigravity\scratch\invoiceai-pro\backend\uploads"),
        Path(r"C:\Users\ASUS\.gemini\antigravity\scratch\invoiceai-pro\test-data"),
    ]
    for d in search_dirs:
        if d.exists():
            for f in d.rglob("*.pdf"):
                if pattern.lower() in f.name.lower():
                    return f
    pytest.skip(f"Test document matching '{pattern}' not found on disk.")


def test_user_actual_invoice_line_item_extraction():
    """Verify that user's actual invoice extracts all line items with correct numbers."""
    inv_path = find_user_pdf("invoice_ai_pro_test_invoice.pdf")
    processor = DocumentProcessor()
    res = processor.process_document(str(inv_path), doc_type_hint="invoice")

    assert res is not None
    assert len(res.line_items) == 2, f"Expected 2 line items, got {len(res.line_items)}: {res.line_items}"

    item1 = res.line_items[0]
    assert "Copier Paper" in item1["description"]
    assert item1["quantity"] == 100.0
    assert item1["unit_price"] == 500.0
    assert item1["line_total"] == 50000.0

    item2 = res.line_items[1]
    assert "Ballpoint Pens" in item2["description"]
    assert item2["quantity"] == 20.0
    assert item2["unit_price"] == 150.0
    assert item2["line_total"] == 3000.0


def test_user_actual_po_line_item_extraction():
    """Verify that user's actual PO extracts all line items with correct numbers."""
    po_path = find_user_pdf("invoice_ai_pro_matching_purchase_order.pdf")
    processor = DocumentProcessor()
    res = processor.process_document(str(po_path), doc_type_hint="purchase_order")

    assert res is not None
    assert len(res.line_items) == 2, f"Expected 2 line items, got {len(res.line_items)}: {res.line_items}"

    item1 = res.line_items[0]
    assert "Copier Paper" in item1["description"]
    assert item1["quantity"] == 100.0
    assert item1["unit_price"] == 500.0
    assert item1["line_total"] == 50000.0

    item2 = res.line_items[1]
    assert "Ballpoint Pens" in item2["description"]
    assert item2["quantity"] == 20.0
    assert item2["unit_price"] == 150.0
    assert item2["line_total"] == 3000.0


def test_inr_sample_documents_extraction():
    """Verify line item extraction on INR test documents."""
    po_path = Path(r"C:\Users\ASUS\.gemini\antigravity\scratch\invoiceai-pro\test-data\purchase_order_PO-2026-IN4580.pdf")
    if not po_path.exists():
        pytest.skip("Test file purchase_order_PO-2026-IN4580.pdf not found.")

    processor = DocumentProcessor()
    res = processor.process_document(str(po_path), doc_type_hint="purchase_order")

    assert len(res.line_items) >= 2, f"Expected line items in PO, got {len(res.line_items)}"
    assert res.line_items[0]["quantity"] == 5.0
    assert res.line_items[0]["unit_price"] == 12000.0
    assert res.line_items[0]["line_total"] == 60000.0


def test_text_and_pipe_line_item_extractor():
    """Verify that general text tables with pipe delimiters extract cleanly."""
    lie = LineItemExtractor()
    sample_text = (
        "Item Description | Quantity | Unit Price | Total\n"
        "Hydraulic Servo Actuators | 4 | 1250.00 | 5000.00\n"
        "Titanium Mounting Brackets | 10 | 150.00 | 1500.00\n"
    )
    items = lie.extract_line_items(sample_text)
    assert len(items) == 2
    assert items[0].quantity == Decimal("4")
    assert items[0].unit_price == Decimal("1250.00")
    assert items[0].line_total == Decimal("5000.00")
    assert items[1].quantity == Decimal("10")
    assert items[1].unit_price == Decimal("150.00")
    assert items[1].line_total == Decimal("1500.00")
