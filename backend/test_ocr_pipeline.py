"""Comprehensive test suite for the InvoiceAI Pro OCR & Document Processing Engine."""

import sys
from pathlib import Path
from decimal import Decimal
from datetime import date

# Add backend directory to sys.path
backend_dir = Path(__file__).resolve().parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

def test_file_handler():
    print("Testing File Handler...")
    from app.services.ocr.file_handler import sanitize_filename, compute_bytes_hash

    # Sanitization checks
    assert sanitize_filename("../../../etc/passwd") == "passwd"
    assert sanitize_filename("my invoice #123 (final).pdf") == "my_invoice_123_final.pdf"
    assert sanitize_filename("") == "unnamed_document"
    assert sanitize_filename("normal.png") == "normal.png"

    # Hash checks
    h = compute_bytes_hash(b"hello invoice")
    assert len(h) == 64
    print("  File handler tests passed!")

def test_text_normalizer():
    print("Testing Text Normalizer...")
    from app.services.ocr.text_normalizer import (
        normalize_text,
        normalize_number,
        normalize_date,
        normalize_currency,
        extract_percentage,
    )

    # 1. Number normalization
    assert normalize_number("$1,234.56") == Decimal("1234.56")
    assert normalize_number("1.234,56") == Decimal("1234.56")
    assert normalize_number("1 234.56") == Decimal("1234.56")
    assert normalize_number("€1,234") == Decimal("1234")
    assert normalize_number("Rs.1,234") == Decimal("1234")
    assert normalize_number("-$50.00") == Decimal("-50.00")
    assert normalize_number("($50.00)") == Decimal("-50.00")
    assert normalize_number("50.00 CR") == Decimal("-50.00")
    assert normalize_number("invalid") is None

    # 2. Date normalization
    assert normalize_date("2026-10-15") == date(2026, 10, 15)
    assert normalize_date("10/15/2026") == date(2026, 10, 15)
    assert normalize_date("15/10/2026") == date(2026, 10, 15)
    assert normalize_date("15-Oct-2026") == date(2026, 10, 15)
    assert normalize_date("October 15, 2026") == date(2026, 10, 15)
    assert normalize_date("15.10.2026") == date(2026, 10, 15)

    # 3. Currency normalization
    assert normalize_currency("Total: $500.00") == "USD"
    assert normalize_currency("Amount: €350") == "EUR"
    assert normalize_currency("Net: £1,200") == "GBP"
    assert normalize_currency("Grand Total: ₹45,000") == "INR"
    assert normalize_currency("Amount: CAD 400.00") == "CAD"

    # 4. Percentage extraction
    assert extract_percentage("Tax (18%)") == Decimal("18")
    assert extract_percentage("GST @ 5.5 %") == Decimal("5.5")

    print("  Text normalizer tests passed!")

def test_document_classifier():
    print("Testing Document Classifier...")
    from app.services.ocr.document_classifier import classify_document

    inv_text = """
    TAX INVOICE
    Invoice Number: INV-98765
    Date: 2026-10-15
    Bill To: ACME Corporation
    Subtotal: $1,000.00
    Tax: $100.00
    Amount Due: $1,100.00
    Payment Terms: Net 30
    """
    res1 = classify_document(inv_text)
    assert res1.doc_type == "invoice"
    assert res1.confidence > 0.7

    po_text = """
    PURCHASE ORDER
    PO Number: PO-2026-0045
    Order Date: 2026-09-20
    Vendor Order Confirmation
    Ship To: Factory Floor 2
    Delivery Date: 2026-10-30
    Total Order Amount: $5,400.00
    """
    res2 = classify_document(po_text)
    assert res2.doc_type == "purchase_order"
    assert res2.confidence > 0.7

    print("  Document classifier tests passed!")

def test_field_extractor():
    print("Testing Field Extractor...")
    from app.services.ocr.field_extractor import FieldExtractor

    sample_doc = """
    Global Supplies Inc.
    100 Industrial Parkway, Austin, TX 78701
    Tax ID: US-987654321

    TAX INVOICE
    Invoice #: INV-2026-904
    Invoice Date: 15-Oct-2026
    Due Date: 15-Nov-2026
    PO Number: PO-88712
    Payment Terms: Net 30

    Bill To:
    Apex Tech Solutions
    500 Innovation Way, Suite 400
    San Francisco, CA 94105

    Description             Qty    Rate       Total
    Cloud Migration Service  10   $150.00   $1,500.00
    Database Audit            1   $500.00     $500.00

    Subtotal: $2,000.00
    Tax (10%): $200.00
    Shipping: $50.00
    Total Amount: $2,250.00
    """

    fe = FieldExtractor()
    extracted = fe.extract_fields(sample_doc)

    assert extracted.get_value("invoice_number") == "INV-2026-904"
    assert extracted.get_value("invoice_date") == date(2026, 10, 15)
    assert extracted.get_value("due_date") == date(2026, 11, 15)
    assert extracted.get_value("po_number") == "PO-88712"
    assert extracted.get_value("payment_terms") == "Net 30"
    assert extracted.get_value("subtotal") == Decimal("2000.00")
    assert extracted.get_value("tax_amount") == Decimal("200.00")
    assert extracted.get_value("total_amount") == Decimal("2250.00")
    assert extracted.get_value("shipping") == Decimal("50.00")
    assert extracted.get_value("currency") == "USD"
    assert "Global Supplies" in extracted.get_value("vendor_name", "")
    assert "Apex Tech" in extracted.get_value("buyer_name", "")
    assert extracted.get_value("vendor_tax_id") == "US-987654321"

    print("  Field extractor tests passed!")

def test_line_item_extractor():
    print("Testing Line Item Extractor...")
    from app.services.ocr.line_item_extractor import LineItemExtractor

    sample_doc = """
    TAX INVOICE
    Invoice #: INV-1001

    Description                    Qty    Price      Amount
    Enterprise License Pack          2    $450.00    $900.00
    Priority Support 24/7           12     $50.00    $600.00
      Includes dedicated SLA
    Hardware Dongle                  5     $20.00    $100.00

    Subtotal: $1,600.00
    Total Amount: $1,600.00
    """

    lie = LineItemExtractor()
    items = lie.extract_line_items(sample_doc)

    assert len(items) == 3
    assert items[0].quantity == Decimal("2")
    assert items[0].unit_price == Decimal("450.00")
    assert items[0].line_total == Decimal("900.00")
    assert "Enterprise License Pack" in items[0].description

    assert items[1].quantity == Decimal("12")
    assert items[1].unit_price == Decimal("50.00")
    assert items[1].line_total == Decimal("600.00")
    # Wrapped description continuation check
    assert "Includes dedicated SLA" in items[1].description

    assert items[2].quantity == Decimal("5")
    assert items[2].unit_price == Decimal("20.00")
    assert items[2].line_total == Decimal("100.00")

    print("  Line item extractor tests passed!")

def test_pipeline():
    print("Testing Pipeline Orchestration...")
    import tempfile
    from app.services.ocr.pipeline import DocumentProcessor

    sample_doc = """
    Vendor: Acme Corporation
    123 Main St, Springfield

    INVOICE
    Invoice No: ACME-5542
    Date: 2026-10-10
    Due Date: 2026-11-10
    PO Ref: PO-9912

    Bill To:
    Beta LLC
    789 Oak Ave, Metropolis

    Item Description         Quantity   Unit Price   Line Total
    Widget A                       10        10.00       100.00
    Widget B                        2        50.00       100.00

    Subtotal: 200.00
    Tax: 20.00
    Total: 220.00
    """

    # Create temporary text file as a mock document
    with tempfile.NamedTemporaryFile("w+", suffix=".txt", delete=False) as tmp:
        tmp.write(sample_doc)
        tmp_path = tmp.name

    processor = DocumentProcessor()
    result = processor.process_document(tmp_path, company_id="test_corp", doc_type_hint="invoice")

    assert result.doc_type == "invoice"
    assert result.extracted_fields["invoice_number"]["value"] == "ACME-5542"
    assert len(result.line_items) == 2
    assert result.overall_confidence > 0.7
    assert result.file_hash != ""

    Path(tmp_path).unlink(missing_ok=True)
    print("  Pipeline tests passed!")

if __name__ == "__main__":
    test_file_handler()
    test_text_normalizer()
    test_document_classifier()
    test_field_extractor()
    test_line_item_extractor()
    test_pipeline()
    print("\nALL OCR ENGINE TESTS PASSED SUCCESSFULLY!")
