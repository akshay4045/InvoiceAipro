"""General-purpose line item extraction engine for InvoiceAI Pro.

Extracts structured invoice line items (line number, SKU/item code, description,
quantity, unit of measure, unit price, tax, discount, line total) from documents
with arbitrary column configurations and orders.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from decimal import Decimal, InvalidOperation
import logging
import re
from typing import Any, Dict, List, Optional, Tuple, Union

from app.services.ocr.layout_analyzer import LayoutInfo, TableStructure
from app.services.ocr.text_normalizer import (
    clean_field_value,
    normalize_number,
    normalize_text,
)

logger = logging.getLogger(__name__)

# Column identification patterns
COL_PATTERNS = {
    "item_code": [
        r"(?i)\b(?:item\s*code|sku|part\s*no\.?|part\s*#|code|item\s*#|hsn|sac|hsn/sac|prod\s*code)\b",
    ],
    "description": [
        r"(?i)\b(?:description|desc|item|particulars|details|product|service|specification)\b",
    ],
    "quantity": [
        r"(?i)\b(?:qty|quantity|qnty|units|nos|count|hours|hrs|vol)\b",
    ],
    "unit_price": [
        r"(?i)\b(?:rate|unit\s*price|price|unit\s*cost|price/unit|cost|unit\s*rate)\b",
    ],
    "discount": [
        r"(?i)\b(?:disc|discount|disc\.?%?)\b",
    ],
    "tax": [
        r"(?i)\b(?:tax|vat|gst|tax\s*%|tax\s*amt)\b",
    ],
    "line_total": [
        r"(?i)\b(?:amount|total|line\s*total|ext\s*price|extended\s*price|net\s*amount|value)\b",
    ],
}

SKIP_ROW_PATTERNS = [
    r"(?i)^\s*(?:subtotal|sub\s*total|sub-total)\b",
    r"(?i)^\s*(?:grand\s*total|total\s*amount|total\s*due|balance\s*due|amount\s*due)\b",
    r"(?i)^\s*(?:total\s*tax|tax\s*amount|vat\s*total|gst\s*total|sales\s*tax)\b",
    r"(?i)^\s*(?:shipping|freight|delivery|handling|s&h)\b",
    r"(?i)^\s*(?:discount|less\s*discount)\b",
    r"(?i)^\s*(?:terms\s*and\s*conditions|payment\s*instructions|thank\s*you|authorized|notes)\b",
    r"(?i)^\s*(?:bank\s*name|account\s*no|iban|swift|ifsc)\b",
    r"(?i)^\s*(?:page\s*\d+\s*of\s*\d+)\b",
    r"^[\s\-_=.*#]{3,}$",  # Horizontal rule
]


@dataclass
class ExtractedLineItem:
    """Structured line item extracted from an invoice or purchase order."""
    line_number: int
    description: str
    quantity: Decimal
    unit_price: Decimal
    line_total: Decimal
    item_code: Optional[str] = None
    unit_of_measure: Optional[str] = None
    tax_amount: Optional[Decimal] = None
    tax_rate: Optional[Decimal] = None
    discount: Optional[Decimal] = None
    confidence_score: float = 0.8
    raw_text: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "line_number": self.line_number,
            "item_code": self.item_code,
            "description": self.description,
            "quantity": float(self.quantity),
            "unit_of_measure": self.unit_of_measure,
            "unit_price": float(self.unit_price),
            "tax_amount": float(self.tax_amount) if self.tax_amount is not None else None,
            "tax_rate": float(self.tax_rate) if self.tax_rate is not None else None,
            "discount": float(self.discount) if self.discount is not None else None,
            "line_total": float(self.line_total),
            "confidence_score": round(float(self.confidence_score), 4),
            "raw_text": self.raw_text,
        }


class LineItemExtractor:
    """Extracts line items from invoices and purchase orders without vendor-specific logic."""

    def __init__(self, tolerance: Decimal = Decimal("0.05")) -> None:
        self.tolerance = tolerance

    def extract_line_items(
        self,
        full_text: str,
        ocr_results: Optional[List[Any]] = None,
        layout_info: Optional[LayoutInfo] = None,
    ) -> List[ExtractedLineItem]:
        """Extract line items from document text or spatial layout.

        Args:
            full_text: Entire document text.
            ocr_results: Optional OCR output with spatial bounding boxes.
            layout_info: Optional layout analysis containing table zones.

        Returns:
            List of ExtractedLineItem instances ordered by line_number.
        """
        lines = [ln.strip() for ln in full_text.splitlines() if ln.strip()]
        if not lines:
            return []

        # 1. Identify table boundaries (start index and end index)
        start_idx, end_idx, header_col_map = self._locate_table(lines, layout_info)
        if start_idx == -1:
            # Fallback: attempt heuristic extraction across the whole document
            return self._heuristic_row_extraction(lines)

        table_rows = lines[start_idx + 1:end_idx]
        extracted_items: List[ExtractedLineItem] = []
        current_item: Optional[ExtractedLineItem] = None
        line_num = 1

        for raw_row in table_rows:
            # Check if this line is a summary row (subtotal/tax/totals) or horizontal line
            if self._is_skip_row(raw_row):
                continue

            parsed = self._parse_table_row(raw_row, header_col_map, line_num)
            if parsed:
                # We found a valid line item row!
                current_item = parsed
                extracted_items.append(current_item)
                line_num += 1
            else:
                # Check if this line is a wrapped description for the previous item
                if current_item and not self._contains_financial_amounts(raw_row):
                    cleaned_continuation = clean_field_value(raw_row)
                    if cleaned_continuation and len(cleaned_continuation) > 1:
                        current_item.description = f"{current_item.description} {cleaned_continuation}".strip()
                        current_item.raw_text = f"{current_item.raw_text}\n{raw_row}"

        # If table parsing yielded nothing, fallback to heuristic extraction
        if not extracted_items:
            extracted_items = self._heuristic_row_extraction(lines)

        return extracted_items

    def _locate_table(
        self,
        lines: List[str],
        layout_info: Optional[LayoutInfo] = None,
    ) -> Tuple[int, int, Dict[str, int]]:
        """Find the start line index, end line index, and column header mapping of the line items table."""
        start_idx = -1
        col_map: Dict[str, int] = {}

        for idx, line in enumerate(lines):
            mapping = self._detect_header_columns(line)
            # Require at least 2 distinct recognized table columns (e.g. description + amount)
            if len(mapping) >= 2:
                start_idx = idx
                col_map = mapping
                break

        if start_idx == -1:
            return -1, len(lines), {}

        # Locate table end index
        end_idx = len(lines)
        for idx in range(start_idx + 1, len(lines)):
            line = lines[idx]
            if self._is_skip_row(line):
                # Subtotal or Grand total indicates the end of line items
                if re.search(r"(?i)\b(total|balance\s*due|subtotal|notes|thank\s*you)\b", line):
                    end_idx = idx
                    break

        return start_idx, end_idx, col_map

    def _detect_header_columns(self, line: str) -> Dict[str, int]:
        """Detect column types and their order in a candidate header line."""
        mapping: Dict[str, int] = {}
        # Split tokens by tabs, pipes, or 2+ consecutive spaces
        tokens = [t.strip() for t in re.split(r"\t|\||\s{2,}", line) if t.strip()]
        if len(tokens) < 2:
            # Try splitting by single space if columns are standard words
            tokens = line.split()

        for idx, token in enumerate(tokens):
            for col_type, patterns in COL_PATTERNS.items():
                if any(re.search(pat, token) for pat in patterns):
                    if col_type not in mapping:
                        mapping[col_type] = idx
                    break

        return mapping

    def _is_skip_row(self, line: str) -> bool:
        """Check if a line matches subtotal, tax, grand total, or footer patterns."""
        for pat in SKIP_ROW_PATTERNS:
            if re.search(pat, line):
                return True
        return False

    def _contains_financial_amounts(self, line: str) -> bool:
        """Check if line contains numbers formatted like prices or monetary totals."""
        return bool(re.search(r"(?:[\$€£₹]|INR|USD|EUR|GBP|CAD|AUD|Rs\.?)\s*\d{1,3}(?:,\d{3})*(?:\.\d{2})\b|\b\d+(?:,\d{3})*\.\d{2}\b", line, re.I))

    def _parse_table_row(
        self,
        raw_line: str,
        col_map: Dict[str, int],
        line_num: int,
    ) -> Optional[ExtractedLineItem]:
        """Parse a single text line into an ExtractedLineItem using detected column map or regex."""
        # 1. Attempt token-aligned parsing if delimiter tokens match column count
        tokens = [t.strip() for t in re.split(r"\t|\||\s{2,}", raw_line) if t.strip()]
        if col_map and len(tokens) >= max(col_map.values(), default=0) + 1:
            item = self._build_from_tokens(tokens, col_map, line_num, raw_line)
            if item:
                return item

        # 2. General-purpose pattern matching
        return self._extract_row_by_regex(raw_line, line_num)

    def _build_from_tokens(
        self,
        tokens: List[str],
        col_map: Dict[str, int],
        line_num: int,
        raw_line: str,
    ) -> Optional[ExtractedLineItem]:
        """Construct line item from delimiter-separated column tokens."""
        desc_idx = col_map.get("description")
        total_idx = col_map.get("line_total")
        qty_idx = col_map.get("quantity")
        price_idx = col_map.get("unit_price")
        code_idx = col_map.get("item_code")

        if total_idx is None or total_idx >= len(tokens):
            return None

        total_val = normalize_number(tokens[total_idx])
        if total_val is None:
            return None

        desc = tokens[desc_idx] if desc_idx is not None and desc_idx < len(tokens) else ""
        qty_val = normalize_number(tokens[qty_idx]) if qty_idx is not None and qty_idx < len(tokens) else Decimal("1")
        if qty_val is None or qty_val <= 0:
            qty_val = Decimal("1")

        price_val = normalize_number(tokens[price_idx]) if price_idx is not None and price_idx < len(tokens) else None
        if price_val is None:
            price_val = total_val / qty_val if qty_val != 0 else total_val

        code_val = tokens[code_idx] if code_idx is not None and code_idx < len(tokens) else None

        confidence = self._compute_confidence(qty_val, price_val, total_val, desc)

        return ExtractedLineItem(
            line_number=line_num,
            item_code=code_val,
            description=clean_field_value(desc),
            quantity=qty_val,
            unit_price=price_val,
            line_total=total_val,
            confidence_score=confidence,
            raw_text=raw_line,
        )

    def _extract_row_by_regex(self, line: str, line_num: int) -> Optional[ExtractedLineItem]:
        """Parse unstructured text line by identifying numbers at the end and description on the left."""
        cleaned = line.strip()
        if not cleaned or self._is_skip_row(cleaned):
            return None

        # 1. Pipe-delimited support: e.g. "Line 1 | SKU-100 | Widget Name | Qty: 4 | Price: $1250 | Total: $5000"
        if "|" in cleaned:
            parts = [p.strip() for p in cleaned.split("|") if p.strip()]
            if len(parts) >= 3:
                t_val = normalize_number(parts[-1])
                p_val = normalize_number(parts[-2])
                q_val = normalize_number(parts[-3]) if len(parts) >= 4 else None
                if t_val is not None:
                    desc_part = parts[0]
                    code_val = None
                    if len(parts) >= 5:
                        code_val = parts[0]
                        desc_part = parts[1]
                    elif len(parts) == 4 and q_val is not None and p_val is not None:
                        desc_part = parts[0]

                    qty_final = q_val if (q_val is not None and q_val > 0) else Decimal("1")
                    price_final = p_val if p_val is not None else (t_val / qty_final)
                    conf = self._compute_confidence(qty_final, price_final, t_val, desc_part)
                    return ExtractedLineItem(
                        line_number=line_num,
                        item_code=code_val,
                        description=clean_field_value(desc_part),
                        quantity=qty_final,
                        unit_price=price_final,
                        line_total=t_val,
                        confidence_score=conf,
                        raw_text=line,
                    )

        # 2. Token-based right-to-left financial scanning
        raw_words = cleaned.split()
        if len(raw_words) >= 3:
            filtered = []
            for w in raw_words:
                w_c = re.sub(r"(?i)^(?:INR|USD|EUR|GBP|CAD|AUD|Rs\.?|₹|\$|€|£)\s*", "", w)
                w_c = re.sub(r"(?i)^(?:qty|quantity|rate|price|amount|total):\s*", "", w_c)
                if w_c:
                    filtered.append(w_c)

            tot = normalize_number(filtered[-1])
            prc = normalize_number(filtered[-2])
            qty = None
            uom = None
            rem_end = -2

            if tot is not None and prc is not None:
                # Check if -3 is qty or (-3 is uom and -4 is qty)
                q_cand = normalize_number(filtered[-3])
                if q_cand is not None and q_cand > 0:
                    qty = q_cand
                    rem_end = -3
                elif len(filtered) >= 4:
                    q_cand2 = normalize_number(filtered[-4])
                    if q_cand2 is not None and q_cand2 > 0:
                        qty = q_cand2
                        uom = filtered[-3]
                        rem_end = -4
            elif tot is not None:
                q_cand = normalize_number(filtered[-2])
                if q_cand is not None and q_cand > 0:
                    qty = q_cand
                    prc = tot / qty if qty != 0 else tot
                    rem_end = -2

            if tot is not None and (prc is not None or qty is not None):
                if qty is None:
                    qty = Decimal("1")
                if prc is None:
                    prc = tot / qty if qty != 0 else tot

                rem_words = filtered[:rem_end]
                if rem_words:
                    idx = line_num
                    if rem_words[0].isdigit() and int(rem_words[0]) < 1000:
                        idx = int(rem_words[0])
                        rem_words = rem_words[1:]

                    code = None
                    if len(rem_words) > 1 and re.match(r"^(?:[A-Za-z0-9\-_]{3,12}|\d{4,8})$", rem_words[-1]):
                        code = rem_words[-1]
                        rem_words = rem_words[:-1]
                    elif len(rem_words) > 1 and re.match(r"^[A-Za-z0-9\-_]{3,12}$", rem_words[0]) and any(c.isdigit() for c in rem_words[0]):
                        code = rem_words[0]
                        rem_words = rem_words[1:]

                    desc = " ".join(rem_words)
                    if desc and len(desc) >= 2 and not self._is_skip_row(desc):
                        conf = self._compute_confidence(qty, prc, tot, desc)
                        return ExtractedLineItem(
                            line_number=idx,
                            item_code=code,
                            description=clean_field_value(desc),
                            quantity=qty,
                            unit_of_measure=uom,
                            unit_price=prc,
                            line_total=tot,
                            confidence_score=conf,
                            raw_text=line,
                        )

        # 3. Fallback regex matching
        num_pattern = r"(?:(?:INR|USD|EUR|GBP|CAD|AUD|Rs\.?|₹|\$|€|£)?\s*-?\d{1,3}(?:[,\s]\d{3})*(?:\.\d{1,4})?|-?\d+(?:\.\d{1,4})?)"
        regex = rf"^(.*?)\s+({num_pattern})\s+({num_pattern})(?:\s+({num_pattern}))?\s*$"
        match = re.match(regex, cleaned)
        if not match:
            single_num_match = re.match(rf"^(.*?)\s+({num_pattern})\s*$", cleaned)
            if single_num_match:
                desc_part = single_num_match.group(1).strip()
                total_part = single_num_match.group(2).strip()
                total_val = normalize_number(total_part)
                if total_val is not None and len(desc_part) >= 3 and not self._is_skip_row(desc_part):
                    return ExtractedLineItem(
                        line_number=line_num,
                        description=clean_field_value(desc_part),
                        quantity=Decimal("1.00"),
                        unit_price=total_val,
                        line_total=total_val,
                        confidence_score=0.65,
                        raw_text=line,
                    )
            return None

        desc_raw, n1_str, n2_str, n3_str = match.groups()
        n1 = normalize_number(n1_str)
        n2 = normalize_number(n2_str)
        n3 = normalize_number(n3_str) if n3_str else None

        desc_clean = clean_field_value(desc_raw)
        if not desc_clean or len(desc_clean) < 2 or self._is_skip_row(desc_clean):
            return None

        item_code = None
        code_match = re.match(r"^([A-Za-z0-9\-_]{2,12})\s+(.+)$", desc_clean)
        if code_match and any(c.isdigit() for c in code_match.group(1)):
            item_code = code_match.group(1)
            desc_clean = code_match.group(2)

        if n1 is not None and n2 is not None and n3 is not None:
            qty = n1
            price = n2
            total = n3
        elif n1 is not None and n2 is not None:
            if n1 == int(n1) and n1 <= 1000:
                qty = n1
                total = n2
                price = total / qty if qty != 0 else total
            else:
                price = n1
                total = n2
                qty = total / price if price != 0 else Decimal("1")
        else:
            return None

        confidence = self._compute_confidence(qty, price, total, desc_clean)

        return ExtractedLineItem(
            line_number=line_num,
            item_code=item_code,
            description=desc_clean,
            quantity=qty,
            unit_price=price,
            line_total=total,
            confidence_score=confidence,
            raw_text=line,
        )

    def _heuristic_row_extraction(self, lines: List[str]) -> List[ExtractedLineItem]:
        """Fallback line item scanning over lines when no table header was detected."""
        extracted: List[ExtractedLineItem] = []
        line_num = 1
        for line in lines:
            if self._is_skip_row(line):
                continue
            item = self._extract_row_by_regex(line, line_num)
            if item and item.confidence_score >= 0.70:
                extracted.append(item)
                line_num += 1
        return extracted

    def _compute_confidence(
        self,
        qty: Decimal,
        unit_price: Decimal,
        line_total: Decimal,
        description: str,
    ) -> float:
        """Calculate confidence based on arithmetic consistency (qty * price ≈ total) and description validity."""
        base = 0.80

        # Description length check
        if len(description) >= 4:
            base += 0.05

        # Arithmetic check: qty * unit_price == line_total
        try:
            expected = qty * unit_price
            diff = abs(expected - line_total)
            if diff <= self.tolerance:
                base += 0.15
            else:
                base -= 0.10
        except Exception:
            pass

        return max(0.2, min(0.99, base))
