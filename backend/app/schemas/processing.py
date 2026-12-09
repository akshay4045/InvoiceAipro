from datetime import datetime
from typing import Any, Dict, Optional
import uuid

from pydantic import BaseModel, ConfigDict

from app.models.processing import (
    MatchStatus,
    ValidationSeverity,
    ValidationStatus,
)
from app.models.vendor import RiskLevel


class OCRResultResponse(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    page_number: int
    raw_text: str
    confidence: Optional[float] = None
    engine: str
    processing_time: Optional[float] = None
    metadata_json: Optional[Dict[str, Any]] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ValidationResultResponse(BaseModel):
    id: uuid.UUID
    invoice_id: uuid.UUID
    rule_id: str
    rule_name: str
    status: ValidationStatus
    field_name: Optional[str] = None
    expected_value: Optional[str] = None
    actual_value: Optional[str] = None
    difference: Optional[str] = None
    explanation: Optional[str] = None
    severity: ValidationSeverity
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MatchResultResponse(BaseModel):
    id: uuid.UUID
    invoice_id: uuid.UUID
    po_id: uuid.UUID
    field_name: str
    po_value: Optional[str] = None
    invoice_value: Optional[str] = None
    match_status: MatchStatus
    difference: Optional[str] = None
    explanation: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DuplicateResultResponse(BaseModel):
    id: uuid.UUID
    invoice_id: uuid.UUID
    duplicate_invoice_id: Optional[uuid.UUID] = None
    signal_type: str
    signal_details: Optional[Dict[str, Any]] = None
    confidence_score: float
    is_confirmed: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RiskResultResponse(BaseModel):
    id: uuid.UUID
    invoice_id: uuid.UUID
    vendor_id: Optional[uuid.UUID] = None
    risk_score: float
    risk_level: RiskLevel
    signal_name: str
    signal_weight: float
    signal_value: Optional[str] = None
    explanation: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
