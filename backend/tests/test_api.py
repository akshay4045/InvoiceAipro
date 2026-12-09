"""Integration tests for FastAPI endpoints, authentication, and tenant isolation."""

import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.models import Company, User, UserRole, Vendor, Invoice, InvoiceStatus
from main import app

# Create in-memory SQLite engine for fast, isolated API testing
TEST_DB_URL = "sqlite:///:memory:"
test_engine = create_engine(
    TEST_DB_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture(scope="module", autouse=True)
def setup_test_db():
    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)


def test_health_endpoints():
    """Verify system and API v1 health checks return 200 OK."""
    res1 = client.get("/health")
    assert res1.status_code == 200
    assert res1.json()["status"] == "healthy"

    res2 = client.get("/api/v1/health")
    assert res2.status_code == 200
    assert res2.json()["status"] == "healthy"


def test_registration_and_authentication_flow():
    """Verify registration creates company + admin, and login returns valid JWT token."""
    reg_payload = {
        "company_name": "Test Enterprise Ltd",
        "email": "admin@testenterprise.com",
        "password": "SecurePassword123!",
        "full_name": "Alice Admin",
    }
    reg_res = client.post("/api/v1/auth/register", json=reg_payload)
    assert reg_res.status_code in (200, 201), f"Registration failed: {reg_res.text}"
    data = reg_res.json()
    assert "access_token" in data
    token = data["access_token"]

    # Verify /me endpoint returns authenticated profile
    me_res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    user_info = me_res.json()
    assert user_info["email"] == "admin@testenterprise.com"
    assert user_info["role"] == "admin"


def test_tenant_isolation():
    """Verify Company A user cannot view Company B invoices or data."""
    # 1. Register Company A
    reg_a = client.post("/api/v1/auth/register", json={
        "company_name": "Company Alpha",
        "email": "alpha@alpha.com",
        "password": "PasswordAlpha123!",
        "full_name": "Alpha User",
    }).json()
    token_a = reg_a["access_token"]

    # 2. Register Company B
    reg_b = client.post("/api/v1/auth/register", json={
        "company_name": "Company Beta",
        "email": "beta@beta.com",
        "password": "PasswordBeta123!",
        "full_name": "Beta User",
    }).json()
    token_b = reg_b["access_token"]

    # 3. Create a vendor for Company A
    v_res = client.post(
        "/api/v1/vendors",
        json={"name": "Alpha Dedicated Vendor", "tax_id": "TAX-ALPHA-1"},
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert v_res.status_code == 201

    # 4. Query vendors with Company B token: Alpha's vendor must NOT appear
    b_vendors = client.get(
        "/api/v1/vendors",
        headers={"Authorization": f"Bearer {token_b}"},
    ).json()

    vendor_names = [v["name"] for v in b_vendors.get("items", [])]
    assert "Alpha Dedicated Vendor" not in vendor_names, "Tenant isolation breach: Company B saw Company A vendor!"
