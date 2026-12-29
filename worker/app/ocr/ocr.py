from statistics import mean


def ocr_image(path: str) -> tuple[str, float]:
    from PIL import Image, ImageOps
    import pytesseract
    from pytesseract import Output

    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
        text = pytesseract.image_to_string(image, config="--psm 6")
        data = pytesseract.image_to_data(image, output_type=Output.DICT, config="--psm 6")
    return text.strip(), _average_confidence(data["conf"])


def ocr_pdf_page(path: str, page_no: int) -> tuple[str, float]:
    from pdf2image import convert_from_path
    import pytesseract
    from pytesseract import Output

    images = convert_from_path(path, dpi=200, first_page=page_no, last_page=page_no, fmt="png")
    if not images:
        return "", 0.0
    image = images[0].convert("RGB")
    text = pytesseract.image_to_string(image, config="--psm 6")
    data = pytesseract.image_to_data(image, output_type=Output.DICT, config="--psm 6")
    return text.strip(), _average_confidence(data["conf"])


def _average_confidence(values: list[str]) -> float:
    scores = []
    for value in values:
        try:
            score = float(value)
        except (TypeError, ValueError):
            continue
        if score >= 0:
            scores.append(score / 100)
    return round(mean(scores), 4) if scores else 0.0
