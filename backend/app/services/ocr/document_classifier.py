"""Document type classification service for InvoiceAI Pro.

Distinguishes between Invoices and Purchase Orders using semantic keyword frequency,
structural heading analysis, and contextual weights.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import logging
import re
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

# Weighted keywords and phrases indicating an INVOICE
INVOICE_SIGNALS: Dict[str, float] = {
    r"\btax\s+invoice\b": 5.0,
    r"\bcommercial\s+invoice\b": 5.0,
    r"\bproforma\s+invoice\b": 4.5,
    r"\bfactura\b": 4.0,
    r"\binvoice\s*(?:number|no\.?|num|#)\b": 3.5,
    r"\binvoice\b": 2.5,
    r"\bbill\s*to\b": 2.0,
    r"\bamount\s*due\b": 2.5,
    r"\bbalance\s*due\b": 2.5,
    r"\bremit\s*(?:to|payment)\b": 3.0,
    r"\bpayment\s*due\b": 2.0,
    r"\bdue\s*date\b": 1.5,
    r"\bsubtotal\b": 1.0,
    r"\bpayment\s*terms\b": 1.5,
}

# Weighted keywords and phrases indicating a PURCHASE ORDER
PO_SIGNALS: Dict[str, float] = {
    r"\bpurchase\s*order\b": 5.0,
    r"\bp\.?\s*o\.?\s*(?:number|no\.?|#)\b": 3.5,
    r"\border\s*acknowledgement\b": 4.0,
    r"\border\s*confirmation\b": 3.5,
    r"\brequisition\s*(?:number|no\.?|#)?\b": 3.5,
    r"\bvendor\s*order\b": 3.0,
    r"\border\s*date\b": 2.0,
    r"\bdelivery\s*date\b": 2.0,
    r"\bship\s*via\b": 1.5,
    r"\bf\.?o\.?b\.?\b": 1.5,
    r"\bbuyer\s*name\b": 1.5,
}


@dataclass
class ClassificationResult:
    """Document classification outcome."""
    doc_type: str  # 'invoice' | 'purchase_order' | 'unknown'
    confidence: float
    invoice_score: float
    po_score: float
    signals: Dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "doc_type": self.doc_type,
            "confidence": round(float(self.confidence), 4),
            "invoice_score": round(float(self.invoice_score), 2),
            "po_score": round(float(self.po_score), 2),
            "signals": self.signals,
        }


def classify_document(
    text: str,
    doc_type_hint: Optional[str] = None,
) -> ClassificationResult:
    """Classify document type as 'invoice', 'purchase_order', or 'unknown'.

    Args:
        text: Plain text content of the document.
        doc_type_hint: Optional user or system provided hint ('invoice' or 'purchase_order').

    Returns:
        ClassificationResult with detected type and confidence.
    """
    if not text or not text.strip():
        # Fallback to hint if no text
        hint = (doc_type_hint or "unknown").lower()
        return ClassificationResult(
            doc_type=hint if hint in ("invoice", "purchase_order") else "unknown",
            confidence=0.5 if hint in ("invoice", "purchase_order") else 0.0,
            invoice_score=0.0,
            po_score=0.0,
            signals={},
        )

    clean_text = text.lower()
    first_chunk = clean_text[:2000]  # Headers carry the highest signal

    inv_score = 0.0
    po_score = 0.0
    detected_signals: Dict[str, int] = {}

    # 1. Evaluate Invoice Signals
    for pattern, weight in INVOICE_SIGNALS.items():
        matches = len(re.findall(pattern, clean_text))
        if matches > 0:
            # Check if match is in the top header section (boost weight)
            header_matches = len(re.findall(pattern, first_chunk))
            effective_weight = weight * 1.5 if header_matches > 0 else weight
            inv_score += effective_weight * min(matches, 3)
            key_name = pattern.replace(r"\b", "").replace(r"\s+", " ").replace("\\", "")
            detected_signals[f"inv_{key_name}"] = matches

    # 2. Evaluate Purchase Order Signals
    for pattern, weight in PO_SIGNALS.items():
        matches = len(re.findall(pattern, clean_text))
        if matches > 0:
            header_matches = len(re.findall(pattern, first_chunk))
            effective_weight = weight * 1.5 if header_matches > 0 else weight
            po_score += effective_weight * min(matches, 3)
            key_name = pattern.replace(r"\b", "").replace(r"\s+", " ").replace("\\", "")
            detected_signals[f"po_{key_name}"] = matches

    # Note: On an invoice, "PO Number: 12345" is common as a reference.
    # If "Purchase Order" title is present at the very top, po_score is amplified.
    if re.search(r"(?i)^\s*(?:purchase\s*order|p\.?\s*o\.?)\b", first_chunk):
        po_score += 4.0

    # 3. Consider hint
    if doc_type_hint:
        normalized_hint = doc_type_hint.strip().lower()
        if normalized_hint == "invoice":
            inv_score += 2.0
        elif normalized_hint in ("purchase_order", "po"):
            po_score += 2.0

    # 4. Determine outcome
    total_score = inv_score + po_score
    if total_score == 0:
        return ClassificationResult(
            doc_type=doc_type_hint or "unknown",
            confidence=0.4 if doc_type_hint else 0.0,
            invoice_score=0.0,
            po_score=0.0,
            signals={},
        )

    if inv_score > po_score:
        confidence = min(0.98, max(0.65, inv_score / total_score))
        return ClassificationResult(
            doc_type="invoice",
            confidence=confidence,
            invoice_score=inv_score,
            po_score=po_score,
            signals=detected_signals,
        )
    elif po_score > inv_score:
        confidence = min(0.98, max(0.65, po_score / total_score))
        return ClassificationResult(
            doc_type="purchase_order",
            confidence=confidence,
            invoice_score=inv_score,
            po_score=po_score,
            signals=detected_signals,
        )
    else:
        # Tie
        doc_type = doc_type_hint or "invoice"  # Invoices are statistically dominant
        return ClassificationResult(
            doc_type=doc_type,
            confidence=0.55,
            invoice_score=inv_score,
            po_score=po_score,
            signals=detected_signals,
        )
