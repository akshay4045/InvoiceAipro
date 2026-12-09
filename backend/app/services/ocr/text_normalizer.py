"""Text and numeric normalization service for InvoiceAI Pro.

Provides robust, general-purpose normalization for:
- Text content and whitespace
- Numbers and monetary amounts (handling US vs European decimal/thousand conventions)
- Calendar dates across numerous standard and localized formats
- Currency symbols and ISO codes
- Percentage values
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import re
import unicodedata
from typing import Optional, Tuple


# Currency symbol and name to ISO 4217 code mapping
CURRENCY_MAP: dict[str, str] = {
    "$": "USD",
    "US$": "USD",
    "USD": "USD",
    "€": "EUR",
    "EUR": "EUR",
    "£": "GBP",
    "GBP": "GBP",
    "₹": "INR",
    "RS.": "INR",
    "RS": "INR",
    "INR": "INR",
    "¥": "JPY",
    "JPY": "JPY",
    "CNY": "CNY",
    "RMB": "CNY",
    "C$": "CAD",
    "CAD": "CAD",
    "A$": "AUD",
    "AUD": "AUD",
    "CHF": "CHF",
    "SEK": "SEK",
    "NOK": "NOK",
    "DKK": "DKK",
    "SGD": "SGD",
    "HKD": "HKD",
    "NZD": "NZD",
    "ZAR": "ZAR",
    "BRL": "BRL",
    "R$": "BRL",
    "AED": "AED",
    "SAR": "SAR",
    "MXN": "MXN",
    "PLN": "PLN",
}

# Month abbreviations and full names to numeric month (1-12)
MONTH_MAP: dict[str, int] = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}


def normalize_text(text: Optional[str]) -> str:
    """Normalize general text by applying unicode NFKC normalization,

    cleaning invisible/control characters, and normalizing whitespace.

    Args:
        text: The input raw string.

    Returns:
        Cleaned, normalized string.
    """
    if not text:
        return ""

    # NFKC compatibility decomposition and composition
    normalized = unicodedata.normalize("NFKC", text)

    # Remove non-printable control characters except newline and tab
    normalized = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", "", normalized)

    # Replace non-breaking spaces and exotic whitespace with standard space
    normalized = re.sub(r"[\u00a0\u1680\u2000-\u200b\u202f\u205f\u3000]", " ", normalized)

    # Collapse multiple consecutive horizontal spaces into one
    normalized = re.sub(r"[ \t]+", " ", normalized)

    # Normalize multiple line breaks to max 2 consecutive newlines
    normalized = re.sub(r"\r\n?", "\n", normalized)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)

    return normalized.strip()


def clean_field_value(text: Optional[str]) -> str:
    """Strip extraneous punctuation, prefix colons, and bounding delimiters from an extracted field.

    Args:
        text: Raw field candidate string.

    Returns:
        Cleaned value string.
    """
    if not text:
        return ""

    val = normalize_text(text)
    # Strip leading colon, dash, equals, pipe, bullet, or space
    val = re.sub(r"^[\s:=#\-\|\•\*\>]+", "", val)
    # Strip trailing punctuation often left by OCR
    val = re.sub(r"[\s\|\*]+$", "", val)
    return val.strip()


def normalize_number(text: Optional[str]) -> Optional[Decimal]:
    """Parse and normalize financial and numeric strings into a clean Decimal.

    Handles:
    - US format: "$1,234.56" -> Decimal('1234.56')
    - European format: "1.234,56" -> Decimal('1234.56')
    - Space-separated format: "1 234.56" or "1 234,56" -> Decimal('1234.56')
    - Currency prefixes/suffixes: "€1,234", "Rs.1,234", "1234.50 USD"
    - Negative values: "-$50.00", "($50.00)", "50.00-", "50.00 CR"
    - Decimals with no integer part: ".50" -> Decimal('0.50')

    Args:
        text: String representation of a numeric amount.

    Returns:
        Decimal object or None if the input cannot be resolved to a valid number.
    """
    if not text:
        return None

    cleaned = str(text).strip()

    # Detect negative indicator: leading/trailing minus, enclosing parentheses, or 'CR' (credit)
    is_negative = False
    if cleaned.startswith("(") and cleaned.endswith(")"):
        is_negative = True
        cleaned = cleaned[1:-1].strip()
    elif cleaned.endswith("-"):
        is_negative = True
        cleaned = cleaned[:-1].strip()
    elif cleaned.startswith("-"):
        is_negative = True
        cleaned = cleaned[1:].strip()
    elif re.search(r"\bCR\b", cleaned, re.IGNORECASE):
        is_negative = True
        cleaned = re.sub(r"\bCR\b", "", cleaned, flags=re.IGNORECASE).strip()

    # Strip leading non-digit characters up to the first digit or decimal dot
    # e.g. "Rs.1,234" -> "1,234", "$1,234.56" -> "1,234.56", "USD .50" -> ".50"
    cleaned = re.sub(r"^[^\d]*(?=\d|\.\d)", "", cleaned)
    # Strip trailing letters or symbols, e.g. "1234.50 USD" -> "1234.50"
    cleaned = re.sub(r"[^\d]+$", "", cleaned).strip()

    # Remove any remaining symbols, currency codes, letters, and extraneous spaces
    # Preserve digits, periods, commas, and internal whitespace for separator analysis
    cleaned = re.sub(r"[^\d.,\s]", "", cleaned).strip()
    if not cleaned:
        return None

    # Handle internal spaces used as thousand separators (e.g. "1 234.56" or "1 234,56")
    cleaned = re.sub(r"\s+", "", cleaned)

    # Disambiguate dot vs comma conventions
    has_dot = "." in cleaned
    has_comma = "," in cleaned

    if has_dot and has_comma:
        # Check positions of the last dot and last comma
        last_dot_pos = cleaned.rfind(".")
        last_comma_pos = cleaned.rfind(",")

        if last_comma_pos > last_dot_pos:
            # European format: 1.234,56 (dot is thousand, comma is decimal)
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            # US format: 1,234.56 (comma is thousand, dot is decimal)
            cleaned = cleaned.replace(",", "")
    elif has_comma and not has_dot:
        # Only comma exists: Could be "1,234" (thousands) or "12,34" / "123,45" (European decimal)
        parts = cleaned.split(",")
        if len(parts) == 2 and len(parts[1]) in (1, 2):
            # European decimal (e.g., 50,00 or 123,5)
            cleaned = f"{parts[0]}.{parts[1]}"
        elif len(parts) > 1 and all(len(p) == 3 for p in parts[1:]):
            # Standard thousand separator (e.g. 1,000 or 1,234,567)
            cleaned = "".join(parts)
        elif len(parts) == 2 and len(parts[1]) == 3:
            # Ambiguous (1,234): Standard accounting/finance usually means thousands
            cleaned = "".join(parts)
        else:
            # Fallback replace comma with dot if 2 decimal places, else remove
            cleaned = cleaned.replace(",", ".")
    elif has_dot and not has_comma:
        # Only dot exists: Could be "1.234" (European thousand) or "1234.56" (US decimal)
        parts = cleaned.split(".")
        if len(parts) > 2:
            # Multiple dots e.g. "1.234.567" -> European thousand separators
            cleaned = "".join(parts)
        elif len(parts) == 2:
            # If 3 digits after single dot, e.g. "1.000" without decimal cents:
            # In general invoice contexts, "10.50" has 2 digits (decimal),
            # "1.000" might be 1000 or 1.000 (quantity).
            # If length of decimal part != 3, it's definitely standard decimal.
            pass

    try:
        val = Decimal(cleaned)
        return -val if is_negative else val
    except InvalidOperation:
        return None


def normalize_date(text: Optional[str]) -> Optional[date]:
    """Parse and normalize date strings into a standard datetime.date object.

    Handles:
    - YYYY-MM-DD, YYYY/MM/DD, YYYY.MM.DD
    - MM/DD/YYYY, DD/MM/YYYY
    - MM-DD-YYYY, DD-MM-YYYY
    - DD.MM.YYYY
    - DD-Mon-YYYY (15-Oct-2024, 01-Jan-2025)
    - Month DD, YYYY (October 15, 2024; Jan 5 2023)
    - DD Month YYYY (15 October 2024; 5 Jan 2023)
    - Two digit year resolution (24 -> 2024)
    - Heuristics for ambiguous MM/DD vs DD/MM (if day > 12, disambiguates automatically)

    Args:
        text: Raw date string.

    Returns:
        datetime.date instance, or None if date could not be parsed.
    """
    if not text:
        return None

    raw = clean_field_value(text)
    if not raw:
        return None

    # 1. Check for Month name formats (e.g., "15-Oct-2026", "October 15, 2026", "15 Oct 2026")
    # Pattern A: DD[- /]Mon[- /]YYYY (e.g. 15-Jan-2024 or 15 January 2024)
    m1 = re.search(
        r"\b(\d{1,2})[\s\-\/\.]([a-zA-Z]{3,9})[\s\-\/\.](\d{2,4})\b",
        raw,
    )
    if m1:
        d_str, mon_str, y_str = m1.groups()
        mon = MONTH_MAP.get(mon_str.lower()[:3])
        if mon:
            try:
                y = _normalize_year(int(y_str))
                return date(y, mon, int(d_str))
            except ValueError:
                pass

    # Pattern B: Mon[- /]DD[, - /]YYYY (e.g. Jan 15, 2024 or October 15 2026)
    m2 = re.search(
        r"\b([a-zA-Z]{3,9})[\s\-\/\.]+(\d{1,2})(?:st|nd|rd|th)?[\s,\-\/\.]+(\d{2,4})\b",
        raw,
    )
    if m2:
        mon_str, d_str, y_str = m2.groups()
        mon = MONTH_MAP.get(mon_str.lower()[:3])
        if mon:
            try:
                y = _normalize_year(int(y_str))
                return date(y, mon, int(d_str))
            except ValueError:
                pass

    # 2. ISO format: YYYY-MM-DD or YYYY/MM/DD or YYYY.MM.DD
    m_iso = re.search(r"\b(\d{4})[\-\/\.](\d{1,2})[\-\/\.](\d{1,2})\b", raw)
    if m_iso:
        y_str, m_str, d_str = m_iso.groups()
        try:
            return date(int(y_str), int(m_str), int(d_str))
        except ValueError:
            pass

    # 3. Numeric: DD/MM/YYYY or MM/DD/YYYY or DD.MM.YYYY
    m_num = re.search(r"\b(\d{1,2})([\-\/\.])(\d{1,2})\2(\d{2,4})\b", raw)
    if m_num:
        first, sep, second, y_str = m_num.groups()
        p1, p2 = int(first), int(second)
        y = _normalize_year(int(y_str))

        # Disambiguate day and month:
        # If sep is dot ('.'), e.g. "15.10.2024", this is European standard (DD.MM.YYYY)
        if sep == ".":
            # Attempt DD.MM.YYYY first
            if 1 <= p2 <= 12 and 1 <= p1 <= 31:
                try:
                    return date(y, p2, p1)
                except ValueError:
                    pass

        # If one number is > 12, it must be the day
        if p1 > 12 and p2 <= 12:
            # DD/MM/YYYY
            try:
                return date(y, p2, p1)
            except ValueError:
                pass
        elif p2 > 12 and p1 <= 12:
            # MM/DD/YYYY
            try:
                return date(y, p1, p2)
            except ValueError:
                pass
        else:
            # Both <= 12: Ambiguous.
            # In international business / standard e-invoicing, default to MM/DD/YYYY for US / standard,
            # or DD/MM/YYYY. We try standard MM/DD/YYYY (or DD/MM/YYYY if month valid).
            try:
                return date(y, p1, p2)
            except ValueError:
                try:
                    return date(y, p2, p1)
                except ValueError:
                    pass

    return None


def _normalize_year(year: int) -> int:
    """Expand two-digit year to four-digit year assuming modern invoice era (2000-2099)."""
    if year < 100:
        return 2000 + year if year < 70 else 1900 + year
    return year


def normalize_currency(text: Optional[str]) -> str:
    """Extract and normalize standard 3-letter ISO currency code from text.

    Args:
        text: String containing currency symbol, ISO code, or phrase.

    Returns:
        3-letter ISO 4217 code (defaulting to "USD" if unidentified).
    """
    if not text:
        return "USD"

    upper_text = text.upper()

    # 1. Exact match against known currency symbol or code
    for token, code in CURRENCY_MAP.items():
        # Match symbol or word boundary code
        if token in ("$", "€", "£", "₹", "¥"):
            if token in text:
                return code
        else:
            if re.search(r"\b" + re.escape(token) + r"\b", upper_text):
                return code

    return "USD"


def extract_percentage(text: Optional[str]) -> Optional[Decimal]:
    """Extract a percentage value from text (e.g., '18%', '5.50 %', 'GST @ 12%').

    Args:
        text: Input text containing a percentage.

    Returns:
        Decimal representation (e.g., Decimal('18.00')) or None.
    """
    if not text:
        return None

    match = re.search(r"(\d+(?:[\.,]\d+)?)\s*%", text)
    if match:
        num_str = match.group(1).replace(",", ".")
        try:
            return Decimal(num_str)
        except InvalidOperation:
            return None

    return None
