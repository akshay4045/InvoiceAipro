"""Vendor management and history service for InvoiceAI Pro.

Handles vendor deduplication, entity resolution, financial statistics,
and historical risk aggregation.
"""

from datetime import date, datetime
from decimal import Decimal
import logging
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.models.invoice import Invoice, InvoiceStatus
from app.models.vendor import RiskLevel, Vendor
from app.services.matching.text_similarity import (
    combined_similarity,
    normalize_for_comparison,
)

logger = logging.getLogger(__name__)


class VendorService:
    """Business logic service for vendor resolution and profile management."""

    @staticmethod
    def create_or_find_vendor(
        db: Session,
        company_id: uuid.UUID,
        vendor_name: str,
        vendor_address: Optional[str] = None,
        vendor_tax_id: Optional[str] = None,
        similarity_threshold: float = 0.85,
    ) -> Vendor:
        """Find an existing vendor by tax ID or fuzzy name match, or register a new vendor.

        Args:
            db: Active SQLAlchemy database session.
            company_id: Tenant company UUID.
            vendor_name: Extracted or supplied vendor name.
            vendor_address: Optional vendor street address.
            vendor_tax_id: Optional vendor tax registration number.
            similarity_threshold: Fuzzy match score to consider names identical (default 0.85).

        Returns:
            Resolved or newly created Vendor record.
        """
        clean_name = (vendor_name or "").strip()
        clean_tax_id = (vendor_tax_id or "").strip() if vendor_tax_id else None
        clean_address = (vendor_address or "").strip() if vendor_address else None

        if not clean_name:
            clean_name = "Unknown Vendor"

        matched_vendor: Optional[Vendor] = None

        # 1. Try finding by exact tax ID within the company
        if clean_tax_id:
            stmt = select(Vendor).where(
                Vendor.company_id == company_id,
                Vendor.tax_id == clean_tax_id,
            )
            matched_vendor = db.execute(stmt).scalars().first()

        # 2. Try exact case-insensitive name match
        if not matched_vendor:
            stmt = select(Vendor).where(
                Vendor.company_id == company_id,
                func.lower(Vendor.name) == clean_name.lower(),
            )
            matched_vendor = db.execute(stmt).scalars().first()

        # 3. Fuzzy text similarity match across company vendors
        if not matched_vendor:
            stmt = select(Vendor).where(Vendor.company_id == company_id)
            existing_vendors = db.execute(stmt).scalars().all()

            best_sim = 0.0
            best_candidate: Optional[Vendor] = None
            for v in existing_vendors:
                sim = combined_similarity(clean_name, v.name)
                if sim > best_sim:
                    best_sim = sim
                    best_candidate = v

            if best_candidate and best_sim >= similarity_threshold:
                matched_vendor = best_candidate
                logger.info(
                    "Fuzzy-matched vendor '%s' to existing '%s' (similarity: %.2f)",
                    clean_name,
                    best_candidate.name,
                    best_sim,
                )

        # 4. If matched, update missing attributes if newly provided
        if matched_vendor:
            updated = False
            if clean_tax_id and not matched_vendor.tax_id:
                matched_vendor.tax_id = clean_tax_id
                updated = True
            if clean_address and not matched_vendor.address:
                matched_vendor.address = clean_address
                updated = True

            if updated:
                db.commit()
                db.refresh(matched_vendor)

            return matched_vendor

        # 5. Create new vendor record
        new_vendor = Vendor(
            company_id=company_id,
            name=clean_name,
            address=clean_address,
            tax_id=clean_tax_id,
            total_invoices=0,
            total_amount=Decimal("0.00"),
            risk_score=0.0,
            risk_level=RiskLevel.LOW,
            is_active=True,
        )
        db.add(new_vendor)
        db.commit()
        db.refresh(new_vendor)
        logger.info("Created new vendor '%s' (id: %s)", new_vendor.name, new_vendor.id)
        return new_vendor

    @staticmethod
    def update_vendor_stats(db: Session, vendor_id: uuid.UUID) -> Optional[Vendor]:
        """Recalculate and persist aggregate invoice count and monetary volume for a vendor.

        Args:
            db: Database session.
            vendor_id: Vendor UUID.

        Returns:
            Updated Vendor record or None if not found.
        """
        stmt = select(Vendor).where(Vendor.id == vendor_id)
        vendor = db.execute(stmt).scalars().first()
        if not vendor:
            return None

        # Exclude rejected invoices from lifetime totals
        stats_stmt = select(
            func.count(Invoice.id),
            func.coalesce(func.sum(Invoice.total_amount), Decimal("0.00")),
        ).where(
            Invoice.vendor_id == vendor_id,
            Invoice.status != InvoiceStatus.REJECTED,
        )
        result = db.execute(stats_stmt).first()
        count, total = result if result else (0, Decimal("0.00"))

        vendor.total_invoices = count or 0
        vendor.total_amount = total or Decimal("0.00")

        db.commit()
        db.refresh(vendor)
        return vendor

    @staticmethod
    def update_vendor_risk(
        db: Session,
        vendor_id: uuid.UUID,
        sample_limit: int = 20,
    ) -> Optional[Vendor]:
        """Aggregate risk score from recent invoices and assign vendor risk classification.

        Args:
            db: Database session.
            vendor_id: Vendor UUID.
            sample_limit: Number of recent invoices to factor into score.

        Returns:
            Updated Vendor record.
        """
        stmt = select(Vendor).where(Vendor.id == vendor_id)
        vendor = db.execute(stmt).scalars().first()
        if not vendor:
            return None

        recent_stmt = (
            select(Invoice.risk_score)
            .where(
                Invoice.vendor_id == vendor_id,
                Invoice.risk_score.isnot(None),
            )
            .order_by(desc(Invoice.created_at))
            .limit(sample_limit)
        )
        scores = db.execute(recent_stmt).scalars().all()

        if scores:
            avg_score = float(sum(scores) / len(scores))
            vendor.risk_score = round(avg_score, 2)

            if avg_score <= 30.0:
                vendor.risk_level = RiskLevel.LOW
            elif avg_score <= 60.0:
                vendor.risk_level = RiskLevel.MEDIUM
            elif avg_score <= 80.0:
                vendor.risk_level = RiskLevel.HIGH
            else:
                vendor.risk_level = RiskLevel.CRITICAL
        else:
            vendor.risk_score = 0.0
            vendor.risk_level = RiskLevel.LOW

        db.commit()
        db.refresh(vendor)
        return vendor

    @staticmethod
    def get_vendor_history(db: Session, vendor_id: uuid.UUID) -> Dict[str, Any]:
        """Retrieve historical transaction analytics and invoice records for a vendor.

        Args:
            db: Database session.
            vendor_id: Vendor UUID.

        Returns:
            Dictionary with aggregated statistics, date ranges, and recent invoices.
        """
        vendor = db.execute(select(Vendor).where(Vendor.id == vendor_id)).scalars().first()
        if not vendor:
            return {
                "vendor_id": str(vendor_id),
                "total_invoices": 0,
                "total_amount": Decimal("0.00"),
                "avg_amount": Decimal("0.00"),
                "first_invoice_date": None,
                "last_invoice_date": None,
                "approved_count": 0,
                "rejected_count": 0,
                "duplicate_count": 0,
                "high_risk_count": 0,
                "avg_risk_score": 0.0,
                "recent_invoices": [],
            }

        # Query all invoices for this vendor
        invoices_stmt = (
            select(Invoice)
            .where(Invoice.vendor_id == vendor_id)
            .order_by(desc(Invoice.created_at))
        )
        invoices = db.execute(invoices_stmt).scalars().all()

        total_count = len(invoices)
        total_amount = sum((inv.total_amount or Decimal("0.00") for inv in invoices), Decimal("0.00"))
        avg_amount = (total_amount / total_count) if total_count > 0 else Decimal("0.00")

        dates = [inv.invoice_date for inv in invoices if inv.invoice_date]
        first_date = min(dates) if dates else None
        last_date = max(dates) if dates else None

        approved_count = sum(1 for inv in invoices if inv.status == InvoiceStatus.APPROVED)
        rejected_count = sum(1 for inv in invoices if inv.status == InvoiceStatus.REJECTED)
        duplicate_count = sum(1 for inv in invoices if inv.is_duplicate)
        high_risk_count = sum(
            1 for inv in invoices if inv.risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL)
        )

        risk_scores = [inv.risk_score for inv in invoices if inv.risk_score is not None]
        avg_risk = (sum(risk_scores) / len(risk_scores)) if risk_scores else 0.0

        recent = [
            {
                "id": str(inv.id),
                "invoice_number": inv.invoice_number,
                "invoice_date": inv.invoice_date.isoformat() if inv.invoice_date else None,
                "total_amount": float(inv.total_amount) if inv.total_amount else 0.0,
                "status": inv.status.value,
                "risk_score": inv.risk_score,
                "risk_level": inv.risk_level.value if inv.risk_level else None,
                "created_at": inv.created_at.isoformat() if inv.created_at else None,
            }
            for inv in invoices[:10]
        ]

        return {
            "vendor_id": str(vendor.id),
            "vendor_name": vendor.name,
            "total_invoices": total_count,
            "total_amount": round(total_amount, 2),
            "avg_amount": round(avg_amount, 2),
            "first_invoice_date": first_date.isoformat() if first_date else None,
            "last_invoice_date": last_date.isoformat() if last_date else None,
            "approved_count": approved_count,
            "rejected_count": rejected_count,
            "duplicate_count": duplicate_count,
            "high_risk_count": high_risk_count,
            "avg_risk_score": round(avg_risk, 2),
            "recent_invoices": recent,
        }


# Module-level convenience functions
create_or_find_vendor = VendorService.create_or_find_vendor
update_vendor_stats = VendorService.update_vendor_stats
update_vendor_risk = VendorService.update_vendor_risk
get_vendor_history = VendorService.get_vendor_history
