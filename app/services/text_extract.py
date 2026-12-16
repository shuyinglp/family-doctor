from pathlib import Path

from ..config import UPLOAD_DIR

MIN_TEXT_CHARS = 40


def _ocr_engine():
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR()


def _ocr_image(path: Path) -> str:
    engine = _ocr_engine()
    result, _ = engine(str(path))
    if not result:
        return ""
    return "\n".join(item[1] for item in result if len(item) > 1)


def extract_text(relative_path: str) -> tuple[str, int]:
    """返回（全文文本，页数）。文字层不足的 PDF 页自动转 OCR。"""
    import pymupdf

    path = UPLOAD_DIR / relative_path
    suffix = path.suffix.lower()

    if suffix != ".pdf":
        return _ocr_image(path), 1

    document = pymupdf.open(path)
    pages: list[str] = []
    try:
        for index, page in enumerate(document):
            text = page.get_text().strip()
            if len(text) < MIN_TEXT_CHARS:
                pixmap = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
                text = _ocr_image_bytes(pixmap.tobytes("png"))
            pages.append(f"[第{index + 1}页]\n{text}")
    finally:
        document.close()
    return "\n\n".join(pages), len(pages)


def _ocr_image_bytes(data: bytes) -> str:
    engine = _ocr_engine()
    result, _ = engine(data)
    if not result:
        return ""
    return "\n".join(item[1] for item in result if len(item) > 1)
