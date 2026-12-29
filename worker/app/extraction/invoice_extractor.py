import re
from decimal import Decimal, InvalidOperation

LABEL_SEPARATOR = r"\s*(?:[:|]\s*|-\s*|\s+)"


def extract_invoice(text: str) -> dict[str, object | None]:
    return {
        "invoice_number": _match(r"\binvoice\s*(?:number|no\.?|#)" + LABEL_SEPARATOR + r"([A-Za-z0-9][A-Za-z0-9/-]*)", text),
        "invoice_date": _match(r"\b(?:invoice\s*date|date)" + LABEL_SEPARATOR + r"(\d{4}-\d{1,2}-\d{1,2})", text),
        "supplier_name": _match(r"\b(?:supplier|vendor|from)" + LABEL_SEPARATOR + r"([^\r\n]+)", text),
        "customer_name": _match(r"\b(?:customer|bill\s*to)" + LABEL_SEPARATOR + r"([^\r\n]+)", text),
        "subtotal": _money(_match(r"\b(?:subtotal|sub\s*total)\b" + LABEL_SEPARATOR + r"([^\r\n]+)", text)),
        "tax": _money(_match(r"\b(?:tax|vat)\b" + LABEL_SEPARATOR + r"([^\r\n]+)", text)),
        "total": _money(_match(r"\b(?:grand\s*total|total)\b" + LABEL_SEPARATOR + r"([^\r\n]+)", text)),
        "currency": _currency(text),
    }


def _match(pattern: str, text: str) -> str | None:
    match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
    return match.group(1).strip() if match else None


def _money(value: str | None) -> Decimal | None:
    if not value:
        return None
    cleaned = re.sub(r"[^\d.,()\-]", "", value)
    negative = cleaned.startswith("(") and cleaned.endswith(")")
    cleaned = cleaned.strip("()")
    if "," in cleaned and "." in cleaned:
        decimal_separator = "," if cleaned.rfind(",") > cleaned.rfind(".") else "."
        thousands_separator = "." if decimal_separator == "," else ","
        cleaned = cleaned.replace(thousands_separator, "").replace(decimal_separator, ".")
    elif "," in cleaned:
        trailing_digits = len(cleaned) - cleaned.rfind(",") - 1
        cleaned = cleaned.replace(",", ".") if trailing_digits in (1, 2) else cleaned.replace(",", "")
    try:
        amount = Decimal(cleaned)
        return -amount if negative else amount
    except (InvalidOperation, ValueError):
        return None


def _currency(text: str) -> str | None:
    codes = re.findall(r"\b(USD|EUR|GBP|BDT|INR|CAD|AUD|JPY)\b", text, re.IGNORECASE)
    if codes:
        return codes[0].upper()
    symbols = {"$": "USD", "€": "EUR", "£": "GBP", "৳": "BDT", "₹": "INR", "¥": "JPY"}
    for symbol, code in symbols.items():
        if symbol in text:
            return code
    return None
