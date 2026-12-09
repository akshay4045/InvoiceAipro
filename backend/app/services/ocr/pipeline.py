"""End-to-end document processing pipeline for InvoiceAI Pro.

Orchestrates:
1. File validation & hashing
2. PDF text extraction & scanned document detection
3. Optical character recognition (OCR) via PaddleOCR when needed
4. Text normalization & unicode hygiene
5. Layout and structural region analysis
6. Document classification (Invoice vs Purchase Order)
7. Multi-pattern field extraction
8. Tabular line item extraction with cross-validation
9. Comprehensive result generation with confidence scoring and audit logs
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import logging
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Union

from app.services.ocr.document_classifier import classify_document
from app.services.ocr.field_extractor import ExtractedFields, FieldExtractor
from app.services.ocr.file_handler import compute_file_hash, get_page_count
from app.services.ocr.image_preprocessor import preprocess_image
from app.services.ocr.layout_analyzer import LayoutAnalyzer, LayoutInfo
from app.services.ocr.line_item_extractor import ExtractedLineItem, LineItemExtractor
from app.services.ocr.ocr_engine import OCRWordResult, PageOCRResult, get_ocr_engine
from app.services.ocr.pdf_extractor import extract_text_from_pdf
from app.services.ocr.text_normalizer import normalize_text

logger = logging.getLogger(__name__)


@dataclass
class ProcessingResult:
    """Consolidated document extraction output."""
    file_path: str
    file_hash: str
    doc_type: str
    raw_text: str
    extracted_fields: Dict[str, Any]
    line_items: List[Dict[str, Any]]
    ocr_results: List[Dict[str, Any]]
    layout_info: Optional[Dict[str, Any]]
    overall_confidence: float
    processing_time: float
    page_count: int
    is_scanned: bool
    is_text_based: bool
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Convert entire result into a JSON-serializable dictionary."""
        return {
            "file_path": self.file_path,
            "file_hash": self.file_hash,
            "doc_type": self.doc_type,
            "raw_text": self.raw_text,
            "extracted_fields": self.extracted_fields,
            "line_items": self.line_items,
            "ocr_results": self.ocr_results,
            "layout_info": self.layout_info,
            "overall_confidence": round(float(self.overall_confidence), 4),
            "processing_time": round(float(self.processing_time), 4),
            "page_count": self.page_count,
            "is_scanned": self.is_scanned,
            "is_text_based": self.is_text_based,
            "warnings": self.warnings,
            "errors": self.errors,
        }


class DocumentProcessor:
    """Main orchestration engine for invoice and purchase order processing."""

    def __init__(
        self,
        ocr_engine=None,
        layout_analyzer: Optional[LayoutAnalyzer] = None,
        field_extractor: Optional[FieldExtractor] = None,
        line_item_extractor: Optional[LineItemExtractor] = None,
    ) -> None:
        self.ocr_engine = ocr_engine or get_ocr_engine()
        self.layout_analyzer = layout_analyzer or LayoutAnalyzer()
        self.field_extractor = field_extractor or FieldExtractor()
        self.line_item_extractor = line_item_extractor or LineItemExtractor()

    def process_document(
        self,
        file_path: Union[str, Path],
        company_id: str = "default",
        doc_type_hint: Optional[str] = None,
        force_ocr: bool = False,
    ) -> ProcessingResult:
        """Execute the end-to-end extraction pipeline on a file.

        Args:
            file_path: Absolute or relative path to the PDF or image document.
            company_id: Tenant or company identifier for storage isolation and context.
            doc_type_hint: Optional hint ('invoice' or 'purchase_order').
            force_ocr: If True, executes OCR even if the PDF contains digital text.

        Returns:
            ProcessingResult containing all extracted metadata, line items, and audit statistics.
        """
        start_time = time.perf_counter()
        warnings: List[str] = []
        errors: List[str] = []
        spatial_lines: List[str] = []

        path = Path(file_path).resolve()
        if not path.is_file():
            err_msg = f"Document file not found: {path}"
            logger.error(err_msg)
            return ProcessingResult(
                file_path=str(path),
                file_hash="",
                doc_type=doc_type_hint or "unknown",
                raw_text="",
                extracted_fields={},
                line_items=[],
                ocr_results=[],
                layout_info=None,
                overall_confidence=0.0,
                processing_time=round(time.perf_counter() - start_time, 4),
                page_count=0,
                is_scanned=False,
                is_text_based=False,
                errors=[err_msg],
            )

        # 1. File verification and cryptographic hash
        try:
            file_hash = compute_file_hash(path)
            page_count = get_page_count(path)
        except Exception as exc:
            warnings.append(f"Failed to calculate file hash: {exc}")
            file_hash = ""
            page_count = 1

        ext = path.suffix.lower().lstrip(".")
        is_pdf = ext == "pdf"
        is_image = ext in ("png", "jpg", "jpeg", "tiff", "tif", "bmp", "webp")
        is_text_file = ext in ("txt", "csv", "text", "json", "log")

        # Inspect magic bytes to identify true file type even with temporary or missing extensions
        header_bytes = b""
        try:
            with open(path, "rb") as f_head:
                header_bytes = f_head.read(32)
        except Exception:
            pass

        if header_bytes.startswith(b"%PDF"):
            is_pdf = True
            is_image = False
            is_text_file = False
        elif (
            header_bytes.startswith(b"\x89PNG\r\n\x1a\n")
            or header_bytes.startswith(b"\xff\xd8\xff")
            or header_bytes.startswith(b"II*\x00")
            or header_bytes.startswith(b"MM\x00*")
            or header_bytes.startswith(b"BM")
            or (header_bytes.startswith(b"RIFF") and b"WEBP" in header_bytes)
        ):
            is_image = True
            is_pdf = False
            is_text_file = False

        # 2. Extract text (PyMuPDF for PDF, plain read for text files, OCR for images)
        raw_text = ""
        is_text_based = False
        is_scanned = False
        page_ocr_records: List[Dict[str, Any]] = []
        spatial_ocr_items: List[Any] = []

        if is_text_file:
            # Plain text files: read directly, no OCR needed
            try:
                raw_text = path.read_text(encoding="utf-8", errors="replace")
                is_text_based = True
                is_scanned = False
                page_ocr_records.append({
                    "page_num": 1,
                    "full_text": raw_text,
                    "avg_confidence": 1.0,
                    "engine": "direct_text_read",
                    "results": [],
                })
            except Exception as text_exc:
                warnings.append(f"Failed to read text file: {text_exc}")
                is_text_based = False

        elif is_pdf:
            try:
                pdf_res = extract_text_from_pdf(path)
                raw_text = pdf_res.get("full_text", "")
                is_text_based = pdf_res.get("is_text_based", False)
                is_scanned = pdf_res.get("is_scanned", True)

                if pdf_res.get("encrypted"):
                    errors.append("PDF document is encrypted or password-protected.")

                # If text is adequate and not forcing OCR, format pages from PyMuPDF
                if is_text_based and not force_ocr:
                    for p in pdf_res.get("pages", []):
                        page_ocr_records.append({
                            "page_num": p["page_num"],
                            "full_text": p["text"],
                            "avg_confidence": 0.95,
                            "engine": "pymupdf_direct",
                            "results": p.get("blocks", []),
                        })
                        for b in p.get("blocks", []):
                            spatial_ocr_items.append(b)

                    # Also extract word-clustered lines to preserve horizontal table rows
                    try:
                        import fitz
                        doc_fitz = fitz.open(str(path))
                        for page in doc_fitz:
                            words = page.get_text("words")
                            if words:
                                line_clusters: Dict[float, List[Any]] = {}
                                for w in words:
                                    cy = (w[1] + w[3]) / 2.0
                                    matched = False
                                    for target_y in list(line_clusters.keys()):
                                        if abs(cy - target_y) <= 4.0:
                                            line_clusters[target_y].append(w)
                                            matched = True
                                            break
                                    if not matched:
                                        line_clusters[cy] = [w]
                                for y in sorted(line_clusters.keys()):
                                    cluster = sorted(line_clusters[y], key=lambda x: x[0])
                                    spatial_lines.append(" ".join(w[4] for w in cluster))
                        doc_fitz.close()
                    except Exception as fitz_exc:
                        logger.debug("Spatial line cluster extraction note: %s", fitz_exc)

            except Exception as pdf_exc:
                warnings.append(f"Direct PDF text extraction encountered issue: {pdf_exc}")
                is_scanned = True

        elif is_image:
            is_scanned = True
        else:
            # Unknown file type: try reading as text
            try:
                raw_text = path.read_text(encoding="utf-8", errors="replace")
                is_text_based = bool(raw_text.strip())
                page_ocr_records.append({
                    "page_num": 1,
                    "full_text": raw_text,
                    "avg_confidence": 0.90,
                    "engine": "fallback_text_read",
                    "results": [],
                })
            except Exception:
                warnings.append(f"Unsupported file type: .{ext}")

        # 3. OCR execution if scanned image, low text quality, or forced
        needs_ocr = (is_scanned or force_ocr or (len(raw_text.split()) < 15)) and (is_pdf or is_image)
        if needs_ocr:
            logger.info("Executing OCR for document: %s (is_pdf=%s)", path.name, is_pdf)
            try:
                if is_pdf:
                    ocr_pages: List[PageOCRResult] = self.ocr_engine.ocr_pdf(path)
                    ocr_text_parts = []
                    page_ocr_records = []
                    spatial_ocr_items = []

                    for page_res in ocr_pages:
                        page_ocr_records.append(page_res.to_dict())
                        if page_res.full_text:
                            ocr_text_parts.append(page_res.full_text)
                        for word in page_res.results:
                            spatial_ocr_items.append(word)

                    if ocr_text_parts:
                        raw_text = "\n\n--- PAGE BREAK ---\n\n".join(ocr_text_parts)
                else:
                    # Single image file
                    word_results: List[OCRWordResult] = self.ocr_engine.ocr_image(path)
                    spatial_ocr_items = word_results
                    lines = [w.text for w in word_results]
                    raw_text = "\n".join(lines)
                    avg_conf = (
                        sum(w.confidence for w in word_results) / len(word_results)
                        if word_results else 0.0
                    )
                    page_ocr_records.append({
                        "page_num": 1,
                        "full_text": raw_text,
                        "avg_confidence": avg_conf,
                        "engine": "paddleocr",
                        "results": [w.to_dict() for w in word_results],
                    })

            except Exception as ocr_exc:
                logger.error("OCR execution failed for %s: %s", path.name, ocr_exc)
                warnings.append(f"OCR execution failed: {ocr_exc}")

        # 4. Text Normalization
        normalized_document_text = normalize_text(raw_text)

        # 5. Document Type Classification
        classification = classify_document(normalized_document_text, doc_type_hint=doc_type_hint)
        detected_doc_type = classification.doc_type

        # 6. Layout Analysis
        layout_info: Optional[LayoutInfo] = None
        try:
            layout_info = self.layout_analyzer.analyze_layout(
                ocr_results=spatial_ocr_items,
                page_text=normalized_document_text,
            )
        except Exception as layout_exc:
            warnings.append(f"Layout analysis failed: {layout_exc}")

        # 7. Field Extraction
        extracted_fields_obj: ExtractedFields = ExtractedFields()
        try:
            extracted_fields_obj = self.field_extractor.extract_fields(
                full_text=normalized_document_text,
                ocr_results=spatial_ocr_items,
                layout_info=layout_info,
            )
        except Exception as fe_exc:
            err_msg = f"Field extraction error: {fe_exc}"
            logger.error(err_msg)
            errors.append(err_msg)

        # 8. Line Item Extraction
        extracted_line_items: List[ExtractedLineItem] = []
        try:
            if spatial_lines:
                spatial_full_text = "\n".join(spatial_lines)
                extracted_line_items = self.line_item_extractor.extract_line_items(
                    full_text=spatial_full_text,
                    ocr_results=spatial_ocr_items,
                    layout_info=layout_info,
                )

            if not extracted_line_items:
                extracted_line_items = self.line_item_extractor.extract_line_items(
                    full_text=normalized_document_text,
                    ocr_results=spatial_ocr_items,
                    layout_info=layout_info,
                )
        except Exception as li_exc:
            warnings.append(f"Line item extraction error: {li_exc}")

        # 9. Compute Overall Processing Confidence
        overall_confidence = self._compute_overall_confidence(
            extracted_fields_obj,
            extracted_line_items,
            page_ocr_records,
            classification.confidence,
        )

        elapsed_time = time.perf_counter() - start_time

        return ProcessingResult(
            file_path=str(path),
            file_hash=file_hash,
            doc_type=detected_doc_type,
            raw_text=normalized_document_text,
            extracted_fields=extracted_fields_obj.to_dict(),
            line_items=[item.to_dict() for item in extracted_line_items],
            ocr_results=page_ocr_records,
            layout_info=layout_info.to_dict() if layout_info else None,
            overall_confidence=overall_confidence,
            processing_time=round(elapsed_time, 4),
            page_count=page_count,
            is_scanned=is_scanned,
            is_text_based=is_text_based,
            warnings=warnings,
            errors=errors,
        )

    def _compute_overall_confidence(
        self,
        fields: ExtractedFields,
        line_items: List[ExtractedLineItem],
        ocr_records: List[Dict[str, Any]],
        classifier_confidence: float,
    ) -> float:
        """Calculate weighted score indicating overall data extraction reliability."""
        weights = {
            "key_fields": 0.45,
            "line_items": 0.25,
            "ocr_quality": 0.20,
            "classification": 0.10,
        }

        # Key fields score: invoice_number, invoice_date, total_amount are mandatory core
        core_fields = ["invoice_number", "invoice_date", "total_amount"]
        core_scores = [
            fields.get_field(fn).confidence
            for fn in core_fields
            if fields.get_field(fn) and fields.get_field(fn).value is not None
        ]
        key_fields_score = sum(core_scores) / len(core_fields) if core_scores else 0.20

        # Line items score
        if line_items:
            line_items_score = sum(item.confidence_score for item in line_items) / len(line_items)
        else:
            line_items_score = 0.50  # Neutral if no line items detected

        # OCR score
        if ocr_records:
            ocr_score = sum(r.get("avg_confidence", 0.8) for r in ocr_records) / len(ocr_records)
        else:
            ocr_score = 0.85

        composite = (
            weights["key_fields"] * key_fields_score +
            weights["line_items"] * line_items_score +
            weights["ocr_quality"] * ocr_score +
            weights["classification"] * classifier_confidence
        )

        return round(float(max(0.1, min(0.99, composite))), 4)


# Global singleton instance
_GLOBAL_DOCUMENT_PROCESSOR: Optional[DocumentProcessor] = None


def get_document_processor() -> DocumentProcessor:
    """Retrieve or initialize global DocumentProcessor instance."""
    global _GLOBAL_DOCUMENT_PROCESSOR
    if _GLOBAL_DOCUMENT_PROCESSOR is None:
        _GLOBAL_DOCUMENT_PROCESSOR = DocumentProcessor()
    return _GLOBAL_DOCUMENT_PROCESSOR
