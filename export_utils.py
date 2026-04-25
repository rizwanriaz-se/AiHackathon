from __future__ import annotations

from typing import Any


def build_customer_summary_text(
    customer_profile: dict[str, Any] | None,
    last_interaction_summary: str,
    next_best_actions: list[str] | None,
) -> str:
    # NEW: text block export builder for customer 360 summary
    if not customer_profile:
        return "No customer profile selected."

    complaint_history = customer_profile.get("complaint_history", [])
    product_holdings = customer_profile.get("product_holdings", [])

    lines = [
        "Customer 360 Summary",
        "====================",
        f"Customer ID: {customer_profile.get('customer_id', '-')}",
        f"Name: {customer_profile.get('name', '-')}",
        f"Account Type: {customer_profile.get('account_type', '-')}",
        f"Balance Tier: {customer_profile.get('balance_tier', '-')}",
        f"Risk Rating: {customer_profile.get('risk_rating', '-')}",
        f"Relationship Manager: {customer_profile.get('relationship_manager', '-')}",
        f"Missed Payments (QTD): {customer_profile.get('missed_payments', '-')}",
        f"Open Complaints: {customer_profile.get('open_complaints', '-')}",
        f"Open Complaints Count: {customer_profile.get('open_complaints_count', '-')}",
        f"Contact Log (Last Contact): {customer_profile.get('contact_log', '-')}",
        f"Complaint History: {', '.join(complaint_history) if complaint_history else 'None'}",
        f"Product Holdings: {', '.join(product_holdings) if product_holdings else 'None'}",
        "",
        "Last Interaction Summary:",
        last_interaction_summary or "No interaction summary available.",
        "",
        "Next-Best-Actions:",
    ]

    for action in (next_best_actions or []):
        lines.append(f"- {action}")

    if not next_best_actions:
        lines.append("- No action suggestions available.")

    return "\n".join(lines)


def generate_summary_pdf_bytes(summary_text: str) -> bytes | None:
    # NEW: optional PDF export (requires `fpdf` package)
    try:
        from fpdf import FPDF
    except Exception:
        return None

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Arial", size=11)

    for line in summary_text.splitlines():
        safe_line = line.encode("latin-1", "replace").decode("latin-1")
        pdf.multi_cell(0, 7, txt=safe_line)

    return bytes(pdf.output(dest="S").encode("latin-1"))
