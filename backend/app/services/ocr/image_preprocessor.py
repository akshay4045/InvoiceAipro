"""Image preprocessing service for InvoiceAI Pro.

Utilizes OpenCV and Pillow to prepare scanned documents, photos, and PDF page renders
for optimal optical character recognition (OCR) accuracy.

Capabilities:
- PDF page rasterization at customizable DPI (default 300)
- Grayscale conversion
- Bilateral filtering / Gaussian denoising
- Skew angle detection and correction (deskewing)
- Adaptive and Otsu binarization
- Rotation correction (0, 90, 180, 270 degrees)
- Dual input support (file paths, numpy arrays, Pillow Images)
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Tuple, Union

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    np = None  # type: ignore
    HAS_NUMPY = False

try:
    from PIL import Image, ImageEnhance, ImageOps
    HAS_PIL = True
except ImportError:
    Image = None  # type: ignore
    ImageEnhance = None  # type: ignore
    ImageOps = None  # type: ignore
    HAS_PIL = False

logger = logging.getLogger(__name__)

# Try importing OpenCV safely
try:
    import cv2  # type: ignore
    HAS_OPENCV = True
except ImportError:
    cv2 = None  # type: ignore
    HAS_OPENCV = False
    logger.warning("OpenCV (cv2) is not installed. Image preprocessor running with Pillow fallback.")


def pdf_page_to_image(pdf_path: str | Path, page_num: int = 1, dpi: int = 300) -> Image.Image:
    """Render a specified page of a PDF document into a high-resolution PIL Image.

    Args:
        pdf_path: File system path to the PDF.
        page_num: 1-indexed page number to render.
        dpi: Target resolution in dots per inch (default 300 for OCR).

    Returns:
        Pillow Image in RGB format.

    Raises:
        FileNotFoundError: If PDF file does not exist.
        ValueError: If requested page number is out of bounds.
        RuntimeError: If PyMuPDF is not installed or rendering fails.
    """
    path = Path(pdf_path)
    if not path.is_file():
        raise FileNotFoundError(f"PDF file does not exist: {path}")

    try:
        import fitz  # PyMuPDF
    except ImportError as e:
        raise RuntimeError("PyMuPDF (fitz) is required to render PDF pages to images.") from e

    with fitz.open(str(path)) as doc:
        total_pages = len(doc)
        if page_num < 1 or page_num > total_pages:
            raise ValueError(f"Page number {page_num} out of bounds (1-{total_pages}) in {path.name}")

        page = doc.load_page(page_num - 1)
        # 72 points per inch standard PDF coordinate system
        zoom = dpi / 72.0
        matrix = fitz.Matrix(zoom, zoom)
        pixmap = page.get_pixmap(matrix=matrix, alpha=False)

        img = Image.frombytes("RGB", [pixmap.width, pixmap.height], pixmap.samples)
        return img


def to_numpy_image(image_input: Union[str, Path, np.ndarray, Image.Image]) -> np.ndarray:
    """Convert any supported image input format into an RGB or grayscale numpy array.

    Args:
        image_input: Path, numpy array, or PIL Image.

    Returns:
        Numpy array (uint8).
    """
    if isinstance(image_input, (str, Path)):
        path = Path(image_input)
        if not path.is_file():
            raise FileNotFoundError(f"Image file does not exist: {path}")
        if not HAS_OPENCV and not HAS_PIL:
            raise RuntimeError("Pillow or OpenCV is required to process image files.")
        if HAS_OPENCV:
            img = cv2.imread(str(path))
            if img is None:
                if HAS_PIL and Image is not None:
                    pil_img = Image.open(path).convert("RGB")
                    return np.array(pil_img) if HAS_NUMPY else pil_img
                raise ValueError(f"Could not read image file: {path}")
            return cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        else:
            if Image is None:
                raise RuntimeError("Pillow is not installed.")
            pil_img = Image.open(path).convert("RGB")
            return np.array(pil_img) if HAS_NUMPY else pil_img

    elif HAS_PIL and Image is not None and isinstance(image_input, Image.Image):
        return np.array(image_input.convert("RGB")) if HAS_NUMPY else image_input

    elif HAS_NUMPY and np is not None and isinstance(image_input, np.ndarray):
        return image_input

    else:
        raise TypeError(f"Unsupported image input type: {type(image_input)}")


def deskew_image(gray_image: np.ndarray) -> Tuple[np.ndarray, float]:
    """Detect and correct document skew angle in a grayscale image.

    Uses the minimum bounding rectangle of detected text contours.

    Args:
        gray_image: Grayscale numpy array (2D uint8).

    Returns:
        Tuple of (deskewed_grayscale_image, detected_angle_in_degrees).
    """
    if not HAS_OPENCV:
        return gray_image, 0.0

    # Invert image: text becomes white, background black
    thresh = cv2.bitwise_not(gray_image)
    thresh = cv2.threshold(thresh, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)[1]

    # Find non-zero pixel coordinates
    coords = np.column_stack(np.where(thresh > 0))
    if len(coords) < 100:
        return gray_image, 0.0

    # Find minimum area bounding box
    angle = cv2.minAreaRect(coords)[-1]

    # Handle minAreaRect angle conventions
    if angle < -45:
        angle = -(90 + angle)
    elif angle > 45:
        angle = 90 - angle
    else:
        angle = -angle

    # Ignore trivial skew (< 0.4 degrees) or extreme false angles (> 30 degrees)
    if abs(angle) < 0.4 or abs(angle) > 30.0:
        return gray_image, 0.0

    (h, w) = gray_image.shape[:2]
    center = (w // 2, h // 2)
    m = cv2.getRotationMatrix2D(center, angle, 1.0)
    rotated = cv2.warpAffine(
        gray_image,
        m,
        (w, h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )

    return rotated, angle


def detect_and_rotate_image(image_input: Union[np.ndarray, Image.Image]) -> Union[np.ndarray, Image.Image]:
    """Detect orientation and rotate image upright if metadata or aspect ratio indicates rotation."""
    if isinstance(image_input, Image.Image):
        # Auto-rotate based on EXIF orientation tag if present
        return ImageOps.exif_transpose(image_input)
    return image_input


def preprocess_image(
    image_input: Union[str, Path, np.ndarray, Image.Image],
    apply_deskew: bool = True,
    binarize: bool = False,
    return_pillow: bool = False,
) -> Union[np.ndarray, Image.Image]:
    """Execute complete image preprocessing pipeline for OCR optimization.

    Steps:
    1. Input normalization to numpy array.
    2. Convert to grayscale.
    3. Noise reduction (bilateral filter / Gaussian blur).
    4. Deskewing to align text lines horizontally.
    5. Adaptive thresholding / contrast adjustment.

    Args:
        image_input: File path, numpy array, or PIL Image.
        apply_deskew: Whether to detect and correct skew angle.
        binarize: If True, produces clean binary (black/white) output.
                  If False, produces enhanced grayscale suitable for deep learning OCR.
        return_pillow: If True, returns PIL.Image.Image instead of numpy array.

    Returns:
        Preprocessed image as np.ndarray or PIL.Image.Image.
    """
    # 1. Convert input
    img_np = to_numpy_image(image_input)

    if not HAS_OPENCV:
        # Pillow fallback implementation
        pil_img = Image.fromarray(img_np).convert("L")
        # Enhance contrast
        enhancer = ImageEnhance.Contrast(pil_img)
        pil_img = enhancer.enhance(1.5)
        if binarize:
            pil_img = pil_img.point(lambda p: 255 if p > 140 else 0)
        return pil_img if return_pillow else np.array(pil_img)

    # 2. Convert to grayscale if necessary
    if len(img_np.shape) == 3:
        gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)
    else:
        gray = img_np.copy()

    # 3. Deskew if enabled
    if apply_deskew:
        gray, _ = deskew_image(gray)

    # 4. Denoise and enhance
    # Bilateral filter removes noise while keeping edges sharp
    denoised = cv2.bilateralFilter(gray, d=7, sigmaColor=50, sigmaSpace=50)

    # 5. Illumination correction / normalization via CLAHE (Contrast Limited Adaptive Histogram Equalization)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(denoised)

    # 6. Optional Binarization
    if binarize:
        # Adaptive Gaussian thresholding works well for non-uniform lighting
        processed = cv2.adaptiveThreshold(
            enhanced,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            blockSize=25,
            C=10,
        )
    else:
        processed = enhanced

    if return_pillow:
        return Image.fromarray(processed)
    return processed
