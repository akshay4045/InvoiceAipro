"""Tests for the Duplicate Detection Service."""

import pytest

from app.services.duplicate.duplicate_detector import DuplicateDetector


@pytest.fixture
def detector():
    return DuplicateDetector()


def test_exact_hash_duplicate(detector):
    """Identical file hash indicates confirmed duplicate document."""
    current_invoice = {
        "invoice_number": "INV-100",
        "vendor_name": "Supplier X",
        "total_amount": 250.00,
        "company_id": "comp-1",
    }
    existing = [
        {
            "id": "inv-orig-1",
            "invoice_number": "INV-100",
            "vendor_name": "Supplier X",
            "total_amount": 250.00,
            "file_hash": "abcdef1234567890abcdef1234567890abcdef1234567890abcdef1234567890",
            "company_id": "comp-1",
        }
    ]

    result = detector.check_duplicates(
        invoice_data=current_invoice,
        existing_invoices=existing,
        file_hash="abcdef1234567890abcdef1234567890abcdef1234567890abcdef1234567890",
    )
    assert result.is_duplicate is True
    assert result.overall_confidence >= 0.95
    assert any(s.signal_type == "S1_EXACT_FILE_HASH" for s in result.signals)


def test_same_vendor_invoice_number_duplicate(detector):
    """Same vendor and invoice number within company indicates confirmed duplicate."""
    current_invoice = {
        "invoice_number": "INV-9999",
        "vendor_name": "Acme Widgets",
        "total_amount": 500.00,
        "company_id": "comp-1",
    }
    existing = [
        {
            "id": "inv-orig-2",
            "invoice_number": "INV-9999",
            "vendor_name": "Acme Widgets Inc",
            "total_amount": 500.00,
            "company_id": "comp-1",
            "file_hash": "hash_different",
        }
    ]

    result = detector.check_duplicates(
        invoice_data=current_invoice,
        existing_invoices=existing,
        file_hash="hash_current",
    )
    assert result.is_duplicate is True
    assert any(s.signal_type == "S2_SAME_VENDOR_INVOICE_NUMBER" for s in result.signals)


def test_distinct_invoices_no_duplicate(detector):
    """Different vendor and invoice number should not be marked as duplicate."""
    current_invoice = {
        "invoice_number": "INV-NEW-01",
        "vendor_name": "New Vendor",
        "total_amount": 100.00,
        "company_id": "comp-1",
    }
    existing = [
        {
            "id": "inv-orig-3",
            "invoice_number": "INV-OLD-99",
            "vendor_name": "Old Vendor",
            "total_amount": 900.00,
            "company_id": "comp-1",
            "file_hash": "old_hash",
        }
    ]

    result = detector.check_duplicates(
        invoice_data=current_invoice,
        existing_invoices=existing,
        file_hash="new_hash",
    )
    assert result.is_duplicate is False
    assert result.is_possible_duplicate is False
