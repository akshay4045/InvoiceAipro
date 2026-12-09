from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.invoices import router as invoices_router
from app.api.v1.vendors import router as vendors_router
from app.api.v1.purchase_orders import router as po_router
from app.api.v1.dashboard import dashboard_router, reports_router, audit_router

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(invoices_router)
api_router.include_router(vendors_router)
api_router.include_router(po_router)
api_router.include_router(dashboard_router)
api_router.include_router(reports_router)
api_router.include_router(audit_router)

__all__ = ["api_router"]
