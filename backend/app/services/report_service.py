"""Report generation and audit log service for InvoiceAI Pro."""

from __future__ import annotations

import csv
import io
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select, func, desc
from sqlalchemy.orm import Session

from app.models.audit import AuditLog, ReviewHistory
from app.models.invoice import Invoice, InvoiceLineItem, InvoiceStatus
from app.models.processing import MatchResult, ValidationResult, DuplicateResult, RiskResult
from app.models.purchase_order import PurchaseOrder
from app.models.vendor import Vendor

logger = logging.getLogger(__name__)


def get_invoice_report(
    db: Session,
    company_id: uuid.UUID,
    page: int = 1,
    page_size: int = 20,
    status: Optional[str] = None,
    vendor_name: Optional[str] = None,
    search: Optional[str] = None,
) -> Dict[str, Any]:
    """Paginated invoice list with summary data."""
    query = select(Invoice).where(Invoice.company_id == company_id)

    if status:
        query = query.where(Invoice.status == status)
    if vendor_name:
        query = query.where(Invoice.vendor_name.ilike(f"%{vendor_name}%"))
    if search:
        query = query.where(
            Invoice.invoice_number.ilike(f"%{search}%")
            | Invoice.vendor_name.ilike(f"%{search}%")
            | Invoice.file_name.ilike(f"%{search}%")
        )

    total = db.execute(
        select(func.count()).select_from(query.subquery())
    ).scalar() or 0

    invoices = db.execute(
        query.order_by(desc(Invoice.created_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars().all()

    items = []
    for inv in invoices:
        val_count = db.execute(
            select(func.count(ValidationResult.id)).where(
                ValidationResult.invoice_id == inv.id,
                ValidationResult.status == "fail",
            )
        ).scalar() or 0

        items.append({
            "id": str(inv.id),
            "invoice_number": inv.invoice_number,
            "vendor_name": inv.vendor_name,
            "invoice_date": inv.invoice_date.isoformat() if inv.invoice_date else None,
            "total_amount": float(inv.total_amount) if inv.total_amount else 0,
            "currency": inv.currency,
            "status": inv.status.value if inv.status else "unknown",
            "processing_status": inv.processing_status.value if inv.processing_status else None,
            "risk_score": inv.risk_score,
            "risk_level": inv.risk_level.value if inv.risk_level else None,
            "is_duplicate": inv.is_duplicate,
            "has_po_match": inv.matched_po_id is not None,
            "validation_errors": val_count,
            "created_at": inv.created_at.isoformat() if inv.created_at else None,
            "file_name": inv.file_name,
        })

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size if page_size else 1,
    }


def get_vendor_report(db: Session, company_id: uuid.UUID) -> List[Dict[str, Any]]:
    """Vendor risk and spending summary."""
    vendors = db.execute(
        select(Vendor).where(Vendor.company_id == company_id).order_by(Vendor.name)
    ).scalars().all()

    result = []
    for v in vendors:
        inv_count = db.execute(
            select(func.count(Invoice.id)).where(
                Invoice.company_id == company_id, Invoice.vendor_id == v.id
            )
        ).scalar() or 0

        total_spent = db.execute(
            select(func.coalesce(func.sum(Invoice.total_amount), 0)).where(
                Invoice.company_id == company_id, Invoice.vendor_id == v.id
            )
        ).scalar() or 0

        result.append({
            "id": str(v.id),
            "name": v.name,
            "address": v.address,
            "tax_id": v.tax_id,
            "invoice_count": inv_count,
            "total_spent": float(total_spent),
            "risk_score": v.risk_score,
            "risk_level": v.risk_level.value if v.risk_level else None,
            "is_active": v.is_active,
        })

    return result


def get_match_report(
    db: Session, company_id: uuid.UUID, invoice_id: uuid.UUID
) -> Optional[Dict[str, Any]]:
    """Detailed PO-Invoice match comparison for a specific invoice."""
    invoice = db.execute(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.company_id == company_id)
    ).scalar_one_or_none()

    if not invoice:
        return None

    matches = db.execute(
        select(MatchResult).where(MatchResult.invoice_id == invoice_id)
    ).scalars().all()

    return {
        "invoice_id": str(invoice.id),
        "invoice_number": invoice.invoice_number,
        "po_id": str(invoice.matched_po_id) if invoice.matched_po_id else None,
        "po_reference": invoice.po_reference,
        "comparisons": [
            {
                "field_name": m.field_name,
                "po_value": m.po_value,
                "invoice_value": m.invoice_value,
                "match_status": m.match_status.value if m.match_status else "unknown",
                "difference": m.difference,
                "explanation": m.explanation,
            }
            for m in matches
        ],
    }


def get_audit_logs(
    db: Session,
    company_id: uuid.UUID,
    page: int = 1,
    page_size: int = 50,
    action: Optional[str] = None,
) -> Dict[str, Any]:
    """Paginated audit logs for a company."""
    query = select(AuditLog).where(AuditLog.company_id == company_id)
    if action:
        query = query.where(AuditLog.action == action)

    total = db.execute(
        select(func.count()).select_from(query.subquery())
    ).scalar() or 0

    logs = db.execute(
        query.order_by(desc(AuditLog.created_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars().all()

    items = [
        {
            "id": str(log.id),
            "user_id": str(log.user_id) if log.user_id else None,
            "action": log.action,
            "entity_type": log.entity_type,
            "entity_id": str(log.entity_id) if log.entity_id else None,
            "details": log.details,
            "ip_address": log.ip_address,
            "created_at": log.created_at.isoformat() if log.created_at else None,
        }
        for log in logs
    ]

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size if page_size else 1,
    }


def generate_csv_export(
    db: Session,
    company_id: uuid.UUID,
    report_type: str = "invoices",
) -> str:
    """Generate a CSV string for export."""
    output = io.StringIO()

    if report_type == "invoices":
        writer = csv.writer(output)
        writer.writerow([
            "Invoice Number", "Vendor", "Date", "Amount", "Currency",
            "Status", "Risk Level", "Risk Score", "Is Duplicate", "PO Reference",
        ])

        invoices = db.execute(
            select(Invoice).where(Invoice.company_id == company_id)
            .order_by(desc(Invoice.created_at))
        ).scalars().all()

        for inv in invoices:
            writer.writerow([
                inv.invoice_number,
                inv.vendor_name or "",
                inv.invoice_date.isoformat() if inv.invoice_date else "",
                float(inv.total_amount) if inv.total_amount else 0,
                inv.currency or "USD",
                inv.status.value if inv.status else "",
                inv.risk_level.value if inv.risk_level else "",
                inv.risk_score or 0,
                inv.is_duplicate,
                inv.po_reference or "",
            ])

    elif report_type == "vendors":
        writer = csv.writer(output)
        writer.writerow(["Vendor Name", "Address", "Tax ID", "Risk Level", "Risk Score", "Active"])

        vendors = db.execute(
            select(Vendor).where(Vendor.company_id == company_id)
        ).scalars().all()

        for v in vendors:
            writer.writerow([
                v.name, v.address or "", v.tax_id or "",
                v.risk_level.value if v.risk_level else "",
                v.risk_score or 0, v.is_active,
            ])

    return output.getvalue()
