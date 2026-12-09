"""Generate realistic, professional sample invoices and purchase orders for InvoiceAI Pro.

Creates formatted PDF documents in the `samples/` directory with:
- Professional layouts (corporate headers, invoice meta boxes, itemized tables, totals)
- Test cases covering:
  1. sample_po.pdf: Standard Purchase Order
  2. sample_invoice_clean.pdf: Perfect 2-way match with PO, valid math, low risk
  3. sample_invoice_mismatch.pdf: Price discrepancy & math anomaly for validation alerts
  4. sample_invoice_duplicate.pdf: Identical invoice number/vendor for duplicate signal test
  5. sample_invoice_unseen_vendor.pdf: Unseen vendor layout (tests OCR & layout generalizability)
"""

import os
from pathlib import Path
import fitz  # PyMuPDF


def draw_header(page, company_name, subtitle, doc_title, doc_number):
    """Draw a clean corporate header."""
    # Header background band
    page.draw_rect(fitz.Rect(40, 40, 555, 105), color=(0.15, 0.23, 0.45), fill=(0.95, 0.97, 1.0))
    page.insert_text((55, 68), company_name, fontsize=16, color=(0.15, 0.23, 0.45))
    page.insert_text((55, 86), subtitle, fontsize=9, color=(0.4, 0.45, 0.55))

    # Document Title badge (e.g., INVOICE / PURCHASE ORDER)
    page.insert_text((400, 68), doc_title, fontsize=16, color=(0.15, 0.23, 0.45))
    page.insert_text((400, 88), doc_number, fontsize=11, color=(0.2, 0.25, 0.35))


def draw_meta_box(page, x, y, width, height, title, rows):
    """Draw an info box with key-value pairs."""
    page.draw_rect(fitz.Rect(x, y, x + width, y + height), color=(0.8, 0.85, 0.9), fill=(0.98, 0.99, 1.0))
    page.insert_text((x + 10, y + 18), title, fontsize=10, color=(0.15, 0.23, 0.45))
    curr_y = y + 36
    for label, val in rows:
        page.insert_text((x + 10, curr_y), label, fontsize=9, color=(0.45, 0.5, 0.55))
        page.insert_text((x + 95, curr_y), str(val), fontsize=9, color=(0.1, 0.1, 0.1))
        curr_y += 16


def draw_table(page, y_start, headers, col_widths, rows):
    """Draw a structured financial table."""
    start_x = 40
    # Header bar
    total_w = sum(col_widths)
    page.draw_rect(fitz.Rect(start_x, y_start, start_x + total_w, y_start + 24), color=(0.15, 0.23, 0.45), fill=(0.15, 0.23, 0.45))
    
    curr_x = start_x
    for i, h in enumerate(headers):
        page.insert_text((curr_x + 6, y_start + 16), h, fontsize=9, color=(1.0, 1.0, 1.0))
        curr_x += col_widths[i]

    # Data rows
    curr_y = y_start + 24
    for r_idx, row in enumerate(rows):
        bg = (0.98, 0.98, 0.99) if r_idx % 2 == 1 else (1.0, 1.0, 1.0)
        page.draw_rect(fitz.Rect(start_x, curr_y, start_x + total_w, curr_y + 20), color=(0.88, 0.9, 0.93), fill=bg)
        
        curr_x = start_x
        for i, val in enumerate(row):
            page.insert_text((curr_x + 6, curr_y + 14), str(val), fontsize=9, color=(0.15, 0.15, 0.15))
            curr_x += col_widths[i]
        curr_y += 20

    return curr_y


def draw_totals(page, y_start, totals):
    """Draw subtotal, tax, and total block aligned on the right."""
    curr_y = y_start + 15
    start_x = 340
    for label, val, is_bold in totals:
        fsize = 11 if is_bold else 9
        col = (0.1, 0.15, 0.35) if is_bold else (0.4, 0.45, 0.5)
        if is_bold:
            page.draw_rect(fitz.Rect(start_x, curr_y - 12, 555, curr_y + 10), color=(0.15, 0.23, 0.45), fill=(0.93, 0.95, 0.98))
        page.insert_text((start_x + 10, curr_y), label, fontsize=fsize, color=col)
        page.insert_text((470, curr_y), str(val), fontsize=fsize, color=(0.1, 0.1, 0.1))
        curr_y += 22


def create_sample_po(output_path):
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    
    draw_header(page, "GLOBAL NEXUS CORP", "Procurement Operations - Industrial Division", "PURCHASE ORDER", "PO-2026-8801")
    
    # Meta boxes: Vendor & PO details
    draw_meta_box(page, 40, 120, 245, 110, "VENDOR INFORMATION", [
        ("Vendor:", "Apex Precision Robotics LLC"),
        ("Address:", "1200 Industrial Pkwy, Suite 400"),
        ("Tax ID:", "US-88492019"),
        ("Contact:", "sales@apexrobotics.com"),
    ])
    
    draw_meta_box(page, 310, 120, 245, 110, "ORDER SPECIFICATIONS", [
        ("PO Number:", "PO-2026-8801"),
        ("PO Date:", "October 10, 2026"),
        ("Payment Terms:", "Net 30"),
        ("Currency:", "USD"),
    ])
    
    headers = ["Item Code", "Description", "Qty", "Unit Price", "Line Total"]
    widths = [90, 215, 50, 75, 85]
    items = [
        ["ROB-SERVO-01", "High-Torque Hydraulic Servo Unit", "4", "$1,250.00", "$5,000.00"],
        ["BRK-TITAN-02", "Titanium Frame Mounting Brackets", "10", "$150.00", "$1,500.00"],
        ["SEN-OPTIC-03", "Industrial Optical Laser Sensor", "5", "$300.00", "$1,500.00"],
    ]
    
    end_y = draw_table(page, 250, headers, widths, items)
    
    draw_totals(page, end_y, [
        ("Subtotal:", "$8,000.00", False),
        ("Tax Amount (8%):", "$640.00", False),
        ("Total PO Amount:", "$8,640.00", True),
    ])
    
    page.insert_text((40, 780), "Authorized Signature: _______________________      Date: October 10, 2026", fontsize=9, color=(0.4, 0.45, 0.5))
    doc.save(output_path)
    doc.close()


def create_clean_invoice(output_path):
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    
    draw_header(page, "APEX PRECISION ROBOTICS LLC", "Advanced Automation Systems & Industrial Hardware", "INVOICE", "INV-2026-9001")
    
    draw_meta_box(page, 40, 120, 245, 115, "SUPPLIER DETAILS", [
        ("Company:", "Apex Precision Robotics LLC"),
        ("Address:", "1200 Industrial Pkwy, Suite 400"),
        ("Tax ID / EIN:", "US-88492019"),
        ("Email:", "billing@apexrobotics.com"),
    ])
    
    draw_meta_box(page, 310, 120, 245, 115, "INVOICE DETAILS", [
        ("Invoice Number:", "INV-2026-9001"),
        ("Invoice Date:", "October 16, 2026"),
        ("Due Date:", "November 15, 2026"),
        ("PO Reference:", "PO-2026-8801"),
    ])
    
    headers = ["Item Code", "Description", "Qty", "Unit Price", "Line Total"]
    widths = [90, 215, 50, 75, 85]
    items = [
        ["ROB-SERVO-01", "High-Torque Hydraulic Servo Unit", "4", "$1,250.00", "$5,000.00"],
        ["BRK-TITAN-02", "Titanium Frame Mounting Brackets", "10", "$150.00", "$1,500.00"],
        ["SEN-OPTIC-03", "Industrial Optical Laser Sensor", "5", "$300.00", "$1,500.00"],
    ]
    
    end_y = draw_table(page, 255, headers, widths, items)
    
    draw_totals(page, end_y, [
        ("Subtotal:", "$8,000.00", False),
        ("Tax Amount (8%):", "$640.00", False),
        ("Total Amount Due:", "$8,640.00", True),
    ])
    
    page.insert_text((40, 760), "Payment Remittance Instructions: Bank of America, Wire Routing #026009593, Acct #9840219401", fontsize=8, color=(0.4, 0.45, 0.5))
    doc.save(output_path)
    doc.close()


def create_mismatch_invoice(output_path):
    """Creates an invoice with intentional discrepancies to test validation and PO mismatch rules."""
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    
    draw_header(page, "APEX PRECISION ROBOTICS LLC", "Discrepancy Test Document - Price & Tax Mismatch", "INVOICE", "INV-2026-9002")
    
    draw_meta_box(page, 40, 120, 245, 115, "SUPPLIER DETAILS", [
        ("Company:", "Apex Precision Robotics LLC"),
        ("Address:", "1200 Industrial Pkwy, Suite 400"),
        ("Tax ID:", "US-88492019"),
        ("Email:", "billing@apexrobotics.com"),
    ])
    
    draw_meta_box(page, 310, 120, 245, 115, "INVOICE DETAILS", [
        ("Invoice Number:", "INV-2026-9002"),
        ("Invoice Date:", "October 18, 2026"),
        ("Due Date:", "November 18, 2026"),
        ("PO Reference:", "PO-2026-8801"),
    ])
    
    headers = ["Item Code", "Description", "Qty", "Unit Price", "Line Total"]
    widths = [90, 215, 50, 75, 85]
    # In this invoice: unit price for servo is marked up to $1,400.00 (PO was $1,250.00)
    items = [
        ["ROB-SERVO-01", "High-Torque Hydraulic Servo Unit", "4", "$1,400.00", "$5,600.00"],
        ["BRK-TITAN-02", "Titanium Frame Mounting Brackets", "10", "$150.00", "$1,500.00"],
        ["SEN-OPTIC-03", "Industrial Optical Laser Sensor", "5", "$300.00", "$1,500.00"],
    ]
    
    end_y = draw_table(page, 255, headers, widths, items)
    
    # Intentional math discrepancy: Subtotal $8,600 + Tax $640 should equal $9,240, but invoice totals $9,900.00
    draw_totals(page, end_y, [
        ("Subtotal:", "$8,600.00", False),
        ("Tax Amount:", "$640.00", False),
        ("Total Amount Due:", "$9,900.00", True),
    ])
    
    page.insert_text((40, 760), "Note: Higher rate charged due to expedited supply schedule.", fontsize=8, color=(0.6, 0.2, 0.2))
    doc.save(output_path)
    doc.close()


def create_unseen_vendor_invoice(output_path):
    """Creates an invoice from a completely different vendor with an alternate format (tests generalization)."""
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    
    # Modern clean layout for Vortex Cloud Systems
    page.draw_rect(fitz.Rect(40, 40, 555, 95), color=(0.05, 0.5, 0.4), fill=(0.94, 0.99, 0.97))
    page.insert_text((55, 68), "VORTEX CLOUD SYSTEMS INC", fontsize=15, color=(0.05, 0.4, 0.3))
    page.insert_text((55, 84), "Enterprise SaaS & Cloud Infrastructure Solutions", fontsize=9, color=(0.3, 0.4, 0.35))
    
    page.insert_text((420, 68), "TAX INVOICE", fontsize=15, color=(0.05, 0.4, 0.3))
    page.insert_text((420, 84), "# VTX-2026-5541", fontsize=10, color=(0.2, 0.25, 0.2))
    
    draw_meta_box(page, 40, 110, 245, 115, "BILL FROM (VENDOR)", [
        ("Supplier:", "Vortex Cloud Systems Inc"),
        ("GST / Tax ID:", "GSTIN-99AABCU9603R1ZM"),
        ("Address:", "800 Technology Way, Level 12"),
        ("Support:", "accounts@vortexcloud.io"),
    ])
    
    draw_meta_box(page, 310, 110, 245, 115, "BILLING DETAILS", [
        ("Bill No:", "VTX-2026-5541"),
        ("Bill Date:", "2026-10-15"),
        ("Payment Due:", "2026-11-15"),
        ("Currency:", "USD"),
    ])
    
    headers = ["SKU / Code", "Service Description", "Qty", "Rate", "Amount"]
    widths = [85, 220, 50, 75, 85]
    items = [
        ["CLOUD-DED-01", "Dedicated GPU Compute Node (Monthly)", "2", "$1,450.00", "$2,900.00"],
        ["CLOUD-STOR-10", "10TB High-Speed NVMe Storage Tier", "1", "$450.00", "$450.00"],
        ["CLOUD-SUPP-PR", "24/7 Enterprise Tier Support SLA", "1", "$500.00", "$500.00"],
    ]
    
    end_y = draw_table(page, 245, headers, widths, items)
    
    draw_totals(page, end_y, [
        ("Net Amount:", "$3,850.00", False),
        ("Tax / VAT (10%):", "$385.00", False),
        ("Grand Total:", "$4,235.00", True),
    ])
    
    page.insert_text((40, 760), "Electronic invoice generated according to digital accounting standards.", fontsize=8, color=(0.4, 0.45, 0.5))
    doc.save(output_path)
    doc.close()


def main():
    samples_dir = Path(__file__).resolve().parent / "samples"
    samples_dir.mkdir(parents=True, exist_ok=True)
    
    po_path = samples_dir / "sample_purchase_order.pdf"
    clean_inv_path = samples_dir / "sample_invoice_clean.pdf"
    mismatch_inv_path = samples_dir / "sample_invoice_mismatch.pdf"
    duplicate_inv_path = samples_dir / "sample_invoice_duplicate.pdf"
    unseen_inv_path = samples_dir / "sample_invoice_unseen_vendor.pdf"
    
    print("Generating test documents in:", samples_dir)
    
    create_sample_po(str(po_path))
    print(f"  [+] Created: {po_path.name}")
    
    create_clean_invoice(str(clean_inv_path))
    print(f"  [+] Created: {clean_inv_path.name}")
    
    create_mismatch_invoice(str(mismatch_inv_path))
    print(f"  [+] Created: {mismatch_inv_path.name}")
    
    # Duplicate invoice has same content/invoice# as clean invoice
    create_clean_invoice(str(duplicate_inv_path))
    print(f"  [+] Created: {duplicate_inv_path.name} (Duplicate of {clean_inv_path.name})")
    
    create_unseen_vendor_invoice(str(unseen_inv_path))
    print(f"  [+] Created: {unseen_inv_path.name}")
    
    print("\nAll sample documents generated successfully!")


if __name__ == "__main__":
    main()
