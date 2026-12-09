"""Risk scoring and anomaly detection engine for InvoiceAI Pro.

Evaluates composite risk across validation errors, PO discrepancies,
duplicate likelihood, OCR quality, and transaction thresholds.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Union

from app.models.processing import MatchStatus, ValidationSeverity, ValidationStatus
from app.models.vendor import RiskLevel
from app.services.validation.financial_validator import to_decimal


@dataclass
class RiskSignal:
    """Individual evaluated risk signal indicator."""

    signal_id: str
    signal_name: str
    weight: float
    value: Optional[str]
    triggered: bool
    explanation: str

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "signal_id": self.signal_id,
            "signal_name": self.signal_name,
            "weight": self.weight,
            "value": self.value,
            "triggered": self.triggered,
            "explanation": self.explanation,
        }


@dataclass
class RiskAssessment:
    """Consolidated risk assessment score and signal breakdown."""

    risk_score: float  # 0.0 to 100.0
    risk_level: RiskLevel  # LOW, MEDIUM, HIGH
    signals: List[RiskSignal] = field(default_factory=list)
    explanation: str = ""
    calculated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "risk_score": round(self.risk_score, 2),
            "risk_level": self.risk_level.value if isinstance(self.risk_level, RiskLevel) else str(self.risk_level),
            "signals": [s.to_dict() for s in self.signals],
            "explanation": self.explanation,
            "calculated_at": self.calculated_at.isoformat(),
        }


class RiskScorer:
    """Multi-dimensional risk scoring engine for AP invoices."""

    def __init__(
        self,
        large_amount_threshold: Union[Decimal, float, str] = Decimal("50000.00"),
        low_ocr_threshold: float = 0.70,
        very_low_ocr_threshold: float = 0.50,
        w_validation_errors: float = 15.0,
        w_validation_warnings: float = 5.0,
        w_missing_critical: float = 10.0,
        w_confirmed_duplicate: float = 40.0,
        w_possible_duplicate: float = 20.0,
        w_po_total_mismatch: float = 15.0,
        w_po_qty_mismatch: float = 10.0,
        w_po_price_mismatch: float = 10.0,
        w_ocr_low: float = 10.0,
        w_ocr_very_low: float = 20.0,
        w_no_po: float = 5.0,
        w_large_amount: float = 5.0,
        w_round_amount: float = 3.0,
    ) -> None:
        """Initialize risk scorer with configurable weights and parameter thresholds."""
        self.large_amount_threshold = (
            to_decimal(large_amount_threshold) or Decimal("50000.00")
        )
        self.low_ocr_threshold = float(low_ocr_threshold)
        self.very_low_ocr_threshold = float(very_low_ocr_threshold)

        self.w_validation_errors = float(w_validation_errors)
        self.w_validation_warnings = float(w_validation_warnings)
        self.w_missing_critical = float(w_missing_critical)
        self.w_confirmed_duplicate = float(w_confirmed_duplicate)
        self.w_possible_duplicate = float(w_possible_duplicate)
        self.w_po_total_mismatch = float(w_po_total_mismatch)
        self.w_po_qty_mismatch = float(w_po_qty_mismatch)
        self.w_po_price_mismatch = float(w_po_price_mismatch)
        self.w_ocr_low = float(w_ocr_low)
        self.w_ocr_very_low = float(w_ocr_very_low)
        self.w_no_po = float(w_no_po)
        self.w_large_amount = float(w_large_amount)
        self.w_round_amount = float(w_round_amount)

    def calculate_risk(
        self,
        invoice_data: Dict[str, Any],
        validation_findings: Optional[List[Any]] = None,
        match_result: Optional[Any] = None,
        duplicate_result: Optional[Any] = None,
        vendor_history: Optional[Dict[str, Any]] = None,
    ) -> RiskAssessment:
        """Calculate holistic risk assessment for an invoice across all dimensions.

        Args:
            invoice_data: Dictionary of invoice attributes.
            validation_findings: List of ValidationFinding instances or dicts.
            match_result: MatchingResult instance or dict.
            duplicate_result: DuplicateCheckResult instance or dict.
            vendor_history: Historical analytics summary for vendor.

        Returns:
            RiskAssessment object with calculated score, category, and signal details.
        """
        validation_findings = validation_findings or []
        signals: List[RiskSignal] = []

        # RS01: Validation errors present (weight: 15)
        signals.append(self._check_rs01_validation_errors(validation_findings))

        # RS02: Validation warnings present (weight: 5)
        signals.append(self._check_rs02_validation_warnings(validation_findings))

        # RS03: Missing critical fields (vendor, total, invoice#) (weight: 10 per missing)
        signals.append(self._check_rs03_missing_critical(invoice_data))

        # RS04: Is confirmed duplicate (weight: 40)
        signals.append(self._check_rs04_confirmed_duplicate(duplicate_result))

        # RS05: Is possible duplicate (weight: 20)
        signals.append(self._check_rs05_possible_duplicate(duplicate_result))

        # RS06: PO mismatch on total (weight: 15)
        signals.append(self._check_rs06_po_total_mismatch(match_result))

        # RS07: PO mismatch on quantities (weight: 10)
        signals.append(self._check_rs07_po_qty_mismatch(match_result))

        # RS08: PO mismatch on prices (weight: 10)
        signals.append(self._check_rs08_po_price_mismatch(match_result))

        # RS09: Low OCR confidence (< 0.7) (weight: 10)
        signals.append(self._check_rs09_low_ocr(invoice_data))

        # RS10: Very low OCR confidence (< 0.5) (weight: 20)
        signals.append(self._check_rs10_very_low_ocr(invoice_data))

        # RS11: No PO reference available (weight: 5)
        signals.append(self._check_rs11_no_po_reference(invoice_data, match_result))

        # RS12: Large invoice amount (> configurable threshold, default $50,000) (weight: 5)
        signals.append(self._check_rs12_large_amount(invoice_data))

        # RS13: Round number total (exactly $X,000.00) (weight: 3)
        signals.append(self._check_rs13_round_total(invoice_data))

        # Sum triggered weights and cap at 100
        raw_score = sum(s.weight for s in signals if s.triggered)
        capped_score = min(100.0, max(0.0, raw_score))

        # Classify risk level: Low (0-30), Medium (31-60), High (61-100)
        if capped_score <= 30.0:
            risk_level = RiskLevel.LOW
        elif capped_score <= 60.0:
            risk_level = RiskLevel.MEDIUM
        else:
            risk_level = RiskLevel.HIGH

        # Build comprehensive explanation
        triggered_signals = [s for s in signals if s.triggered]
        if triggered_signals:
            summary_triggers = "; ".join(
                f"{s.signal_name} (+{s.weight:.0f})" for s in triggered_signals
            )
            explanation = f"Invoice assessed as {risk_level.value.upper()} risk (score: {capped_score:.0f}/100) due to: {summary_triggers}."
        else:
            explanation = "Invoice assessed as LOW risk (score: 0/100). No risk anomalies detected."

        if not vendor_history:
            explanation += " Note: Vendor historical anomaly analysis is unavailable."

        return RiskAssessment(
            risk_score=capped_score,
            risk_level=risk_level,
            signals=signals,
            explanation=explanation,
            calculated_at=datetime.now(timezone.utc),
        )

    # --- Signal Implementations ---

    def _check_rs01_validation_errors(self, findings: List[Any]) -> RiskSignal:
        error_count = 0
        for f in findings:
            status = getattr(f, "status", None) or (f.get("status") if isinstance(f, dict) else None)
            severity = getattr(f, "severity", None) or (f.get("severity") if isinstance(f, dict) else None)
            
            is_fail = status in (ValidationStatus.FAIL, "fail")
            is_error = severity in (ValidationSeverity.ERROR, "error")
            if is_fail and is_error:
                error_count += 1

        triggered = error_count > 0
        return RiskSignal(
            signal_id="RS01",
            signal_name="Validation Errors Present",
            weight=self.w_validation_errors if triggered else 0.0,
            value=f"{error_count} error(s)" if triggered else "0 errors",
            triggered=triggered,
            explanation=(
                f"Invoice triggered {error_count} hard validation error(s)."
                if triggered
                else "No hard validation errors present."
            ),
        )

    def _check_rs02_validation_warnings(self, findings: List[Any]) -> RiskSignal:
        warning_count = 0
        for f in findings:
            status = getattr(f, "status", None) or (f.get("status") if isinstance(f, dict) else None)
            severity = getattr(f, "severity", None) or (f.get("severity") if isinstance(f, dict) else None)
            
            is_warning_status = status in (ValidationStatus.WARNING, "warning")
            is_warning_sev = severity in (ValidationSeverity.WARNING, "warning")
            if is_warning_status or is_warning_sev:
                warning_count += 1

        triggered = warning_count > 0
        return RiskSignal(
            signal_id="RS02",
            signal_name="Validation Warnings Present",
            weight=self.w_validation_warnings if triggered else 0.0,
            value=f"{warning_count} warning(s)" if triggered else "0 warnings",
            triggered=triggered,
            explanation=(
                f"Invoice triggered {warning_count} validation warning(s)."
                if triggered
                else "No validation warnings present."
            ),
        )

    def _check_rs03_missing_critical(self, invoice_data: Dict[str, Any]) -> RiskSignal:
        missing_fields: List[str] = []
        if not str(invoice_data.get("vendor_name") or "").strip():
            missing_fields.append("vendor_name")
        if to_decimal(invoice_data.get("total_amount")) is None:
            missing_fields.append("total_amount")
        if not str(invoice_data.get("invoice_number") or "").strip():
            missing_fields.append("invoice_number")

        count = len(missing_fields)
        triggered = count > 0
        total_weight = self.w_missing_critical * count if triggered else 0.0

        return RiskSignal(
            signal_id="RS03",
            signal_name="Missing Critical Fields",
            weight=total_weight,
            value=", ".join(missing_fields) if triggered else "All present",
            triggered=triggered,
            explanation=(
                f"Missing {count} critical field(s): {', '.join(missing_fields)}."
                if triggered
                else "All critical fields (vendor, total, invoice number) are present."
            ),
        )

    def _check_rs04_confirmed_duplicate(self, duplicate_result: Optional[Any]) -> RiskSignal:
        is_confirmed = False
        duplicate_id = None
        if duplicate_result:
            is_confirmed = bool(
                getattr(duplicate_result, "is_duplicate", False)
                or (
                    duplicate_result.get("is_duplicate", False)
                    if isinstance(duplicate_result, dict)
                    else False
                )
            )
            duplicate_id = getattr(duplicate_result, "duplicate_of_id", None) or (
                duplicate_result.get("duplicate_of_id")
                if isinstance(duplicate_result, dict)
                else None
            )

        return RiskSignal(
            signal_id="RS04",
            signal_name="Confirmed Duplicate Invoice",
            weight=self.w_confirmed_duplicate if is_confirmed else 0.0,
            value=f"Duplicate of {duplicate_id}" if is_confirmed else "No",
            triggered=is_confirmed,
            explanation=(
                f"Invoice is a confirmed duplicate of invoice ID {duplicate_id}."
                if is_confirmed
                else "Invoice is not a confirmed duplicate."
            ),
        )

    def _check_rs05_possible_duplicate(self, duplicate_result: Optional[Any]) -> RiskSignal:
        is_possible = False
        is_confirmed = False
        duplicate_id = None
        if duplicate_result:
            is_confirmed = bool(
                getattr(duplicate_result, "is_duplicate", False)
                or (
                    duplicate_result.get("is_duplicate", False)
                    if isinstance(duplicate_result, dict)
                    else False
                )
            )
            is_possible = bool(
                getattr(duplicate_result, "is_possible_duplicate", False)
                or (
                    duplicate_result.get("is_possible_duplicate", False)
                    if isinstance(duplicate_result, dict)
                    else False
                )
            )
            duplicate_id = getattr(duplicate_result, "duplicate_of_id", None) or (
                duplicate_result.get("duplicate_of_id")
                if isinstance(duplicate_result, dict)
                else None
            )

        # Trigger RS05 only if possible but not already flagged as confirmed RS04
        triggered = is_possible and not is_confirmed
        return RiskSignal(
            signal_id="RS05",
            signal_name="Possible Duplicate Invoice",
            weight=self.w_possible_duplicate if triggered else 0.0,
            value=f"Possible duplicate of {duplicate_id}" if triggered else "No",
            triggered=triggered,
            explanation=(
                f"Invoice flagged as a possible duplicate of invoice ID {duplicate_id}."
                if triggered
                else "No possible duplicate condition detected."
            ),
        )

    def _check_rs06_po_total_mismatch(self, match_result: Optional[Any]) -> RiskSignal:
        triggered = False
        details = "No PO match"
        if match_result:
            headers = getattr(match_result, "header_comparisons", []) or (
                match_result.get("header_comparisons", [])
                if isinstance(match_result, dict)
                else []
            )
            for h in headers:
                fname = getattr(h, "field_name", None) or (h.get("field_name") if isinstance(h, dict) else None)
                mstatus = getattr(h, "match_status", None) or (h.get("match_status") if isinstance(h, dict) else None)
                diff = getattr(h, "difference", None) or (h.get("difference") if isinstance(h, dict) else None)
                if fname == "total_amount":
                    if mstatus in (MatchStatus.MISMATCH, "mismatch"):
                        triggered = True
                        details = f"Diff: {diff}"
                    break

        return RiskSignal(
            signal_id="RS06",
            signal_name="PO Total Amount Mismatch",
            weight=self.w_po_total_mismatch if triggered else 0.0,
            value=details if triggered else "Matched or N/A",
            triggered=triggered,
            explanation=(
                f"PO reconciliation identified total amount discrepancy ({details})."
                if triggered
                else "Invoice total amount matches Purchase Order or PO not evaluated."
            ),
        )

    def _check_rs07_po_qty_mismatch(self, match_result: Optional[Any]) -> RiskSignal:
        triggered = False
        mismatch_count = 0
        if match_result:
            items = getattr(match_result, "item_comparisons", []) or (
                match_result.get("item_comparisons", [])
                if isinstance(match_result, dict)
                else []
            )
            for i in items:
                qty_match = getattr(i, "qty_match", True) if not isinstance(i, dict) else i.get("qty_match", True)
                if not qty_match:
                    mismatch_count += 1
            triggered = mismatch_count > 0

        return RiskSignal(
            signal_id="RS07",
            signal_name="PO Line Item Quantity Mismatch",
            weight=self.w_po_qty_mismatch if triggered else 0.0,
            value=f"{mismatch_count} lines" if triggered else "0 lines",
            triggered=triggered,
            explanation=(
                f"{mismatch_count} line item(s) have quantity discrepancies against Purchase Order."
                if triggered
                else "All matched line item quantities reconcile with Purchase Order."
            ),
        )

    def _check_rs08_po_price_mismatch(self, match_result: Optional[Any]) -> RiskSignal:
        triggered = False
        mismatch_count = 0
        if match_result:
            items = getattr(match_result, "item_comparisons", []) or (
                match_result.get("item_comparisons", [])
                if isinstance(match_result, dict)
                else []
            )
            for i in items:
                price_match = getattr(i, "price_match", True) if not isinstance(i, dict) else i.get("price_match", True)
                if not price_match:
                    mismatch_count += 1
            triggered = mismatch_count > 0

        return RiskSignal(
            signal_id="RS08",
            signal_name="PO Line Item Unit Price Mismatch",
            weight=self.w_po_price_mismatch if triggered else 0.0,
            value=f"{mismatch_count} lines" if triggered else "0 lines",
            triggered=triggered,
            explanation=(
                f"{mismatch_count} line item(s) have unit price discrepancies against Purchase Order."
                if triggered
                else "All matched line item unit prices reconcile with Purchase Order."
            ),
        )

    def _check_rs09_low_ocr(self, invoice_data: Dict[str, Any]) -> RiskSignal:
        ocr_conf = invoice_data.get("ocr_confidence")
        try:
            val = float(ocr_conf) if ocr_conf is not None else None
        except (ValueError, TypeError):
            val = None

        # Triggers when OCR confidence is low (< 0.70) but not very low (>= 0.50)
        triggered = val is not None and (self.very_low_ocr_threshold <= val < self.low_ocr_threshold)
        return RiskSignal(
            signal_id="RS09",
            signal_name="Low OCR Confidence (< 0.7)",
            weight=self.w_ocr_low if triggered else 0.0,
            value=f"{val:.2f}" if val is not None else "N/A",
            triggered=triggered,
            explanation=(
                f"Document OCR confidence ({val:.2f}) is below standard 0.70 threshold."
                if triggered
                else "OCR confidence meets or exceeds 0.70."
            ),
        )

    def _check_rs10_very_low_ocr(self, invoice_data: Dict[str, Any]) -> RiskSignal:
        ocr_conf = invoice_data.get("ocr_confidence")
        try:
            val = float(ocr_conf) if ocr_conf is not None else None
        except (ValueError, TypeError):
            val = None

        triggered = val is not None and (val < self.very_low_ocr_threshold)
        return RiskSignal(
            signal_id="RS10",
            signal_name="Very Low OCR Confidence (< 0.5)",
            weight=self.w_ocr_very_low if triggered else 0.0,
            value=f"{val:.2f}" if val is not None else "N/A",
            triggered=triggered,
            explanation=(
                f"Document OCR confidence ({val:.2f}) is critically low (< 0.50), indicating high extraction risk."
                if triggered
                else "OCR confidence is not critically degraded."
            ),
        )

    def _check_rs11_no_po_reference(
        self,
        invoice_data: Dict[str, Any],
        match_result: Optional[Any],
    ) -> RiskSignal:
        po_ref = invoice_data.get("po_reference")
        has_po = bool(po_ref and str(po_ref).strip())

        triggered = not has_po
        return RiskSignal(
            signal_id="RS11",
            signal_name="No PO Reference Provided",
            weight=self.w_no_po if triggered else 0.0,
            value="Missing" if triggered else str(po_ref),
            triggered=triggered,
            explanation=(
                "Invoice was submitted without an associated Purchase Order reference."
                if triggered
                else f"PO reference '{po_ref}' is present."
            ),
        )

    def _check_rs12_large_amount(self, invoice_data: Dict[str, Any]) -> RiskSignal:
        total = to_decimal(invoice_data.get("total_amount"))
        triggered = total is not None and total > self.large_amount_threshold

        return RiskSignal(
            signal_id="RS12",
            signal_name="Large Invoice Amount",
            weight=self.w_large_amount if triggered else 0.0,
            value=f"${total:.2f}" if total is not None else "None",
            triggered=triggered,
            explanation=(
                f"Invoice total (${total:.2f}) exceeds high-value threshold (${self.large_amount_threshold:.2f})."
                if triggered
                else f"Invoice total is within standard thresholds (<= ${self.large_amount_threshold:.2f})."
            ),
        )

    def _check_rs13_round_total(self, invoice_data: Dict[str, Any]) -> RiskSignal:
        total = to_decimal(invoice_data.get("total_amount"))
        triggered = False
        if total is not None and total > Decimal("0.00"):
            # Check if total is an exact multiple of $1,000.00
            triggered = (total % Decimal("1000.00")) == Decimal("0.00")

        return RiskSignal(
            signal_id="RS13",
            signal_name="Round Number Total Amount",
            weight=self.w_round_amount if triggered else 0.0,
            value=f"${total:.2f}" if total is not None else "None",
            triggered=triggered,
            explanation=(
                f"Invoice total (${total:.2f}) is an exact round thousands figure, which often warrants manual verification."
                if triggered
                else "Invoice total amount is not an exact round thousands figure."
            ),
        )
