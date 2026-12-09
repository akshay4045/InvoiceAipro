import enum
from typing import TYPE_CHECKING, Any, Dict, Optional
import uuid

from sqlalchemy import (
    Boolean,
    Enum as SAEnum,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin
from app.models.vendor import RiskLevel

if TYPE_CHECKING:
    from app.models.document import DocumentStore
    from app.models.invoice import Invoice
    from app.models.purchase_order import PurchaseOrder
    from app.models.vendor import Vendor


class ValidationStatus(str, enum.Enum):
    """Validation rule execution outcome."""
    PASS = "pass"
    FAIL = "fail"
    WARNING = "warning"
    SKIP = "skip"


class ValidationSeverity(str, enum.Enum):
    """Validation issue severity level."""
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class MatchStatus(str, enum.Enum):
    """2-way / 3-way reconciliation match status."""
    MATCH = "match"
    MISMATCH = "mismatch"
    REVIEW = "review"
    UNKNOWN = "unknown"


class OCRResult(Base, TimestampMixin):
    """Raw OCR text and page-level metadata."""

    __tablename__ = "ocr_results"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    page_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    raw_text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    confidence: Mapped[Optional[float]] = mapped_column(
        Float,
        nullable=True,
    )
    engine: Mapped[str] = mapped_column(
        String(50),
        default="paddleocr",
        nullable=False,
    )
    processing_time: Mapped[Optional[float]] = mapped_column(
        Float,
        nullable=True,
    )
    metadata_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON,
        nullable=True,
    )

    # Relationships
    document: Mapped["DocumentStore"] = relationship(
        "DocumentStore",
        back_populates="ocr_results",
    )

    def __repr__(self) -> str:
        return f"<OCRResult doc={self.document_id} page={self.page_number} conf={self.confidence}>"


class ValidationResult(Base, TimestampMixin):
    """Deterministic validation rule outcome for an invoice."""

    __tablename__ = "validation_results"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("invoices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rule_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )
    rule_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    status: Mapped[ValidationStatus] = mapped_column(
        SAEnum(ValidationStatus, native_enum=False, length=50),
        nullable=False,
        index=True,
    )
    field_name: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
    )
    expected_value: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    actual_value: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    difference: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    explanation: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    severity: Mapped[ValidationSeverity] = mapped_column(
        SAEnum(ValidationSeverity, native_enum=False, length=50),
        default=ValidationSeverity.ERROR,
        nullable=False,
        index=True,
    )

    # Relationships
    invoice: Mapped["Invoice"] = relationship(
        "Invoice",
        back_populates="validation_results",
    )

    def __repr__(self) -> str:
        return f"<ValidationResult {self.rule_id}: {self.status.value}>"


class MatchResult(Base, TimestampMixin):
    """Reconciliation result between an invoice and a purchase order."""

    __tablename__ = "match_results"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("invoices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    po_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("purchase_orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    field_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    po_value: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    invoice_value: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    match_status: Mapped[MatchStatus] = mapped_column(
        SAEnum(MatchStatus, native_enum=False, length=50),
        nullable=False,
        index=True,
    )
    difference: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    explanation: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )

    # Relationships
    invoice: Mapped["Invoice"] = relationship(
        "Invoice",
        back_populates="match_results",
    )
    purchase_order: Mapped["PurchaseOrder"] = relationship(
        "PurchaseOrder",
        back_populates="match_results",
    )

    def __repr__(self) -> str:
        return f"<MatchResult field={self.field_name} status={self.match_status.value}>"


class DuplicateResult(Base, TimestampMixin):
    """Duplicate invoice detection signal and confidence match."""

    __tablename__ = "duplicate_results"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("invoices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    duplicate_invoice_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid,
        ForeignKey("invoices.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    signal_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )
    signal_details: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON,
        nullable=True,
    )
    confidence_score: Mapped[float] = mapped_column(
        Float,
        nullable=False,
    )
    is_confirmed: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    # Relationships
    invoice: Mapped["Invoice"] = relationship(
        "Invoice",
        foreign_keys=[invoice_id],
        back_populates="duplicate_results",
    )
    duplicate_invoice: Mapped[Optional["Invoice"]] = relationship(
        "Invoice",
        foreign_keys=[duplicate_invoice_id],
    )

    def __repr__(self) -> str:
        return f"<DuplicateResult signal={self.signal_type} conf={self.confidence_score}>"


class RiskResult(Base, TimestampMixin):
    """Risk indicators and anomaly signals evaluated for an invoice."""

    __tablename__ = "risk_results"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("invoices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    vendor_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid,
        ForeignKey("vendors.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    risk_score: Mapped[float] = mapped_column(
        Float,
        nullable=False,
    )
    risk_level: Mapped[RiskLevel] = mapped_column(
        SAEnum(RiskLevel, native_enum=False, length=50),
        nullable=False,
        index=True,
    )
    signal_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    signal_weight: Mapped[float] = mapped_column(
        Float,
        default=1.0,
        nullable=False,
    )
    signal_value: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    explanation: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )

    # Relationships
    invoice: Mapped["Invoice"] = relationship(
        "Invoice",
        back_populates="risk_results",
    )
    vendor: Mapped[Optional["Vendor"]] = relationship(
        "Vendor",
        back_populates="risk_results",
    )

    def __repr__(self) -> str:
        return f"<RiskResult {self.signal_name} (Level: {self.risk_level.value})>"
