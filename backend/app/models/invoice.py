from datetime import date, datetime
from decimal import Decimal
import enum
from typing import TYPE_CHECKING, Any, Dict, List, Optional
import uuid

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum as SAEnum,
    Float,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin
from app.models.vendor import RiskLevel

if TYPE_CHECKING:
    from app.models.company import Company
    from app.models.vendor import Vendor
    from app.models.purchase_order import PurchaseOrder
    from app.models.user import User
    from app.models.processing import (
        ValidationResult,
        MatchResult,
        DuplicateResult,
        RiskResult,
    )
    from app.models.audit import ReviewHistory


class InvoiceStatus(str, enum.Enum):
    """Business lifecycle status of an invoice."""
    UPLOADED = "uploaded"
    PROCESSING = "processing"
    EXTRACTED = "extracted"
    VALIDATED = "validated"
    MATCHED = "matched"
    REVIEWED = "reviewed"
    APPROVED = "approved"
    REJECTED = "rejected"


class ProcessingStatus(str, enum.Enum):
    """Pipeline processing stage status."""
    PENDING = "pending"
    OCR_COMPLETE = "ocr_complete"
    EXTRACTION_COMPLETE = "extraction_complete"
    VALIDATION_COMPLETE = "validation_complete"
    MATCHING_COMPLETE = "matching_complete"
    RISK_COMPLETE = "risk_complete"
    COMPLETE = "complete"
    FAILED = "failed"


class Invoice(Base, TimestampMixin):
    """Invoice document and extracted financial entity."""

    __tablename__ = "invoices"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    vendor_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid,
        ForeignKey("vendors.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    matched_po_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid,
        ForeignKey("purchase_orders.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Identifiers & References
    invoice_number: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )
    invoice_date: Mapped[Optional[date]] = mapped_column(
        Date,
        nullable=True,
        index=True,
    )
    due_date: Mapped[Optional[date]] = mapped_column(
        Date,
        nullable=True,
    )
    po_reference: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        index=True,
    )

    # Vendor Details
    vendor_name: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        index=True,
    )
    vendor_address: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    vendor_tax_id: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        index=True,
    )

    # Buyer Details
    buyer_name: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
    )
    buyer_address: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    buyer_tax_id: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
    )

    # Financial Summary
    currency: Mapped[str] = mapped_column(
        String(10),
        default="USD",
        nullable=False,
    )
    payment_terms: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
    )
    subtotal: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(15, 2),
        nullable=True,
    )
    tax_amount: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(15, 2),
        nullable=True,
    )
    discount_amount: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(15, 2),
        nullable=True,
    )
    shipping_amount: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(15, 2),
        nullable=True,
    )
    total_amount: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(15, 2),
        nullable=True,
        index=True,
    )
    amount_due: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(15, 2),
        nullable=True,
    )

    # Workflow & Processing Status
    status: Mapped[InvoiceStatus] = mapped_column(
        SAEnum(InvoiceStatus, native_enum=False, length=50),
        default=InvoiceStatus.UPLOADED,
        nullable=False,
        index=True,
    )
    processing_status: Mapped[ProcessingStatus] = mapped_column(
        SAEnum(ProcessingStatus, native_enum=False, length=50),
        default=ProcessingStatus.PENDING,
        nullable=False,
        index=True,
    )

    # File storage details
    file_path: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
    )
    file_name: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
    )
    file_hash: Mapped[Optional[str]] = mapped_column(
        String(64),
        nullable=True,
        index=True,
    )
    file_size: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
    )
    mime_type: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
    )
    page_count: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
    )

    # Text & Extracted Structures
    raw_text: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    extracted_data: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON,
        nullable=True,
    )
    normalized_data: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON,
        nullable=True,
    )
    ocr_confidence: Mapped[Optional[float]] = mapped_column(
        Float,
        nullable=True,
    )
    extraction_confidence: Mapped[Optional[float]] = mapped_column(
        Float,
        nullable=True,
    )

    # Duplicate Detection
    is_duplicate: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
        index=True,
    )
    duplicate_of_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid,
        ForeignKey("invoices.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    duplicate_score: Mapped[Optional[float]] = mapped_column(
        Float,
        nullable=True,
    )

    # Risk Analysis
    risk_score: Mapped[Optional[float]] = mapped_column(
        Float,
        nullable=True,
    )
    risk_level: Mapped[Optional[RiskLevel]] = mapped_column(
        SAEnum(RiskLevel, native_enum=False, length=50),
        nullable=True,
        index=True,
    )

    # Human Review
    reviewed_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    review_notes: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )

    # Relationships
    company: Mapped["Company"] = relationship(
        "Company",
        back_populates="invoices",
    )
    vendor: Mapped[Optional["Vendor"]] = relationship(
        "Vendor",
        back_populates="invoices",
    )
    matched_po: Mapped[Optional["PurchaseOrder"]] = relationship(
        "PurchaseOrder",
        back_populates="invoices",
    )
    duplicate_of: Mapped[Optional["Invoice"]] = relationship(
        "Invoice",
        remote_side=[id],
    )
    reviewer: Mapped[Optional["User"]] = relationship(
        "User",
        back_populates="reviewed_invoices",
        foreign_keys=[reviewed_by],
    )
    line_items: Mapped[List["InvoiceLineItem"]] = relationship(
        "InvoiceLineItem",
        back_populates="invoice",
        cascade="all, delete-orphan",
        order_by="InvoiceLineItem.line_number",
    )
    validation_results: Mapped[List["ValidationResult"]] = relationship(
        "ValidationResult",
        back_populates="invoice",
        cascade="all, delete-orphan",
    )
    match_results: Mapped[List["MatchResult"]] = relationship(
        "MatchResult",
        back_populates="invoice",
        cascade="all, delete-orphan",
    )
    duplicate_results: Mapped[List["DuplicateResult"]] = relationship(
        "DuplicateResult",
        back_populates="invoice",
        foreign_keys="DuplicateResult.invoice_id",
        cascade="all, delete-orphan",
    )
    risk_results: Mapped[List["RiskResult"]] = relationship(
        "RiskResult",
        back_populates="invoice",
        cascade="all, delete-orphan",
    )
    review_histories: Mapped[List["ReviewHistory"]] = relationship(
        "ReviewHistory",
        back_populates="invoice",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Invoice {self.invoice_number} - {self.vendor_name} ({self.status.value})>"


class InvoiceLineItem(Base, TimestampMixin):
    """Line item itemized within an invoice."""

    __tablename__ = "invoice_line_items"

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
    line_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    item_code: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
    )
    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    quantity: Mapped[Decimal] = mapped_column(
        Numeric(12, 4),
        default=Decimal("1.0000"),
        nullable=False,
    )
    unit_of_measure: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
    )
    unit_price: Mapped[Decimal] = mapped_column(
        Numeric(15, 2),
        nullable=False,
    )
    tax_amount: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(15, 2),
        default=Decimal("0.00"),
        nullable=True,
    )
    tax_rate: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(5, 4),
        nullable=True,
    )
    discount: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(15, 2),
        default=Decimal("0.00"),
        nullable=True,
    )
    line_total: Mapped[Decimal] = mapped_column(
        Numeric(15, 2),
        nullable=False,
    )
    confidence_score: Mapped[Optional[float]] = mapped_column(
        Float,
        nullable=True,
    )
    raw_text: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )

    # Verification status
    is_verified: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    verified_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    verified_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Relationships
    invoice: Mapped["Invoice"] = relationship(
        "Invoice",
        back_populates="line_items",
    )
    verifier: Mapped[Optional["User"]] = relationship(
        "User",
        back_populates="verified_line_items",
        foreign_keys=[verified_by],
    )

    def __repr__(self) -> str:
        return f"<InvoiceLineItem #{self.line_number}: {self.description[:30]} (${self.line_total})>"
