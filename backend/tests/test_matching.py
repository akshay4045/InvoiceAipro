"""Tests for the PO-to-Invoice 2-way Matching Service."""

import pytest

from app.models.processing import MatchStatus
from app.services.matching.po_matcher import POMatcher


@pytest.fixture
def matcher():
    return POMatcher()


def test_perfect_two_way_match(matcher):
    """Invoice matching PO on vendor, total, and items should return overall MATCH."""
    po_data = {
        "po_number": "PO-1001",
        "vendor_name": "Apex Technology Corp",
        "currency": "USD",
        "subtotal": 1000.00,
        "tax_amount": 100.00,
        "total_amount": 1100.00,
    }
    po_items = [
        {"description": "Enterprise Software License", "quantity": 10, "unit_price": 100.00, "line_total": 1000.00},
    ]

    invoice_data = {
        "invoice_number": "INV-500",
        "po_reference": "PO-1001",
        "vendor_name": "Apex Technology Corp",
        "currency": "USD",
        "subtotal": 1000.00,
        "tax_amount": 100.00,
        "total_amount": 1100.00,
    }
    invoice_items = [
        {"description": "Enterprise Software License", "quantity": 10, "unit_price": 100.00, "line_total": 1000.00},
    ]

    result = matcher.match_invoice_to_po(invoice_data, invoice_items, po_data, po_items)
    assert result.overall_status == "MATCH"
    assert result.match_score >= 90.0


def test_discrepancy_price_mismatch(matcher):
    """Unit price or total mismatch should be detected and flagged."""
    po_data = {
        "po_number": "PO-2002",
        "vendor_name": "Global Office Supplies",
        "currency": "USD",
        "total_amount": 500.00,
    }
    po_items = [
        {"description": "Ergonomic Chairs", "quantity": 5, "unit_price": 100.00, "line_total": 500.00},
    ]

    # Vendor invoices at $120 each instead of $100
    invoice_data = {
        "invoice_number": "INV-700",
        "po_reference": "PO-2002",
        "vendor_name": "Global Office Supplies",
        "currency": "USD",
        "total_amount": 600.00,
    }
    invoice_items = [
        {"description": "Ergonomic Chairs", "quantity": 5, "unit_price": 120.00, "line_total": 600.00},
    ]

    result = matcher.match_invoice_to_po(invoice_data, invoice_items, po_data, po_items)
    assert result.overall_status in ("MISMATCH", "REVIEW")
    total_comparisons = [c for c in result.header_comparisons if c.field_name == "total_amount"]
    assert len(total_comparisons) == 1
    assert total_comparisons[0].match_status == MatchStatus.MISMATCH


def test_missing_po_returns_not_available(matcher):
    """When no PO exists, match status must be NOT_AVAILABLE without fabricating matches."""
    invoice_data = {"invoice_number": "INV-800", "total_amount": 100.00}
    invoice_items = []

    result = matcher.match_invoice_to_po(invoice_data, invoice_items, po_data=None, po_items=[])
    assert result.overall_status == "NOT_AVAILABLE"
