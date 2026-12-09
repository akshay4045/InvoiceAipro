"""InvoiceAI Pro Document Processing and OCR Engine.

A universal, general-purpose document processing pipeline for invoices
and purchase orders from any vendor.
"""

from app.services.ocr.document_classifier import (
    ClassificationResult,
    classify_document,
)
from app.services.ocr.field_extractor import (
    ExtractedField,
    ExtractedFields,
    FieldExtractor,
)
from app.services.ocr.file_handler import (
    FileValidationError,
    compute_file_hash,
    get_page_count,
    sanitize_filename,
    save_upload,
    validate_file,
)
from app.services.ocr.image_preprocessor import (
    HAS_OPENCV,
    deskew_image,
    detect_and_rotate_image,
    pdf_page_to_image,
    preprocess_image,
    to_numpy_image,
)
from app.services.ocr.layout_analyzer import (
    BoundingBox,
    DocumentRegion,
    LayoutAnalyzer,
    LayoutInfo,
    TableColumn,
    TableStructure,
)
from app.services.ocr.line_item_extractor import (
    ExtractedLineItem,
    LineItemExtractor,
)
from app.services.ocr.ocr_engine import (
    OCREngine,
    OCRWordResult,
    PageOCRResult,
    get_ocr_engine,
)
from app.services.ocr.pdf_extractor import (
    PDFExtractionError,
    extract_text_from_pdf,
)
from app.services.ocr.pipeline import (
    DocumentProcessor,
    ProcessingResult,
    get_document_processor,
)
from app.services.ocr.text_normalizer import (
    clean_field_value,
    extract_percentage,
    normalize_currency,
    normalize_date,
    normalize_number,
    normalize_text,
)

__all__ = [
    # File Handler
    "FileValidationError",
    "validate_file",
    "compute_file_hash",
    "save_upload",
    "get_page_count",
    "sanitize_filename",
    # PDF Extractor
    "PDFExtractionError",
    "extract_text_from_pdf",
    # Image Preprocessor
    "HAS_OPENCV",
    "preprocess_image",
    "pdf_page_to_image",
    "deskew_image",
    "detect_and_rotate_image",
    "to_numpy_image",
    # OCR Engine
    "OCREngine",
    "OCRWordResult",
    "PageOCRResult",
    "get_ocr_engine",
    # Text Normalizer
    "normalize_text",
    "normalize_number",
    "normalize_date",
    "normalize_currency",
    "clean_field_value",
    "extract_percentage",
    # Layout Analyzer
    "BoundingBox",
    "DocumentRegion",
    "TableColumn",
    "TableStructure",
    "LayoutInfo",
    "LayoutAnalyzer",
    # Field Extractor
    "ExtractedField",
    "ExtractedFields",
    "FieldExtractor",
    # Line Item Extractor
    "ExtractedLineItem",
    "LineItemExtractor",
    # Document Classifier
    "ClassificationResult",
    "classify_document",
    # Pipeline
    "DocumentProcessor",
    "ProcessingResult",
    "get_document_processor",
]
