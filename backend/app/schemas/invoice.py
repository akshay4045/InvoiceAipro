from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.models.invoice import InvoiceStatus, ProcessingStatus
from app.models.vendor import RiskLevel


# Line Item Schemas
class LineItemBase(BaseModel):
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


class InvoiceLineItemResponse(LineItemBase):
    id: uuid.UUID
    invoice_id: uuid.UUID
    confidence_score: Optional[float] = None
    raw_text: Optional[str] = None
    is_verified: bool
    verified_by: Optional[uuid.UUID] = None
    verified_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class LineItemUpdateRequest(BaseModel):
    id: Optional[uuid.UUID] = None
    line_number: Optional[int] = None
    item_code: Optional[str] = None
    description: Optional[str] = None
    quantity: Optional[Decimal] = None
    unit_of_measure: Optional[str] = None
    unit_price: Optional[Decimal] = None
    tax_amount: Optional[Decimal] = None
    tax_rate: Optional[Decimal] = None
    discount: Optional[Decimal] = None
    line_total: Optional[Decimal] = None
    is_verified: Optional[bool] = None


# Invoice Schemas
class InvoiceResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    vendor_id: Optional[uuid.UUID] = None
    matched_po_id: Optional[uuid.UUID] = None
    invoice_number: str
    invoice_date: Optional[date] = None
    due_date: Optional[date] = None
    po_reference: Optional[str] = None
    vendor_name: Optional[str] = None
    vendor_address: Optional[str] = None
    vendor_tax_id: Optional[str] = None
    buyer_name: Optional[str] = None
    buyer_address: Optional[str] = None
    buyer_tax_id: Optional[str] = None
    currency: str = "USD"
    payment_terms: Optional[str] = None
    subtotal: Optional[Decimal] = None
    tax_amount: Optional[Decimal] = None
    discount_amount: Optional[Decimal] = None
    shipping_amount: Optional[Decimal] = None
    total_amount: Optional[Decimal] = None
    amount_due: Optional[Decimal] = None
    status: InvoiceStatus
    processing_status: ProcessingStatus
    file_path: Optional[str] = None
    file_name: Optional[str] = None
    file_hash: Optional[str] = None
    file_size: Optional[int] = None
    mime_type: Optional[str] = None
    page_count: Optional[int] = None
    ocr_confidence: Optional[float] = None
    extraction_confidence: Optional[float] = None
    is_duplicate: bool
    duplicate_of_id: Optional[uuid.UUID] = None
    duplicate_score: Optional[float] = None
    risk_score: Optional[float] = None
    risk_level: Optional[RiskLevel] = None
    reviewed_by: Optional[uuid.UUID] = None
    reviewed_at: Optional[datetime] = None
    review_notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class InvoiceDetailResponse(InvoiceResponse):
    raw_text: Optional[str] = None
    extracted_data: Optional[Dict[str, Any]] = None
    normalized_data: Optional[Dict[str, Any]] = None
    line_items: List[InvoiceLineItemResponse] = []


class InvoiceUploadResponse(BaseModel):
    id: uuid.UUID
    invoice_number: str
    status: InvoiceStatus
    processing_status: ProcessingStatus
    file_name: str
    message: str = "Invoice uploaded successfully and queued for processing"


class InvoiceUpdateRequest(BaseModel):
    invoice_number: Optional[str] = None
    invoice_date: Optional[date] = None
    due_date: Optional[date] = None
    po_reference: Optional[str] = None
    vendor_name: Optional[str] = None
    vendor_address: Optional[str] = None
    vendor_tax_id: Optional[str] = None
    buyer_name: Optional[str] = None
    buyer_address: Optional[str] = None
    buyer_tax_id: Optional[str] = None
    currency: Optional[str] = None
    payment_terms: Optional[str] = None
    subtotal: Optional[Decimal] = None
    tax_amount: Optional[Decimal] = None
    discount_amount: Optional[Decimal] = None
    shipping_amount: Optional[Decimal] = None
    total_amount: Optional[Decimal] = None
    amount_due: Optional[Decimal] = None
    status: Optional[InvoiceStatus] = None
    review_notes: Optional[str] = None
    line_items: Optional[List[LineItemUpdateRequest]] = None


class InvoiceListResponse(BaseModel):
    items: List[InvoiceResponse]
    total: int
    page: int
    size: int
    pages: int
