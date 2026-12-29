from decimal import Decimal


def validate_invoice(invoice: dict[str, object | None]) -> list[dict[str, str]]:
    errors = []
    if not invoice.get("invoice_number"):
        errors.append({"rule_code": "required_invoice_number", "field_name": "invoice_number", "severity": "warning", "message": "Invoice number is missing"})
    if invoice.get("total") is None:
        errors.append({"rule_code": "required_total", "field_name": "total", "severity": "error", "message": "Total is missing"})

    subtotal = invoice.get("subtotal")
    tax = invoice.get("tax")
    total = invoice.get("total")
    if isinstance(subtotal, Decimal) and isinstance(tax, Decimal) and isinstance(total, Decimal):
        if abs(subtotal + tax - total) > Decimal("0.01"):
            errors.append({"rule_code": "total_mismatch", "field_name": "total", "severity": "error", "message": "Subtotal plus tax does not equal total"})
    return errors
