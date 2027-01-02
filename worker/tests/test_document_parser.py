from pathlib import Path

import pytest
import xlwt
from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageEnhance, ImageFont
from pypdf.errors import PdfReadError
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app.parsers.document_parser import parse_document


def _draw_invoice(path: Path):
    image = Image.new("RGB", (1800, 700), "white")
    draw = ImageDraw.Draw(image)
    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    font = ImageFont.truetype(font_path, 48)
    lines = [
        "Invoice Number: OCR-1008",
        "Invoice Date: 2026-12-30",
        "Supplier: OCR Test Ltd",
        "Customer: Test Buyer",
        "Subtotal: 80.00",
        "Tax: 20.00",
        "Total: 100.00",
        "Currency: USD",
    ]
    for index, line in enumerate(lines):
        draw.text((60, 40 + index * 75), line, fill="black", font=font)
    image.save(path)
    return path


def test_parses_csv_rows(tmp_path):
    path = tmp_path / "invoice.csv"
    path.write_text("Field,Value\nInvoice Number,CSV-1\nTotal,12.50\n", encoding="utf-8")

    pages = parse_document(str(path))

    assert len(pages) == 1
    assert pages[0].method == "spreadsheet"
    assert "Invoice Number | CSV-1" in pages[0].content


def test_parses_each_xlsx_sheet_as_page(tmp_path):
    path = tmp_path / "invoice.xlsx"
    workbook = Workbook()
    workbook.active.title = "Invoice"
    workbook.active.append(["Invoice Number", "XLSX-1"])
    workbook.create_sheet("Summary").append(["Total", 12.5])
    workbook.save(path)

    pages = parse_document(str(path))

    assert [(page.page_no, page.sheet_name) for page in pages] == [(1, "Invoice"), (2, "Summary")]
    assert pages[0].method == "spreadsheet"
    assert "XLSX-1" in pages[0].content


def test_parses_legacy_xls_sheet(tmp_path):
    path = tmp_path / "invoice.xls"
    workbook = xlwt.Workbook()
    sheet = workbook.add_sheet("Invoice")
    sheet.write(0, 0, "Invoice Number")
    sheet.write(0, 1, "XLS-1")
    workbook.save(str(path))

    pages = parse_document(str(path))

    assert pages[0].sheet_name == "Invoice"
    assert "XLS-1" in pages[0].content


def test_extracts_digital_pdf_text(tmp_path):
    path = tmp_path / "digital.pdf"
    pdf = canvas.Canvas(str(path))
    pdf.drawString(72, 720, "Invoice Number: PDF-1")
    pdf.drawString(72, 680, "Total: 12.50")
    pdf.save()

    pages = parse_document(str(path))

    assert len(pages) == 1
    assert pages[0].method == "digital"
    assert "PDF-1" in pages[0].content


def test_parses_every_pdf_page(tmp_path):
    path = tmp_path / "multi-page.pdf"
    pdf = canvas.Canvas(str(path))
    pdf.drawString(72, 720, "Invoice Number: PDF-1")
    pdf.showPage()
    pdf.drawString(72, 720, "Continuation page")
    pdf.save()

    pages = parse_document(str(path))

    assert [page.page_no for page in pages] == [1, 2]
    assert "PDF-1" in pages[0].content
    assert "Continuation page" in pages[1].content


def test_reports_corrupted_pdf(tmp_path):
    path = tmp_path / "corrupted.pdf"
    path.write_bytes(b"not a valid PDF")

    with pytest.raises(PdfReadError):
        parse_document(str(path))


def test_ocr_reads_image_invoice(tmp_path):
    path = _draw_invoice(tmp_path / "invoice.png")

    page = parse_document(str(path))[0]

    assert page.method == "ocr"
    assert "OCR-1008" in page.content
    assert page.ocr_confidence is not None and page.ocr_confidence > 0


def test_ocr_improves_low_resolution_low_contrast_image(tmp_path):
    source_path = _draw_invoice(tmp_path / "source.png")
    path = tmp_path / "degraded.png"
    with Image.open(source_path) as source:
        degraded = source.resize((720, 280), Image.Resampling.LANCZOS)
        ImageEnhance.Contrast(degraded).enhance(0.35).save(path)

    page = parse_document(str(path))[0]

    assert "OCR-1008" in page.content
    assert page.ocr_confidence is not None and page.ocr_confidence > 0


def test_ocr_reads_scanned_pdf_page(tmp_path):
    image_path = _draw_invoice(tmp_path / "scan.png")
    pdf_path = tmp_path / "scan.pdf"
    pdf = canvas.Canvas(str(pdf_path), pagesize=(900, 350))
    pdf.drawImage(ImageReader(str(image_path)), 0, 0, width=900, height=350)
    pdf.save()

    page = parse_document(str(pdf_path))[0]

    assert page.method == "ocr"
    assert "OCR-1008" in page.content


def test_rejects_unknown_extension(tmp_path):
    path = tmp_path / "invoice.doc"
    path.write_text("not supported", encoding="utf-8")

    with pytest.raises(ValueError, match="Unsupported file type"):
        parse_document(str(path))
