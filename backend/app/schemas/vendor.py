from datetime import datetime
from decimal import Decimal
from typing import List, Optional
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.vendor import RiskLevel


class VendorBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    address: Optional[str] = None
    tax_id: Optional[str] = Field(None, max_length=100)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(None, max_length=50)
    contact_person: Optional[str] = Field(None, max_length=255)
    payment_terms: Optional[str] = Field(None, max_length=100)


class VendorCreate(VendorBase):
    pass


class VendorUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    address: Optional[str] = None
    tax_id: Optional[str] = Field(None, max_length=100)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(None, max_length=50)
    contact_person: Optional[str] = Field(None, max_length=255)
    payment_terms: Optional[str] = Field(None, max_length=100)
    is_active: Optional[bool] = None


class VendorResponse(VendorBase):
    id: uuid.UUID
    company_id: uuid.UUID
    is_active: bool
    total_invoices: int
    total_amount: Decimal
    risk_score: Optional[float] = None
    risk_level: Optional[RiskLevel] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class VendorListResponse(BaseModel):
    items: List[VendorResponse]
    total: int
    page: int
    size: int
    pages: int
