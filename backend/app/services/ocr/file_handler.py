"""File validation and storage service for InvoiceAI Pro.

Handles file validation, cryptographic hashing, secure storage on disk,
filename sanitization, and page count detection.
"""

from __future__ import annotations

import hashlib
import mimetypes
import os
from pathlib import Path
import re
from typing import Any, Dict, Optional, Set
import uuid

try:
    import aiofiles
    HAS_AIOFILES = True
except ImportError:
    aiofiles = None  # type: ignore
    HAS_AIOFILES = False
from fastapi import UploadFile

from app.core.config import settings


class FileValidationError(ValueError):
    """Raised when an uploaded file fails validation checks."""
    pass


# Comprehensive mapping of allowed MIME types and common aliases
MIME_TYPE_MAPPING: Dict[str, Set[str]] = {
    "pdf": {"application/pdf", "application/x-pdf", "application/acrobat"},
    "png": {"image/png", "image/x-png"},
    "jpg": {"image/jpeg", "image/pjpeg", "image/jpg"},
    "jpeg": {"image/jpeg", "image/pjpeg", "image/jpg"},
    "tiff": {"image/tiff", "image/x-tiff"},
    "tif": {"image/tiff", "image/x-tiff"},
}


def sanitize_filename(name: str) -> str:
    """Sanitize an uploaded filename to prevent directory traversal and filesystem attacks.

    Args:
        name: The raw filename string received from client.

    Returns:
        A cleaned, safe filename string containing only alphanumeric,
        dot, underscore, and hyphen characters.
    """
    if not name:
        return "unnamed_document"

    # Extract base name to defeat directory traversal
    base_name = os.path.basename(name.replace("\\", "/"))

    # Split name and extension
    stem, dot, ext = base_name.rpartition(".")
    if not dot:
        # No extension provided
        stem = base_name
        ext = ""

    # Replace spaces and punctuation with underscores, retain alphanumeric, hyphen, underscore
    clean_stem = re.sub(r"[^\w\-]", "_", stem)
    clean_stem = re.sub(r"_+", "_", clean_stem).strip("._")
    if not clean_stem:
        clean_stem = "file"

    clean_ext = re.sub(r"[^\w]", "", ext).lower()

    # Limit stem length to 100 characters to prevent OS path limit overflow
    clean_stem = clean_stem[:100]

    return f"{clean_stem}.{clean_ext}" if clean_ext else clean_stem


def validate_file(file: UploadFile) -> Dict[str, Any]:
    """Validate uploaded file format, size, and MIME type against system constraints.

    Args:
        file: The FastAPI UploadFile instance to validate.

    Returns:
        A dictionary containing validated metadata:
        {"filename": str, "extension": str, "content_type": str, "size_bytes": int}

    Raises:
        FileValidationError: If file fails validation criteria.
    """
    if not file or not file.filename:
        raise FileValidationError("No file uploaded or filename is empty.")

    filename = file.filename
    clean_name = sanitize_filename(filename)

    # 1. Validate Extension
    ext = clean_name.rpartition(".")[2].lower() if "." in clean_name else ""
    allowed_extensions = [e.lower().lstrip(".") for e in settings.ALLOWED_EXTENSIONS]

    if not ext or ext not in allowed_extensions:
        allowed_str = ", ".join(sorted(allowed_extensions))
        raise FileValidationError(
            f"File extension '.{ext}' is not permitted. Allowed extensions are: {allowed_str}."
        )

    # 2. Validate MIME type
    content_type = (file.content_type or "").lower().strip()
    expected_mimes = MIME_TYPE_MAPPING.get(ext, set())
    guessed_type, _ = mimetypes.guess_type(clean_name)
    if guessed_type:
        expected_mimes.add(guessed_type.lower())

    # Fallback allowance for generic application/octet-stream if extension matches
    if content_type and content_type != "application/octet-stream":
        if expected_mimes and content_type not in expected_mimes:
            raise FileValidationError(
                f"File MIME type '{content_type}' does not match expected types for extension '.{ext}'."
            )

    # 3. Validate File Size
    # Check if size attribute is available directly on UploadFile
    size_bytes: Optional[int] = getattr(file, "size", None)
    if size_bytes is None:
        # Seek to end to determine size if not provided by server
        try:
            file.file.seek(0, os.SEEK_END)
            size_bytes = file.file.tell()
            file.file.seek(0)
        except Exception as exc:
            raise FileValidationError(f"Could not read upload stream size: {exc}") from exc

    if size_bytes <= 0:
        raise FileValidationError("Uploaded file is empty (0 bytes).")

    max_bytes = settings.max_file_size_bytes
    if size_bytes > max_bytes:
        max_mb = settings.MAX_FILE_SIZE_MB
        uploaded_mb = size_bytes / (1024 * 1024)
        raise FileValidationError(
            f"File size ({uploaded_mb:.2f} MB) exceeds maximum allowed limit of {max_mb} MB."
        )

    return {
        "filename": clean_name,
        "extension": ext,
        "content_type": content_type or guessed_type or "application/octet-stream",
        "size_bytes": size_bytes,
    }


def compute_file_hash(file_path: str | Path) -> str:
    """Compute SHA-256 cryptographic hash of a file on disk.

    Args:
        file_path: Path to target file.

    Returns:
        Hexadecimal SHA-256 checksum string.

    Raises:
        FileNotFoundError: If file does not exist.
        IOError: If file cannot be read.
    """
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"File not found for hash calculation: {path}")

    hasher = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)

    return hasher.hexdigest()


def compute_bytes_hash(data: bytes) -> str:
    """Compute SHA-256 cryptographic hash of raw bytes."""
    return hashlib.sha256(data).hexdigest()


async def save_upload(
    file: UploadFile,
    company_id: str,
    doc_type: str = "invoice",
) -> Dict[str, Any]:
    """Persist an uploaded file to structured directory on disk.

    Directory structure:
        {UPLOAD_DIR}/{company_id}/{doc_type}/{uuid}_{safe_filename}

    Args:
        file: The FastAPI UploadFile instance.
        company_id: The UUID or string ID of the owning tenant/company.
        doc_type: Subdirectory category, e.g. 'invoice' or 'purchase_order'.

    Returns:
        Dictionary containing file persistence metadata:
        {
            "file_path": str,
            "relative_path": str,
            "file_name": str,
            "original_name": str,
            "file_hash": str,
            "file_size": int,
            "mime_type": str,
            "page_count": int
        }
    """
    validation_info = validate_file(file)
    safe_name = validation_info["filename"]
    unique_prefix = uuid.uuid4().hex[:12]
    stored_filename = f"{unique_prefix}_{safe_name}"

    # Construct destination directory
    clean_company = re.sub(r"[^\w\-]", "", str(company_id)) or "default"
    clean_doctype = re.sub(r"[^\w\-]", "", str(doc_type)).lower() or "document"

    upload_root = Path(settings.UPLOAD_DIR).resolve()
    target_dir = upload_root / clean_company / clean_doctype
    target_dir.mkdir(parents=True, exist_ok=True)

    dest_path = target_dir / stored_filename

    # Stream write chunks asynchronously while calculating SHA256 simultaneously
    hasher = hashlib.sha256()
    bytes_written = 0

    await file.seek(0)
    if HAS_AIOFILES and aiofiles is not None:
        async with aiofiles.open(dest_path, "wb") as out_file:
            while chunk := await file.read(65536):
                hasher.update(chunk)
                await out_file.write(chunk)
                bytes_written += len(chunk)
    else:
        with open(dest_path, "wb") as out_file:
            while chunk := await file.read(65536):
                hasher.update(chunk)
                out_file.write(chunk)
                bytes_written += len(chunk)

    # Reset seek pointer for any subsequent middleware or handlers
    await file.seek(0)

    calculated_hash = hasher.hexdigest()
    page_count = get_page_count(str(dest_path))

    return {
        "file_path": str(dest_path.resolve()),
        "relative_path": str(dest_path.relative_to(upload_root.parent) if upload_root.parent in dest_path.parents else dest_path),
        "file_name": stored_filename,
        "original_name": file.filename or safe_name,
        "file_hash": calculated_hash,
        "file_size": bytes_written,
        "mime_type": validation_info["content_type"],
        "page_count": page_count,
    }


def get_page_count(file_path: str | Path) -> int:
    """Determine the number of pages in a document.

    Supports PDF files via PyMuPDF (fitz) or fallback binary inspection,
    and returns 1 for raster images (PNG, JPG, TIFF).

    Args:
        file_path: Absolute or relative path to file.

    Returns:
        Integer count of pages (minimum 1).
    """
    path = Path(file_path)
    if not path.is_file():
        return 1

    ext = path.suffix.lower().lstrip(".")

    if ext == "pdf":
        # 1. Attempt PyMuPDF (fitz)
        try:
            import fitz  # type: ignore

            with fitz.open(str(path)) as doc:
                count = len(doc)
                if count > 0:
                    return count
        except Exception:
            pass

        # 2. Fallback heuristic: search for /Type /Page in raw PDF stream
        try:
            with open(path, "rb") as f:
                content = f.read()
                # Find all occurrences of /Type /Page (excluding /Pages)
                page_matches = re.findall(rb"/Type\s*/Page\b", content)
                if page_matches:
                    return len(page_matches)
        except Exception:
            pass

        return 1

    # Image formats are single-page documents
    return 1
