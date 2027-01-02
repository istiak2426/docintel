from decimal import Decimal


def validate_invoice(
    invoice: dict[str, object | None],
    line_items: list[dict[str, object | None]] | None = None,
) -> list[dict[str, str]]:
    errors = []
    required_fields = (
        "invoice_number", "invoice_date", "supplier_name", "customer_name",
        "subtotal", "tax", "total", "currency",
    )
    for field_name in required_fields:
        if invoice.get(field_name) is None:
            severity = "error" if field_name == "total" else "warning"
            errors.append({
                "rule_code": f"required_{field_name}",
                "field_name": field_name,
                "severity": severity,
                "message": f"{field_name.replace('_', ' ').capitalize()} is missing",
            })

    subtotal = invoice.get("subtotal")
    tax = invoice.get("tax")
    total = invoice.get("total")
    if isinstance(subtotal, Decimal) and isinstance(tax, Decimal) and isinstance(total, Decimal):
        if abs(subtotal + tax - total) > Decimal("0.01"):
            errors.append({"rule_code": "total_mismatch", "field_name": "total", "severity": "error", "message": "Subtotal plus tax does not equal total"})

    items = line_items or []
    for line_no, item in enumerate(items, start=1):
        quantity = item.get("quantity")
        unit_price = item.get("unit_price")
        amount = item.get("amount")
        if all(isinstance(value, Decimal) for value in (quantity, unit_price, amount)):
            if abs(quantity * unit_price - amount) > Decimal("0.01"):
                errors.append({
                    "rule_code": "line_item_amount_mismatch",
                    "field_name": f"line_items[{line_no}].amount",
                    "severity": "error",
                    "message": f"Line item {line_no} amount does not equal quantity times unit price",
                })

    if items and isinstance(subtotal, Decimal):
        amounts = [item.get("amount") for item in items]
        if all(isinstance(amount, Decimal) for amount in amounts):
            if abs(sum(amounts, Decimal(0)) - subtotal) > Decimal("0.01"):
                errors.append({
                    "rule_code": "line_items_subtotal_mismatch",
                    "field_name": "subtotal",
                    "severity": "error",
                    "message": "Line item amounts do not add up to subtotal",
                })
    return errors
