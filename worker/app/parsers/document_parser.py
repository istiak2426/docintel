import csv
import io
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ParsedPage:
    page_no: int
    content: str
    method: str
    sheet_name: str | None = None
    ocr_confidence: float | None = None


SUPPORTED_EXTENSIONS = {
    ".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp",
    ".txt", ".csv", ".xlsx", ".xlsm", ".xls",
}


def parse_document(path: str, file_name: str | None = None) -> list[ParsedPage]:
    extension = Path(file_name or path).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file type: {extension or '(no extension)'}")
    if extension == ".pdf":
        return parse_pdf(path)
    if extension in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}:
        return [parse_image(path)]
    if extension == ".csv":
        return [parse_csv(path)]
    if extension == ".txt":
        content = Path(path).read_text(encoding="utf-8-sig", errors="replace")
        return [ParsedPage(1, content, "digital")]
    return parse_excel(path, extension)


def parse_pdf(path: str) -> list[ParsedPage]:
    from pypdf import PdfReader

    reader = PdfReader(path, strict=False)
    pages: list[ParsedPage] = []
    for page_no, page in enumerate(reader.pages, start=1):
        digital_text = (page.extract_text() or "").strip()
        if digital_text:
            pages.append(ParsedPage(page_no, digital_text, "digital"))
        else:
            from app.ocr.ocr import ocr_pdf_page

            text, confidence = ocr_pdf_page(path, page_no)
            pages.append(ParsedPage(page_no, text, "ocr", ocr_confidence=confidence))
    return pages


def parse_image(path: str) -> ParsedPage:
    from app.ocr.ocr import ocr_image

    text, confidence = ocr_image(path)
    return ParsedPage(1, text, "ocr", ocr_confidence=confidence)


def parse_csv(path: str) -> ParsedPage:
    raw = Path(path).read_bytes()
    text = raw.decode("utf-8-sig", errors="replace")
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel

    rows = list(csv.reader(io.StringIO(text), dialect))
    content = "\n".join(" | ".join(cell.strip() for cell in row) for row in rows if any(cell.strip() for cell in row))
    return ParsedPage(1, content, "spreadsheet", sheet_name=Path(path).stem)


def parse_excel(path: str, extension: str) -> list[ParsedPage]:
    if extension == ".xls":
        return _parse_xls(path)

    from openpyxl import load_workbook

    workbook = load_workbook(path, read_only=True, data_only=True)
    pages: list[ParsedPage] = []
    try:
        for page_no, sheet in enumerate(workbook.worksheets, start=1):
            lines = []
            for row in sheet.iter_rows(values_only=True):
                cells = [_format_cell(value) for value in row]
                if any(cells):
                    lines.append(_join_cells(cells))
            pages.append(ParsedPage(page_no, "\n".join(lines), "spreadsheet", sheet.title))
    finally:
        workbook.close()
    return pages


def _parse_xls(path: str) -> list[ParsedPage]:
    import xlrd

    workbook = xlrd.open_workbook(path, on_demand=True)
    pages: list[ParsedPage] = []
    try:
        for page_no, sheet in enumerate(workbook.sheets(), start=1):
            lines = []
            for row_no in range(sheet.nrows):
                cells = [_format_cell(value) for value in sheet.row_values(row_no)]
                if any(cells):
                    lines.append(_join_cells(cells))
            pages.append(ParsedPage(page_no, "\n".join(lines), "spreadsheet", sheet.name))
    finally:
        workbook.release_resources()
    return pages


def _format_cell(value: object) -> str:
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _join_cells(cells: list[str]) -> str:
    while cells and not cells[-1]:
        cells.pop()
    return " | ".join(cells)
