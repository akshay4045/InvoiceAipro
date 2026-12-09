"""Tests for the Financial Validation Engine."""

from decimal import Decimal
import pytest

from app.models.processing import ValidationSeverity, ValidationStatus
from app.services.validation.financial_validator import FinancialValidator


@pytest.fixture
def validator():
    return FinancialValidator()


def test_validation_clean_invoice(validator):
    """Clean invoice with matching arithmetic should pass all rules."""
    invoice_data = {
        "invoice_number": "INV-2026-001",
        "invoice_date": "2026-10-15",
        "vendor_name": "Acme Industrial Supplies",
        "currency": "USD",
        "subtotal": 200.00,
        "tax_amount": 20.00,
        "discount_amount": 0.00,
        "shipping_amount": 0.00,
        "total_amount": 220.00,
    }
    line_items = [
        {"description": "Item A", "quantity": 10, "unit_price": 10.00, "line_total": 100.00},
        {"description": "Item B", "quantity": 2, "unit_price": 50.00, "line_total": 100.00},
    ]

    findings = validator.validate_invoice(invoice_data, line_items)
    
    # Check that there are no error-level failures
    errors = [f for f in findings if f.status == ValidationStatus.FAIL and f.severity == ValidationSeverity.ERROR]
    assert len(errors) == 0, f"Expected 0 errors, got: {[e.explanation for e in errors]}"


def test_validation_arithmetic_mismatch(validator):
    """Line total mismatch (qty * price != total) should trigger R006 failure."""
    invoice_data = {
        "invoice_number": "INV-2026-002",
        "invoice_date": "2026-10-15",
        "vendor_name": "Beta Corp",
        "currency": "USD",
        "subtotal": 150.00,
        "total_amount": 150.00,
    }
    # 2 * 50 = 100, but line_total is claimed as 80
    line_items = [
        {"description": "Item A", "quantity": 2, "unit_price": 50.00, "line_total": 80.00},
    ]

    findings = validator.validate_invoice(invoice_data, line_items)
    r006_failures = [f for f in findings if f.rule_id == "R006" and f.status == ValidationStatus.FAIL]
    assert len(r006_failures) >= 1
    assert "differ from quantity" in r006_failures[0].explanation.lower() or "discrepanc" in r006_failures[0].explanation.lower()


def test_validation_sum_of_lines_mismatch(validator):
    """Sum of lines != subtotal should trigger R007 failure."""
    invoice_data = {
        "invoice_number": "INV-2026-003",
        "invoice_date": "2026-10-15",
        "vendor_name": "Gamma Corp",
        "currency": "USD",
        "subtotal": 500.00,  # Lines sum to 200, but subtotal is 500
        "total_amount": 500.00,
    }
    line_items = [
        {"description": "Item 1", "quantity": 1, "unit_price": 100.00, "line_total": 100.00},
        {"description": "Item 2", "quantity": 1, "unit_price": 100.00, "line_total": 100.00},
    ]

    findings = validator.validate_invoice(invoice_data, line_items)
    r007_failures = [f for f in findings if f.rule_id == "R007" and f.status == ValidationStatus.FAIL]
    assert len(r007_failures) >= 1


def test_validation_missing_invoice_number(validator):
    """Missing or empty invoice number should trigger R001 error."""
    invoice_data = {
        "invoice_number": "",
        "invoice_date": "2026-10-15",
        "vendor_name": "Delta Corp",
        "total_amount": 100.00,
    }
    line_items = [
        {"description": "Service", "quantity": 1, "unit_price": 100.00, "line_total": 100.00},
    ]

    findings = validator.validate_invoice(invoice_data, line_items)
    r001_failures = [f for f in findings if f.rule_id == "R001" and f.status == ValidationStatus.FAIL]
    assert len(r001_failures) == 1
    assert r001_failures[0].severity == ValidationSeverity.ERROR
