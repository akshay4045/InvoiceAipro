from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.models.purchase_order import POStatus


class POLineItemBase(BaseModel):
    line_number: int
    item_code: Optional[str] = None
    description: str
    quantity: Decimal = Field(default=Decimal("1.0000"))
    unit_of_measure: Optional[str] = None
    unit_price: Decimal
    tax_amount: Optional[Decimal] = Decimal("0.00")
    tax_rate: Optional[Decimal] = None
    discount: Optional[Decimal] = Decimal("0.00")
    line_total: Decimal


class POLineItemResponse(POLineItemBase):
    id: uuid.UUID
    po_id: uuid.UUID
    confidence_score: Optional[float] = None
    raw_text: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class POResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    vendor_id: Optional[uuid.UUID] = None
    po_number: str
    po_date: Optional[date] = None
    vendor_name: Optional[str] = None
    buyer_name: Optional[str] = None
    currency: str = "USD"
    subtotal: Optional[Decimal] = None
    tax_amount: Optional[Decimal] = None
    total_amount: Optional[Decimal] = None
    status: POStatus
    notes: Optional[str] = None
    file_path: Optional[str] = None
    file_name: Optional[str] = None
    file_hash: Optional[str] = None
    page_count: Optional[int] = None
    ocr_confidence: Optional[float] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PODetailResponse(POResponse):
    raw_text: Optional[str] = None
    extracted_data: Optional[Dict[str, Any]] = None
    line_items: List[POLineItemResponse] = []


class POUploadResponse(BaseModel):
    id: uuid.UUID
    po_number: str
    status: POStatus
    file_name: str
    message: str = "Purchase order uploaded successfully"


class POListResponse(BaseModel):
    items: List[POResponse]
    total: int
    page: int
    size: int
    pages: int
