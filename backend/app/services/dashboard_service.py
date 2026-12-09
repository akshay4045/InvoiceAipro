"""Dashboard metrics service for InvoiceAI Pro.

All metrics are database-backed — no fake or hardcoded data.
"""

from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select, case, and_
from sqlalchemy.orm import Session

from app.models.invoice import Invoice, InvoiceStatus, ProcessingStatus
from app.models.purchase_order import PurchaseOrder
from app.models.vendor import Vendor, RiskLevel

logger = logging.getLogger(__name__)


def get_dashboard_metrics(db: Session, company_id: uuid.UUID) -> Dict[str, Any]:
    """Return top-level KPI metrics for the dashboard."""
    total_invoices = db.execute(
        select(func.count(Invoice.id)).where(Invoice.company_id == company_id)
    ).scalar() or 0

    total_pos = db.execute(
        select(func.count(PurchaseOrder.id)).where(PurchaseOrder.company_id == company_id)
    ).scalar() or 0

    total_vendors = db.execute(
        select(func.count(Vendor.id)).where(Vendor.company_id == company_id)
    ).scalar() or 0

    total_amount = db.execute(
        select(func.coalesce(func.sum(Invoice.total_amount), 0))
        .where(Invoice.company_id == company_id)
    ).scalar() or 0

    pending_review = db.execute(
        select(func.count(Invoice.id)).where(
            Invoice.company_id == company_id,
            Invoice.status.in_([
                InvoiceStatus.EXTRACTED,
                InvoiceStatus.VALIDATED,
                InvoiceStatus.MATCHED,
            ]),
        )
    ).scalar() or 0

    matched_count = db.execute(
        select(func.count(Invoice.id)).where(
            Invoice.company_id == company_id,
            Invoice.matched_po_id.isnot(None),
        )
    ).scalar() or 0

    approved_count = db.execute(
        select(func.count(Invoice.id)).where(
            Invoice.company_id == company_id,
            Invoice.status == InvoiceStatus.APPROVED,
        )
    ).scalar() or 0

    rejected_count = db.execute(
        select(func.count(Invoice.id)).where(
            Invoice.company_id == company_id,
            Invoice.status == InvoiceStatus.REJECTED,
        )
    ).scalar() or 0

    duplicate_count = db.execute(
        select(func.count(Invoice.id)).where(
            Invoice.company_id == company_id,
            Invoice.is_duplicate == True,
        )
    ).scalar() or 0

    # Recent invoices
    recent_rows = db.execute(
        select(Invoice)
        .where(Invoice.company_id == company_id)
        .order_by(Invoice.created_at.desc())
        .limit(10)
    ).scalars().all()

    recent_invoices = [
        {
            "id": str(inv.id),
            "invoice_number": inv.invoice_number,
            "vendor_name": inv.vendor_name,
            "total_amount": float(inv.total_amount) if inv.total_amount else 0,
            "status": inv.status.value if inv.status else "unknown",
            "risk_level": inv.risk_level.value if inv.risk_level else None,
            "risk_score": inv.risk_score,
            "created_at": inv.created_at.isoformat() if inv.created_at else None,
            "invoice_date": inv.invoice_date.isoformat() if inv.invoice_date else None,
        }
        for inv in recent_rows
    ]

    return {
        "total_invoices": total_invoices,
        "total_purchase_orders": total_pos,
        "total_vendors": total_vendors,
        "total_invoice_amount": float(total_amount),
        "pending_review": pending_review,
        "pending_review_count": pending_review,
        "matched_count": matched_count,
        "approved_count": approved_count,
        "rejected_count": rejected_count,
        "duplicate_count": duplicate_count,
        "recent_invoices": recent_invoices,
    }


def get_invoice_volume_over_time(
    db: Session, company_id: uuid.UUID, days: int = 30
) -> List[Dict[str, Any]]:
    """Return daily invoice counts and totals for the past N days."""
    start_date = datetime.now(timezone.utc) - timedelta(days=days)

    rows = db.execute(
        select(
            func.date(Invoice.created_at).label("day"),
            func.count(Invoice.id).label("count"),
            func.coalesce(func.sum(Invoice.total_amount), 0).label("total"),
        )
        .where(Invoice.company_id == company_id, Invoice.created_at >= start_date)
        .group_by(func.date(Invoice.created_at))
        .order_by(func.date(Invoice.created_at))
    ).all()

    return [
        {"date": str(row.day), "count": row.count, "total": float(row.total)}
        for row in rows
    ]


def get_risk_distribution(db: Session, company_id: uuid.UUID) -> Dict[str, int]:
    """Return counts of invoices by risk level."""
    low = db.execute(
        select(func.count(Invoice.id)).where(
            Invoice.company_id == company_id,
            Invoice.risk_level == RiskLevel.LOW,
        )
    ).scalar() or 0

    medium = db.execute(
        select(func.count(Invoice.id)).where(
            Invoice.company_id == company_id,
            Invoice.risk_level == RiskLevel.MEDIUM,
        )
    ).scalar() or 0

    high = db.execute(
        select(func.count(Invoice.id)).where(
            Invoice.company_id == company_id,
            Invoice.risk_level == RiskLevel.HIGH,
        )
    ).scalar() or 0

    unscored = db.execute(
        select(func.count(Invoice.id)).where(
            Invoice.company_id == company_id,
            Invoice.risk_level.is_(None),
        )
    ).scalar() or 0

    return {"low": low, "medium": medium, "high": high, "unscored": unscored}


def get_vendor_summary(db: Session, company_id: uuid.UUID) -> List[Dict[str, Any]]:
    """Return summary stats per vendor."""
    vendors = db.execute(
        select(Vendor).where(Vendor.company_id == company_id).order_by(Vendor.name)
    ).scalars().all()

    result = []
    for v in vendors:
        inv_count = db.execute(
            select(func.count(Invoice.id)).where(
                Invoice.company_id == company_id,
                Invoice.vendor_id == v.id,
            )
        ).scalar() or 0

        total_amt = db.execute(
            select(func.coalesce(func.sum(Invoice.total_amount), 0)).where(
                Invoice.company_id == company_id,
                Invoice.vendor_id == v.id,
            )
        ).scalar() or 0

        result.append({
            "id": str(v.id),
            "name": v.name,
            "invoice_count": inv_count,
            "total_amount": float(total_amt),
            "risk_score": v.risk_score,
            "risk_level": v.risk_level.value if v.risk_level else None,
        })

    return result
