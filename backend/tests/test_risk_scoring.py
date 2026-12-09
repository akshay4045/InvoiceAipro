"""Tests for the Risk Scoring Engine."""

import pytest

from app.models.vendor import RiskLevel
from app.services.risk.risk_scorer import RiskScorer


@pytest.fixture
def scorer():
    return RiskScorer()


def test_clean_invoice_low_risk(scorer):
    """Clean invoice with no errors or duplicates should receive LOW risk classification."""
    invoice_data = {
        "invoice_number": "INV-101",
        "vendor_name": "Reliable Vendor",
        "total_amount": 200.00,
        "ocr_confidence": 0.95,
        "po_reference": "PO-101",
    }
    validation_findings = []  # No validation errors
    match_result = {"overall_status": "MATCH"}
    duplicate_result = {"is_duplicate": False, "is_possible_duplicate": False}

    assessment = scorer.calculate_risk(
        invoice_data=invoice_data,
        validation_findings=validation_findings,
        match_result=match_result,
        duplicate_result=duplicate_result,
    )

    assert assessment.risk_level == RiskLevel.LOW
    assert assessment.risk_score <= 30.0


def test_duplicate_and_validation_error_high_risk(scorer):
    """Invoice that is a confirmed duplicate and has arithmetic errors should be HIGH risk."""
    invoice_data = {
        "invoice_number": "INV-DUP-1",
        "vendor_name": "Suspicious Vendor",
        "total_amount": 75000.00,
        "ocr_confidence": 0.40,
    }
    validation_findings = [
        {"rule_id": "R006", "severity": "error", "status": "fail", "explanation": "Arithmetic error"},
        {"rule_id": "R008", "severity": "error", "status": "fail", "explanation": "Total mismatch"},
    ]
    duplicate_result = {
        "is_duplicate": True,
        "is_possible_duplicate": True,
        "overall_confidence": 0.95,
        "signals": [{"signal_type": "IDENTICAL_INVOICE_NUMBER", "confidence_score": 0.95}],
    }

    assessment = scorer.calculate_risk(
        invoice_data=invoice_data,
        validation_findings=validation_findings,
        duplicate_result=duplicate_result,
    )

    assert assessment.risk_level == RiskLevel.HIGH
    assert assessment.risk_score >= 60.0
    assert any(s.signal_id == "RS04" and s.triggered for s in assessment.signals)


def test_risk_scoring_determinism(scorer):
    """Identical inputs must yield identical risk scores and signals."""
    invoice_data = {"invoice_number": "INV-DET-1", "total_amount": 1200.00}
    val = [{"rule_id": "R003", "severity": "warning", "status": "fail"}]

    res1 = scorer.calculate_risk(invoice_data=invoice_data, validation_findings=val)
    res2 = scorer.calculate_risk(invoice_data=invoice_data, validation_findings=val)

    assert res1.risk_score == res2.risk_score
    assert res1.risk_level == res2.risk_level
    assert len(res1.signals) == len(res2.signals)
