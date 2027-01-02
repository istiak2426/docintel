from statistics import mean


def ocr_image(path: str) -> tuple[str, float]:
    from PIL import Image
    import pytesseract
    from pytesseract import Output

    with Image.open(path) as source:
        image = _prepare_for_ocr(source)
        try:
            text = pytesseract.image_to_string(image, config="--psm 6")
            data = pytesseract.image_to_data(image, output_type=Output.DICT, config="--psm 6")
        finally:
            image.close()
    return text.strip(), _average_confidence(data["conf"])


def ocr_pdf_page(path: str, page_no: int) -> tuple[str, float]:
    from pdf2image import convert_from_path
    import pytesseract
    from pytesseract import Output

    images = convert_from_path(path, dpi=200, first_page=page_no, last_page=page_no, fmt="png")
    if not images:
        return "", 0.0
    image = _prepare_for_ocr(images[0])
    try:
        text = pytesseract.image_to_string(image, config="--psm 6")
        data = pytesseract.image_to_data(image, output_type=Output.DICT, config="--psm 6")
    finally:
        image.close()
        images[0].close()
    return text.strip(), _average_confidence(data["conf"])


def _prepare_for_ocr(source):
    from PIL import Image, ImageEnhance, ImageOps

    image = ImageOps.autocontrast(ImageOps.exif_transpose(source).convert("L"))
    if image.width < 1000:
        scale = 2 if image.width < 700 else 1.5
        image = image.resize(
            (round(image.width * scale), round(image.height * scale)),
            Image.Resampling.LANCZOS,
        )
    return ImageEnhance.Contrast(image).enhance(1.35)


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
