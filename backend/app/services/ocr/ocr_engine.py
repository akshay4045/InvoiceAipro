"""OCR engine wrapper around PaddleOCR for InvoiceAI Pro.

Provides a unified interface for text detection and recognition on images and PDF documents.
Implements lazy model initialization, thread-safe singleton access, and graceful fallback
when PaddleOCR is unavailable.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import logging
from pathlib import Path
import threading
from typing import Any, Dict, List, Optional, Tuple, Union

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    np = None  # type: ignore
    HAS_NUMPY = False

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    Image = None  # type: ignore
    HAS_PIL = False

from app.services.ocr.image_preprocessor import (
    HAS_OPENCV,
    pdf_page_to_image,
    preprocess_image,
    to_numpy_image,
)

logger = logging.getLogger(__name__)


@dataclass
class OCRWordResult:
    """Represents a recognized text segment with its spatial bounding polygon and confidence score."""
    text: str
    confidence: float
    bbox: List[List[float]]  # 4 corner points: [[x1,y1], [x2,y2], [x3,y3], [x4,y4]]
    rect: Tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)  # (x_min, y_min, x_max, y_max)

    def __post_init__(self) -> None:
        if not self.rect or self.rect == (0.0, 0.0, 0.0, 0.0):
            if self.bbox and len(self.bbox) >= 4:
                xs = [pt[0] for pt in self.bbox]
                ys = [pt[1] for pt in self.bbox]
                self.rect = (float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys)))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "text": self.text,
            "confidence": round(float(self.confidence), 4),
            "bbox": self.bbox,
            "rect": list(self.rect),
        }


@dataclass
class PageOCRResult:
    """Aggregated OCR output for a single document page."""
    page_num: int
    results: List[OCRWordResult] = field(default_factory=list)
    full_text: str = ""
    avg_confidence: float = 0.0
    width: int = 0
    height: int = 0
    engine: str = "paddleocr"
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "page_num": self.page_num,
            "results": [r.to_dict() for r in self.results],
            "full_text": self.full_text,
            "avg_confidence": round(float(self.avg_confidence), 4),
            "width": self.width,
            "height": self.height,
            "engine": self.engine,
            "error": self.error,
        }


class OCREngine:
    """High-performance OCR service wrapper for PaddleOCR."""

    def __init__(
        self,
        lang: str = "en",
        use_angle_cls: bool = True,
        show_log: bool = False,
    ) -> None:
        self.lang = lang
        self.use_angle_cls = use_angle_cls
        self.show_log = show_log
        self._paddle_ocr = None
        self._init_lock = threading.Lock()
        self._is_available: Optional[bool] = None

    @property
    def is_available(self) -> bool:
        """Check if PaddleOCR library is installed and loadable in the environment."""
        if self._is_available is None:
            try:
                import paddleocr  # noqa: F401
                self._is_available = True
            except ImportError:
                self._is_available = False
        return self._is_available

    def _get_ocr_instance(self) -> Any:
        """Lazy thread-safe initialization of the underlying PaddleOCR model."""
        if self._paddle_ocr is None:
            with self._init_lock:
                if self._paddle_ocr is None:
                    if not self.is_available:
                        raise RuntimeError(
                            "PaddleOCR is not installed in the Python environment. "
                            "Please install paddlepaddle and paddleocr."
                        )
                    from paddleocr import PaddleOCR  # type: ignore

                    logger.info("Initializing PaddleOCR (lang=%s, angle_cls=%s)...", self.lang, self.use_angle_cls)
                    self._paddle_ocr = PaddleOCR(
                        use_angle_cls=self.use_angle_cls,
                        lang=self.lang,
                        show_log=self.show_log,
                    )
        return self._paddle_ocr

    def ocr_image(
        self,
        image_input: Union[str, Path, np.ndarray, Image.Image],
        apply_preprocessing: bool = True,
    ) -> List[OCRWordResult]:
        """Perform text detection and recognition on an image.

        Args:
            image_input: File path, numpy array, or PIL Image.
            apply_preprocessing: If True, applies noise filtering and contrast enhancement before OCR.

        Returns:
            List of structured OCRWordResult objects ordered by reading position.
        """
        # Preprocess image
        if apply_preprocessing:
            processed_np = preprocess_image(image_input, apply_deskew=True, binarize=False)
        else:
            processed_np = to_numpy_image(image_input)

        if not self.is_available:
            logger.warning("PaddleOCR is unavailable; skipping image text detection.")
            return []

        try:
            ocr_client = self._get_ocr_instance()
            raw_results = ocr_client.ocr(processed_np, cls=self.use_angle_cls)
        except Exception as exc:
            logger.error("OCR execution error: %s", exc)
            return []

        word_results: List[OCRWordResult] = []
        if not raw_results or not raw_results[0]:
            return word_results

        # PaddleOCR returns: [ [ [bbox_pts], (text, confidence) ], ... ]
        for line in raw_results[0]:
            if not line or len(line) < 2:
                continue
            bbox_coords = line[0]  # [[x1, y1], [x2, y2], [x3, y3], [x4, y4]]
            text_conf = line[1]    # (text, confidence)

            if isinstance(text_conf, (list, tuple)) and len(text_conf) >= 2:
                text = str(text_conf[0]).strip()
                confidence = float(text_conf[1])
            else:
                text = str(text_conf).strip()
                confidence = 1.0

            if text:
                word_results.append(OCRWordResult(
                    text=text,
                    confidence=confidence,
                    bbox=bbox_coords,
                ))

        # Sort reading order: Top-to-bottom, Left-to-right
        word_results.sort(key=lambda r: (round(r.rect[1] / 15.0), r.rect[0]))

        return word_results

    def ocr_pdf(
        self,
        pdf_path: Union[str, Path],
        dpi: int = 300,
        max_pages: Optional[int] = None,
    ) -> List[PageOCRResult]:
        """Perform full optical character recognition on every page of a PDF document.

        Args:
            pdf_path: Path to the target PDF file.
            dpi: Resolution for page rendering.
            max_pages: Optional limit on the number of pages to process.

        Returns:
            List of PageOCRResult objects for each page processed.
        """
        path = Path(pdf_path)
        if not path.is_file():
            raise FileNotFoundError(f"PDF file does not exist: {path}")

        try:
            import fitz
            doc = fitz.open(str(path))
            total_pages = len(doc)
            doc.close()
        except Exception as e:
            logger.error("Failed to read PDF page count: %s", e)
            total_pages = 1

        pages_to_process = min(total_pages, max_pages) if max_pages else total_pages
        page_results: List[PageOCRResult] = []

        for p_idx in range(pages_to_process):
            page_num = p_idx + 1
            try:
                page_img = pdf_page_to_image(path, page_num=page_num, dpi=dpi)
                w, h = page_img.size

                word_results = self.ocr_image(page_img, apply_preprocessing=True)

                # Assemble full page text
                lines = [w.text for w in word_results]
                page_text = "\n".join(lines)

                avg_conf = (
                    sum(w.confidence for w in word_results) / len(word_results)
                    if word_results else 0.0
                )

                page_results.append(PageOCRResult(
                    page_num=page_num,
                    results=word_results,
                    full_text=page_text,
                    avg_confidence=avg_conf,
                    width=w,
                    height=h,
                    engine="paddleocr",
                ))

            except Exception as page_exc:
                logger.error("Failed OCR on page %d of %s: %s", page_num, path.name, page_exc)
                page_results.append(PageOCRResult(
                    page_num=page_num,
                    results=[],
                    full_text="",
                    avg_confidence=0.0,
                    width=0,
                    height=0,
                    engine="paddleocr",
                    error=str(page_exc),
                ))

        return page_results


# Thread-safe global singleton
_GLOBAL_OCR_ENGINE: Optional[OCREngine] = None
_GLOBAL_ENGINE_LOCK = threading.Lock()


def get_ocr_engine(lang: str = "en", use_angle_cls: bool = True) -> OCREngine:
    """Retrieve or initialize the global singleton OCREngine instance."""
    global _GLOBAL_OCR_ENGINE
    if _GLOBAL_OCR_ENGINE is None:
        with _GLOBAL_ENGINE_LOCK:
            if _GLOBAL_OCR_ENGINE is None:
                _GLOBAL_OCR_ENGINE = OCREngine(
                    lang=lang,
                    use_angle_cls=use_angle_cls,
                    show_log=False,
                )
    return _GLOBAL_OCR_ENGINE
