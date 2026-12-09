"""Vendor API endpoints for InvoiceAI Pro."""

from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func, desc
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_active_user
from app.models.invoice import Invoice
from app.models.user import User
from app.models.vendor import Vendor, RiskLevel

router = APIRouter(prefix="/vendors", tags=["Vendors"])


@router.get("")
def list_vendors(
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """List all vendors for the current company."""
    query = select(Vendor).where(Vendor.company_id == current_user.company_id)
    if search:
        query = query.where(Vendor.name.ilike(f"%{search}%"))

    vendors = db.execute(query.order_by(Vendor.name)).scalars().all()

    items = []
    for v in vendors:
        inv_count = db.execute(
            select(func.count(Invoice.id)).where(
                Invoice.vendor_id == v.id,
                Invoice.company_id == current_user.company_id,
            )
        ).scalar() or 0

        total_amt = db.execute(
            select(func.coalesce(func.sum(Invoice.total_amount), 0)).where(
                Invoice.vendor_id == v.id,
                Invoice.company_id == current_user.company_id,
            )
        ).scalar() or 0

        items.append({
            "id": str(v.id),
            "name": v.name,
            "address": v.address,
            "tax_id": v.tax_id,
            "email": v.email,
            "phone": v.phone,
            "contact_person": v.contact_person,
            "payment_terms": v.payment_terms,
            "is_active": v.is_active,
            "invoice_count": inv_count,
            "total_invoices": inv_count,
            "total_amount": float(total_amt),
            "risk_score": v.risk_score,
            "risk_level": v.risk_level.value if v.risk_level else None,
        })

    return {"items": items, "total": len(items)}


@router.get("/{vendor_id}")
def get_vendor(
    vendor_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Get vendor detail."""
    vendor = db.execute(
        select(Vendor).where(
            Vendor.id == vendor_id,
            Vendor.company_id == current_user.company_id,
        )
    ).scalar_one_or_none()

    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found")

    invoices = db.execute(
        select(Invoice).where(
            Invoice.vendor_id == vendor_id,
            Invoice.company_id == current_user.company_id,
        ).order_by(desc(Invoice.created_at)).limit(20)
    ).scalars().all()

    return {
        "id": str(vendor.id),
        "name": vendor.name,
        "address": vendor.address,
        "tax_id": vendor.tax_id,
        "email": vendor.email,
        "phone": vendor.phone,
        "contact_person": vendor.contact_person,
        "payment_terms": vendor.payment_terms,
        "is_active": vendor.is_active,
        "risk_score": vendor.risk_score,
        "risk_level": vendor.risk_level.value if vendor.risk_level else None,
        "invoices": [
            {
                "id": str(inv.id),
                "invoice_number": inv.invoice_number,
                "total_amount": float(inv.total_amount) if inv.total_amount else 0,
                "status": inv.status.value if inv.status else "unknown",
                "invoice_date": inv.invoice_date.isoformat() if inv.invoice_date else None,
                "risk_score": inv.risk_score,
            }
            for inv in invoices
        ],
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_vendor(
    body: dict,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Create a new vendor."""
    vendor = Vendor(
        id=uuid.uuid4(),
        company_id=current_user.company_id,
        name=body.get("name", ""),
        address=body.get("address"),
        tax_id=body.get("tax_id"),
        email=body.get("email"),
        phone=body.get("phone"),
        contact_person=body.get("contact_person"),
        payment_terms=body.get("payment_terms"),
    )
    db.add(vendor)
    db.commit()
    return {"id": str(vendor.id), "name": vendor.name, "message": "Vendor created"}


@router.put("/{vendor_id}")
def update_vendor(
    vendor_id: uuid.UUID,
    body: dict,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Update a vendor."""
    vendor = db.execute(
        select(Vendor).where(
            Vendor.id == vendor_id,
            Vendor.company_id == current_user.company_id,
        )
    ).scalar_one_or_none()

    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found")

    for field in ["name", "address", "tax_id", "email", "phone", "contact_person", "payment_terms"]:
        if field in body:
            setattr(vendor, field, body[field])

    db.commit()
    return {"id": str(vendor.id), "message": "Vendor updated"}
