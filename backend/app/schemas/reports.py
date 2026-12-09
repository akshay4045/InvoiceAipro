from datetime import date
from decimal import Decimal
from typing import List, Optional
import uuid

from pydantic import BaseModel

from app.models.invoice import InvoiceStatus
from app.models.processing import MatchStatus
from app.models.vendor import RiskLevel


class ReportFilters(BaseModel):
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    vendor_id: Optional[uuid.UUID] = None
    status: Optional[InvoiceStatus] = None
    risk_level: Optional[RiskLevel] = None
    min_amount: Optional[Decimal] = None
    max_amount: Optional[Decimal] = None


class InvoiceReportItem(BaseModel):
    id: uuid.UUID
    invoice_number: str
    invoice_date: Optional[date] = None
    vendor_name: Optional[str] = None
    total_amount: Optional[Decimal] = None
    status: InvoiceStatus
    risk_level: Optional[RiskLevel] = None
    po_reference: Optional[str] = None
    match_status: Optional[str] = None


class InvoiceReportResponse(BaseModel):
    filters: ReportFilters
    total_count: int
    total_amount: Decimal
    items: List[InvoiceReportItem]


class VendorReportItem(BaseModel):
    vendor_id: uuid.UUID
    vendor_name: str
    invoice_count: int
    total_amount: Decimal
    average_invoice_value: Decimal
    risk_level: Optional[RiskLevel] = None


class VendorReportResponse(BaseModel):
    total_vendors: int
    total_spend: Decimal
    items: List[VendorReportItem]


class MatchReportItem(BaseModel):
    invoice_id: uuid.UUID
    invoice_number: str
    po_id: Optional[uuid.UUID] = None
    po_number: Optional[str] = None
    vendor_name: Optional[str] = None
    invoice_amount: Optional[Decimal] = None
    po_amount: Optional[Decimal] = None
    amount_diff: Optional[Decimal] = None
    match_status: Optional[MatchStatus] = None


class MatchReportResponse(BaseModel):
    total_checked: int
    total_matched: int
    total_mismatched: int
    match_accuracy_rate: float
    items: List[MatchReportItem]
