"""Offline OCR through the macOS Vision framework (PyObjC), for scanned PDFs."""
from __future__ import annotations

import os
import subprocess
import tempfile

import Quartz  # noqa: F401  (ensures the framework is loadable)
import Vision
from Foundation import NSURL


def ocr_image(path: str, languages: tuple[str, ...] = ("en-US", "zh-Hans")) -> list[str]:
    """Return recognised text lines, top-to-bottom."""
    url = NSURL.fileURLWithPath_(path)
    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    request.setRecognitionLanguages_(list(languages))
    request.setUsesLanguageCorrection_(True)
    handler = Vision.VNImageRequestHandler.alloc().initWithURL_options_(url, {})
    ok, err = handler.performRequests_error_([request], None)
    if not ok:
        raise RuntimeError(f"Vision OCR failed: {err}")

    items = []
    for obs in request.results() or []:
        candidates = obs.topCandidates_(1)
        if not candidates:
            continue
        box = obs.boundingBox()
        # Vision's origin is bottom-left; convert to top-down reading order.
        items.append((round(1.0 - box.origin.y, 3), round(box.origin.x, 3),
                      candidates[0].string()))
    items.sort(key=lambda t: (t[0], t[1]))
    return [text for _, _, text in items]


def render_page(pdf_path: str, page_no: int, out_png: str, size: int = 1600) -> bool:
    """Render one PDF page to PNG (full CropBox) with pypdf + sips."""
    import pypdf

    reader = pypdf.PdfReader(pdf_path)
    writer = pypdf.PdfWriter()
    page = reader.pages[page_no - 1]
    try:
        page.mediabox = page.cropbox
    except Exception:
        pass
    writer.add_page(page)
    with tempfile.TemporaryDirectory(prefix="ocr-pdf-") as tmp:
        single = os.path.join(tmp, "page.pdf")
        with open(single, "wb") as f:
            writer.write(f)
        subprocess.run(["sips", "-s", "format", "png", "-Z", str(size), single, "--out", out_png],
                       check=False, capture_output=True)
    return os.path.exists(out_png)


def ocr_half(pdf_path: str, page_no: int, part: str, size: int = 1800) -> str:
    """OCR one half of an imposed sheet (the bottom half is rotated 180 degrees)."""
    from PIL import Image

    tmp = tempfile.mkdtemp(prefix="ocr-half-")
    png = os.path.join(tmp, "sheet.png")
    if not render_page(pdf_path, page_no, png, size=size):
        return ""
    img = Image.open(png).convert("RGBA")
    bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
    bg.alpha_composite(img)
    img = bg.convert("RGB")
    w, h = img.size
    if part == "a":
        img = img.crop((0, 0, w, h // 2))
    else:
        img = img.crop((0, h // 2, w, h)).rotate(180)
    half = os.path.join(tmp, "half.png")
    img.save(half)
    return " ".join(ocr_image(half)).strip()


def ocr_page(pdf_path: str, page_no: int, workdir: str | None = None) -> str:
    """Render and OCR one page; returns lines joined by spaces."""
    tmp = workdir or tempfile.mkdtemp(prefix="ocr-")
    png = os.path.join(tmp, f"p{page_no}.png")
    if not render_page(pdf_path, page_no, png):
        return ""
    lines = ocr_image(png)
    return " ".join(lines).strip()


def ocr_pdf(pdf_path: str, pages: list[int] | None = None) -> dict[int, str]:
    """OCR several pages in one pass; returns {page_no: text}."""
    import pypdf

    total = len(pypdf.PdfReader(pdf_path).pages)
    wanted = pages or list(range(1, total + 1))
    out: dict[int, str] = {}
    with tempfile.TemporaryDirectory(prefix="ocr-book-") as tmp:
        for no in wanted:
            out[no] = ocr_page(pdf_path, no, tmp)
    return out
