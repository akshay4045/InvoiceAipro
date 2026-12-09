"""Invoice API endpoints for InvoiceAI Pro."""

from __future__ import annotations

import os
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import select, func, desc
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import get_current_active_user
from app.models.audit import ReviewHistory
from app.models.invoice import Invoice, InvoiceLineItem, InvoiceStatus
from app.models.processing import (
    DuplicateResult, MatchResult, RiskResult, ValidationResult,
)
from app.models.user import User
from app.services.invoice_service import (
    approve_invoice,
    process_uploaded_invoice,
    reject_invoice,
    update_invoice_fields,
)
from app.services.ocr.file_handler import save_upload, validate_file

router = APIRouter(prefix="/invoices", tags=["Invoices"])


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_invoice(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Upload and process an invoice document."""
    # Validate file
    try:
        validate_file(file)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    # Save file
    try:
        saved = await save_upload(
            file=file,
            company_id=str(current_user.company_id),
            doc_type="invoices",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"File upload failed: {e}")

    # Process invoice
    invoice = process_uploaded_invoice(
        db=db,
        file_path=saved["file_path"],
        file_name=saved["original_name"],
        company_id=current_user.company_id,
        user_id=current_user.id,
        file_size=saved.get("file_size", 0),
        mime_type=saved.get("mime_type", ""),
    )

    return {
        "id": str(invoice.id),
        "invoice_number": invoice.invoice_number,
        "vendor_name": invoice.vendor_name,
        "status": invoice.status.value if invoice.status else "unknown",
        "processing_status": invoice.processing_status.value if invoice.processing_status else None,
        "risk_score": invoice.risk_score,
        "risk_level": invoice.risk_level.value if invoice.risk_level else None,
        "is_duplicate": invoice.is_duplicate,
        "duplicate_score": invoice.duplicate_score,
        "total_amount": float(invoice.total_amount) if invoice.total_amount else None,
        "message": "Invoice uploaded and processed successfully",
    }


@router.get("")
def list_invoices(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: Optional[str] = Query(None, alias="status"),
    search: Optional[str] = None,
    risk_level: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """List invoices for the current company."""
    query = select(Invoice).where(Invoice.company_id == current_user.company_id)

    if status_filter:
        query = query.where(Invoice.status == status_filter)
    if risk_level:
        query = query.where(Invoice.risk_level == risk_level)
    if search:
        query = query.where(
            Invoice.invoice_number.ilike(f"%{search}%")
            | Invoice.vendor_name.ilike(f"%{search}%")
        )

    total = db.execute(select(func.count()).select_from(query.subquery())).scalar() or 0

    invoices = db.execute(
        query.order_by(desc(Invoice.created_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars().all()

    return {
        "items": [_invoice_summary(inv) for inv in invoices],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size if page_size else 1,
    }


@router.get("/{invoice_id}")
def get_invoice(
    invoice_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Get full invoice detail."""
    invoice = db.execute(
        select(Invoice).where(
            Invoice.id == invoice_id,
            Invoice.company_id == current_user.company_id,
        )
    ).scalar_one_or_none()

    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")

    line_items = db.execute(
        select(InvoiceLineItem).where(InvoiceLineItem.invoice_id == invoice_id)
        .order_by(InvoiceLineItem.line_number)
    ).scalars().all()

    validations = db.execute(
        select(ValidationResult).where(ValidationResult.invoice_id == invoice_id)
    ).scalars().all()

    duplicates = db.execute(
        select(DuplicateResult).where(DuplicateResult.invoice_id == invoice_id)
    ).scalars().all()

    matches = db.execute(
        select(MatchResult).where(MatchResult.invoice_id == invoice_id)
    ).scalars().all()

    risks = db.execute(
        select(RiskResult).where(RiskResult.invoice_id == invoice_id)
    ).scalars().all()

    reviews = db.execute(
        select(ReviewHistory).where(ReviewHistory.invoice_id == invoice_id)
        .order_by(desc(ReviewHistory.created_at))
    ).scalars().all()

    return {
        **_invoice_detail(invoice),
        "line_items": [_line_item_dict(li) for li in line_items],
        "validation_results": [_validation_dict(v) for v in validations],
        "duplicate_results": [_duplicate_dict(d) for d in duplicates],
        "match_results": [_match_dict(m) for m in matches],
        "risk_results": [_risk_dict(r) for r in risks],
        "review_history": [_review_dict(r) for r in reviews],
    }


@router.put("/{invoice_id}")
def update_invoice(
    invoice_id: uuid.UUID,
    updates: dict,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Update invoice fields (human review corrections)."""
    invoice = update_invoice_fields(
        db=db,
        invoice_id=invoice_id,
        company_id=current_user.company_id,
        updates=updates,
        user_id=current_user.id,
    )
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")

    return {"message": "Invoice updated", "id": str(invoice.id)}


@router.post("/{invoice_id}/approve")
def approve(
    invoice_id: uuid.UUID,
    body: dict = {},
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Approve an invoice."""
    inv = approve_invoice(
        db=db,
        invoice_id=invoice_id,
        company_id=current_user.company_id,
        user_id=current_user.id,
        notes=body.get("notes", ""),
    )
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return {"message": "Invoice approved", "id": str(inv.id)}


@router.post("/{invoice_id}/reject")
def reject(
    invoice_id: uuid.UUID,
    body: dict = {},
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Reject an invoice."""
    inv = reject_invoice(
        db=db,
        invoice_id=invoice_id,
        company_id=current_user.company_id,
        user_id=current_user.id,
        notes=body.get("notes", ""),
    )
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return {"message": "Invoice rejected", "id": str(inv.id)}


@router.get("/{invoice_id}/validation")
def get_validation_results(
    invoice_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Get validation results for an invoice."""
    _ensure_invoice_access(db, invoice_id, current_user.company_id)

    results = db.execute(
        select(ValidationResult).where(ValidationResult.invoice_id == invoice_id)
    ).scalars().all()

    return {"items": [_validation_dict(v) for v in results]}


@router.get("/{invoice_id}/duplicates")
def get_duplicate_results(
    invoice_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Get duplicate results for an invoice."""
    _ensure_invoice_access(db, invoice_id, current_user.company_id)

    results = db.execute(
        select(DuplicateResult).where(DuplicateResult.invoice_id == invoice_id)
    ).scalars().all()

    return {"items": [_duplicate_dict(d) for d in results]}


@router.get("/{invoice_id}/matching")
def get_matching_results(
    invoice_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Get PO matching results for an invoice."""
    _ensure_invoice_access(db, invoice_id, current_user.company_id)

    results = db.execute(
        select(MatchResult).where(MatchResult.invoice_id == invoice_id)
    ).scalars().all()

    return {"items": [_match_dict(m) for m in results]}


@router.get("/{invoice_id}/risk")
def get_risk_results(
    invoice_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Get risk analysis results for an invoice."""
    _ensure_invoice_access(db, invoice_id, current_user.company_id)

    results = db.execute(
        select(RiskResult).where(RiskResult.invoice_id == invoice_id)
    ).scalars().all()

    return {"items": [_risk_dict(r) for r in results]}


# ---------- Helpers ----------

def _ensure_invoice_access(db: Session, invoice_id: uuid.UUID, company_id: uuid.UUID):
    exists = db.execute(
        select(Invoice.id).where(Invoice.id == invoice_id, Invoice.company_id == company_id)
    ).scalar_one_or_none()
    if not exists:
        raise HTTPException(status_code=404, detail="Invoice not found")


def _invoice_summary(inv: Invoice) -> dict:
    return {
        "id": str(inv.id),
        "invoice_number": inv.invoice_number,
        "vendor_name": inv.vendor_name,
        "invoice_date": inv.invoice_date.isoformat() if inv.invoice_date else None,
        "total_amount": float(inv.total_amount) if inv.total_amount else 0,
        "currency": inv.currency,
        "status": inv.status.value if inv.status else "unknown",
        "risk_level": inv.risk_level.value if inv.risk_level else None,
        "risk_score": inv.risk_score,
        "is_duplicate": inv.is_duplicate,
        "has_po_match": inv.matched_po_id is not None,
        "created_at": inv.created_at.isoformat() if inv.created_at else None,
    }


def _invoice_detail(inv: Invoice) -> dict:
    return {
        **_invoice_summary(inv),
        "due_date": inv.due_date.isoformat() if inv.due_date else None,
        "po_reference": inv.po_reference,
        "vendor_address": inv.vendor_address,
        "vendor_tax_id": inv.vendor_tax_id,
        "buyer_name": inv.buyer_name,
        "buyer_address": inv.buyer_address,
        "buyer_tax_id": inv.buyer_tax_id,
        "payment_terms": inv.payment_terms,
        "subtotal": float(inv.subtotal) if inv.subtotal else None,
        "tax_amount": float(inv.tax_amount) if inv.tax_amount else None,
        "discount_amount": float(inv.discount_amount) if inv.discount_amount else None,
        "shipping_amount": float(inv.shipping_amount) if inv.shipping_amount else None,
        "amount_due": float(inv.amount_due) if inv.amount_due else None,
        "processing_status": inv.processing_status.value if inv.processing_status else None,
        "file_name": inv.file_name,
        "file_hash": inv.file_hash,
        "page_count": inv.page_count,
        "ocr_confidence": inv.ocr_confidence,
        "extraction_confidence": inv.extraction_confidence,
        "duplicate_score": inv.duplicate_score,
        "review_notes": inv.review_notes,
        "reviewed_at": inv.reviewed_at.isoformat() if inv.reviewed_at else None,
        "extracted_data": inv.extracted_data,
    }


def _line_item_dict(li: InvoiceLineItem) -> dict:
    return {
        "id": str(li.id),
        "line_number": li.line_number,
        "item_code": li.item_code,
        "description": li.description,
        "quantity": float(li.quantity),
        "unit_of_measure": li.unit_of_measure,
        "unit_price": float(li.unit_price),
        "tax_amount": float(li.tax_amount) if li.tax_amount else None,
        "tax_rate": float(li.tax_rate) if li.tax_rate else None,
        "discount": float(li.discount) if li.discount else None,
        "line_total": float(li.line_total),
        "confidence_score": li.confidence_score,
        "is_verified": li.is_verified,
    }


def _validation_dict(v: ValidationResult) -> dict:
    return {
        "id": str(v.id),
        "rule_id": v.rule_id,
        "rule_name": v.rule_name,
        "status": v.status.value if v.status else "unknown",
        "severity": v.severity.value if v.severity else "info",
        "field_name": v.field_name,
        "expected_value": v.expected_value,
        "actual_value": v.actual_value,
        "difference": v.difference,
        "explanation": v.explanation,
    }


def _duplicate_dict(d: DuplicateResult) -> dict:
    return {
        "id": str(d.id),
        "duplicate_invoice_id": str(d.duplicate_invoice_id) if d.duplicate_invoice_id else None,
        "signal_type": d.signal_type,
        "signal_details": d.signal_details,
        "confidence_score": d.confidence_score,
        "is_confirmed": d.is_confirmed,
    }


def _match_dict(m: MatchResult) -> dict:
    return {
        "id": str(m.id),
        "field_name": m.field_name,
        "po_value": m.po_value,
        "invoice_value": m.invoice_value,
        "match_status": m.match_status.value if m.match_status else "unknown",
        "difference": m.difference,
        "explanation": m.explanation,
    }


def _risk_dict(r: RiskResult) -> dict:
    return {
        "id": str(r.id),
        "signal_name": r.signal_name,
        "signal_weight": r.signal_weight,
        "signal_value": r.signal_value,
        "risk_score": r.risk_score,
        "risk_level": r.risk_level.value if r.risk_level else None,
        "explanation": r.explanation,
    }


def _review_dict(r: ReviewHistory) -> dict:
    return {
        "id": str(r.id),
        "field_name": r.field_name,
        "old_value": r.old_value,
        "new_value": r.new_value,
        "action": r.action.value if r.action else None,
        "notes": r.notes,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }
