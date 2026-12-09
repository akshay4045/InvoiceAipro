from datetime import date
from decimal import Decimal
import enum
from typing import TYPE_CHECKING, Any, Dict, List, Optional
import uuid

from sqlalchemy import (
    Date,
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

if TYPE_CHECKING:
    from app.models.company import Company
    from app.models.vendor import Vendor
    from app.models.invoice import Invoice
    from app.models.processing import MatchResult


class POStatus(str, enum.Enum):
    """Purchase Order processing status."""
    UPLOADED = "uploaded"
    EXTRACTED = "extracted"
    VALIDATED = "validated"
    MATCHED = "matched"


class PurchaseOrder(Base, TimestampMixin):
    """Purchase Order document entity."""

    __tablename__ = "purchase_orders"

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
    po_number: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )
    po_date: Mapped[Optional[date]] = mapped_column(
        Date,
        nullable=True,
    )
    vendor_name: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        index=True,
    )
    buyer_name: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
    )
    currency: Mapped[str] = mapped_column(
        String(10),
        default="USD",
        nullable=False,
    )
    subtotal: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(15, 2),
        nullable=True,
    )
    tax_amount: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(15, 2),
        nullable=True,
    )
    total_amount: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(15, 2),
        nullable=True,
        index=True,
    )
    status: Mapped[POStatus] = mapped_column(
        SAEnum(POStatus, native_enum=False, length=50),
        default=POStatus.UPLOADED,
        nullable=False,
        index=True,
    )
    notes: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )

    # Document file metadata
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
    page_count: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
    )

    # Extraction and OCR fields
    raw_text: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    extracted_data: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON,
        nullable=True,
    )
    ocr_confidence: Mapped[Optional[float]] = mapped_column(
        Float,
        nullable=True,
    )

    # Relationships
    company: Mapped["Company"] = relationship(
        "Company",
        back_populates="purchase_orders",
    )
    vendor: Mapped[Optional["Vendor"]] = relationship(
        "Vendor",
        back_populates="purchase_orders",
    )
    line_items: Mapped[List["POLineItem"]] = relationship(
        "POLineItem",
        back_populates="purchase_order",
        cascade="all, delete-orphan",
        order_by="POLineItem.line_number",
    )
    invoices: Mapped[List["Invoice"]] = relationship(
        "Invoice",
        back_populates="matched_po",
    )
    match_results: Mapped[List["MatchResult"]] = relationship(
        "MatchResult",
        back_populates="purchase_order",
    )

    def __repr__(self) -> str:
        return f"<PurchaseOrder {self.po_number} ({self.status.value})>"


class POLineItem(Base, TimestampMixin):
    """Line item within a Purchase Order."""

    __tablename__ = "po_line_items"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )
    po_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("purchase_orders.id", ondelete="CASCADE"),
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

    # Relationships
    purchase_order: Mapped["PurchaseOrder"] = relationship(
        "PurchaseOrder",
        back_populates="line_items",
    )

    def __repr__(self) -> str:
        return f"<POLineItem #{self.line_number}: {self.description[:30]} (${self.line_total})>"
