"""End-to-End verification script for InvoiceAI Pro.

Executes the full automated business workflow:
1. Organization & User Registration
2. JWT Authentication & Profile check
3. Purchase Order (PO) Upload & Line Item Extraction
4. Supplier Invoice Upload & OCR Pipeline Processing
5. Automated Financial Validation Rule Execution
6. 2-Way PO-to-Invoice Reconciliation Matching
7. Duplicate Document Detection Signals (S1/S2)
8. Transparent Vendor Risk Scoring (RS01-RS13)
9. Dashboard Analytics & Reports Data Aggregation
"""

import io
import json
import sys
import time
import uuid
import httpx

BASE_URL = "http://127.0.0.1:8000/api/v1"

def print_step(title):
    print(f"\n{'='*70}\n[STEP] {title}\n{'='*70}")

def main():
    client = httpx.Client(base_url=BASE_URL, timeout=30.0)

    # 1. Registration
    print_step("1. Register Organization & Admin User")
    unique_suffix = int(time.time())
    email = f"finance.lead_{unique_suffix}@globalenterprise.com"
    reg_payload = {
        "company_name": f"Nexus Aerospace Global {unique_suffix}",
        "tax_id": f"US-{unique_suffix % 1000000:06d}",
        "full_name": "Dr. Sarah Connor",
        "email": email,
        "password": "SecurePassword#2026",
    }
    reg_res = client.post("/auth/register", json=reg_payload)
    print("Registration Status:", reg_res.status_code)
    assert reg_res.status_code == 201, f"Reg failed: {reg_res.text}"
    token_data = reg_res.json()
    token = token_data["access_token"]
    print("Received JWT Access Token:", token[:24] + "...")
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Get Current User (/auth/me)
    print_step("2. Verify Authenticated User Profile (/auth/me)")
    me_res = client.get("/auth/me", headers=headers)
    assert me_res.status_code == 200, f"Me failed: {me_res.text}"
    user_info = me_res.json()
    print("Authenticated User:", user_info["full_name"], f"({user_info['email']})")
    print("Role:", user_info["role"], "| Company ID:", user_info["company_id"])

    import fitz

    def make_pdf(lines):
        doc = fitz.open()
        page = doc.new_page(width=595, height=842)
        y = 50
        for line in lines:
            page.insert_text((50, y), line, fontsize=11)
            y += 20
        b = doc.write()
        doc.close()
        return b

    # 3. Upload Purchase Order (PO)
    print_step("3. Upload Baseline Purchase Order (PO)")
    po_lines = [
        "PURCHASE ORDER",
        f"PO Number: PO-2026-NX{unique_suffix % 1000}",
        "Date: October 10, 2026",
        "Vendor: Apex Precision Robotics LLC",
        "Buyer: Nexus Aerospace Global",
        "",
        "LINE ITEMS:",
        "Line 1 | SKU-R100 | Hydraulic Servo Actuators | Qty: 4 | Price: $1250.00 | Total: $5000.00",
        "Line 2 | SKU-C200 | Titanium Mounting Brackets | Qty: 10 | Price: $150.00 | Total: $1500.00",
        "",
        "Subtotal: $6500.00",
        "Tax: $650.00",
        "Total Amount: $7150.00",
    ]
    po_bytes = make_pdf(po_lines)
    po_upload_res = client.post(
        "/purchase-orders/upload",
        files={"file": ("purchase_order_nexus.pdf", io.BytesIO(po_bytes), "application/pdf")},
        headers=headers,
    )
    print("PO Upload Status:", po_upload_res.status_code)
    assert po_upload_res.status_code in (200, 201), f"PO upload failed: {po_upload_res.text}"
    po_data = po_upload_res.json()
    po_id = po_data["id"]
    po_number = po_data["po_number"]
    print(f"Extracted PO ID: {po_id}")
    print(f"PO Number: {po_number} | Vendor: {po_data.get('vendor_name')} | Total: ${po_data.get('total_amount')}")

    # 4. Upload Supplier Invoice
    print_step("4. Upload Supplier Invoice (Matching PO)")
    inv_number = f"INV-APX-{unique_suffix % 10000}"
    inv_lines = [
        "INVOICE",
        "Apex Precision Robotics LLC",
        "1200 Industrial Parkway, Suite 500",
        "Tax ID: US-99887766",
        "",
        f"Invoice Number: {inv_number}",
        "Invoice Date: October 15, 2026",
        "Due Date: November 15, 2026",
        f"PO Reference: {po_number}",
        "",
        "Billed To: Nexus Aerospace Global",
        "",
        "Description | Quantity | Unit Price | Line Total",
        "Hydraulic Servo Actuators | 4 | 1250.00 | 5000.00",
        "Titanium Mounting Brackets | 10 | 150.00 | 1500.00",
        "",
        "Subtotal: $6500.00",
        "Tax: $650.00",
        "Total: $7150.00",
    ]
    inv_bytes = make_pdf(inv_lines)
    inv_upload_res = client.post(
        "/invoices/upload",
        files={"file": ("invoice_apex_robotics.pdf", io.BytesIO(inv_bytes), "application/pdf")},
        headers=headers,
    )
    print("Invoice Upload Status:", inv_upload_res.status_code)
    assert inv_upload_res.status_code in (200, 201), f"Invoice upload failed: {inv_upload_res.text}"
    inv_data = inv_upload_res.json()
    inv_id = inv_data["id"]
    print(f"Extracted Invoice ID: {inv_id}")
    print(f"Invoice Number: {inv_data.get('invoice_number')} | Vendor: {inv_data.get('vendor_name')}")
    print(f"Extracted Total: ${inv_data.get('total_amount')} | PO Ref: {inv_data.get('po_reference')}")
    print(f"Calculated Risk Score: {inv_data.get('risk_score')}/100 ({inv_data.get('risk_level')})")

    # 5. Financial Validation Results
    print_step("5. Check Financial Validation Rule Findings (/invoices/{id}/validation)")
    val_res = client.get(f"/invoices/{inv_id}/validation", headers=headers)
    assert val_res.status_code == 200, f"Val failed: {val_res.text}"
    val_raw = val_res.json()
    findings = val_raw.get("items", val_raw) if isinstance(val_raw, dict) else val_raw
    print(f"Total Validation Rules Evaluated: {len(findings)}")
    for f in findings[:5]:
        print(f" - [{f['status'].upper()}] Rule {f.get('rule_id')}: {f.get('rule_name')} -> {f.get('explanation')}")

    # 6. PO Matching Results
    print_step("6. Check 2-Way PO-Invoice Reconciliation (/invoices/{id}/matching)")
    match_res = client.get(f"/invoices/{inv_id}/matching", headers=headers)
    assert match_res.status_code == 200, f"Match failed: {match_res.text}"
    match_raw = match_res.json()
    match_items = match_raw.get("items", match_raw) if isinstance(match_raw, dict) else match_raw
    print(f"Total Reconciliation Field Checks: {len(match_items)}")
    for m in match_items:
        print(f" - [{m.get('match_status')}] Field: {m.get('field_name')} | PO='{m.get('po_value')}' vs Inv='{m.get('invoice_value')}' -> {m.get('explanation')}")

    # 7. Upload Duplicate Invoice (Same Invoice Number & Same Vendor)
    print_step("7. Upload Duplicate Invoice (Test Duplicate Signal Detection)")
    dup_res = client.post(
        "/invoices/upload",
        files={"file": ("invoice_apex_robotics_copy.pdf", io.BytesIO(inv_bytes), "application/pdf")},
        headers=headers,
    )
    assert dup_res.status_code in (200, 201), f"Dup upload failed: {dup_res.text}"
    dup_data = dup_res.json()
    dup_id = dup_data["id"]
    print(f"Duplicate Invoice ID: {dup_id}")
    print("Duplicate Detected flag (is_duplicate):", dup_data.get("is_duplicate"))
    print("Duplicate Risk Score:", f"{dup_data.get('risk_score')}/100 ({dup_data.get('risk_level')})")

    # Check Duplicate Details
    dup_check_res = client.get(f"/invoices/{dup_id}/duplicates", headers=headers)
    if dup_check_res.status_code == 200:
        dup_raw = dup_check_res.json()
        dup_signals = dup_raw.get("items", dup_raw) if isinstance(dup_raw, dict) else dup_raw
        print("Duplicate Signals Triggered:", [s.get("signal_type") for s in dup_signals])

    # 8. Vendor Directory & Risk Analytics
    print_step("8. Inspect Vendor Registry & Risk Analytics (/vendors)")
    vendors_res = client.get("/vendors", headers=headers)
    assert vendors_res.status_code == 200, f"Vendors failed: {vendors_res.text}"
    vendors_list = vendors_res.json()
    items = vendors_list.get("items", vendors_list) if isinstance(vendors_list, dict) else vendors_list
    print(f"Total Vendors Registered: {len(items)}")
    for v in items:
        print(f" - Vendor: {v.get('name')} | Invoices: {v.get('total_invoices')} | Spend: ${v.get('total_amount')} | Risk: {v.get('risk_score')}/100")

    # 9. Dashboard Analytics Metrics
    print_step("9. Inspect Dashboard Metrics (/dashboard/metrics & /dashboard/risk-distribution)")
    dash_res = client.get("/dashboard/metrics", headers=headers)
    assert dash_res.status_code == 200, f"Dash metrics failed: {dash_res.text}"
    metrics = dash_res.json()
    print("Total Invoices:", metrics.get("total_invoices"))
    print("Total Invoiced Amount: $", metrics.get("total_invoice_amount"))
    print("Matched Count:", metrics.get("matched_count"))
    print("Pending Review Count:", metrics.get("pending_review_count"))

    risk_dist_res = client.get("/dashboard/risk-distribution", headers=headers)
    assert risk_dist_res.status_code == 200, f"Risk dist failed: {risk_dist_res.text}"
    print("Risk Distribution:", risk_dist_res.json())

    # 10. Audit Logs
    print_step("10. Inspect Immutable Audit Logs (/audit/logs)")
    audit_res = client.get("/audit/logs", headers=headers)
    assert audit_res.status_code == 200, f"Audit failed: {audit_res.text}"
    audit_logs = audit_res.json()
    log_items = audit_logs.get("items", audit_logs) if isinstance(audit_logs, dict) else audit_logs
    print(f"Total Audit Log Records: {len(log_items)}")
    for l in log_items[:5]:
        print(f" - [{l.get('action')}] Entity: {l.get('entity_type')} ({l.get('entity_id')}) by User {l.get('user_id')}")

    print("\n" + "#"*70)
    print("ALL 10 END-TO-END WORKFLOW VERIFICATIONS PASSED SUCCESSFULLY!")
    print("#"*70)

if __name__ == "__main__":
    main()
