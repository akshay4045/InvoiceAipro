from datetime import datetime
from typing import Any, Dict, List, Optional
import uuid

from pydantic import BaseModel, ConfigDict

from app.models.audit import ReviewAction


class AuditLogResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    user_id: Optional[uuid.UUID] = None
    action: str
    entity_type: str
    entity_id: Optional[str] = None
    details: Optional[Dict[str, Any]] = None
    ip_address: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ReviewHistoryResponse(BaseModel):
    id: uuid.UUID
    invoice_id: uuid.UUID
    user_id: Optional[uuid.UUID] = None
    field_name: str
    old_value: Optional[str] = None
    new_value: Optional[str] = None
    action: ReviewAction
    notes: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AuditLogListResponse(BaseModel):
    items: List[AuditLogResponse]
    total: int
    page: int
    size: int
    pages: int


class ReviewHistoryListResponse(BaseModel):
    items: List[ReviewHistoryResponse]
    total: int
    page: int
    size: int
    pages: int
