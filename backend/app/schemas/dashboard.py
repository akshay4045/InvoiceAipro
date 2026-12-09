from decimal import Decimal
from typing import Dict, List, Optional
import uuid

from pydantic import BaseModel

from app.models.vendor import RiskLevel


class DashboardMetrics(BaseModel):
    total_invoices: int = 0
    total_amount: Decimal = Decimal("0.00")
    pending_review: int = 0
    approved_invoices: int = 0
    rejected_invoices: int = 0
    duplicate_detected: int = 0
    high_risk_invoices: int = 0
    po_match_rate: float = 0.0  # percentage 0.0 - 100.0
    avg_processing_time_seconds: float = 0.0


class InvoiceVolumeData(BaseModel):
    date: str
    count: int
    amount: Decimal
    status_breakdown: Dict[str, int] = {}


class RiskDistribution(BaseModel):
    low: int = 0
    medium: int = 0
    high: int = 0
    critical: int = 0


class VendorSummary(BaseModel):
    vendor_id: uuid.UUID
    vendor_name: str
    total_invoices: int
    total_spend: Decimal
    risk_level: Optional[RiskLevel] = None
    risk_score: Optional[float] = None


class DashboardOverviewResponse(BaseModel):
    metrics: DashboardMetrics
    volume_trend: List[InvoiceVolumeData] = []
    risk_distribution: RiskDistribution
    top_vendors: List[VendorSummary] = []
