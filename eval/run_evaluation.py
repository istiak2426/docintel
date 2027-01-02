import csv
import json
import statistics
import tempfile
import time
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

import xlwt
from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app.extraction.invoice_extractor import extract_invoice
from app.parsers.document_parser import parse_document

ROOT = Path("/eval")
FIELDS = (
    "invoice_number", "invoice_date", "supplier_name", "customer_name",
    "subtotal", "tax", "total", "currency", "line_items",
)
INVOICE_FIELDS = FIELDS[:-1]


def _expected(code: str, supplier: str) -> dict[str, object]:
    return {
        "invoice_number": code,
        "invoice_date": "2026-12-30",
        "supplier_name": supplier,
        "customer_name": "Evaluation Buyer",
        "subtotal": Decimal("80.00"),
        "tax": Decimal("20.00"),
        "total": Decimal("100.00"),
        "currency": "USD",
        "line_items": [{
            "description": "Evaluation service",
            "quantity": Decimal("2"),
            "unit_price": Decimal("40.00"),
            "amount": Decimal("80.00"),
        }],
    }


def _lines(labels: dict[str, object], run_id: str | None = None) -> list[str]:
    names = {
        "invoice_number": "Invoice Number", "invoice_date": "Invoice Date",
        "supplier_name": "Supplier", "customer_name": "Customer",
        "subtotal": "Subtotal", "tax": "Tax", "total": "Total", "currency": "Currency",
    }
    lines = [f"{names[field]}: {labels[field]}" for field in INVOICE_FIELDS]
    lines.extend([
        "Description | Quantity | Unit Price | Amount",
        "Evaluation service | 2 | 40.00 | 80.00",
    ])
    if run_id:
        lines.append(f"Batch ID: {run_id}")
    return lines


def _make_image(path: Path, labels: dict[str, object], run_id: str | None = None) -> Path:
    image = Image.new("RGB", (1800, 1100), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 48)
    for line_no, line in enumerate(_lines(labels, run_id)):
        draw.text((60, 35 + line_no * 78), line, fill="black", font=font)
    image.save(path)
    return path


def _make_xlsx(path: Path, labels: dict[str, object], run_id: str | None = None):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Invoice"
    for line in _lines(labels, run_id):
        if ": " in line:
            sheet.append(line.split(": ", 1))
        else:
            sheet.append([cell.strip() for cell in line.split("|")])
    workbook.save(path)


def _make_xls(path: Path, labels: dict[str, object], run_id: str | None = None):
    workbook = xlwt.Workbook()
    sheet = workbook.add_sheet("Invoice")
    for row_no, line in enumerate(_lines(labels, run_id)):
        cells = line.split(": ", 1) if ": " in line else [cell.strip() for cell in line.split("|")]
        for column, value in enumerate(cells):
            sheet.write(row_no, column, value)
    workbook.save(str(path))


def _make_csv(path: Path, labels: dict[str, object], run_id: str | None = None):
    names = {
        "invoice_number": "Invoice Number", "invoice_date": "Invoice Date",
        "supplier_name": "Supplier", "customer_name": "Customer",
        "subtotal": "Subtotal", "tax": "Tax", "total": "Total", "currency": "Currency",
    }
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Field", "Value"])
        for field in FIELDS:
            if field == "line_items":
                continue
            writer.writerow([names[field], labels[field]])
        writer.writerow(["Description", "Quantity", "Unit Price", "Amount"])
        writer.writerow(["Evaluation service", "2", "40.00", "80.00"])
        if run_id:
            writer.writerow(["Batch ID", run_id])


def _same(field: str, expected: object, actual: object) -> bool:
    if expected is None or actual is None:
        return expected is actual
    if field == "line_items":
        if not isinstance(expected, list) or not isinstance(actual, list) or len(expected) != len(actual):
            return False
        actual_names = {"unit_price": "unitPrice"}
        return all(
            all(
                _same(key, expected_item.get(key), actual_item.get(actual_names.get(key, key)))
                for key in ("description", "quantity", "unit_price", "amount")
            )
            for expected_item, actual_item in zip(expected, actual)
        )
    if field in {"subtotal", "tax", "total"}:
        try:
            return Decimal(str(expected)) == Decimal(str(actual))
        except InvalidOperation:
            return False
    if field in {"quantity", "unit_price", "amount"}:
        try:
            return Decimal(str(expected)) == Decimal(str(actual))
        except InvalidOperation:
            return False
    return str(expected).strip().casefold() == str(actual).strip().casefold()


def generate_cases(temp: Path, run_id: str | None = None) -> list[tuple[str, Path, dict[str, object]]]:
    cases = []
    run_suffix = f"-{run_id}" if run_id else "-001"
    digital = _expected(f"PDF-DIGITAL{run_suffix}", "Digital PDF Supplier")
    digital_pdf = temp / "digital.pdf"
    pdf = canvas.Canvas(str(digital_pdf))
    for line_no, line in enumerate(_lines(digital, run_id)):
        pdf.drawString(48, 780 - line_no * 48, line)
    pdf.save()
    cases.append(("pdf_digital", digital_pdf, digital))

    scanned = _expected(f"PDF-OCR{run_suffix}", "Scanned PDF Supplier")
    scan_image = _make_image(temp / "scanned.png", scanned, run_id)
    scan_pdf = temp / "scanned.pdf"
    pdf = canvas.Canvas(str(scan_pdf), pagesize=(900, 550))
    pdf.drawImage(ImageReader(str(scan_image)), 0, 0, width=900, height=550)
    pdf.save()
    cases.append(("pdf_scanned_ocr", scan_pdf, scanned))

    image_expected = _expected(f"IMAGE-OCR{run_suffix}", "Image OCR Supplier")
    image_path = _make_image(temp / "image.png", image_expected, run_id)
    cases.append(("image_ocr", image_path, image_expected))

    xlsx_expected = _expected(f"EXCEL-XLSX{run_suffix}", "XLSX Supplier")
    xlsx_path = temp / "invoice.xlsx"
    _make_xlsx(xlsx_path, xlsx_expected, run_id)
    cases.append(("excel_xlsx", xlsx_path, xlsx_expected))

    xls_expected = _expected(f"EXCEL-XLS{run_suffix}", "Legacy Excel Supplier")
    xls_path = temp / "invoice.xls"
    _make_xls(xls_path, xls_expected, run_id)
    cases.append(("excel_xls", xls_path, xls_expected))

    csv_expected = _expected(f"CSV{run_suffix}", "CSV Supplier")
    csv_path = temp / "invoice.csv"
    _make_csv(csv_path, csv_expected, run_id)
    cases.append(("csv", csv_path, csv_expected))
    return cases


def run():
    samples = []
    with tempfile.TemporaryDirectory(prefix="docintel-eval-") as temp_dir:
        cases = generate_cases(Path(temp_dir))
        for name, path, expected in cases:
            started = time.perf_counter()
            try:
                pages = parse_document(str(path), path.name)
                parsed_text = "\n".join(page.content for page in pages)
                actual = extract_invoice(parsed_text)
                matches = [field for field in FIELDS if _same(field, expected[field], actual[field])]
                samples.append(
                    {
                        "format": name,
                        "status": "completed",
                        "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                        "fields_correct": len(matches),
                        "fields_total": len(FIELDS),
                        "field_accuracy": round(len(matches) / len(FIELDS), 4),
                        "matched_fields": matches,
                        "ocr_confidence": [page.ocr_confidence for page in pages if page.ocr_confidence is not None],
                    }
                )
            except Exception as exc:
                samples.append(
                    {
                        "format": name,
                        "status": "failed",
                        "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                        "fields_correct": 0,
                        "fields_total": len(FIELDS),
                        "field_accuracy": 0,
                        "matched_fields": [],
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )

    fields_correct = sum(sample["fields_correct"] for sample in samples)
    fields_total = sum(sample["fields_total"] for sample in samples)
    latencies = [sample["latency_ms"] for sample in samples]
    documents_completed = sum(sample["status"] == "completed" for sample in samples)
    documents_failed = len(samples) - documents_completed
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset": "six deterministic synthetic invoice fixtures generated at run time; not a real-world accuracy claim",
        "samples": samples,
        "summary": {
            "documents": len(samples),
            "documents_completed": documents_completed,
            "documents_failed": documents_failed,
            "document_success_rate": documents_completed / len(samples) if samples else 0,
            "document_failure_rate": documents_failed / len(samples) if samples else 0,
            "fields_correct": fields_correct,
            "fields_total": fields_total,
            "field_accuracy": round(fields_correct / fields_total, 4) if fields_total else 0,
            "mean_latency_ms": round(statistics.mean(latencies), 2) if latencies else 0,
            "median_latency_ms": round(statistics.median(latencies), 2) if latencies else 0,
            "max_latency_ms": round(max(latencies), 2) if latencies else 0,
        },
    }

    ROOT.mkdir(parents=True, exist_ok=True)
    (ROOT / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    lines = [
        "# Evaluation Results",
        "",
        f"Generated: {report['generated_at_utc']}",
        "",
        "This is a small synthetic smoke benchmark, not a production or representative real-world accuracy claim.",
        "",
        f"- Documents: {len(samples)}",
        f"- Successful / failed documents: {documents_completed} / {documents_failed} "
        f"({report['summary']['document_success_rate']:.1%} success, {report['summary']['document_failure_rate']:.1%} failure)",
        f"- Exact field accuracy: {fields_correct}/{fields_total} ({report['summary']['field_accuracy']:.1%})",
        f"- Mean / median / max latency: {report['summary']['mean_latency_ms']} / {report['summary']['median_latency_ms']} / {report['summary']['max_latency_ms']} ms",
        "",
        "| Format | Status | Field accuracy | Latency (ms) |",
        "|---|---|---:|---:|",
    ]
    for sample in samples:
        lines.append(
            f"| {sample['format']} | {sample['status']} | {sample['fields_correct']}/{sample['fields_total']} "
            f"({sample['field_accuracy']:.1%}) | {sample['latency_ms']} |"
        )
    lines.extend(
        [
            "",
            "Fixtures are generated at run time; no customer documents are used. Timing is specific to the machine/container where the command ran.",
            "",
        ]
    )
    (ROOT / "report.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    run()
