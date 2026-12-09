"""Invoice processing orchestration service for InvoiceAI Pro.

Coordinates document upload, OCR extraction, vendor resolution, validation,
duplicate detection, PO matching, risk scoring, and human review workflows.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.audit import AuditLog, ReviewHistory, ReviewAction
from app.models.invoice import Invoice, InvoiceLineItem, InvoiceStatus, ProcessingStatus
from app.models.processing import (
    DuplicateResult,
    MatchResult,
    MatchStatus,
    RiskResult,
    ValidationResult,
    ValidationSeverity,
    ValidationStatus,
)
from app.models.purchase_order import PurchaseOrder, POLineItem
from app.models.vendor import RiskLevel, Vendor
from app.services.duplicate.duplicate_detector import DuplicateDetector
from app.services.matching.po_matcher import POMatcher
from app.services.ocr.file_handler import compute_file_hash
from app.services.ocr.pipeline import DocumentProcessor, get_document_processor
from app.services.risk.risk_scorer import RiskScorer
from app.services.validation.financial_validator import FinancialValidator
from app.services.vendor_service import create_or_find_vendor, update_vendor_stats

logger = logging.getLogger(__name__)


def _safe_decimal(val: Any) -> Optional[Decimal]:
    """Safely convert a value to Decimal."""
    if val is None:
        return None
    try:
        if isinstance(val, Decimal):
            return val
        return Decimal(str(val))
    except Exception:
        return None


def _make_json_safe(obj: Any) -> Any:
    """Recursively convert non-JSON serializable objects (date, Decimal, UUID) to primitives."""
    from datetime import date as dt_date
    if isinstance(obj, (dt_date, datetime)):
        return obj.isoformat()
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, uuid.UUID):
        return str(obj)
    if isinstance(obj, dict):
        return {k: _make_json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_make_json_safe(v) for v in obj]
    return obj


def _extract_field_value(fields: dict, name: str, default=None):
    """Get a field value from the extracted_fields dict structure."""
    field_data = fields.get(name)
    if field_data is None:
        return default
    if isinstance(field_data, dict):
        return field_data.get("value", default)
    return field_data


def process_uploaded_invoice(
    db: Session,
    file_path: str,
    file_name: str,
    company_id: uuid.UUID,
    user_id: uuid.UUID,
    file_size: int = 0,
    mime_type: str = "",
) -> Invoice:
    """Run the full processing pipeline on an uploaded invoice file.

    Steps:
    1. Create Invoice record with status UPLOADED
    2. Run DocumentProcessor pipeline (OCR/extraction)
    3. Create or find vendor
    4. Populate Invoice fields from extraction
    5. Create InvoiceLineItem records
    6. Run financial validation
    7. Run duplicate detection
    8. Attempt PO matching if PO reference found
    9. Run risk scoring
    10. Update invoice status
    11. Create audit log
    12. Return complete Invoice
    """
    # 1. Create initial invoice record
    invoice = Invoice(
        id=uuid.uuid4(),
        company_id=company_id,
        invoice_number=f"PENDING-{uuid.uuid4().hex[:8]}",
        status=InvoiceStatus.UPLOADED,
        processing_status=ProcessingStatus.PENDING,
        file_path=file_path,
        file_name=file_name,
        file_size=file_size,
        mime_type=mime_type,
    )
    db.add(invoice)
    db.flush()

    try:
        # 2. Run document processing pipeline
        processor = get_document_processor()
        result = processor.process_document(
            file_path=file_path,
            company_id=str(company_id),
            doc_type_hint="invoice",
        )

        invoice.raw_text = result.raw_text
        invoice.extracted_data = _make_json_safe(result.extracted_fields)
        invoice.normalized_data = result.to_dict()
        invoice.file_hash = result.file_hash
        invoice.page_count = result.page_count
        invoice.ocr_confidence = result.overall_confidence
        invoice.extraction_confidence = result.overall_confidence
        invoice.processing_status = ProcessingStatus.EXTRACTION_COMPLETE

        # 3. Extract field values
        fields = result.extracted_fields or {}
        inv_num = _extract_field_value(fields, "invoice_number")
        if inv_num:
            invoice.invoice_number = str(inv_num)

        inv_date = _extract_field_value(fields, "invoice_date")
        if inv_date:
            try:
                from datetime import date as date_type
                if isinstance(inv_date, str):
                    invoice.invoice_date = date_type.fromisoformat(inv_date)
                elif isinstance(inv_date, date_type):
                    invoice.invoice_date = inv_date
            except Exception:
                pass

        due_date = _extract_field_value(fields, "due_date")
        if due_date:
            try:
                from datetime import date as date_type
                if isinstance(due_date, str):
                    invoice.due_date = date_type.fromisoformat(due_date)
                elif isinstance(due_date, date_type):
                    invoice.due_date = due_date
            except Exception:
                pass

        invoice.po_reference = _extract_field_value(fields, "po_number")
        invoice.vendor_name = _extract_field_value(fields, "vendor_name")
        invoice.vendor_address = _extract_field_value(fields, "vendor_address")
        invoice.vendor_tax_id = _extract_field_value(fields, "vendor_tax_id")
        invoice.buyer_name = _extract_field_value(fields, "buyer_name")
        invoice.buyer_address = _extract_field_value(fields, "buyer_address")
        invoice.currency = _extract_field_value(fields, "currency") or "USD"
        invoice.payment_terms = _extract_field_value(fields, "payment_terms")
        invoice.subtotal = _safe_decimal(_extract_field_value(fields, "subtotal"))
        invoice.tax_amount = _safe_decimal(_extract_field_value(fields, "tax_amount"))
        invoice.discount_amount = _safe_decimal(_extract_field_value(fields, "discount"))
        invoice.shipping_amount = _safe_decimal(_extract_field_value(fields, "shipping"))
        invoice.total_amount = _safe_decimal(_extract_field_value(fields, "total_amount"))
        invoice.amount_due = _safe_decimal(_extract_field_value(fields, "total_amount"))

        # 4. Create/find vendor
        if invoice.vendor_name:
            vendor = create_or_find_vendor(
                db=db,
                company_id=company_id,
                vendor_name=invoice.vendor_name,
                vendor_address=invoice.vendor_address,
                vendor_tax_id=invoice.vendor_tax_id,
            )
            invoice.vendor_id = vendor.id

        # 5. Create line items
        for idx, item_dict in enumerate(result.line_items or []):
            line_item = InvoiceLineItem(
                id=uuid.uuid4(),
                invoice_id=invoice.id,
                line_number=idx + 1,
                description=item_dict.get("description", "Unknown Item"),
                quantity=_safe_decimal(item_dict.get("quantity")) or Decimal("1"),
                unit_price=_safe_decimal(item_dict.get("unit_price")) or Decimal("0"),
                line_total=_safe_decimal(item_dict.get("line_total")) or Decimal("0"),
                tax_amount=_safe_decimal(item_dict.get("tax_amount")),
                tax_rate=_safe_decimal(item_dict.get("tax_rate")),
                item_code=item_dict.get("item_code"),
                unit_of_measure=item_dict.get("unit_of_measure"),
                confidence_score=item_dict.get("confidence_score", 0.0),
                raw_text=item_dict.get("raw_text"),
            )
            db.add(line_item)

        invoice.status = InvoiceStatus.EXTRACTED
        db.flush()

        # 6. Financial validation
        invoice_data = _invoice_to_validation_dict(invoice)
        line_items_data = _line_items_to_validation_list(db, invoice.id)

        validator = FinancialValidator()
        findings = validator.validate_invoice(invoice_data, line_items_data)

        for finding in findings:
            vr = ValidationResult(
                id=uuid.uuid4(),
                invoice_id=invoice.id,
                rule_id=finding.rule_id,
                rule_name=finding.rule_name,
                status=finding.status,
                severity=finding.severity,
                field_name=finding.field_name,
                expected_value=finding.expected_value,
                actual_value=finding.actual_value,
                difference=finding.difference,
                explanation=finding.explanation,
            )
            db.add(vr)

        invoice.processing_status = ProcessingStatus.VALIDATION_COMPLETE
        invoice.status = InvoiceStatus.VALIDATED
        db.flush()

        # 7. Duplicate detection
        existing_invoices = _get_existing_invoices_for_duplicate_check(db, company_id, invoice.id)
        detector = DuplicateDetector()
        dup_result = detector.check_duplicates(
            invoice_data=invoice_data,
            existing_invoices=existing_invoices,
            file_hash=invoice.file_hash,
        )

        invoice.is_duplicate = dup_result.is_duplicate
        invoice.duplicate_score = dup_result.overall_confidence

        for signal in dup_result.signals:
            dr = DuplicateResult(
                id=uuid.uuid4(),
                invoice_id=invoice.id,
                duplicate_invoice_id=uuid.UUID(signal.matched_invoice_id) if signal.matched_invoice_id else None,
                signal_type=signal.signal_type,
                signal_details=signal.signal_details,
                confidence_score=signal.confidence_score,
                is_confirmed=signal.is_confirmed,
            )
            db.add(dr)

        db.flush()

        # 8. PO matching
        match_result_obj = None
        if invoice.po_reference:
            po = _find_po_by_reference(db, company_id, invoice.po_reference)
            if po:
                po_data = _po_to_match_dict(po)
                po_items = _po_items_to_match_list(db, po.id)
                matcher = POMatcher()
                match_result_obj = matcher.match_invoice_to_po(
                    invoice_data=invoice_data,
                    invoice_items=line_items_data,
                    po_data=po_data,
                    po_items=po_items,
                )

                invoice.matched_po_id = po.id

                for comp in match_result_obj.header_comparisons:
                    mr = MatchResult(
                        id=uuid.uuid4(),
                        invoice_id=invoice.id,
                        po_id=po.id,
                        field_name=comp.field_name,
                        po_value=str(comp.po_value) if comp.po_value is not None else None,
                        invoice_value=str(comp.invoice_value) if comp.invoice_value is not None else None,
                        match_status=comp.match_status if isinstance(comp.match_status, MatchStatus)
                            else MatchStatus.UNKNOWN,
                        difference=str(comp.difference) if comp.difference is not None else None,
                        explanation=comp.explanation,
                    )
                    db.add(mr)

                invoice.processing_status = ProcessingStatus.MATCHING_COMPLETE
                invoice.status = InvoiceStatus.MATCHED

        db.flush()

        # 9. Risk scoring
        validation_findings_dicts = [f.to_dict() for f in findings]
        match_dict = match_result_obj.to_dict() if match_result_obj else None
        dup_dict = dup_result.to_dict()

        scorer = RiskScorer()
        risk = scorer.calculate_risk(
            invoice_data=invoice_data,
            validation_findings=validation_findings_dicts,
            match_result=match_dict,
            duplicate_result=dup_dict,
        )

        invoice.risk_score = risk.risk_score
        invoice.risk_level = risk.risk_level

        for signal in risk.signals:
            rr = RiskResult(
                id=uuid.uuid4(),
                invoice_id=invoice.id,
                vendor_id=invoice.vendor_id,
                risk_score=signal.weight if signal.triggered else 0.0,
                risk_level=risk.risk_level,
                signal_name=signal.signal_name,
                signal_weight=signal.weight,
                signal_value=signal.value,
                explanation=signal.explanation,
            )
            db.add(rr)

        invoice.processing_status = ProcessingStatus.COMPLETE
        db.flush()

        # 10. Update vendor stats
        if invoice.vendor_id:
            update_vendor_stats(db, invoice.vendor_id)

        # 11. Audit log
        audit = AuditLog(
            id=uuid.uuid4(),
            company_id=company_id,
            user_id=user_id,
            action="invoice_processed",
            entity_type="invoice",
            entity_id=str(invoice.id),
            details={
                "file_name": file_name,
                "invoice_number": invoice.invoice_number,
                "vendor_name": invoice.vendor_name,
                "total_amount": float(invoice.total_amount) if invoice.total_amount else None,
                "risk_score": invoice.risk_score,
                "risk_level": invoice.risk_level.value if invoice.risk_level else None,
                "is_duplicate": invoice.is_duplicate,
                "processing_time": result.processing_time,
            },
        )
        db.add(audit)
        db.commit()

    except Exception as exc:
        logger.error("Invoice processing failed: %s", exc, exc_info=True)
        invoice.processing_status = ProcessingStatus.FAILED
        invoice.status = InvoiceStatus.PROCESSING

        audit = AuditLog(
            id=uuid.uuid4(),
            company_id=company_id,
            user_id=user_id,
            action="invoice_processing_failed",
            entity_type="invoice",
            entity_id=invoice.id,
            details={"error": str(exc), "file_name": file_name},
        )
        db.add(audit)
        db.commit()

    return invoice


def update_invoice_fields(
    db: Session,
    invoice_id: uuid.UUID,
    company_id: uuid.UUID,
    updates: Dict[str, Any],
    user_id: uuid.UUID,
) -> Optional[Invoice]:
    """Update specific fields on an invoice (human review corrections)."""
    invoice = db.execute(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.company_id == company_id)
    ).scalar_one_or_none()

    if not invoice:
        return None

    allowed_fields = {
        "invoice_number", "invoice_date", "due_date", "vendor_name", "vendor_address",
        "vendor_tax_id", "buyer_name", "buyer_address", "currency", "payment_terms",
        "subtotal", "tax_amount", "discount_amount", "shipping_amount", "total_amount",
        "amount_due", "po_reference", "review_notes",
    }

    for field_name, new_value in updates.items():
        if field_name not in allowed_fields:
            continue

        old_value = getattr(invoice, field_name, None)
        setattr(invoice, field_name, new_value)

        review = ReviewHistory(
            id=uuid.uuid4(),
            invoice_id=invoice.id,
            user_id=user_id,
            field_name=field_name,
            old_value=str(old_value) if old_value is not None else None,
            new_value=str(new_value) if new_value is not None else None,
            action=ReviewAction.CORRECTION,
            notes=f"Field '{field_name}' updated during review",
        )
        db.add(review)

    invoice.status = InvoiceStatus.REVIEWED
    invoice.reviewed_by = user_id
    invoice.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    return invoice


def approve_invoice(
    db: Session,
    invoice_id: uuid.UUID,
    company_id: uuid.UUID,
    user_id: uuid.UUID,
    notes: str = "",
) -> Optional[Invoice]:
    """Approve an invoice after review."""
    invoice = db.execute(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.company_id == company_id)
    ).scalar_one_or_none()
    if not invoice:
        return None

    invoice.status = InvoiceStatus.APPROVED
    invoice.reviewed_by = user_id
    invoice.reviewed_at = datetime.now(timezone.utc)
    invoice.review_notes = notes

    review = ReviewHistory(
        id=uuid.uuid4(),
        invoice_id=invoice.id,
        user_id=user_id,
        field_name="status",
        old_value=invoice.status.value if invoice.status else "",
        new_value=InvoiceStatus.APPROVED.value,
        action=ReviewAction.APPROVAL,
        notes=notes,
    )
    db.add(review)

    audit = AuditLog(
        id=uuid.uuid4(),
        company_id=company_id,
        user_id=user_id,
        action="invoice_approved",
        entity_type="invoice",
        entity_id=invoice.id,
        details={"notes": notes},
    )
    db.add(audit)
    db.commit()
    return invoice


def reject_invoice(
    db: Session,
    invoice_id: uuid.UUID,
    company_id: uuid.UUID,
    user_id: uuid.UUID,
    notes: str = "",
) -> Optional[Invoice]:
    """Reject an invoice after review."""
    invoice = db.execute(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.company_id == company_id)
    ).scalar_one_or_none()
    if not invoice:
        return None

    invoice.status = InvoiceStatus.REJECTED
    invoice.reviewed_by = user_id
    invoice.reviewed_at = datetime.now(timezone.utc)
    invoice.review_notes = notes

    review = ReviewHistory(
        id=uuid.uuid4(),
        invoice_id=invoice.id,
        user_id=user_id,
        field_name="status",
        old_value=invoice.status.value if invoice.status else "",
        new_value=InvoiceStatus.REJECTED.value,
        action=ReviewAction.REJECTION,
        notes=notes,
    )
    db.add(review)
    db.commit()
    return invoice


# ---------- Helper functions for building dicts ----------

def _invoice_to_validation_dict(inv: Invoice) -> dict:
    return {
        "invoice_number": inv.invoice_number,
        "invoice_date": inv.invoice_date.isoformat() if inv.invoice_date else None,
        "due_date": inv.due_date.isoformat() if inv.due_date else None,
        "vendor_name": inv.vendor_name,
        "buyer_name": inv.buyer_name,
        "currency": inv.currency,
        "subtotal": float(inv.subtotal) if inv.subtotal else None,
        "tax_amount": float(inv.tax_amount) if inv.tax_amount else None,
        "discount_amount": float(inv.discount_amount) if inv.discount_amount else None,
        "shipping_amount": float(inv.shipping_amount) if inv.shipping_amount else None,
        "total_amount": float(inv.total_amount) if inv.total_amount else None,
        "po_reference": inv.po_reference,
    }


def _line_items_to_validation_list(db: Session, invoice_id: uuid.UUID) -> List[dict]:
    items = db.execute(
        select(InvoiceLineItem).where(InvoiceLineItem.invoice_id == invoice_id)
    ).scalars().all()
    return [
        {
            "description": item.description,
            "quantity": float(item.quantity),
            "unit_price": float(item.unit_price),
            "line_total": float(item.line_total),
            "tax_amount": float(item.tax_amount) if item.tax_amount else None,
            "item_code": item.item_code,
        }
        for item in items
    ]


def _get_existing_invoices_for_duplicate_check(
    db: Session, company_id: uuid.UUID, exclude_id: uuid.UUID
) -> List[dict]:
    invoices = db.execute(
        select(Invoice)
        .where(Invoice.company_id == company_id, Invoice.id != exclude_id)
        .order_by(Invoice.created_at.desc())
        .limit(500)
    ).scalars().all()
    return [
        {
            "id": str(inv.id),
            "invoice_number": inv.invoice_number,
            "vendor_name": inv.vendor_name,
            "total_amount": float(inv.total_amount) if inv.total_amount else None,
            "invoice_date": inv.invoice_date.isoformat() if inv.invoice_date else None,
            "file_hash": inv.file_hash,
            "company_id": str(inv.company_id),
        }
        for inv in invoices
    ]


def _find_po_by_reference(db: Session, company_id: uuid.UUID, po_ref: str) -> Optional[PurchaseOrder]:
    return db.execute(
        select(PurchaseOrder).where(
            PurchaseOrder.company_id == company_id,
            PurchaseOrder.po_number == po_ref,
        )
    ).scalar_one_or_none()


def _po_to_match_dict(po: PurchaseOrder) -> dict:
    return {
        "po_number": po.po_number,
        "vendor_name": po.vendor_name,
        "currency": po.currency,
        "subtotal": float(po.subtotal) if po.subtotal else None,
        "tax_amount": float(po.tax_amount) if po.tax_amount else None,
        "total_amount": float(po.total_amount) if po.total_amount else None,
    }


def _po_items_to_match_list(db: Session, po_id: uuid.UUID) -> List[dict]:
    items = db.execute(
        select(POLineItem).where(POLineItem.po_id == po_id)
    ).scalars().all()
    return [
        {
            "description": item.description,
            "quantity": float(item.quantity),
            "unit_price": float(item.unit_price),
            "line_total": float(item.line_total),
            "item_code": item.item_code,
        }
        for item in items
    ]
