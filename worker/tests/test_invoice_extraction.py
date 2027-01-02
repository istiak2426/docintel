from decimal import Decimal

from app.extraction.invoice_extractor import extract_invoice
from app.validation.invoice_validator import validate_invoice


def test_extracts_fields_from_text_and_spreadsheet_rows():
    invoice = extract_invoice(
        "Invoice Number | INV-42\n"
        "Invoice Date | 2026-12-30\n"
        "Supplier | Sample Ltd\n"
        "Customer | Buyer Co\n"
        "Subtotal | $1,234.50\n"
        "Tax | $246.90\n"
        "Total | $1,481.40\n"
        "Description | Quantity | Unit Price | Amount\n"
        "Consulting | 2 | 100.00 | 200.00\n"
        "Currency | USD"
    )

    assert invoice["invoice_number"] == "INV-42"
    assert invoice["supplier_name"] == "Sample Ltd"
    assert invoice["subtotal"] == Decimal("1234.50")
    assert invoice["total"] == Decimal("1481.40")
    assert invoice["currency"] == "USD"
    assert invoice["line_items"] == [{
        "description": "Consulting",
        "quantity": Decimal("2"),
        "unit_price": Decimal("100.00"),
        "amount": Decimal("200.00"),
    }]


def test_supports_decimal_comma_and_parenthesized_negative():
    invoice = extract_invoice("Subtotal: 123,45\nTax: (2.50)\nTotal: 120,95")

    assert invoice["subtotal"] == Decimal("123.45")
    assert invoice["tax"] == Decimal("-2.50")
    assert invoice["total"] == Decimal("120.95")


def test_validation_flags_missing_total_and_arithmetic_mismatch():
    missing_total = validate_invoice({"invoice_number": "A", "total": None})
    mismatch = validate_invoice({
        "invoice_number": "A",
        "subtotal": Decimal("10"),
        "tax": Decimal("2"),
        "total": Decimal("13"),
    })

    assert any(error["rule_code"] == "required_total" for error in missing_total)
    assert any(error["rule_code"] == "total_mismatch" for error in mismatch)


def test_validation_flags_missing_fields_and_line_item_inconsistency():
    missing_fields = validate_invoice({"invoice_number": "A"})
    inconsistent_items = validate_invoice(
        {"subtotal": Decimal("24.00")},
        [{
            "description": "Widget",
            "quantity": Decimal("2"),
            "unit_price": Decimal("10.00"),
            "amount": Decimal("25.00"),
        }],
    )

    assert any(error["rule_code"] == "required_supplier_name" for error in missing_fields)
    assert any(error["rule_code"] == "line_item_amount_mismatch" for error in inconsistent_items)
    assert any(error["rule_code"] == "line_items_subtotal_mismatch" for error in inconsistent_items)
