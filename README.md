# InvoiceAI Pro — Intelligent Invoice Processing System

**InvoiceAI Pro** is a centralized web application that automates receiving, extracting, validating, and reviewing supplier invoices. It replaces slow, error-prone manual invoice processing with an end-to-end workflow combining OCR extraction, two-way Purchase Order (PO) reconciliation, rule-based risk assessment, vendor analytics, and audit logging.

---

## Why InvoiceAI Pro?

Manual invoice handling often leads to data-entry mistakes, duplicate payments, slow PO matching, and scattered vendor risk data. InvoiceAI Pro brings the entire lifecycle into one unified platform.

## Key Features

- **Automated OCR Extraction:** Extracts invoice details (dates, amounts, GST numbers, line items) from uploaded PDFs and images.
- **Data Validation:** Automatically flags missing, inconsistent, or mismatched fields.
- **Duplicate Detection:** Identifies repeated or potentially duplicate invoice records before approval.
- **Two-Way PO Reconciliation:** Links and compares supplier invoices against Purchase Orders.
- **Rule-Based Risk Assessment:** Evaluates invoices and vendors against predefined risk rules in the Risk Center.
- **Vendor Analytics:** Tracks supplier spending, exposure, and key performance metrics.
- **Audit Logging & Workflows:** Maintains structured audit trails for all key actions and supports review/approval workflows.

---

## How It Works

1. **Sign In & Upload:** A company user logs in and uploads a supplier invoice or Purchase Order (PDF/image).
2. **Document Processing & OCR:** PyMuPDF inspects/renders PDFs, while PaddleOCR, Tesseract OCR, and Regex extract structured text and key fields.
3. **Validation & Duplicate Check:** The backend validates amounts/fields and checks PostgreSQL for duplicate records.
4. **PO Reconciliation:** The invoice is linked to its Purchase Order to verify matching values.
5. **Risk & Analytics:** Predefined risk rules score the invoice, and vendor analytics update automatically.
6. **Review & Audit:** Every action is recorded in audit logs as the user reviews and approves or rejects the transaction.

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React.js, Vite, JavaScript, HTML, CSS |
| **Backend** | Python, FastAPI, Uvicorn |
| **Database & ORM** | PostgreSQL, SQLAlchemy, Alembic |
| **OCR & Document Processing** | PaddleOCR, Tesseract OCR, PyMuPDF, Regex |
| **Caching, Testing & DevOps** | Redis, Pytest, Docker, Docker Compose, Swagger UI / OpenAPI |

---

## Project Structure

```text
InvoiceAipro/
├── backend/                     # FastAPI server, OCR pipeline, validation, risk engine, DB models
├── frontend/                    # React + Vite UI (Dashboard, Invoices, Vendors, Risk Center, Auth)
├── test-data/                   # Sample supplier invoice & purchase order PDFs
├── .env.example                 # Environment variable template
├── generate_sample_invoices.py  # Script to generate sample test documents
└── verify_e2e.py                # End-to-end verification script
