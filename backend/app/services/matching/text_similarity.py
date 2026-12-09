"""Text normalization and similarity comparison utilities for InvoiceAI Pro.

Provides deterministic similarity measures used in PO-to-invoice line matching,
vendor deduplication, and fuzzy text reconciliation.
"""

from difflib import SequenceMatcher
import re
from typing import Optional, Set


def normalize_for_comparison(text: Optional[str]) -> str:
    """Normalize text by converting to lowercase, removing punctuation, and collapsing whitespace.

    Args:
        text: Raw input string or None.

    Returns:
        Normalized clean string or empty string if input was None or empty.
    """
    if text is None:
        return ""
    # Convert to lowercase
    normalized = str(text).lower()
    # Replace punctuation characters with spaces
    normalized = re.sub(r"[^\w\s]", " ", normalized)
    # Collapse multiple whitespace characters into single space
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return normalized


def _get_tokens(text: Optional[str]) -> Set[str]:
    """Helper to extract distinct alphanumeric word tokens from normalized text."""
    normalized = normalize_for_comparison(text)
    if not normalized:
        return set()
    return set(normalized.split())


def token_overlap_similarity(text1: Optional[str], text2: Optional[str]) -> float:
    """Compute token overlap similarity (Jaccard / Dice coefficient) between two strings.

    Args:
        text1: First input text.
        text2: Second input text.

    Returns:
        Score between 0.0 and 1.0.
    """
    tokens1 = _get_tokens(text1)
    tokens2 = _get_tokens(text2)

    if not tokens1 and not tokens2:
        return 1.0 if (text1 is not None and text2 is not None) else 0.0
    if not tokens1 or not tokens2:
        return 0.0

    intersection = tokens1.intersection(tokens2)
    union = tokens1.union(tokens2)
    if not union:
        return 0.0

    # Jaccard index
    return float(len(intersection) / len(union))


def contains_similarity(text1: Optional[str], text2: Optional[str]) -> float:
    """Check substring containment similarity between two strings.

    If one normalized string contains the other, returns a score proportional
    to the length ratio of the shorter string to the longer string.

    Args:
        text1: First input text.
        text2: Second input text.

    Returns:
        Score between 0.0 and 1.0.
    """
    norm1 = normalize_for_comparison(text1)
    norm2 = normalize_for_comparison(text2)

    if not norm1 and not norm2:
        return 1.0 if (text1 is not None and text2 is not None) else 0.0
    if not norm1 or not norm2:
        return 0.0

    if norm1 == norm2:
        return 1.0

    short_str, long_str = (norm1, norm2) if len(norm1) <= len(norm2) else (norm2, norm1)
    if short_str in long_str:
        return float(len(short_str) / len(long_str))

    return 0.0


def combined_similarity(text1: Optional[str], text2: Optional[str]) -> float:
    """Compute an aggregated similarity metric combining token overlap, containment, and character sequence matching.

    Args:
        text1: First input text.
        text2: Second input text.

    Returns:
        Aggregated similarity score between 0.0 and 1.0.
    """
    norm1 = normalize_for_comparison(text1)
    norm2 = normalize_for_comparison(text2)

    if not norm1 and not norm2:
        return 1.0 if (text1 is not None and text2 is not None) else 0.0
    if not norm1 or not norm2:
        return 0.0

    if norm1 == norm2:
        return 1.0

    # 1. Token overlap (Jaccard)
    token_sim = token_overlap_similarity(norm1, norm2)

    # 2. Substring containment
    contain_sim = contains_similarity(norm1, norm2)

    # 3. SequenceMatcher (Levenshtein-like character edit distance ratio)
    seq_ratio = SequenceMatcher(None, norm1, norm2).ratio()

    # If full containment is present with substantial length, boost score
    if contain_sim >= 0.7:
        return round(max(contain_sim, seq_ratio, token_sim), 4)

    # Weighted blend: 40% sequence matcher, 40% token overlap, 20% containment
    combined = (0.40 * seq_ratio) + (0.40 * token_sim) + (0.20 * contain_sim)
    return round(min(1.0, max(0.0, combined)), 4)
