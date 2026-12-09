"""Duplicate invoice detection engine for InvoiceAI Pro.

Detects potential and confirmed duplicate invoice submissions using multi-signal heuristics:
S1: Exact file content hash match (1.00)
S2: Same company + same vendor + same invoice number (0.95)
S3: Same vendor + same total amount + same invoice date (0.70)
S4: Similar vendor + similar total amount (within 1%) + proximate date (within 7 days) (0.50)
"""

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
import re
from typing import Any, Dict, List, Optional, Union

from app.services.matching.text_similarity import (
    combined_similarity,
    normalize_for_comparison,
)
from app.services.validation.financial_validator import to_date, to_decimal


@dataclass
class DuplicateSignal:
    """Represents a specific duplicate detection signal trigger."""

    signal_type: str  # S1_EXACT_FILE_HASH, S2_SAME_VENDOR_INVOICE_NUM, etc.
    signal_details: Dict[str, Any]
    confidence_score: float
    matched_invoice_id: Optional[str]
    is_confirmed: bool

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "signal_type": self.signal_type,
            "signal_details": self.signal_details,
            "confidence_score": self.confidence_score,
            "matched_invoice_id": self.matched_invoice_id,
            "is_confirmed": self.is_confirmed,
        }


@dataclass
class DuplicateCheckResult:
    """Aggregated duplicate detection result for an invoice."""

    is_duplicate: bool  # Confirmed duplicate (confidence >= 0.9)
    is_possible_duplicate: bool  # Possible duplicate (confidence >= 0.5)
    duplicate_of_id: Optional[str] = None
    signals: List[DuplicateSignal] = field(default_factory=list)
    overall_confidence: float = 0.0
    explanation: str = "No duplicate invoices detected."

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "is_duplicate": self.is_duplicate,
            "is_possible_duplicate": self.is_possible_duplicate,
            "duplicate_of_id": self.duplicate_of_id,
            "signals": [s.to_dict() for s in self.signals],
            "overall_confidence": round(self.overall_confidence, 4),
            "explanation": self.explanation,
        }


def normalize_vendor_name(name: Optional[str]) -> str:
    """Normalize vendor name by stripping legal designations, punctuation, and extra whitespace."""
    if not name:
        return ""
    norm = normalize_for_comparison(name)
    # Remove common corporate suffixes
    suffixes = [
        r"\binc\b",
        r"\bincorporated\b",
        r"\bcorp\b",
        r"\bcorporation\b",
        r"\bllc\b",
        r"\bltd\b",
        r"\blimited\b",
        r"\bgmbh\b",
        r"\bco\b",
        r"\bcompany\b",
        r"\bsa\b",
        r"\bplc\b",
    ]
    for s in suffixes:
        norm = re.sub(s, "", norm)
    norm = re.sub(r"\s+", " ", norm).strip()
    return norm


def normalize_invoice_number(inv_num: Optional[str]) -> str:
    """Normalize invoice number by stripping prefixes, dashes, symbols, and leading zeros."""
    if not inv_num:
        return ""
    norm = str(inv_num).lower().strip()
    # Strip common prefix labels like 'inv', 'invoice', 'no', '#'
    norm = re.sub(r"^(invoice|inv|no|num|#)[\s\-_.:]*", "", norm)
    # Remove all non-alphanumeric characters
    norm = re.sub(r"[^a-z0-9]", "", norm)
    # Strip leading zeros if numeric portion remains
    lstripped = norm.lstrip("0")
    return lstripped if lstripped else norm


class DuplicateDetector:
    """Duplicate invoice detection engine with multi-signal confidence scoring."""

    def __init__(
        self,
        confirmed_threshold: float = 0.90,
        possible_threshold: float = 0.50,
        amount_variance_tolerance: float = 0.01,  # 1% variance
        date_proximity_days: int = 7,
    ) -> None:
        """Initialize detector with customizable thresholds.

        Args:
            confirmed_threshold: Minimum confidence score to mark confirmed duplicate (default 0.90).
            possible_threshold: Minimum confidence score to mark possible duplicate (default 0.50).
            amount_variance_tolerance: Relative allowable total discrepancy (0.01 = 1%).
            date_proximity_days: Day window for close invoice dates (default 7 days).
        """
        self.confirmed_threshold = float(confirmed_threshold)
        self.possible_threshold = float(possible_threshold)
        self.amount_variance_tolerance = float(amount_variance_tolerance)
        self.date_proximity_days = int(date_proximity_days)

    def check_duplicates(
        self,
        invoice_data: Dict[str, Any],
        existing_invoices: Optional[List[Dict[str, Any]]] = None,
        file_hash: Optional[str] = None,
    ) -> DuplicateCheckResult:
        """Evaluate invoice against existing database records for duplicate signals.

        Args:
            invoice_data: Current invoice attributes.
            existing_invoices: List of candidate historical invoice records.
            file_hash: SHA-256 or MD5 hash of current invoice file.

        Returns:
            DuplicateCheckResult containing triggers, confidence, and matched invoice IDs.
        """
        existing_invoices = existing_invoices or []
        if not existing_invoices:
            return DuplicateCheckResult(
                is_duplicate=False,
                is_possible_duplicate=False,
                duplicate_of_id=None,
                signals=[],
                overall_confidence=0.0,
                explanation="First invoice in company or no existing invoices available for comparison.",
            )

        current_id = str(invoice_data.get("id") or "").strip()
        current_hash = (
            file_hash or invoice_data.get("file_hash") or ""
        ).strip().lower()
        current_inv_num = normalize_invoice_number(invoice_data.get("invoice_number"))
        current_vendor = normalize_vendor_name(invoice_data.get("vendor_name"))
        current_date = to_date(invoice_data.get("invoice_date"))
        current_total = to_decimal(invoice_data.get("total_amount"))

        signals: List[DuplicateSignal] = []

        for existing in existing_invoices:
            ex_id = str(existing.get("id") or "").strip()
            # Do not compare invoice to itself
            if current_id and ex_id and current_id == ex_id:
                continue

            ex_hash = (existing.get("file_hash") or "").strip().lower()
            ex_inv_num = normalize_invoice_number(existing.get("invoice_number"))
            ex_vendor = normalize_vendor_name(existing.get("vendor_name"))
            ex_date = to_date(existing.get("invoice_date"))
            ex_total = to_decimal(existing.get("total_amount"))

            # S1: Exact file hash match (confidence: 1.0)
            if current_hash and ex_hash and current_hash == ex_hash:
                signals.append(
                    DuplicateSignal(
                        signal_type="S1_EXACT_FILE_HASH",
                        signal_details={
                            "matched_invoice_id": ex_id,
                            "file_hash": current_hash,
                        },
                        confidence_score=1.0,
                        matched_invoice_id=ex_id,
                        is_confirmed=True,
                    )
                )

            # S2: Same company + same vendor + same invoice_number (confidence: 0.95)
            if (
                current_vendor
                and ex_vendor
                and current_inv_num
                and ex_inv_num
                and current_vendor == ex_vendor
                and current_inv_num == ex_inv_num
            ):
                signals.append(
                    DuplicateSignal(
                        signal_type="S2_SAME_VENDOR_INVOICE_NUMBER",
                        signal_details={
                            "matched_invoice_id": ex_id,
                            "vendor_name": invoice_data.get("vendor_name"),
                            "invoice_number": invoice_data.get("invoice_number"),
                        },
                        confidence_score=0.95,
                        matched_invoice_id=ex_id,
                        is_confirmed=True,
                    )
                )

            # S3: Same vendor + same total + same date (confidence: 0.70)
            if (
                current_vendor
                and ex_vendor
                and current_total is not None
                and ex_total is not None
                and current_date is not None
                and ex_date is not None
            ):
                is_same_vendor = (
                    current_vendor == ex_vendor
                    or combined_similarity(current_vendor, ex_vendor) >= 0.85
                )
                is_same_total = abs(current_total - ex_total) <= Decimal("0.02")
                is_same_date = current_date == ex_date

                if is_same_vendor and is_same_total and is_same_date:
                    signals.append(
                        DuplicateSignal(
                            signal_type="S3_SAME_VENDOR_AMOUNT_DATE",
                            signal_details={
                                "matched_invoice_id": ex_id,
                                "vendor_name": invoice_data.get("vendor_name"),
                                "total_amount": f"{current_total:.2f}",
                                "invoice_date": current_date.isoformat(),
                            },
                            confidence_score=0.70,
                            matched_invoice_id=ex_id,
                            is_confirmed=False,
                        )
                    )

            # S4: Similar vendor name + similar total (within 1%) + close date (within 7 days) (confidence: 0.50)
            if (
                current_vendor
                and ex_vendor
                and current_total is not None
                and ex_total is not None
                and current_date is not None
                and ex_date is not None
            ):
                vendor_sim = combined_similarity(current_vendor, ex_vendor)
                is_sim_vendor = vendor_sim >= 0.70

                max_t = max(abs(current_total), abs(ex_total))
                pct_diff = (
                    float(abs(current_total - ex_total) / max_t)
                    if max_t > Decimal("0.00")
                    else 0.0
                )
                is_sim_total = pct_diff <= self.amount_variance_tolerance

                date_diff_days = abs((current_date - ex_date).days)
                is_close_date = date_diff_days <= self.date_proximity_days

                # Avoid duplicating S3 if S3 already matched exactly
                if is_sim_vendor and is_sim_total and is_close_date:
                    if not (current_vendor == ex_vendor and current_total == ex_total and current_date == ex_date):
                        signals.append(
                            DuplicateSignal(
                                signal_type="S4_SIMILAR_VENDOR_AMOUNT_DATE",
                                signal_details={
                                    "matched_invoice_id": ex_id,
                                    "vendor_similarity": round(vendor_sim, 2),
                                    "amount_variance_pct": round(pct_diff * 100, 2),
                                    "date_difference_days": date_diff_days,
                                },
                                confidence_score=0.50,
                                matched_invoice_id=ex_id,
                                is_confirmed=False,
                            )
                        )

        if not signals:
            return DuplicateCheckResult(
                is_duplicate=False,
                is_possible_duplicate=False,
                duplicate_of_id=None,
                signals=[],
                overall_confidence=0.0,
                explanation="No duplicate signals detected across existing records.",
            )

        # Sort signals descending by confidence score
        signals.sort(key=lambda s: s.confidence_score, reverse=True)
        top_signal = signals[0]
        overall_confidence = top_signal.confidence_score
        duplicate_of_id = top_signal.matched_invoice_id

        is_confirmed = overall_confidence >= self.confirmed_threshold
        is_possible = overall_confidence >= self.possible_threshold

        explanation_parts = []
        for s in signals:
            desc = s.signal_type.replace("_", " ").title()
            explanation_parts.append(
                f"{desc} against invoice {s.matched_invoice_id or 'unknown'} (confidence: {s.confidence_score * 100:.0f}%)"
            )
        explanation = "; ".join(explanation_parts)

        return DuplicateCheckResult(
            is_duplicate=is_confirmed,
            is_possible_duplicate=is_possible,
            duplicate_of_id=duplicate_of_id,
            signals=signals,
            overall_confidence=overall_confidence,
            explanation=explanation,
        )
