"""Dashboard, Reports, and Audit Log API endpoints for InvoiceAI Pro."""

from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_active_user
from app.models.user import User
from app.services.dashboard_service import (
    get_dashboard_metrics,
    get_invoice_volume_over_time,
    get_risk_distribution,
    get_vendor_summary,
)
from app.services.report_service import (
    generate_csv_export,
    get_audit_logs,
    get_invoice_report,
    get_match_report,
    get_vendor_report,
)

dashboard_router = APIRouter(prefix="/dashboard", tags=["Dashboard"])
reports_router = APIRouter(prefix="/reports", tags=["Reports"])
audit_router = APIRouter(prefix="/audit", tags=["Audit"])


# ===== Dashboard =====

@dashboard_router.get("/metrics")
def dashboard_metrics(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Get dashboard KPI metrics."""
    return get_dashboard_metrics(db, current_user.company_id)


@dashboard_router.get("/volume")
def invoice_volume(
    days: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Get invoice volume over time."""
    return get_invoice_volume_over_time(db, current_user.company_id, days)


@dashboard_router.get("/risk-distribution")
def risk_dist(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Get risk distribution counts."""
    return get_risk_distribution(db, current_user.company_id)


@dashboard_router.get("/vendors")
@dashboard_router.get("/vendor-summary")
def vendor_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Get vendor summary data."""
    return get_vendor_summary(db, current_user.company_id)


# ===== Reports =====

@reports_router.get("/invoices")
def invoice_report(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[str] = None,
    vendor_name: Optional[str] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Get paginated invoice report."""
    return get_invoice_report(
        db, current_user.company_id,
        page=page, page_size=page_size,
        status=status, vendor_name=vendor_name, search=search,
    )


@reports_router.get("/vendors")
def vendor_report(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Get vendor risk/spending report."""
    return get_vendor_report(db, current_user.company_id)


@reports_router.get("/match/{invoice_id}")
def match_report(
    invoice_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Get PO-Invoice match report."""
    result = get_match_report(db, current_user.company_id, invoice_id)
    if not result:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return result


@reports_router.get("/export/{report_type}")
def export_csv(
    report_type: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Export report as CSV."""
    if report_type not in ("invoices", "vendors"):
        raise HTTPException(status_code=400, detail="Invalid report type")

    csv_content = generate_csv_export(db, current_user.company_id, report_type)

    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={report_type}_report.csv"},
    )


# ===== Audit =====

@audit_router.get("/logs")
def audit_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    action: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Get paginated audit logs."""
    return get_audit_logs(
        db, current_user.company_id,
        page=page, page_size=page_size, action=action,
    )
