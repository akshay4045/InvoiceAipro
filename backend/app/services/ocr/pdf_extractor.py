"""PDF text extraction service for InvoiceAI Pro using PyMuPDF (fitz).

Extracts text, structural text blocks, image presence, and page metadata.
Automatically classifies whether a document is natively text-based or scanned.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class PDFExtractionError(Exception):
    """Raised when PDF extraction encounters an unrecoverable failure."""
    pass


def extract_text_from_pdf(file_path: str | Path) -> Dict[str, Any]:
    """Extract page-by-page text, layout blocks, and metadata from a PDF file.

    Evaluates whether the PDF contains embedded digital text or consists of scanned
    images requiring full optical character recognition (OCR).

    Args:
        file_path: Path to the target PDF file on disk.

    Returns:
        Dict containing:
        {
            "pages": [
                {
                    "page_num": int,
                    "text": str,
                    "has_images": bool,
                    "word_count": int,
                    "char_count": int,
                    "width": float,
                    "height": float,
                    "blocks": list[dict]
                }
            ],
            "full_text": str,
            "total_pages": int,
            "is_text_based": bool,
            "is_scanned": bool,
            "encrypted": bool,
            "error": Optional[str]
        }

    Raises:
        PDFExtractionError: If the file does not exist or PyMuPDF cannot open it.
    """
    path = Path(file_path)
    if not path.is_file():
        raise PDFExtractionError(f"File not found: {path}")

    try:
        import fitz  # PyMuPDF
    except ImportError:
        logger.warning("PyMuPDF (fitz) is not installed. PDF extraction running in degraded mode.")
        return _fallback_pdf_text_extraction(path)

    pages_data: List[Dict[str, Any]] = []
    full_text_parts: List[str] = []
    total_words = 0
    pages_with_adequate_text = 0

    try:
        doc = fitz.open(str(path))
    except Exception as exc:
        raise PDFExtractionError(f"Failed to open PDF '{path.name}': {exc}") from exc

    try:
        # Check encryption
        if doc.is_encrypted:
            # Try authenticating with empty string password (common for readable encrypted PDFs)
            authenticated = doc.authenticate("")
            if not authenticated:
                doc.close()
                return {
                    "pages": [],
                    "full_text": "",
                    "total_pages": 0,
                    "is_text_based": False,
                    "is_scanned": False,
                    "encrypted": True,
                    "error": "PDF is password protected and cannot be extracted.",
                }

        total_pages = len(doc)
        if total_pages == 0:
            doc.close()
            return {
                "pages": [],
                "full_text": "",
                "total_pages": 0,
                "is_text_based": False,
                "is_scanned": False,
                "encrypted": False,
                "error": "PDF document contains 0 pages.",
            }

        for page_idx in range(total_pages):
            page_num = page_idx + 1
            try:
                page = doc.load_page(page_idx)
                rect = page.rect
                page_width = float(rect.width)
                page_height = float(rect.height)

                # Extract text
                page_text = page.get_text("text") or ""
                cleaned_text = page_text.strip()

                # Extract text blocks with bounding boxes: (x0, y0, x1, y1, text, block_no, block_type)
                # block_type 0 = text, 1 = image
                raw_blocks = page.get_text("blocks") or []
                formatted_blocks = []
                for b in raw_blocks:
                    if len(b) >= 5:
                        formatted_blocks.append({
                            "bbox": [float(b[0]), float(b[1]), float(b[2]), float(b[3])],
                            "text": str(b[4]).strip(),
                            "type": int(b[6]) if len(b) >= 7 else (0 if isinstance(b[4], str) else 1),
                        })

                # Check if page has raster images
                image_list = page.get_images(full=True)
                has_images = len(image_list) > 0

                words = cleaned_text.split()
                word_count = len(words)
                char_count = len(cleaned_text)
                total_words += word_count

                # A page is considered text-bearing if it has > 15 words
                if word_count >= 15:
                    pages_with_adequate_text += 1

                pages_data.append({
                    "page_num": page_num,
                    "text": cleaned_text,
                    "has_images": has_images,
                    "word_count": word_count,
                    "char_count": char_count,
                    "width": page_width,
                    "height": page_height,
                    "blocks": formatted_blocks,
                })

                if cleaned_text:
                    full_text_parts.append(cleaned_text)

            except Exception as page_exc:
                logger.error("Error extracting text from page %d of %s: %s", page_num, path.name, page_exc)
                pages_data.append({
                    "page_num": page_num,
                    "text": "",
                    "has_images": False,
                    "word_count": 0,
                    "char_count": 0,
                    "width": 0.0,
                    "height": 0.0,
                    "blocks": [],
                    "error": str(page_exc),
                })

        doc.close()

    except Exception as exc:
        raise PDFExtractionError(f"Unexpected error processing PDF '{path.name}': {exc}") from exc

    full_text = "\n\n--- PAGE BREAK ---\n\n".join(full_text_parts)

    # Classification logic:
    # If the majority of pages have at least 15 words or average word count per page >= 20,
    # the document is considered text-based. Otherwise, it is treated as scanned/raster.
    avg_words_per_page = total_words / max(total_pages, 1)
    is_text_based = (pages_with_adequate_text / max(total_pages, 1) >= 0.5) and (avg_words_per_page >= 15)
    is_scanned = not is_text_based

    return {
        "pages": pages_data,
        "full_text": full_text,
        "total_pages": total_pages,
        "is_text_based": is_text_based,
        "is_scanned": is_scanned,
        "encrypted": False,
        "error": None,
    }


def _fallback_pdf_text_extraction(path: Path) -> Dict[str, Any]:
    """Fallback text extraction when PyMuPDF is unavailable."""
    # Attempt simple binary stream regex text extraction for uncompressed streams
    try:
        with open(path, "rb") as f:
            content = f.read()

        import re
        text_matches = re.findall(rb"\(([\x20-\x7E\s]+)\)\s*Tj", content)
        extracted = " ".join([m.decode("ascii", errors="ignore") for m in text_matches])

        word_count = len(extracted.split())
        return {
            "pages": [{
                "page_num": 1,
                "text": extracted,
                "has_images": True,
                "word_count": word_count,
                "char_count": len(extracted),
                "width": 612.0,
                "height": 792.0,
                "blocks": [],
            }],
            "full_text": extracted,
            "total_pages": 1,
            "is_text_based": word_count > 20,
            "is_scanned": word_count <= 20,
            "encrypted": False,
            "error": "PyMuPDF not installed. Used fallback extraction.",
        }
    except Exception as e:
        return {
            "pages": [],
            "full_text": "",
            "total_pages": 0,
            "is_text_based": False,
            "is_scanned": True,
            "encrypted": False,
            "error": f"Fallback extraction failed: {e}",
        }
