"""Purchase Order processing and management service for InvoiceAI Pro.

Handles ingestion, extraction parsing, entity creation, and PO retrieval for matching.
"""

from datetime import date, datetime
from decimal import Decimal
import hashlib
import json
import logging
import os
import re
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.audit import AuditLog
from app.models.purchase_order import POLineItem, POStatus, PurchaseOrder
from app.services.matching.text_similarity import normalize_for_comparison
from app.services.validation.financial_validator import to_date, to_decimal
from app.services.vendor_service import VendorService

logger = logging.getLogger(__name__)


def compute_file_hash_and_size(file_path: Optional[str]) -> tuple[Optional[str], Optional[int]]:
    """Compute SHA-256 hash and byte size of a file if it exists."""
    if not file_path or not os.path.exists(file_path):
        return None, None
    try:
        sha256 = hashlib.sha256()
        size = os.path.getsize(file_path)
        with open(file_path, "rb") as f:
            while chunk := f.read(65536):
                sha256.update(chunk)
        return sha256.hexdigest(), size
    except Exception as e:
        logger.warning("Could not compute hash for file %s: %s", file_path, e)
        return None, None


def make_json_safe(obj: Any) -> Any:
    """Recursively convert non-JSON serializable objects (date, Decimal, UUID) to primitives."""
    if isinstance(obj, (date, datetime)):
        return obj.isoformat()
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, uuid.UUID):
        return str(obj)
    if isinstance(obj, dict):
        return {k: make_json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [make_json_safe(v) for v in obj]
    return obj


def extract_po_data_from_file(file_path: Optional[str], file_name: str) -> Dict[str, Any]:
    """Extract structured PO metadata and line items from file or fallback heuristics."""
    default_po_number = f"PO-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
    extracted: Dict[str, Any] = {
        "po_number": default_po_number,
        "po_date": date.today(),
        "vendor_name": "Unknown Vendor",
        "buyer_name": None,
        "currency": "USD",
        "subtotal": Decimal("0.00"),
        "tax_amount": Decimal("0.00"),
        "total_amount": Decimal("0.00"),
        "line_items": [],
        "raw_text": "",
        "ocr_confidence": 0.95,
    }

    if not file_path or not os.path.exists(file_path):
        return extracted

    try:
        # Check if the file is JSON test data
        if file_path.lower().endswith(".json"):
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                extracted["po_number"] = data.get("po_number") or default_po_number
                extracted["po_date"] = to_date(data.get("po_date")) or date.today()
                extracted["vendor_name"] = data.get("vendor_name") or "Unknown Vendor"
                extracted["buyer_name"] = data.get("buyer_name")
                extracted["currency"] = (data.get("currency") or "USD").upper()
                extracted["subtotal"] = to_decimal(data.get("subtotal")) or Decimal("0.00")
                extracted["tax_amount"] = to_decimal(data.get("tax_amount")) or Decimal("0.00")
                extracted["total_amount"] = to_decimal(data.get("total_amount")) or Decimal("0.00")
                extracted["line_items"] = data.get("line_items") or []
                extracted["raw_text"] = json.dumps(data)
                return extracted

        # Use general DocumentProcessor pipeline for PDFs and images
        from app.services.ocr.pipeline import get_document_processor
        processor = get_document_processor()
        proc_result = processor.process_document(file_path, doc_type_hint="purchase_order")

        extracted["raw_text"] = proc_result.raw_text
        extracted["ocr_confidence"] = proc_result.overall_confidence
        fields = proc_result.extracted_fields or {}

        # PO number
        if "po_number" in fields and fields["po_number"].get("value"):
            extracted["po_number"] = str(fields["po_number"]["value"])
        elif "invoice_number" in fields and fields["invoice_number"].get("value"):
            extracted["po_number"] = str(fields["invoice_number"]["value"])

        # Vendor name
        if "vendor_name" in fields and fields["vendor_name"].get("value"):
            extracted["vendor_name"] = str(fields["vendor_name"]["value"])

        # PO date
        if "invoice_date" in fields and fields["invoice_date"].get("value"):
            extracted["po_date"] = to_date(fields["invoice_date"]["value"]) or date.today()

        # Buyer
        if "buyer_name" in fields and fields["buyer_name"].get("value"):
            extracted["buyer_name"] = str(fields["buyer_name"]["value"])

        # Currency
        if "currency" in fields and fields["currency"].get("value"):
            extracted["currency"] = str(fields["currency"]["value"])

        # Amounts
        if "total_amount" in fields and fields["total_amount"].get("value") is not None:
            extracted["total_amount"] = to_decimal(fields["total_amount"]["value"]) or Decimal("0.00")
        if "subtotal" in fields and fields["subtotal"].get("value") is not None:
            extracted["subtotal"] = to_decimal(fields["subtotal"]["value"]) or Decimal("0.00")
        if "tax_amount" in fields and fields["tax_amount"].get("value") is not None:
            extracted["tax_amount"] = to_decimal(fields["tax_amount"]["value"]) or Decimal("0.00")

        # Line items
        if proc_result.line_items:
            extracted["line_items"] = [
                {
                    "line_number": li.get("line_number") if isinstance(li, dict) else getattr(li, "line_number", None),
                    "item_code": li.get("item_code") if isinstance(li, dict) else getattr(li, "item_code", None),
                    "description": li.get("description") if isinstance(li, dict) else getattr(li, "description", None),
                    "quantity": float(li.get("quantity", 1.0) if isinstance(li, dict) else getattr(li, "quantity", 1.0)),
                    "unit_price": float(li.get("unit_price", 0.0) if isinstance(li, dict) else getattr(li, "unit_price", 0.0)),
                    "line_total": float(li.get("line_total", 0.0) if isinstance(li, dict) else getattr(li, "line_total", 0.0)),
                }
                for li in proc_result.line_items
            ]

    except Exception as e:
        logger.warning("Error during PO file parsing %s: %s", file_path, e)

    return extracted


class POService:
    """Service handling Purchase Order document ingestion and matching queries."""

    @staticmethod
    def process_uploaded_po(
        db: Session,
        file_path: str,
        file_name: str,
        company_id: uuid.UUID,
        user_id: Optional[uuid.UUID] = None,
        override_data: Optional[Dict[str, Any]] = None,
    ) -> PurchaseOrder:
        """Process an uploaded Purchase Order document and register it in the system.

        Args:
            db: Database session.
            file_path: File system storage path.
            file_name: Original uploaded filename.
            company_id: Tenant company UUID.
            user_id: User who uploaded the document.
            override_data: Optional dictionary of pre-extracted or user-provided values.

        Returns:
            Created and persisted PurchaseOrder entity with line items.
        """
        file_hash, file_size = compute_file_hash_and_size(file_path)

        # Extract data from file
        extracted = extract_po_data_from_file(file_path, file_name)
        if override_data:
            extracted.update(override_data)

        # Resolve or create vendor
        vendor_name = extracted.get("vendor_name") or "Unknown Vendor"
        vendor = VendorService.create_or_find_vendor(
            db=db,
            company_id=company_id,
            vendor_name=vendor_name,
        )

        subtotal = to_decimal(extracted.get("subtotal")) or Decimal("0.00")
        tax_amount = to_decimal(extracted.get("tax_amount")) or Decimal("0.00")
        total_amount = to_decimal(extracted.get("total_amount")) or (subtotal + tax_amount)

        po = PurchaseOrder(
            company_id=company_id,
            vendor_id=vendor.id if vendor else None,
            po_number=str(extracted.get("po_number") or f"PO-{uuid.uuid4().hex[:8].upper()}"),
            po_date=to_date(extracted.get("po_date")) or date.today(),
            vendor_name=vendor_name,
            buyer_name=extracted.get("buyer_name"),
            currency=(extracted.get("currency") or "USD").upper(),
            subtotal=subtotal,
            tax_amount=tax_amount,
            total_amount=total_amount,
            status=POStatus.EXTRACTED,
            file_path=file_path,
            file_name=file_name,
            file_hash=file_hash,
            raw_text=extracted.get("raw_text"),
            extracted_data=make_json_safe(extracted),
            ocr_confidence=extracted.get("ocr_confidence", 0.95),
        )
        db.add(po)
        db.flush()

        # Ingest line items
        raw_items = extracted.get("line_items") or []
        for idx, item in enumerate(raw_items, 1):
            qty = to_decimal(item.get("quantity")) or Decimal("1.0000")
            price = to_decimal(item.get("unit_price")) or Decimal("0.00")
            ltotal = to_decimal(item.get("line_total")) or round(qty * price, 2)

            po_line = POLineItem(
                po_id=po.id,
                line_number=item.get("line_number", idx),
                item_code=item.get("item_code"),
                description=item.get("description") or f"Item #{idx}",
                quantity=qty,
                unit_of_measure=item.get("unit_of_measure"),
                unit_price=price,
                tax_amount=to_decimal(item.get("tax_amount")) or Decimal("0.00"),
                line_total=ltotal,
                confidence_score=float(item.get("confidence_score") or 0.95),
            )
            db.add(po_line)

        # Audit log entry
        audit = AuditLog(
            company_id=company_id,
            user_id=user_id,
            action="PO_UPLOADED",
            entity_type="purchase_order",
            entity_id=str(po.id),
            details={
                "po_number": po.po_number,
                "vendor_name": po.vendor_name,
                "total_amount": f"{po.total_amount:.2f}",
                "line_items_count": len(raw_items),
            },
        )
        db.add(audit)

        db.commit()
        db.refresh(po)
        logger.info("Successfully ingested PurchaseOrder %s (id: %s)", po.po_number, po.id)
        return po

    @staticmethod
    def get_po_for_matching(
        db: Session,
        company_id: uuid.UUID,
        po_reference: Optional[str],
    ) -> Optional[PurchaseOrder]:
        """Find PurchaseOrder within company matching the specified reference number.

        Args:
            db: Database session.
            company_id: Tenant company UUID.
            po_reference: PO reference number string from invoice.

        Returns:
            Matched PurchaseOrder entity or None if not found.
        """
        if not po_reference or not str(po_reference).strip():
            return None

        clean_ref = str(po_reference).strip()

        # 1. Exact match on po_number
        stmt = select(PurchaseOrder).where(
            PurchaseOrder.company_id == company_id,
            PurchaseOrder.po_number == clean_ref,
        )
        po = db.execute(stmt).scalars().first()
        if po:
            return po

        # 2. Case-insensitive match
        stmt = select(PurchaseOrder).where(
            PurchaseOrder.company_id == company_id,
            func.lower(PurchaseOrder.po_number) == clean_ref.lower(),
        )
        po = db.execute(stmt).scalars().first()
        if po:
            return po

        # 3. Normalized comparison (removing dashes, leading zeros, and prefixes)
        norm_ref = normalize_for_comparison(clean_ref).replace(" ", "").replace("-", "")
        stmt = select(PurchaseOrder).where(PurchaseOrder.company_id == company_id)
        company_pos = db.execute(stmt).scalars().all()

        for candidate in company_pos:
            norm_cand = (
                normalize_for_comparison(candidate.po_number)
                .replace(" ", "")
                .replace("-", "")
            )
            if norm_ref and norm_cand and (norm_ref == norm_cand or norm_ref in norm_cand or norm_cand in norm_ref):
                return candidate

        return None


# Module-level convenience functions
process_uploaded_po = POService.process_uploaded_po
get_po_for_matching = POService.get_po_for_matching
