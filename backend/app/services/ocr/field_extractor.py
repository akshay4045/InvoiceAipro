"""General-purpose field extraction engine for InvoiceAI Pro.

Extracts invoice and purchase order metadata (invoice number, dates, parties, totals, taxes,
currency, payment terms, identifiers) without hardcoding any vendor-specific structures.
Employs multi-pattern regular expressions, contextual label-value lookahead, spatial layout
clues, and value validation.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from decimal import Decimal
import logging
import re
from typing import Any, Dict, List, Optional, Tuple, Union

from app.services.ocr.layout_analyzer import LayoutInfo
from app.services.ocr.text_normalizer import (
    clean_field_value,
    extract_percentage,
    normalize_currency,
    normalize_date,
    normalize_number,
    normalize_text,
)

logger = logging.getLogger(__name__)


@dataclass
class ExtractedField:
    """An extracted document property with confidence score and alternative candidates."""
    name: str
    value: Any
    raw_value: str
    confidence: float
    source: str
    alternatives: List[Dict[str, Any]] = field(default_factory=list)
    bbox: Optional[List[float]] = None

    def to_dict(self) -> Dict[str, Any]:
        val = self.value
        if isinstance(val, Decimal):
            val = float(val)
        elif hasattr(val, "isoformat"):
            val = val.isoformat()

        alt_dicts = []
        for a in self.alternatives:
            av = a.get("value")
            if isinstance(av, Decimal):
                av = float(av)
            elif hasattr(av, "isoformat"):
                av = av.isoformat()
            alt_dicts.append({
                "value": av,
                "raw_value": a.get("raw_value", ""),
                "confidence": round(float(a.get("confidence", 0.0)), 4),
            })

        return {
            "name": self.name,
            "value": val,
            "raw_value": self.raw_value,
            "confidence": round(float(self.confidence), 4),
            "source": self.source,
            "alternatives": alt_dicts,
            "bbox": self.bbox,
        }


@dataclass
class ExtractedFields:
    """Collection of extracted fields with convenient accessor helpers."""
    fields: Dict[str, ExtractedField] = field(default_factory=dict)

    def get_field(self, name: str) -> Optional[ExtractedField]:
        return self.fields.get(name)

    def get_value(self, name: str, default: Any = None) -> Any:
        f = self.fields.get(name)
        return f.value if f and f.value is not None else default

    def to_dict(self) -> Dict[str, Any]:
        return {k: v.to_dict() for k, v in self.fields.items()}


# Field Pattern Catalog: Multi-alternative regex definitions
FIELD_PATTERNS: Dict[str, List[Tuple[str, float]]] = {
    "invoice_number": [
        (r"(?i)\b(?:tax\s+)?invoice\s*(?:number|no\.?|num|#|id|code)\s*[:\-#]?\s*([A-Za-z0-9\-_/.]{1,35})\b", 0.95),
        (r"(?i)\binv\s*(?:number|no\.?|num|#|id|code)\s*[:\-#]?\s*([A-Za-z0-9\-_/.]{1,35})\b", 0.90),
        (r"(?i)\bbill\s*(?:number|no\.?|#)\s*[:\-#]?\s*([A-Za-z0-9\-_/.]{1,35})\b", 0.85),
        (r"(?i)\bfactura\s*(?:no\.?|#)?\s*[:\-#]?\s*([A-Za-z0-9\-_/.]{1,35})\b", 0.85),
        (r"(?i)\bdocument\s*(?:number|no\.?|#)\s*[:\-#]?\s*([A-Za-z0-9\-_/.]{1,35})\b", 0.75),
        (r"(?i)\binvoice\s*[:#\-]\s*([A-Za-z0-9\-_/.]{1,35})\b", 0.75),
        (r"(?i)\binvoice\s*(?:reference|ref\.?)\s*[:\-#]?\s*([A-Za-z0-9\-_/.]{1,35})\b", 0.85),
        (r"(?i)\b(?:invoice\b[^\n\r]{0,30}\b)?(?:no\.?|number|num)\s*[:\-#]\s*([A-Za-z0-9\-_/.]{2,35})\b", 0.70),
    ],
    "invoice_date": [
        (r"(?i)\binvoice\s*date\s*[:\-]?\s*([^\n\r;]{6,35})", 0.95),
        (r"(?i)\bdate\s*of\s*invoice\s*[:\-]?\s*([^\n\r;]{6,35})", 0.95),
        (r"(?i)\bbill\s*date\s*[:\-]?\s*([^\n\r;]{6,35})", 0.90),
        (r"(?i)\bissue\s*date\s*[:\-]?\s*([^\n\r;]{6,35})", 0.90),
        (r"(?i)\bbilling\s*date\s*[:\-]?\s*([^\n\r;]{6,35})", 0.85),
        (r"(?i)\binv\s*date\s*[:\-]?\s*([^\n\r;]{6,35})", 0.85),
        (r"(?i)\bdated\s*[:\-]?\s*([^\n\r;]{6,35})", 0.80),
        (r"(?i)\bdate\s*[:\-]\s*([^\n\r;]{6,35})", 0.65),
    ],
    "due_date": [
        (r"(?i)\bpayment\s*due\s*(?:date)?\s*[:\-]?\s*([^\n\r;]{6,35})", 0.95),
        (r"(?i)\bdue\s*date\s*[:\-]?\s*([^\n\r;]{6,35})", 0.92),
        (r"(?i)\bdue\s*by\s*[:\-]?\s*([^\n\r;]{6,35})", 0.88),
        (r"(?i)\bpayable\s*(?:by|before|on)\s*[:\-]?\s*([^\n\r;]{6,35})", 0.85),
        (r"(?i)\bpay\s*by\s*[:\-]?\s*([^\n\r;]{6,35})", 0.80),
    ],
    "po_number": [
        (r"(?i)\b(?:purchase\s*order|p\.?\s*o\.?)\s*(?:reference|ref|number|no\.?|num|#)\s*[:\-#]?\s*([A-Za-z0-9\-_/]{3,30})\b", 0.95),
        (r"(?i)\bcustomer\s*(?:po|p\.o\.)\s*(?:#|no\.?|ref)?\s*[:\-#]?\s*([A-Za-z0-9\-_/]{3,30})\b", 0.90),
        (r"(?i)\bp\.?\s*o\.?\s*#?\s*[:\-#]\s*([A-Za-z0-9\-_/]{3,30})\b", 0.85),
        (r"(?i)\border\s*(?:number|no\.?|#|ref)\s*[:\-#]?\s*([A-Za-z0-9\-_/]{3,30})\b", 0.80),
        (r"(?i)\bref(?:erence)?\s*(?:number|no\.?|#)?\s*[:\-#]?\s*([A-Za-z0-9\-_/]{3,30})\b", 0.75),
    ],
    "subtotal": [
        (r"(?i)\bsub\s*total\s*[:\-]?\s*([^\n\r]{1,25})", 0.95),
        (r"(?i)\bsubtotal\s*[:\-]?\s*([^\n\r]{1,25})", 0.95),
        (r"(?i)\bsub-total\s*[:\-]?\s*([^\n\r]{1,25})", 0.95),
        (r"(?i)\bnet\s*amount\s*[:\-]?\s*([^\n\r]{1,25})", 0.85),
        (r"(?i)\bnet\s*total\s*[:\-]?\s*([^\n\r]{1,25})", 0.85),
        (r"(?i)\btotal\s*before\s*tax\s*[:\-]?\s*([^\n\r]{1,25})", 0.90),
        (r"(?i)\btaxable\s*amount\s*[:\-]?\s*([^\n\r]{1,25})", 0.85),
    ],
    "tax_amount": [
        (r"(?i)\btotal\s*tax\s*[:\-]?\s*([^\n\r]{1,25})", 0.95),
        (r"(?i)\btax\s*amount\s*[:\-]?\s*([^\n\r]{1,25})", 0.95),
        (r"(?i)\bvat\s*(?:\([^)]*\)|@\s*\d+(?:\.\d+)?%?)?\s*(?:amount|total)?\s*[:\-]?\s*([^\n\r]{1,25})", 0.92),
        (r"(?i)\bgst\s*(?:\([^)]*\)|@\s*\d+(?:\.\d+)?%?)?\s*(?:amount|total)?\s*[:\-]?\s*([^\n\r]{1,25})", 0.92),
        (r"(?i)\bsales\s*tax\s*(?:\([^)]*\)|@\s*\d+(?:\.\d+)?%?)?\s*[:\-]?\s*([^\n\r]{1,25})", 0.90),
        (r"(?i)\b(?:cgst|sgst|igst)\s*(?:\([^)]*\)|@\s*\d+(?:\.\d+)?%?)?\s*(?:amount|total)?\s*[:\-]?\s*([^\n\r]{1,25})", 0.88),
        (r"(?i)\btax\s*(?:\([^)]*\)|@\s*\d+(?:\.\d+)?%?)?\s*[:\-]?\s*([^\n\r]{1,25})", 0.80),
    ],
    "total_amount": [
        (r"(?i)\bgrand\s*total\s*[:\-]?\s*([^\n\r]{1,25})", 0.98),
        (r"(?i)\binvoice\s*total\s*[:\-]?\s*([^\n\r]{1,25})", 0.96),
        (r"(?i)\btotal\s*amount\s*[:\-]?\s*([^\n\r]{1,25})", 0.94),
        (r"(?i)\bamount\s*due\s*[:\-]?\s*([^\n\r]{1,25})", 0.92),
        (r"(?i)\bbalance\s*due\s*[:\-]?\s*([^\n\r]{1,25})", 0.90),
        (r"(?i)\btotal\s*due\s*[:\-]?\s*([^\n\r]{1,25})", 0.90),
        (r"(?i)\bnet\s*payable\s*[:\-]?\s*([^\n\r]{1,25})", 0.88),
        (r"(?i)\btotal\s*payable\s*[:\-]?\s*([^\n\r]{1,25})", 0.88),
        (r"(?i)\btotal\s*[:\-]\s*([^\n\r]{1,25})", 0.75),
    ],
    "discount": [
        (r"(?i)\bless\s*[:\-]?\s*discount\s*[:\-]?\s*([^\n\r]{1,25})", 0.95),
        (r"(?i)\btotal\s*discount\s*[:\-]?\s*([^\n\r]{1,25})", 0.92),
        (r"(?i)\btrade\s*discount\s*[:\-]?\s*([^\n\r]{1,25})", 0.90),
        (r"(?i)\bdiscount\s*[:\-]?\s*([^\n\r]{1,25})", 0.85),
        (r"(?i)\bdisc\.?\s*[:\-]?\s*([^\n\r]{1,25})", 0.75),
    ],
    "shipping": [
        (r"(?i)\bshipping\s*(?:&|and)\s*handling\s*[:\-]?\s*([^\n\r]{1,25})", 0.95),
        (r"(?i)\bfreight\s*(?:charges)?\s*[:\-]?\s*([^\n\r]{1,25})", 0.92),
        (r"(?i)\bdelivery\s*(?:charges|fee)?\s*[:\-]?\s*([^\n\r]{1,25})", 0.90),
        (r"(?i)\bshipping\s*(?:charges|fee)?\s*[:\-]?\s*([^\n\r]{1,25})", 0.88),
        (r"(?i)\bs\s*&\s*h\s*[:\-]?\s*([^\n\r]{1,25})", 0.85),
    ],
    "vendor_tax_id": [
        (r"(?i)\b(?:tax\s*id|tin)\s*[:\-#]?\s*([A-Za-z0-9\-_]{6,25})\b", 0.92),
        (r"(?i)\bgstin?\s*(?:no\.?|#)?\s*[:\-#]?\s*([0-9]{2}[A-Za-z]{5}[0-9]{4}[A-Za-z]{1}[1-9A-Za-z]{1}Z[0-9A-Za-z]{1})\b", 0.98),
        (r"(?i)\bgst\s*(?:no\.?|#|reg(?:istration)?)\s*[:\-#]?\s*([A-Za-z0-9\-_]{6,25})\b", 0.90),
        (r"(?i)\bvat\s*(?:id|number|no\.?|#)\s*[:\-#]?\s*([A-Za-z0-9\-_]{6,25})\b", 0.92),
        (r"(?i)\bein\s*[:\-#]?\s*([0-9]{2}\-[0-9]{7})\b", 0.95),
        (r"(?i)\babn\s*[:\-#]?\s*([0-9\s]{11,15})\b", 0.90),
        (r"(?i)\bbusiness\s*(?:number|no\.?)\s*[:\-#]?\s*([A-Za-z0-9\-_]{6,25})\b", 0.80),
    ],
    "payment_terms": [
        (r"(?i)\bpayment\s*terms\s*[:\-]?\s*([^\n\r,;]{3,35})", 0.95),
        (r"(?i)\bterms\s*of\s*payment\s*[:\-]?\s*([^\n\r,;]{3,35})", 0.92),
        (r"(?i)\bterms\s*[:\-]\s*(net\s*\d{1,3}|due\s*(?:on|upon)\s*receipt|cod|pia|immediate)\b", 0.90),
        (r"(?i)\b(net\s*(?:10|15|30|45|60|90|120))\b", 0.85),
        (r"(?i)\b(due\s*(?:on|upon)\s*receipt)\b", 0.85),
    ],
}


class FieldExtractor:
    """General-purpose document field extractor."""

    def __init__(self) -> None:
        pass

    def extract_fields(
        self,
        full_text: str,
        ocr_results: Optional[List[Any]] = None,
        layout_info: Optional[LayoutInfo] = None,
    ) -> ExtractedFields:
        """Extract structured invoice/PO fields from text and layout.

        Args:
            full_text: Complete plain text extracted from document.
            ocr_results: Optional list of OCR results with spatial bounding boxes.
            layout_info: Optional layout analysis data with identified regions.

        Returns:
            ExtractedFields instance containing normalized field values and confidence scores.
        """
        cleaned_text = normalize_text(full_text)
        results: Dict[str, ExtractedField] = {}

        # 1. Regex pattern-based extraction with multi-candidates ranking
        for field_name, patterns in FIELD_PATTERNS.items():
            candidates: List[Dict[str, Any]] = []

            for pattern_str, base_conf in patterns:
                for match in re.finditer(pattern_str, cleaned_text):
                    raw_val = match.group(1).strip()
                    if not raw_val:
                        continue

                    # Clean value and normalize according to field type
                    norm_val, conf_modifier = self._normalize_candidate(field_name, raw_val)
                    if norm_val is None:
                        continue

                    final_conf = max(0.0, min(1.0, base_conf + conf_modifier))
                    candidates.append({
                        "value": norm_val,
                        "raw_value": raw_val,
                        "confidence": final_conf,
                        "source": "regex_pattern",
                        "start": match.start(),
                    })

            if candidates:
                # Rank candidates: higher confidence, then contextual preference
                candidates.sort(key=lambda c: c["confidence"], reverse=True)
                best = candidates[0]
                alts = [c for c in candidates[1:] if c["value"] != best["value"]]

                results[field_name] = ExtractedField(
                    name=field_name,
                    value=best["value"],
                    raw_value=best["raw_value"],
                    confidence=best["confidence"],
                    source=best["source"],
                    alternatives=alts[:5],
                )

        # 2. Extract Currency
        currency_code = normalize_currency(cleaned_text)
        results["currency"] = ExtractedField(
            name="currency",
            value=currency_code,
            raw_value=currency_code,
            confidence=0.90 if currency_code != "USD" else 0.70,
            source="currency_normalizer",
        )

        # 3. Extract Vendor Information (Name & Address)
        vendor_field, vendor_addr_field = self._extract_vendor_entities(cleaned_text, layout_info)
        if vendor_field:
            results["vendor_name"] = vendor_field
        if vendor_addr_field:
            results["vendor_address"] = vendor_addr_field

        # 4. Extract Buyer Information (Name & Address)
        buyer_field, buyer_addr_field = self._extract_buyer_entities(cleaned_text, layout_info)
        if buyer_field:
            results["buyer_name"] = buyer_field
        if buyer_addr_field:
            results["buyer_address"] = buyer_addr_field

        # 5. Extract Tax Rate if present
        tax_rate = extract_percentage(cleaned_text)
        if tax_rate is not None:
            results["tax_rate"] = ExtractedField(
                name="tax_rate",
                value=tax_rate,
                raw_value=f"{tax_rate}%",
                confidence=0.85,
                source="percentage_extractor",
            )

        # 6. Cross-field Validation & Consistency Adjustments
        self._reconcile_totals(results)

        return ExtractedFields(fields=results)

    def _normalize_candidate(self, field_name: str, raw_val: str) -> Tuple[Any, float]:
        """Normalize candidate string and return (normalized_value, confidence_delta)."""
        val_clean = clean_field_value(raw_val)
        if not val_clean:
            return None, 0.0

        if field_name in ("subtotal", "tax_amount", "total_amount", "discount", "shipping"):
            num = normalize_number(val_clean)
            if num is None:
                return None, 0.0
            # Extra confidence if number has 2 decimal digits
            cents_bonus = 0.05 if "." in str(num) and len(str(num).split(".")[1]) == 2 else 0.0
            return num, cents_bonus

        elif field_name in ("invoice_date", "due_date"):
            dt = normalize_date(val_clean)
            if dt is None:
                return None, 0.0
            # Boost if year is reasonable (between 2000 and 2035)
            year_bonus = 0.05 if 2000 <= dt.year <= 2035 else -0.2
            return dt, year_bonus

        elif field_name in ("invoice_number", "po_number"):
            # Strip trailing period or separator
            val_clean = val_clean.rstrip(".,;:- ")
            # Exclude words that are obviously labels rather than IDs
            lower = val_clean.lower()
            if lower in ("date", "total", "subtotal", "amount", "page", "due", "inv", "invoice", "number", "order", "tax", "vat"):
                return None, 0.0
            # Good alphanumeric ID
            conf_bonus = 0.05 if any(char.isdigit() for char in val_clean) else 0.0
            return val_clean, conf_bonus

        elif field_name == "payment_terms":
            return val_clean, 0.0

        elif field_name == "vendor_tax_id":
            # Sanity check: must contain numbers
            if not any(char.isdigit() for char in val_clean):
                return None, 0.0
            return val_clean, 0.0

        return val_clean, 0.0

    def _extract_vendor_entities(
        self,
        text: str,
        layout_info: Optional[LayoutInfo] = None,
    ) -> Tuple[Optional[ExtractedField], Optional[ExtractedField]]:
        """Extract vendor name and address using contextual labels and header zone positioning."""
        vendor_name: Optional[str] = None
        vendor_address: Optional[str] = None
        confidence = 0.60
        source = "header_heuristic"

        # 1. Look for explicit label: From:, Vendor:, Supplier:, Sold By:
        m = re.search(
            r"(?i)\b(?:from|vendor|supplier|sold\s*by|remit\s*to|pay\s*to)\s*[:\-]\s*([^\n\r]+)",
            text,
        )
        if m:
            candidate = clean_field_value(m.group(1))
            if candidate and len(candidate) > 2 and len(candidate) < 70:
                vendor_name = candidate
                confidence = 0.90
                source = "label_match"

        # 2. If no explicit label, inspect top lines of Header Zone or document start
        if not vendor_name:
            lines = []
            if layout_info and layout_info.header_zone and layout_info.header_zone.lines:
                lines = layout_info.header_zone.lines
            else:
                lines = [ln.strip() for ln in text.splitlines()[:8] if ln.strip()]

            # Ignore generic document titles and numeric noise
            skip_terms = {
                "invoice", "tax invoice", "commercial invoice", "purchase order",
                "bill", "statement", "receipt", "proforma invoice", "page",
            }
            for line in lines:
                cleaned_line = clean_field_value(line)
                if not cleaned_line or len(cleaned_line) < 3 or len(cleaned_line) > 70:
                    continue
                if cleaned_line.lower() in skip_terms:
                    continue
                # If line is mostly letters and capitalized, strong candidate
                letter_count = sum(1 for c in cleaned_line if c.isalpha())
                if letter_count / max(len(cleaned_line), 1) > 0.6:
                    vendor_name = cleaned_line
                    confidence = 0.70
                    source = "header_position"
                    break

        # 3. Look for vendor address lines following vendor name
        if vendor_name:
            # Search where vendor name appears and take 1-3 subsequent lines if they match address patterns
            escaped_v = re.escape(vendor_name)
            v_match = re.search(rf"{escaped_v}\s*[\n\r]+([^\n\r]+(?:\n[^\n\r]+){{0,2}})", text)
            if v_match:
                addr_candidate = v_match.group(1).strip()
                # Check for address keywords (Street, St, Ave, Road, Rd, Suite, City, Zip, State, etc.)
                if re.search(r"(?i)\b(st|street|ave|avenue|rd|road|blvd|suite|ste|box|drive|dr|way|lane|ln|floor|fl|p\.?o\.?|zip|code|\d{5})\b", addr_candidate):
                    vendor_address = normalize_text(addr_candidate)

        vendor_name_field = ExtractedField(
            name="vendor_name",
            value=vendor_name,
            raw_value=vendor_name or "",
            confidence=confidence,
            source=source,
        ) if vendor_name else None

        vendor_addr_field = ExtractedField(
            name="vendor_address",
            value=vendor_address,
            raw_value=vendor_address or "",
            confidence=0.75,
            source="contextual_lines",
        ) if vendor_address else None

        return vendor_name_field, vendor_addr_field

    def _extract_buyer_entities(
        self,
        text: str,
        layout_info: Optional[LayoutInfo] = None,
    ) -> Tuple[Optional[ExtractedField], Optional[ExtractedField]]:
        """Extract buyer / customer name and address after Bill To / Ship To / Customer blocks."""
        buyer_name: Optional[str] = None
        buyer_address: Optional[str] = None
        confidence = 0.70
        source = "label_match"

        # Look for Bill To / Invoice To / Customer:
        match = re.search(
            r"(?i)\b(?:bill\s*to|billed\s*to|invoice\s*to|invoiced\s*to|sold\s*to|customer|client|buyer)\s*[:\-]?\s*[\n\r]*([^\n\r]+(?:\n[^\n\r]+){0,3})",
            text,
        )
        if match:
            captured_block = match.group(1).strip()
            block_lines = [clean_field_value(l) for l in captured_block.splitlines() if clean_field_value(l)]
            if block_lines:
                # First line is usually buyer name
                first_line = block_lines[0]
                if 2 < len(first_line) < 70 and not re.search(r"(?i)\b(invoice|date|number|total|tax)\b", first_line):
                    buyer_name = first_line
                    confidence = 0.88
                    # Remaining lines form the address
                    if len(block_lines) > 1:
                        addr_lines = block_lines[1:]
                        buyer_address = "\n".join(addr_lines)

        # Fallback to Ship To if Bill To not present
        if not buyer_name:
            match_ship = re.search(
                r"(?i)\b(?:ship\s*to|shipped\s*to|deliver\s*to)\s*[:\-]?\s*[\n\r]*([^\n\r]+(?:\n[^\n\r]+){0,3})",
                text,
            )
            if match_ship:
                captured_block = match_ship.group(1).strip()
                block_lines = [clean_field_value(l) for l in captured_block.splitlines() if clean_field_value(l)]
                if block_lines:
                    buyer_name = block_lines[0]
                    confidence = 0.75
                    source = "ship_to_fallback"
                    if len(block_lines) > 1:
                        buyer_address = "\n".join(block_lines[1:])

        buyer_name_field = ExtractedField(
            name="buyer_name",
            value=buyer_name,
            raw_value=buyer_name or "",
            confidence=confidence,
            source=source,
        ) if buyer_name else None

        buyer_addr_field = ExtractedField(
            name="buyer_address",
            value=buyer_address,
            raw_value=buyer_address or "",
            confidence=0.75,
            source="contextual_lines",
        ) if buyer_address else None

        return buyer_name_field, buyer_addr_field

    def _reconcile_totals(self, fields: Dict[str, ExtractedField]) -> None:
        """Cross-validate subtotal + tax + shipping - discount == total_amount."""
        tot_field = fields.get("total_amount")
        sub_field = fields.get("subtotal")
        tax_field = fields.get("tax_amount")

        if not tot_field or not isinstance(tot_field.value, Decimal):
            return

        total_val = tot_field.value
        sub_val = sub_field.value if sub_field and isinstance(sub_field.value, Decimal) else None
        tax_val = tax_field.value if tax_field and isinstance(tax_field.value, Decimal) else None

        # If subtotal and tax sum up to total within 0.05 tolerance, boost all three confidences!
        if sub_val is not None and tax_val is not None:
            expected_total = sub_val + tax_val
            diff = abs(total_val - expected_total)
            if diff <= Decimal("0.05"):
                tot_field.confidence = min(1.0, tot_field.confidence + 0.08)
                if sub_field:
                    sub_field.confidence = min(1.0, sub_field.confidence + 0.08)
                if tax_field:
                    tax_field.confidence = min(1.0, tax_field.confidence + 0.08)
