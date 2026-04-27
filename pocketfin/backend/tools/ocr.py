"""
OCR Tool
Extracts raw text from PDF, image, or plain text files.
Falls back gracefully if Tesseract is not installed.
"""
import io
import os
from pathlib import Path
import pytesseract
pytesseract.pytesseract.tesseract_cmd = r"C:\Users\zhouj\anaconda3\envs\si405\Library\bin\tesseract.exe"


def extract_text(file_bytes: bytes, filename: str) -> dict:
    """
    Input:  raw file bytes + filename (used to detect type)
    Output: { raw_text: str, page_count: int, confidence: float, method: str }
    """
    ext = Path(filename).suffix.lower()

    if ext == ".txt":
        return _from_text(file_bytes)
    elif ext == ".pdf":
        return _from_pdf(file_bytes, filename)
    elif ext in (".png", ".jpg", ".jpeg", ".webp", ".tiff"):
        return _from_image(file_bytes)
    else:
        # Try as plain text
        try:
            text = file_bytes.decode("utf-8", errors="ignore")
            return {"raw_text": text, "page_count": 1, "confidence": 0.7, "method": "plaintext"}
        except Exception:
            return {"raw_text": "", "page_count": 0, "confidence": 0.0, "method": "failed"}


def _from_text(file_bytes: bytes) -> dict:
    text = file_bytes.decode("utf-8", errors="ignore")
    return {"raw_text": text, "page_count": 1, "confidence": 1.0, "method": "plaintext"}


def _from_pdf(file_bytes: bytes, filename: str) -> dict:
    """Try pdfplumber first (text PDFs), fall back to Tesseract OCR for scanned PDFs."""
    try:
        import pdfplumber
        text_parts = []
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            page_count = len(pdf.pages)
            for page in pdf.pages:
                # Use extract_text() only — avoids duplicate/garbled output from
                # extract_tables() on complex multi-column financial layouts
                t = page.extract_text(layout=True) or page.extract_text() or ""
                if t.strip():
                    text_parts.append(t)

        full_text = "\n\n".join(text_parts).strip()
        if full_text:
            return {"raw_text": full_text, "page_count": page_count, "confidence": 0.95, "method": "pdfplumber"}

        # If no text extracted, it's a scanned PDF — use OCR
        return _ocr_pdf_pages(file_bytes)

    except ImportError:
        return _ocr_pdf_pages(file_bytes)
    except Exception as e:
        return {"raw_text": f"[PDF extraction failed: {e}]", "page_count": 0, "confidence": 0.0, "method": "failed"}


def _ocr_pdf_pages(file_bytes: bytes) -> dict:
    """Convert PDF pages to images then OCR each page."""
    try:
        import pytesseract
        pytesseract.pytesseract.tesseract_cmd = r"C:\Users\zhouj\anaconda3\envs\si405\Library\bin\tesseract.exe"
        from PIL import Image
        # pdf2image is optional; if not available, skip
        try:
            from pdf2image import convert_from_bytes
            images = convert_from_bytes(file_bytes, dpi=200)
        except ImportError:
            return {"raw_text": "[Install pdf2image for scanned PDF support]", "page_count": 0, "confidence": 0.0, "method": "failed"}

        texts = []
        for img in images:
            texts.append(pytesseract.image_to_string(img))
        return {
            "raw_text": "\n\n".join(texts),
            "page_count": len(images),
            "confidence": 0.75,
            "method": "tesseract_pdf"
        }
    except Exception as e:
        return {"raw_text": f"[OCR failed: {e}]", "page_count": 0, "confidence": 0.0, "method": "failed"}


def _from_image(file_bytes: bytes) -> dict:
    """OCR a single image file."""
    try:
        import pytesseract
        pytesseract.pytesseract.tesseract_cmd = r"C:\Users\zhouj\anaconda3\envs\si405\Library\bin\tesseract.exe"
        from PIL import Image
        img = Image.open(io.BytesIO(file_bytes))
        text = pytesseract.image_to_string(img)
        return {"raw_text": text, "page_count": 1, "confidence": 0.80, "method": "tesseract_image"}
    except ImportError:
        return {"raw_text": "[pytesseract not installed — install Tesseract + pytesseract]", "page_count": 1, "confidence": 0.0, "method": "failed"}
    except Exception as e:
        return {"raw_text": f"[Image OCR failed: {e}]", "page_count": 1, "confidence": 0.0, "method": "failed"}
