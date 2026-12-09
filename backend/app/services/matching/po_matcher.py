"""Purchase Order to Invoice matching engine for InvoiceAI Pro.

Performs 2-way / 3-way reconciliation across document headers and itemized lines.
Evaluates vendor alignment, PO reference validity, monetary amounts, and line-item descriptions.
"""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Dict, List, Optional, Set, Tuple, Union

from app.models.processing import MatchStatus
from app.services.matching.text_similarity import (
    combined_similarity,
    normalize_for_comparison,
)
from app.services.validation.financial_validator import to_decimal


@dataclass
class FieldComparison:
    """Header-level or document-level field reconciliation outcome."""

    field_name: str
    po_value: Optional[str]
    invoice_value: Optional[str]
    match_status: MatchStatus
    difference: Optional[str] = None
    explanation: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            "field_name": self.field_name,
            "po_value": self.po_value,
            "invoice_value": self.invoice_value,
            "match_status": self.match_status.value if isinstance(self.match_status, MatchStatus) else str(self.match_status),
            "difference": self.difference,
            "explanation": self.explanation,
        }


@dataclass
class ItemComparison:
    """Detailed reconciliation comparison for a matched line item pair."""

    po_item: Dict[str, Any]
    invoice_item: Dict[str, Any]
    description_similarity: float
    qty_match: bool
    price_match: bool
    amount_match: bool
    overall_status: MatchStatus

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            "po_item": self.po_item,
            "invoice_item": self.invoice_item,
            "description_similarity": self.description_similarity,
            "qty_match": self.qty_match,
            "price_match": self.price_match,
            "amount_match": self.amount_match,
            "overall_status": self.overall_status.value if isinstance(self.overall_status, MatchStatus) else str(self.overall_status),
        }


@dataclass
class MatchingResult:
    """Consolidated reconciliation result between Invoice and Purchase Order."""

    overall_status: str  # MATCH, MISMATCH, PARTIAL, REVIEW, NOT_AVAILABLE
    match_score: float  # 0.0 to 100.0
    header_comparisons: List[FieldComparison] = field(default_factory=list)
    item_comparisons: List[ItemComparison] = field(default_factory=list)
    unmatched_invoice_items: List[Dict[str, Any]] = field(default_factory=list)
    unmatched_po_items: List[Dict[str, Any]] = field(default_factory=list)
    summary: str = ""
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            "overall_status": self.overall_status,
            "match_score": self.match_score,
            "header_comparisons": [c.to_dict() for c in self.header_comparisons],
            "item_comparisons": [i.to_dict() for i in self.item_comparisons],
            "unmatched_invoice_items": self.unmatched_invoice_items,
            "unmatched_po_items": self.unmatched_po_items,
            "summary": self.summary,
            "warnings": self.warnings,
        }


class POMatcher:
    """Reconciliation engine matching invoices with purchase orders."""

    def __init__(
        self,
        similarity_threshold: float = 0.60,
        amount_tolerance: Union[Decimal, float, str] = Decimal("0.02"),
        vendor_similarity_threshold: float = 0.70,
    ) -> None:
        """Initialize matcher with configurable thresholds.

        Args:
            similarity_threshold: Minimum text similarity score to link line items.
            amount_tolerance: Tolerance in dollars/currency units for amount equality.
            vendor_similarity_threshold: Minimum text similarity score for vendor names.
        """
        self.similarity_threshold = float(similarity_threshold)
        self.amount_tolerance = to_decimal(amount_tolerance) or Decimal("0.02")
        self.vendor_similarity_threshold = float(vendor_similarity_threshold)

    def match_invoice_to_po(
        self,
        invoice_data: Dict[str, Any],
        invoice_items: Optional[List[Dict[str, Any]]] = None,
        po_data: Optional[Dict[str, Any]] = None,
        po_items: Optional[List[Dict[str, Any]]] = None,
    ) -> MatchingResult:
        """Perform full 2-way header and line reconciliation.

        Args:
            invoice_data: Invoice header attributes.
            invoice_items: List of line items on invoice.
            po_data: Purchase Order header attributes.
            po_items: List of line items on PO.

        Returns:
            MatchingResult containing field comparisons, item mappings, score, and overall status.
        """
        invoice_items = invoice_items or []
        po_items = po_items or []

        # If PO is not provided, return NOT_AVAILABLE result gracefully
        if not po_data:
            return MatchingResult(
                overall_status="NOT_AVAILABLE",
                match_score=0.0,
                header_comparisons=[],
                item_comparisons=[],
                unmatched_invoice_items=invoice_items,
                unmatched_po_items=[],
                summary="Purchase order not found or not specified for matching.",
                warnings=["No matching Purchase Order found in system."],
            )

        header_comparisons: List[FieldComparison] = []
        warnings: List[str] = []

        # 1. PO Reference Match
        po_ref_comp = self._match_po_reference(invoice_data, po_data)
        header_comparisons.append(po_ref_comp)
        if po_ref_comp.match_status != MatchStatus.MATCH:
            warnings.append(po_ref_comp.explanation or "PO reference mismatch")

        # 2. Vendor Name Match
        vendor_comp = self._match_vendor_name(invoice_data, po_data)
        header_comparisons.append(vendor_comp)
        if vendor_comp.match_status == MatchStatus.MISMATCH:
            warnings.append(vendor_comp.explanation or "Vendor name mismatch")

        # 3. Currency Match
        currency_comp = self._match_currency(invoice_data, po_data)
        header_comparisons.append(currency_comp)
        if currency_comp.match_status != MatchStatus.MATCH:
            warnings.append(currency_comp.explanation or "Currency mismatch")

        # 4. Subtotal Match
        subtotal_comp = self._match_amount(
            "subtotal",
            invoice_data.get("subtotal"),
            po_data.get("subtotal"),
        )
        header_comparisons.append(subtotal_comp)

        # 5. Tax Amount Match
        tax_comp = self._match_amount(
            "tax_amount",
            invoice_data.get("tax_amount"),
            po_data.get("tax_amount"),
        )
        header_comparisons.append(tax_comp)

        # 6. Total Amount Match
        total_comp = self._match_amount(
            "total_amount",
            invoice_data.get("total_amount"),
            po_data.get("total_amount"),
        )
        header_comparisons.append(total_comp)
        if total_comp.match_status == MatchStatus.MISMATCH:
            warnings.append(total_comp.explanation or "Total amount mismatch between Invoice and PO")

        # Line item matching
        item_comps, unmatched_inv, unmatched_po = self._match_line_items(
            invoice_items,
            po_items,
        )

        # Score calculation and classification
        match_score = self._compute_match_score(
            header_comparisons=header_comparisons,
            item_comparisons=item_comps,
            invoice_items_count=len(invoice_items),
            po_items_count=len(po_items),
        )

        overall_status, summary = self._determine_overall_status(
            match_score=match_score,
            header_comparisons=header_comparisons,
            item_comparisons=item_comps,
            unmatched_inv=unmatched_inv,
            unmatched_po=unmatched_po,
        )

        return MatchingResult(
            overall_status=overall_status,
            match_score=round(match_score, 2),
            header_comparisons=header_comparisons,
            item_comparisons=item_comps,
            unmatched_invoice_items=unmatched_inv,
            unmatched_po_items=unmatched_po,
            summary=summary,
            warnings=warnings,
        )

    # --- Header Comparison Helpers ---

    def _match_po_reference(
        self,
        invoice_data: Dict[str, Any],
        po_data: Dict[str, Any],
    ) -> FieldComparison:
        inv_ref = invoice_data.get("po_reference") or invoice_data.get("po_number")
        po_num = po_data.get("po_number") or po_data.get("po_reference")

        norm_inv = normalize_for_comparison(inv_ref)
        norm_po = normalize_for_comparison(po_num)

        if not norm_inv:
            return FieldComparison(
                field_name="po_reference",
                po_value=str(po_num) if po_num else None,
                invoice_value=None,
                match_status=MatchStatus.REVIEW,
                difference="Invoice missing PO reference",
                explanation="Invoice does not specify a PO reference number.",
            )

        if norm_inv == norm_po or norm_inv in norm_po or norm_po in norm_inv:
            return FieldComparison(
                field_name="po_reference",
                po_value=str(po_num),
                invoice_value=str(inv_ref),
                match_status=MatchStatus.MATCH,
                difference=None,
                explanation=f"Invoice PO reference '{inv_ref}' matches PO number '{po_num}'.",
            )

        return FieldComparison(
            field_name="po_reference",
            po_value=str(po_num),
            invoice_value=str(inv_ref),
            match_status=MatchStatus.MISMATCH,
            difference=f"Invoice: {inv_ref} vs PO: {po_num}",
            explanation=f"Invoice PO reference '{inv_ref}' does not match PO number '{po_num}'.",
        )

    def _match_vendor_name(
        self,
        invoice_data: Dict[str, Any],
        po_data: Dict[str, Any],
    ) -> FieldComparison:
        inv_vendor = invoice_data.get("vendor_name")
        po_vendor = po_data.get("vendor_name")

        if not inv_vendor or not po_vendor:
            return FieldComparison(
                field_name="vendor_name",
                po_value=str(po_vendor) if po_vendor else None,
                invoice_value=str(inv_vendor) if inv_vendor else None,
                match_status=MatchStatus.REVIEW,
                difference="Missing vendor name on one or both documents",
                explanation="Cannot verify vendor name alignment due to missing data.",
            )

        sim = combined_similarity(inv_vendor, po_vendor)
        if sim >= 0.90:
            return FieldComparison(
                field_name="vendor_name",
                po_value=str(po_vendor),
                invoice_value=str(inv_vendor),
                match_status=MatchStatus.MATCH,
                difference=None,
                explanation=f"Vendor names match closely (similarity {sim:.2f}).",
            )
        if sim >= self.vendor_similarity_threshold:
            return FieldComparison(
                field_name="vendor_name",
                po_value=str(po_vendor),
                invoice_value=str(inv_vendor),
                match_status=MatchStatus.REVIEW,
                difference=f"Similarity: {sim:.2f}",
                explanation=f"Vendor names differ slightly ({inv_vendor} vs {po_vendor}, sim: {sim:.2f}).",
            )

        return FieldComparison(
            field_name="vendor_name",
            po_value=str(po_vendor),
            invoice_value=str(inv_vendor),
            match_status=MatchStatus.MISMATCH,
            difference=f"Similarity: {sim:.2f}",
            explanation=f"Vendor name on invoice '{inv_vendor}' differs significantly from PO '{po_vendor}'.",
        )

    def _match_currency(
        self,
        invoice_data: Dict[str, Any],
        po_data: Dict[str, Any],
    ) -> FieldComparison:
        inv_curr = (invoice_data.get("currency") or "USD").strip().upper()
        po_curr = (po_data.get("currency") or "USD").strip().upper()

        if inv_curr == po_curr:
            return FieldComparison(
                field_name="currency",
                po_value=po_curr,
                invoice_value=inv_curr,
                match_status=MatchStatus.MATCH,
                difference=None,
                explanation=f"Currency matches ({inv_curr}).",
            )

        return FieldComparison(
            field_name="currency",
            po_value=po_curr,
            invoice_value=inv_curr,
            match_status=MatchStatus.MISMATCH,
            difference=f"{inv_curr} != {po_curr}",
            explanation=f"Invoice currency ({inv_curr}) does not match PO currency ({po_curr}).",
        )

    def _match_amount(
        self,
        field_name: str,
        invoice_val: Any,
        po_val: Any,
    ) -> FieldComparison:
        inv_dec = to_decimal(invoice_val)
        po_dec = to_decimal(po_val)

        if inv_dec is None and po_dec is None:
            return FieldComparison(
                field_name=field_name,
                po_value=None,
                invoice_value=None,
                match_status=MatchStatus.MATCH,
                difference=None,
                explanation=f"{field_name} is omitted on both documents.",
            )

        if inv_dec is None or po_dec is None:
            return FieldComparison(
                field_name=field_name,
                po_value=f"{po_dec:.2f}" if po_dec is not None else None,
                invoice_value=f"{inv_dec:.2f}" if inv_dec is not None else None,
                match_status=MatchStatus.REVIEW,
                difference="Present on only one document",
                explanation=f"{field_name} is missing on one of the documents.",
            )

        diff = abs(inv_dec - po_dec)
        if diff <= self.amount_tolerance:
            return FieldComparison(
                field_name=field_name,
                po_value=f"{po_dec:.2f}",
                invoice_value=f"{inv_dec:.2f}",
                match_status=MatchStatus.MATCH,
                difference=f"{diff:.2f}",
                explanation=f"{field_name} matches ({inv_dec:.2f} vs {po_dec:.2f}, diff {diff:.2f}).",
            )

        return FieldComparison(
            field_name=field_name,
            po_value=f"{po_dec:.2f}",
            invoice_value=f"{inv_dec:.2f}",
            match_status=MatchStatus.MISMATCH,
            difference=f"{diff:.2f}",
            explanation=f"{field_name} discrepancy: Invoice has {inv_dec:.2f}, PO has {po_dec:.2f} (diff: {diff:.2f}).",
        )

    # --- Line Item Matching ---

    def _match_line_items(
        self,
        invoice_items: List[Dict[str, Any]],
        po_items: List[Dict[str, Any]],
    ) -> Tuple[List[ItemComparison], List[Dict[str, Any]], List[Dict[str, Any]]]:
        if not invoice_items and not po_items:
            return [], [], []
        if not po_items:
            return [], list(invoice_items), []
        if not invoice_items:
            return [], [], list(po_items)

        # Candidate pairs with description similarity
        candidates: List[Tuple[float, int, int]] = []
        for i_idx, inv_item in enumerate(invoice_items):
            inv_desc = inv_item.get("description", "")
            for p_idx, po_item in enumerate(po_items):
                po_desc = po_item.get("description", "")
                sim = combined_similarity(inv_desc, po_desc)
                if sim >= self.similarity_threshold:
                    candidates.append((sim, i_idx, p_idx))

        # Sort candidates descending by similarity
        candidates.sort(key=lambda x: x[0], reverse=True)

        matched_invoice_indices: Set[int] = set()
        matched_po_indices: Set[int] = set()
        item_comparisons: List[ItemComparison] = []

        for sim, i_idx, p_idx in candidates:
            if i_idx in matched_invoice_indices or p_idx in matched_po_indices:
                continue

            inv_item = invoice_items[i_idx]
            po_item = po_items[p_idx]

            matched_invoice_indices.add(i_idx)
            matched_po_indices.add(p_idx)

            # Check quantity
            inv_qty = to_decimal(inv_item.get("quantity"))
            po_qty = to_decimal(po_item.get("quantity"))
            qty_match = False
            if inv_qty is not None and po_qty is not None:
                qty_match = abs(inv_qty - po_qty) <= Decimal("0.0001")

            # Check unit price
            inv_price = to_decimal(inv_item.get("unit_price"))
            po_price = to_decimal(po_item.get("unit_price"))
            price_match = False
            if inv_price is not None and po_price is not None:
                price_match = abs(inv_price - po_price) <= self.amount_tolerance

            # Check line total amount
            inv_total = to_decimal(inv_item.get("line_total"))
            po_total = to_decimal(po_item.get("line_total"))
            amount_match = False
            if inv_total is not None and po_total is not None:
                amount_match = abs(inv_total - po_total) <= self.amount_tolerance

            # Status determination
            if qty_match and price_match and amount_match:
                status = MatchStatus.MATCH
            elif amount_match or (qty_match and price_match):
                status = MatchStatus.REVIEW
            else:
                status = MatchStatus.MISMATCH

            item_comparisons.append(
                ItemComparison(
                    po_item=po_item,
                    invoice_item=inv_item,
                    description_similarity=round(sim, 4),
                    qty_match=qty_match,
                    price_match=price_match,
                    amount_match=amount_match,
                    overall_status=status,
                )
            )

        unmatched_invoice = [
            inv_item
            for idx, inv_item in enumerate(invoice_items)
            if idx not in matched_invoice_indices
        ]
        unmatched_po = [
            po_item
            for idx, po_item in enumerate(po_items)
            if idx not in matched_po_indices
        ]

        return item_comparisons, unmatched_invoice, unmatched_po

    # --- Score & Classification Calculation ---

    def _compute_match_score(
        self,
        header_comparisons: List[FieldComparison],
        item_comparisons: List[ItemComparison],
        invoice_items_count: int,
        po_items_count: int,
    ) -> float:
        # Header weights total: 50 points
        # Lines weights total: 50 points
        score = 0.0

        comp_dict = {c.field_name: c for c in header_comparisons}

        # PO Reference: 15 pts
        po_ref = comp_dict.get("po_reference")
        if po_ref and po_ref.match_status == MatchStatus.MATCH:
            score += 15.0
        elif po_ref and po_ref.match_status == MatchStatus.REVIEW:
            score += 5.0

        # Vendor Name: 10 pts
        vendor = comp_dict.get("vendor_name")
        if vendor and vendor.match_status == MatchStatus.MATCH:
            score += 10.0
        elif vendor and vendor.match_status == MatchStatus.REVIEW:
            score += 5.0

        # Currency: 5 pts
        curr = comp_dict.get("currency")
        if curr and curr.match_status == MatchStatus.MATCH:
            score += 5.0

        # Total Amount: 15 pts
        tot = comp_dict.get("total_amount")
        if tot and tot.match_status == MatchStatus.MATCH:
            score += 15.0
        elif tot and tot.match_status == MatchStatus.REVIEW:
            score += 5.0

        # Subtotal: 5 pts
        sub = comp_dict.get("subtotal")
        if sub and sub.match_status == MatchStatus.MATCH:
            score += 5.0

        # Line items scoring (50 pts total)
        total_items_to_match = max(invoice_items_count, po_items_count)
        if total_items_to_match > 0:
            matched_count = len(item_comparisons)
            match_ratio = matched_count / total_items_to_match
            # Description overlap coverage: 20 pts
            score += 20.0 * match_ratio

            # Quality of matched items:
            if matched_count > 0:
                qty_matches = sum(1 for i in item_comparisons if i.qty_match)
                price_matches = sum(1 for i in item_comparisons if i.price_match)
                amount_matches = sum(1 for i in item_comparisons if i.amount_match)

                score += 10.0 * (qty_matches / matched_count)
                score += 10.0 * (price_matches / matched_count)
                score += 10.0 * (amount_matches / matched_count)
        else:
            # When no items exist on both sides, scale header score (50 max) to 100
            score = score * 2.0

        return min(100.0, max(0.0, score))

    def _determine_overall_status(
        self,
        match_score: float,
        header_comparisons: List[FieldComparison],
        item_comparisons: List[ItemComparison],
        unmatched_inv: List[Dict[str, Any]],
        unmatched_po: List[Dict[str, Any]],
    ) -> Tuple[str, str]:
        comp_dict = {c.field_name: c for c in header_comparisons}
        total_comp = comp_dict.get("total_amount")
        total_mismatch = (
            total_comp is not None and total_comp.match_status == MatchStatus.MISMATCH
        )

        has_unmatched_lines = bool(unmatched_inv or unmatched_po)
        all_items_matched_perfectly = (
            len(item_comparisons) > 0
            and not has_unmatched_lines
            and all(i.overall_status == MatchStatus.MATCH for i in item_comparisons)
        )

        if match_score >= 95.0 and not total_mismatch and (not item_comparisons or all_items_matched_perfectly):
            return "MATCH", "Invoice perfectly reconciles with Purchase Order headers and line items."

        if total_mismatch and match_score < 50.0:
            return "MISMATCH", "Critical mismatch on total invoice amount and PO parameters."

        if match_score >= 70.0 and (has_unmatched_lines or total_mismatch):
            if has_unmatched_lines:
                return (
                    "PARTIAL",
                    f"Partial match: {len(item_comparisons)} line item(s) matched, "
                    f"but {len(unmatched_inv)} invoice line(s) and {len(unmatched_po)} PO line(s) remain unmatched.",
                )
            return "REVIEW", "Total amount or field variances detected requiring manual review."

        if match_score >= 50.0:
            return "REVIEW", "Moderate reconciliation discrepancies identified requiring human verification."

        return "MISMATCH", "Significant differences identified between Invoice and Purchase Order."
