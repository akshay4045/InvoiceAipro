"""Purchase Order API endpoints for InvoiceAI Pro."""

from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import select, func, desc
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_active_user
from app.models.purchase_order import PurchaseOrder, POLineItem, POStatus
from app.models.user import User
from app.services.ocr.file_handler import save_upload, validate_file
from app.services.po_service import process_uploaded_po

router = APIRouter(prefix="/purchase-orders", tags=["Purchase Orders"])


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_po(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Upload and process a purchase order document."""
    try:
        validate_file(file)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    try:
        saved = await save_upload(
            file=file,
            company_id=str(current_user.company_id),
            doc_type="purchase_orders",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"File upload failed: {e}")

    po = process_uploaded_po(
        db=db,
        file_path=saved["file_path"],
        file_name=saved["original_name"],
        company_id=current_user.company_id,
        user_id=current_user.id,
    )

    return {
        "id": str(po.id),
        "po_number": po.po_number,
        "vendor_name": po.vendor_name,
        "status": po.status.value if po.status else "unknown",
        "total_amount": float(po.total_amount) if po.total_amount else None,
        "message": "Purchase order uploaded and processed",
    }


@router.get("")
def list_pos(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """List purchase orders for the current company."""
    query = select(PurchaseOrder).where(PurchaseOrder.company_id == current_user.company_id)

    if search:
        query = query.where(
            PurchaseOrder.po_number.ilike(f"%{search}%")
            | PurchaseOrder.vendor_name.ilike(f"%{search}%")
        )

    total = db.execute(select(func.count()).select_from(query.subquery())).scalar() or 0

    pos = db.execute(
        query.order_by(desc(PurchaseOrder.created_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars().all()

    return {
        "items": [
            {
                "id": str(po.id),
                "po_number": po.po_number,
                "vendor_name": po.vendor_name,
                "po_date": po.po_date.isoformat() if po.po_date else None,
                "total_amount": float(po.total_amount) if po.total_amount else 0,
                "currency": po.currency,
                "status": po.status.value if po.status else "unknown",
                "created_at": po.created_at.isoformat() if po.created_at else None,
            }
            for po in pos
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/{po_id}")
def get_po(
    po_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Get purchase order detail."""
    po = db.execute(
        select(PurchaseOrder).where(
            PurchaseOrder.id == po_id,
            PurchaseOrder.company_id == current_user.company_id,
        )
    ).scalar_one_or_none()

    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found")

    items = db.execute(
        select(POLineItem).where(POLineItem.po_id == po_id)
        .order_by(POLineItem.line_number)
    ).scalars().all()

    return {
        "id": str(po.id),
        "po_number": po.po_number,
        "vendor_name": po.vendor_name,
        "buyer_name": po.buyer_name,
        "po_date": po.po_date.isoformat() if po.po_date else None,
        "currency": po.currency,
        "subtotal": float(po.subtotal) if po.subtotal else None,
        "tax_amount": float(po.tax_amount) if po.tax_amount else None,
        "total_amount": float(po.total_amount) if po.total_amount else None,
        "status": po.status.value if po.status else "unknown",
        "file_name": po.file_name,
        "line_items": [
            {
                "id": str(item.id),
                "line_number": item.line_number,
                "description": item.description,
                "quantity": float(item.quantity),
                "unit_price": float(item.unit_price),
                "line_total": float(item.line_total),
                "item_code": item.item_code,
            }
            for item in items
        ],
    }
