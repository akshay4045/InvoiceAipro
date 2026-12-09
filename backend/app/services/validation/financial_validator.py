"""Financial validation engine for InvoiceAI Pro.

Executes deterministic accounting and consistency rules across invoice headers and line items.
Identifies discrepancies, missing mandatory data, arithmetic anomalies, and duplicate risks.
"""

from dataclasses import dataclass, asdict
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
import re
from typing import Any, Dict, List, Optional, Set, Union

from app.models.processing import ValidationSeverity, ValidationStatus


# Set of recognized standard ISO 4217 currency codes
RECOGNIZED_CURRENCIES: Set[str] = {
    "USD", "EUR", "GBP", "CAD", "AUD", "JPY", "INR", "CHF", "CNY", "NZD",
    "SGD", "HKD", "SEK", "NOK", "DKK", "MXN", "BRL", "ZAR", "AED", "SAR",
    "PLN", "THB", "KRW", "TRY", "ILS", "CLP", "COP", "CZK", "HUF", "IDR",
    "MYR", "PHP", "RON", "TWD", "VND"
}


@dataclass
class ValidationFinding:
    """Individual rule validation result representation."""

    rule_id: str
    rule_name: str
    status: ValidationStatus
    severity: ValidationSeverity
    field_name: Optional[str] = None
    expected_value: Optional[str] = None
    actual_value: Optional[str] = None
    difference: Optional[str] = None
    explanation: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert finding into dictionary format suitable for serialization."""
        return {
            "rule_id": self.rule_id,
            "rule_name": self.rule_name,
            "status": self.status.value if isinstance(self.status, ValidationStatus) else str(self.status),
            "severity": self.severity.value if isinstance(self.severity, ValidationSeverity) else str(self.severity),
            "field_name": self.field_name,
            "expected_value": self.expected_value,
            "actual_value": self.actual_value,
            "difference": self.difference,
            "explanation": self.explanation,
        }


def to_decimal(val: Any) -> Optional[Decimal]:
    """Safely convert any numeric or string input to a normalized Decimal."""
    if val is None:
        return None
    if isinstance(val, Decimal):
        return val
    if isinstance(val, (int, float)):
        return Decimal(str(val))
    if isinstance(val, str):
        cleaned = val.strip()
        if not cleaned:
            return None
        # Remove currency symbols and formatting commas
        cleaned = re.sub(r"[^\d.-]", "", cleaned)
        try:
            return Decimal(cleaned)
        except InvalidOperation:
            return None
    return None


def to_date(val: Any) -> Optional[date]:
    """Safely parse input into a standard Python date object."""
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    if isinstance(val, str):
        cleaned = val.strip()
        if not cleaned:
            return None
        # Try common date formats
        formats = [
            "%Y-%m-%d",
            "%Y/%m/%d",
            "%d-%m-%Y",
            "%d/%m/%Y",
            "%m/%d/%Y",
            "%m-%d-%Y",
            "%Y.%m.%d",
            "%b %d, %Y",
            "%B %d, %Y",
            "%d %b %Y",
            "%d %B %Y",
        ]
        # Handle ISO with T (e.g. 2026-10-15T00:00:00)
        if "T" in cleaned:
            try:
                return datetime.fromisoformat(cleaned.replace("Z", "+00:00")).date()
            except ValueError:
                pass

        for fmt in formats:
            try:
                return datetime.strptime(cleaned, fmt).date()
            except ValueError:
                continue
    return None


class FinancialValidator:
    """Deterministic validation engine for accounts payable invoices."""

    def __init__(self, rounding_tolerance: Union[Decimal, float, str] = Decimal("0.02")) -> None:
        """Initialize validator with configurable numeric rounding tolerance.

        Args:
            rounding_tolerance: Allowed difference between computed and reported amounts.
        """
        self.rounding_tolerance = (
            to_decimal(rounding_tolerance) or Decimal("0.02")
        )

    def validate_invoice(
        self,
        invoice_data: Dict[str, Any],
        line_items: Optional[List[Dict[str, Any]]] = None,
    ) -> List[ValidationFinding]:
        """Validate an invoice and its line items against financial integrity rules.

        Args:
            invoice_data: Dictionary containing invoice header fields.
            line_items: List of dictionary records representing line items.

        Returns:
            List of ValidationFinding instances for all evaluated rules.
        """
        line_items = line_items or []
        findings: List[ValidationFinding] = []

        # R001: Invoice number present and non-empty (error)
        findings.append(self._check_r001_invoice_number(invoice_data))

        # R002: Invoice date present and valid (error)
        findings.append(self._check_r002_invoice_date(invoice_data))

        # R003: Vendor name present (warning)
        findings.append(self._check_r003_vendor_name(invoice_data))

        # R004: Total amount present and > 0 (error)
        findings.append(self._check_r004_total_amount(invoice_data))

        # R005: Line items present (warning)
        findings.append(self._check_r005_line_items_present(line_items))

        # R006: For each line item: qty * unit_price ≈ line_total (error)
        findings.append(self._check_r006_line_item_math(line_items))

        # R007: Sum of line_totals ≈ subtotal (error)
        findings.append(self._check_r007_subtotal_sum(invoice_data, line_items))

        # R008: subtotal + tax - discount + shipping ≈ total (error)
        findings.append(self._check_r008_total_formula(invoice_data, line_items))

        # R009: All quantities > 0 (warning)
        findings.append(self._check_r009_quantities_positive(line_items))

        # R010: All unit prices >= 0 (warning)
        findings.append(self._check_r10_unit_prices_non_negative(line_items))

        # R011: Tax amount >= 0 if present (warning)
        findings.append(self._check_r011_tax_non_negative(invoice_data))

        # R012: Date not in far future (> 30 days from now) (warning)
        findings.append(self._check_r012_date_not_far_future(invoice_data))

        # R013: Date not too old (> 2 years) (info)
        findings.append(self._check_r013_date_not_too_old(invoice_data))

        # R014: Currency is recognized (info)
        findings.append(self._check_r014_currency_recognized(invoice_data))

        # R015: Duplicate invoice number within same vendor (warning)
        findings.append(self._check_r015_duplicate_invoice_number(invoice_data))

        return findings

    # --- Rule Implementations ---

    def _check_r001_invoice_number(self, invoice_data: Dict[str, Any]) -> ValidationFinding:
        inv_num = invoice_data.get("invoice_number")
        if inv_num is not None and str(inv_num).strip():
            return ValidationFinding(
                rule_id="R001",
                rule_name="Invoice Number Present",
                status=ValidationStatus.PASS,
                severity=ValidationSeverity.ERROR,
                field_name="invoice_number",
                expected_value="Non-empty string",
                actual_value=str(inv_num).strip(),
                difference=None,
                explanation="Invoice number is present.",
            )
        return ValidationFinding(
            rule_id="R001",
            rule_name="Invoice Number Present",
            status=ValidationStatus.FAIL,
            severity=ValidationSeverity.ERROR,
            field_name="invoice_number",
            expected_value="Non-empty string",
            actual_value=str(inv_num) if inv_num is not None else None,
            difference="Missing invoice number",
            explanation="Invoice number is missing or empty.",
        )

    def _check_r002_invoice_date(self, invoice_data: Dict[str, Any]) -> ValidationFinding:
        raw_date = invoice_data.get("invoice_date")
        parsed = to_date(raw_date)
        if parsed is not None:
            return ValidationFinding(
                rule_id="R002",
                rule_name="Invoice Date Present and Valid",
                status=ValidationStatus.PASS,
                severity=ValidationSeverity.ERROR,
                field_name="invoice_date",
                expected_value="Valid date format",
                actual_value=parsed.isoformat(),
                difference=None,
                explanation="Invoice date is present and in a recognized valid date format.",
            )
        return ValidationFinding(
            rule_id="R002",
            rule_name="Invoice Date Present and Valid",
            status=ValidationStatus.FAIL,
            severity=ValidationSeverity.ERROR,
            field_name="invoice_date",
            expected_value="Valid date format (e.g. YYYY-MM-DD)",
            actual_value=str(raw_date) if raw_date is not None else None,
            difference="Missing or unparseable date",
            explanation="Invoice date is missing or invalid.",
        )

    def _check_r003_vendor_name(self, invoice_data: Dict[str, Any]) -> ValidationFinding:
        vendor_name = invoice_data.get("vendor_name")
        if vendor_name is not None and str(vendor_name).strip():
            return ValidationFinding(
                rule_id="R003",
                rule_name="Vendor Name Present",
                status=ValidationStatus.PASS,
                severity=ValidationSeverity.WARNING,
                field_name="vendor_name",
                expected_value="Non-empty vendor name",
                actual_value=str(vendor_name).strip(),
                difference=None,
                explanation="Vendor name is present.",
            )
        return ValidationFinding(
            rule_id="R003",
            rule_name="Vendor Name Present",
            status=ValidationStatus.WARNING,
            severity=ValidationSeverity.WARNING,
            field_name="vendor_name",
            expected_value="Non-empty vendor name",
            actual_value=None,
            difference="Missing vendor name",
            explanation="Vendor name is not identified on the invoice.",
        )

    def _check_r004_total_amount(self, invoice_data: Dict[str, Any]) -> ValidationFinding:
        total = to_decimal(invoice_data.get("total_amount"))
        if total is not None and total > Decimal("0.00"):
            return ValidationFinding(
                rule_id="R004",
                rule_name="Total Amount Positive",
                status=ValidationStatus.PASS,
                severity=ValidationSeverity.ERROR,
                field_name="total_amount",
                expected_value="> 0.00",
                actual_value=f"{total:.2f}",
                difference=None,
                explanation=f"Invoice total amount is valid and positive ({total:.2f}).",
            )
        actual_str = f"{total:.2f}" if total is not None else "None"
        return ValidationFinding(
            rule_id="R004",
            rule_name="Total Amount Positive",
            status=ValidationStatus.FAIL,
            severity=ValidationSeverity.ERROR,
            field_name="total_amount",
            expected_value="> 0.00",
            actual_value=actual_str,
            difference=f"Total is {actual_str}",
            explanation="Invoice total amount is missing, zero, or negative.",
        )

    def _check_r005_line_items_present(self, line_items: List[Dict[str, Any]]) -> ValidationFinding:
        count = len(line_items)
        if count > 0:
            return ValidationFinding(
                rule_id="R005",
                rule_name="Line Items Present",
                status=ValidationStatus.PASS,
                severity=ValidationSeverity.WARNING,
                field_name="line_items",
                expected_value=">= 1 line item",
                actual_value=f"{count} item(s)",
                difference=None,
                explanation=f"Found {count} line item(s) on the invoice.",
            )
        return ValidationFinding(
            rule_id="R005",
            rule_name="Line Items Present",
            status=ValidationStatus.WARNING,
            severity=ValidationSeverity.WARNING,
            field_name="line_items",
            expected_value=">= 1 line item",
            actual_value="0 items",
            difference="No line items detected",
            explanation="Invoice does not contain itemized line items.",
        )

    def _check_r006_line_item_math(self, line_items: List[Dict[str, Any]]) -> ValidationFinding:
        if not line_items:
            return ValidationFinding(
                rule_id="R006",
                rule_name="Line Item Quantity * Unit Price Matches Total",
                status=ValidationStatus.SKIP,
                severity=ValidationSeverity.ERROR,
                field_name="line_items",
                expected_value=None,
                actual_value=None,
                difference=None,
                explanation="Skipped: No line items available to verify line arithmetic.",
            )

        mismatches: List[str] = []
        verified_count = 0

        for idx, item in enumerate(line_items, 1):
            line_no = item.get("line_number", idx)
            qty = to_decimal(item.get("quantity"))
            unit_price = to_decimal(item.get("unit_price"))
            line_total = to_decimal(item.get("line_total"))

            if qty is not None and unit_price is not None and line_total is not None:
                verified_count += 1
                calc_total = round(qty * unit_price, 2)
                diff = abs(calc_total - round(line_total, 2))
                if diff > self.rounding_tolerance:
                    mismatches.append(
                        f"Line {line_no}: qty ({qty}) * price ({unit_price:.2f}) = {calc_total:.2f} "
                        f"!= total ({line_total:.2f}), diff={diff:.2f}"
                    )

        if verified_count == 0:
            return ValidationFinding(
                rule_id="R006",
                rule_name="Line Item Quantity * Unit Price Matches Total",
                status=ValidationStatus.SKIP,
                severity=ValidationSeverity.ERROR,
                field_name="line_items",
                expected_value=None,
                actual_value="Incomplete line item fields",
                difference=None,
                explanation="Skipped: Line items lack sufficient quantity, price, or total values for arithmetic check.",
            )

        if mismatches:
            return ValidationFinding(
                rule_id="R006",
                rule_name="Line Item Quantity * Unit Price Matches Total",
                status=ValidationStatus.FAIL,
                severity=ValidationSeverity.ERROR,
                field_name="line_items",
                expected_value=f"Within ±{self.rounding_tolerance:.2f}",
                actual_value="; ".join(mismatches[:3]),
                difference=f"{len(mismatches)} line item(s) have calculation discrepancies",
                explanation=f"{len(mismatches)} of {verified_count} line items differ from quantity * unit price beyond tolerance ({self.rounding_tolerance:.2f}).",
            )

        return ValidationFinding(
            rule_id="R006",
            rule_name="Line Item Quantity * Unit Price Matches Total",
            status=ValidationStatus.PASS,
            severity=ValidationSeverity.ERROR,
            field_name="line_items",
            expected_value=f"Within ±{self.rounding_tolerance:.2f}",
            actual_value=f"{verified_count} line items verified",
            difference=None,
            explanation=f"All {verified_count} itemized line totals match quantity * unit price within tolerance ({self.rounding_tolerance:.2f}).",
        )

    def _check_r007_subtotal_sum(
        self,
        invoice_data: Dict[str, Any],
        line_items: List[Dict[str, Any]],
    ) -> ValidationFinding:
        subtotal = to_decimal(invoice_data.get("subtotal"))
        if subtotal is None:
            return ValidationFinding(
                rule_id="R007",
                rule_name="Sum of Line Items Matches Subtotal",
                status=ValidationStatus.SKIP,
                severity=ValidationSeverity.ERROR,
                field_name="subtotal",
                expected_value=None,
                actual_value=None,
                difference=None,
                explanation="Skipped: Subtotal is not specified on invoice.",
            )

        if not line_items:
            return ValidationFinding(
                rule_id="R007",
                rule_name="Sum of Line Items Matches Subtotal",
                status=ValidationStatus.SKIP,
                severity=ValidationSeverity.ERROR,
                field_name="line_items",
                expected_value=f"{subtotal:.2f}",
                actual_value="0 items",
                difference=None,
                explanation="Skipped: No line items available to sum against subtotal.",
            )

        calculated_sum = Decimal("0.00")
        has_items = False
        for item in line_items:
            lt = to_decimal(item.get("line_total"))
            if lt is not None:
                calculated_sum += lt
                has_items = True

        if not has_items:
            return ValidationFinding(
                rule_id="R007",
                rule_name="Sum of Line Items Matches Subtotal",
                status=ValidationStatus.SKIP,
                severity=ValidationSeverity.ERROR,
                field_name="line_items",
                expected_value=f"{subtotal:.2f}",
                actual_value="No valid line totals",
                difference=None,
                explanation="Skipped: Line items lack line_total values.",
            )

        diff = abs(round(calculated_sum, 2) - round(subtotal, 2))
        if diff <= self.rounding_tolerance:
            return ValidationFinding(
                rule_id="R007",
                rule_name="Sum of Line Items Matches Subtotal",
                status=ValidationStatus.PASS,
                severity=ValidationSeverity.ERROR,
                field_name="subtotal",
                expected_value=f"{calculated_sum:.2f}",
                actual_value=f"{subtotal:.2f}",
                difference=f"{diff:.2f}",
                explanation=f"Sum of line totals ({calculated_sum:.2f}) matches subtotal ({subtotal:.2f}) within tolerance ({self.rounding_tolerance:.2f}).",
            )

        return ValidationFinding(
            rule_id="R007",
            rule_name="Sum of Line Items Matches Subtotal",
            status=ValidationStatus.FAIL,
            severity=ValidationSeverity.ERROR,
            field_name="subtotal",
            expected_value=f"{calculated_sum:.2f}",
            actual_value=f"{subtotal:.2f}",
            difference=f"{diff:.2f}",
            explanation=f"Sum of line items ({calculated_sum:.2f}) differs from subtotal ({subtotal:.2f}) by {diff:.2f} (tolerance: {self.rounding_tolerance:.2f}).",
        )

    def _check_r008_total_formula(
        self,
        invoice_data: Dict[str, Any],
        line_items: List[Dict[str, Any]],
    ) -> ValidationFinding:
        total = to_decimal(invoice_data.get("total_amount"))
        subtotal = to_decimal(invoice_data.get("subtotal"))
        tax = to_decimal(invoice_data.get("tax_amount")) or Decimal("0.00")
        discount = to_decimal(invoice_data.get("discount_amount")) or Decimal("0.00")
        shipping = to_decimal(invoice_data.get("shipping_amount")) or Decimal("0.00")

        if total is None:
            return ValidationFinding(
                rule_id="R008",
                rule_name="Total Matches Subtotal + Tax - Discount + Shipping",
                status=ValidationStatus.SKIP,
                severity=ValidationSeverity.ERROR,
                field_name="total_amount",
                expected_value=None,
                actual_value=None,
                difference=None,
                explanation="Skipped: Invoice total amount is missing.",
            )

        # If subtotal is not given, attempt to infer from line items sum
        if subtotal is None:
            if line_items:
                sum_lt = sum(
                    (to_decimal(i.get("line_total")) or Decimal("0.00") for i in line_items),
                    Decimal("0.00"),
                )
                if sum_lt > Decimal("0.00"):
                    subtotal = sum_lt

        if subtotal is None:
            return ValidationFinding(
                rule_id="R008",
                rule_name="Total Matches Subtotal + Tax - Discount + Shipping",
                status=ValidationStatus.SKIP,
                severity=ValidationSeverity.ERROR,
                field_name="subtotal",
                expected_value=None,
                actual_value=None,
                difference=None,
                explanation="Skipped: Neither subtotal nor line item totals available to calculate expected total.",
            )

        expected_total = round(subtotal + tax - discount + shipping, 2)
        actual_total = round(total, 2)
        diff = abs(expected_total - actual_total)

        if diff <= self.rounding_tolerance:
            return ValidationFinding(
                rule_id="R008",
                rule_name="Total Matches Subtotal + Tax - Discount + Shipping",
                status=ValidationStatus.PASS,
                severity=ValidationSeverity.ERROR,
                field_name="total_amount",
                expected_value=f"{expected_total:.2f}",
                actual_value=f"{actual_total:.2f}",
                difference=f"{diff:.2f}",
                explanation=(
                    f"Reported total ({actual_total:.2f}) matches calculated total "
                    f"({subtotal:.2f} + {tax:.2f} - {discount:.2f} + {shipping:.2f} = {expected_total:.2f}) "
                    f"within tolerance ({self.rounding_tolerance:.2f})."
                ),
            )

        return ValidationFinding(
            rule_id="R008",
            rule_name="Total Matches Subtotal + Tax - Discount + Shipping",
            status=ValidationStatus.FAIL,
            severity=ValidationSeverity.ERROR,
            field_name="total_amount",
            expected_value=f"{expected_total:.2f}",
            actual_value=f"{actual_total:.2f}",
            difference=f"{diff:.2f}",
            explanation=(
                f"Reported total ({actual_total:.2f}) differs from calculated formula "
                f"({subtotal:.2f} + {tax:.2f} - {discount:.2f} + {shipping:.2f} = {expected_total:.2f}) "
                f"by {diff:.2f}."
            ),
        )

    def _check_r009_quantities_positive(self, line_items: List[Dict[str, Any]]) -> ValidationFinding:
        if not line_items:
            return ValidationFinding(
                rule_id="R009",
                rule_name="Line Item Quantities Positive",
                status=ValidationStatus.SKIP,
                severity=ValidationSeverity.WARNING,
                field_name="line_items.quantity",
                expected_value="> 0",
                actual_value=None,
                difference=None,
                explanation="Skipped: No line items available.",
            )

        invalid_lines: List[str] = []
        for idx, item in enumerate(line_items, 1):
            qty = to_decimal(item.get("quantity"))
            line_no = item.get("line_number", idx)
            if qty is not None and qty <= Decimal("0.00"):
                invalid_lines.append(f"Line {line_no} (qty: {qty})")

        if invalid_lines:
            return ValidationFinding(
                rule_id="R009",
                rule_name="Line Item Quantities Positive",
                status=ValidationStatus.WARNING,
                severity=ValidationSeverity.WARNING,
                field_name="line_items.quantity",
                expected_value="All quantities > 0",
                actual_value="; ".join(invalid_lines[:3]),
                difference=f"{len(invalid_lines)} line(s) with quantity <= 0",
                explanation=f"Found line item(s) with non-positive quantities: {', '.join(invalid_lines)}.",
            )

        return ValidationFinding(
            rule_id="R009",
            rule_name="Line Item Quantities Positive",
            status=ValidationStatus.PASS,
            severity=ValidationSeverity.WARNING,
            field_name="line_items.quantity",
            expected_value="All quantities > 0",
            actual_value="All positive",
            difference=None,
            explanation="All line item quantities are positive.",
        )

    def _check_r10_unit_prices_non_negative(self, line_items: List[Dict[str, Any]]) -> ValidationFinding:
        if not line_items:
            return ValidationFinding(
                rule_id="R010",
                rule_name="Line Item Unit Prices Non-Negative",
                status=ValidationStatus.SKIP,
                severity=ValidationSeverity.WARNING,
                field_name="line_items.unit_price",
                expected_value=">= 0.00",
                actual_value=None,
                difference=None,
                explanation="Skipped: No line items available.",
            )

        negative_lines: List[str] = []
        for idx, item in enumerate(line_items, 1):
            price = to_decimal(item.get("unit_price"))
            line_no = item.get("line_number", idx)
            if price is not None and price < Decimal("0.00"):
                negative_lines.append(f"Line {line_no} (price: {price:.2f})")

        if negative_lines:
            return ValidationFinding(
                rule_id="R010",
                rule_name="Line Item Unit Prices Non-Negative",
                status=ValidationStatus.WARNING,
                severity=ValidationSeverity.WARNING,
                field_name="line_items.unit_price",
                expected_value="All unit prices >= 0.00",
                actual_value="; ".join(negative_lines[:3]),
                difference=f"{len(negative_lines)} line(s) with negative price",
                explanation=f"Found line item(s) with negative unit prices: {', '.join(negative_lines)}.",
            )

        return ValidationFinding(
            rule_id="R010",
            rule_name="Line Item Unit Prices Non-Negative",
            status=ValidationStatus.PASS,
            severity=ValidationSeverity.WARNING,
            field_name="line_items.unit_price",
            expected_value="All unit prices >= 0.00",
            actual_value="All non-negative",
            difference=None,
            explanation="All line item unit prices are non-negative.",
        )

    def _check_r011_tax_non_negative(self, invoice_data: Dict[str, Any]) -> ValidationFinding:
        tax = to_decimal(invoice_data.get("tax_amount"))
        if tax is None:
            return ValidationFinding(
                rule_id="R011",
                rule_name="Tax Amount Non-Negative",
                status=ValidationStatus.SKIP,
                severity=ValidationSeverity.WARNING,
                field_name="tax_amount",
                expected_value=">= 0.00",
                actual_value=None,
                difference=None,
                explanation="Skipped: Tax amount is not specified on the invoice.",
            )

        if tax >= Decimal("0.00"):
            return ValidationFinding(
                rule_id="R011",
                rule_name="Tax Amount Non-Negative",
                status=ValidationStatus.PASS,
                severity=ValidationSeverity.WARNING,
                field_name="tax_amount",
                expected_value=">= 0.00",
                actual_value=f"{tax:.2f}",
                difference=None,
                explanation=f"Tax amount is non-negative ({tax:.2f}).",
            )

        return ValidationFinding(
            rule_id="R011",
            rule_name="Tax Amount Non-Negative",
            status=ValidationStatus.WARNING,
            severity=ValidationSeverity.WARNING,
            field_name="tax_amount",
            expected_value=">= 0.00",
            actual_value=f"{tax:.2f}",
            difference=f"Negative tax: {tax:.2f}",
            explanation=f"Invoice tax amount is negative ({tax:.2f}).",
        )

    def _check_r012_date_not_far_future(self, invoice_data: Dict[str, Any]) -> ValidationFinding:
        dt = to_date(invoice_data.get("invoice_date"))
        if dt is None:
            return ValidationFinding(
                rule_id="R012",
                rule_name="Invoice Date Not In Far Future",
                status=ValidationStatus.SKIP,
                severity=ValidationSeverity.WARNING,
                field_name="invoice_date",
                expected_value=None,
                actual_value=None,
                difference=None,
                explanation="Skipped: Invoice date missing or unparseable.",
            )

        today = date.today()
        max_future = today + timedelta(days=30)
        if dt <= max_future:
            return ValidationFinding(
                rule_id="R012",
                rule_name="Invoice Date Not In Far Future",
                status=ValidationStatus.PASS,
                severity=ValidationSeverity.WARNING,
                field_name="invoice_date",
                expected_value=f"<= {max_future.isoformat()}",
                actual_value=dt.isoformat(),
                difference=None,
                explanation=f"Invoice date {dt.isoformat()} is within 30 days of today.",
            )

        days_ahead = (dt - today).days
        return ValidationFinding(
            rule_id="R012",
            rule_name="Invoice Date Not In Far Future",
            status=ValidationStatus.WARNING,
            severity=ValidationSeverity.WARNING,
            field_name="invoice_date",
            expected_value=f"<= {max_future.isoformat()}",
            actual_value=dt.isoformat(),
            difference=f"{days_ahead} days in future",
            explanation=f"Invoice date {dt.isoformat()} is {days_ahead} days in the future (exceeds 30-day limit).",
        )

    def _check_r013_date_not_too_old(self, invoice_data: Dict[str, Any]) -> ValidationFinding:
        dt = to_date(invoice_data.get("invoice_date"))
        if dt is None:
            return ValidationFinding(
                rule_id="R013",
                rule_name="Invoice Date Within Two Years",
                status=ValidationStatus.SKIP,
                severity=ValidationSeverity.INFO,
                field_name="invoice_date",
                expected_value=None,
                actual_value=None,
                difference=None,
                explanation="Skipped: Invoice date missing or unparseable.",
            )

        today = date.today()
        min_date = today - timedelta(days=730)
        if dt >= min_date:
            return ValidationFinding(
                rule_id="R013",
                rule_name="Invoice Date Within Two Years",
                status=ValidationStatus.PASS,
                severity=ValidationSeverity.INFO,
                field_name="invoice_date",
                expected_value=f">= {min_date.isoformat()}",
                actual_value=dt.isoformat(),
                difference=None,
                explanation=f"Invoice date {dt.isoformat()} is within the last 2 years.",
            )

        days_old = (today - dt).days
        return ValidationFinding(
            rule_id="R013",
            rule_name="Invoice Date Within Two Years",
            status=ValidationStatus.FAIL,
            severity=ValidationSeverity.INFO,
            field_name="invoice_date",
            expected_value=f">= {min_date.isoformat()}",
            actual_value=dt.isoformat(),
            difference=f"{days_old} days old",
            explanation=f"Invoice date {dt.isoformat()} is {days_old} days old (exceeds 2-year threshold).",
        )

    def _check_r014_currency_recognized(self, invoice_data: Dict[str, Any]) -> ValidationFinding:
        curr = invoice_data.get("currency")
        if not curr:
            return ValidationFinding(
                rule_id="R014",
                rule_name="Currency Code Recognized",
                status=ValidationStatus.SKIP,
                severity=ValidationSeverity.INFO,
                field_name="currency",
                expected_value="Recognized 3-letter currency code",
                actual_value=None,
                difference=None,
                explanation="Skipped: Currency not specified.",
            )

        curr_code = str(curr).strip().upper()
        if curr_code in RECOGNIZED_CURRENCIES:
            return ValidationFinding(
                rule_id="R014",
                rule_name="Currency Code Recognized",
                status=ValidationStatus.PASS,
                severity=ValidationSeverity.INFO,
                field_name="currency",
                expected_value="Standard ISO 4217 code",
                actual_value=curr_code,
                difference=None,
                explanation=f"Currency '{curr_code}' is a standard recognized currency code.",
            )

        return ValidationFinding(
            rule_id="R014",
            rule_name="Currency Code Recognized",
            status=ValidationStatus.WARNING,
            severity=ValidationSeverity.INFO,
            field_name="currency",
            expected_value="Standard ISO 4217 code",
            actual_value=curr_code,
            difference=f"Unrecognized currency: {curr_code}",
            explanation=f"Currency '{curr_code}' is not recognized in standard international currency list.",
        )

    def _check_r015_duplicate_invoice_number(self, invoice_data: Dict[str, Any]) -> ValidationFinding:
        inv_num = str(invoice_data.get("invoice_number", "")).strip().lower()
        vendor = str(invoice_data.get("vendor_name", "")).strip().lower()
        existing_invoices = invoice_data.get("existing_invoices") or []
        current_id = str(invoice_data.get("id", "")).strip()

        if not inv_num or not vendor or not existing_invoices:
            return ValidationFinding(
                rule_id="R015",
                rule_name="Duplicate Invoice Number Within Same Vendor",
                status=ValidationStatus.PASS,
                severity=ValidationSeverity.WARNING,
                field_name="invoice_number",
                expected_value="Unique invoice number for vendor",
                actual_value=str(invoice_data.get("invoice_number", "")),
                difference=None,
                explanation="No duplicate invoice number identified for this vendor.",
            )

        for ex in existing_invoices:
            ex_id = str(ex.get("id", "")).strip()
            if current_id and ex_id and current_id == ex_id:
                continue

            ex_num = str(ex.get("invoice_number", "")).strip().lower()
            ex_vendor = str(ex.get("vendor_name", "")).strip().lower()

            if ex_num and ex_vendor and ex_num == inv_num and ex_vendor == vendor:
                return ValidationFinding(
                    rule_id="R015",
                    rule_name="Duplicate Invoice Number Within Same Vendor",
                    status=ValidationStatus.WARNING,
                    severity=ValidationSeverity.WARNING,
                    field_name="invoice_number",
                    expected_value="Unique invoice number for vendor",
                    actual_value=str(invoice_data.get("invoice_number")),
                    difference=f"Matches existing invoice {ex.get('id', 'N/A')}",
                    explanation=(
                        f"Invoice number '{invoice_data.get('invoice_number')}' is already registered "
                        f"for vendor '{invoice_data.get('vendor_name')}'."
                    ),
                )

        return ValidationFinding(
            rule_id="R015",
            rule_name="Duplicate Invoice Number Within Same Vendor",
            status=ValidationStatus.PASS,
            severity=ValidationSeverity.WARNING,
            field_name="invoice_number",
            expected_value="Unique invoice number for vendor",
            actual_value=str(invoice_data.get("invoice_number")),
            difference=None,
            explanation="Invoice number is unique for this vendor.",
        )
