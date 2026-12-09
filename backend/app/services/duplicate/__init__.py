"""Duplicate invoice detection package for InvoiceAI Pro."""

from app.services.duplicate.duplicate_detector import (
    DuplicateCheckResult,
    DuplicateDetector,
    DuplicateSignal,
    normalize_invoice_number,
    normalize_vendor_name,
)

__all__ = [
    "DuplicateCheckResult",
    "DuplicateDetector",
    "DuplicateSignal",
    "normalize_invoice_number",
    "normalize_vendor_name",
]
