"""PDF page extraction: text, imposed-sheet splitting, duplicates, covers, blanks."""
from __future__ import annotations

import hashlib
import logging
import os
from dataclasses import dataclass, field, asdict

import pypdf

from .text import tokens

logging.getLogger("pypdf").setLevel(logging.ERROR)


@dataclass
class Page:
    page: int                     # 1-based PDF page number
    part: str = ""                # "" | "a" | "b" (two book pages imposed on one sheet)
    text: str = ""
    tokens: list[str] = field(default_factory=list)
    image_hash: str = ""
    kind: str = "content"         # content | cover | blank | duplicate
    dup_of: str | None = None     # label of the first copy
    ocr: bool = False             # text came from OCR

    @property
    def label(self) -> str:
        return f"p{self.page:02d}{self.part}"

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class Sheet:
    page: int
    texts: list[tuple[str, str]]  # [(part, text)] in reading order
    image_hash: str = ""
    imposed: bool = False
    kind: str = "content"
    ocr: bool = False


def _image_hash(page) -> str:
    """Hash the raw image XObjects drawn on the page (detects true duplicates)."""
    hashes = []
    try:
        resources = page.get("/Resources")
        if resources is None:
            return ""
        xobjects = resources.get("/XObject")
        if xobjects is None:
            return ""
        for name in xobjects:
            obj = xobjects[name].get_object()
            if obj.get("/Subtype") != "/Image":
                continue
            try:
                data = obj.get_data()
            except Exception:
                data = getattr(obj, "_data", b"") or b""
            if data:
                hashes.append(hashlib.sha1(data).hexdigest())
    except Exception:
        return ""
    return "|".join(sorted(hashes))


def _chunks_with_y(page) -> list[tuple[float, str]]:
    """(baseline y in user space, text) for every text chunk on the page."""
    out: list[tuple[float, str]] = []

    def visitor(text, cm, tm, font_dict, font_size):
        t = (text or "").strip()
        if not t:
            return
        y = cm[1] * tm[4] + cm[3] * tm[5] + cm[5]
        out.append((y, t))

    try:
        page.extract_text(visitor_text=visitor)
    except Exception:
        return []
    return out


def _is_imposed(page) -> tuple[bool, float]:
    """A print imposition puts two book pages on one sheet with a doubled crop box."""
    try:
        crop = page.cropbox
        media = page.mediabox
        crop_h = float(crop.height)
        media_h = float(media.height)
        if crop_h <= 0:
            return False, 0.0
        offset = float(media.lower_left[1]) - float(crop.lower_left[1])
        if media_h > 0 and offset >= 0.4 * crop_h:
            return True, float(media.lower_left[1])
    except Exception:
        pass
    return False, 0.0


def read_pages(pdf_path: str, unit: str = "auto", ocr: bool = True) -> list[Page]:
    """Extract book pages.

    unit: "auto" splits imposed sheets at the MediaBox boundary, "sheet" keeps
    one item per PDF page, "page" forces splitting when the sheet looks imposed.
    """
    reader = pypdf.PdfReader(pdf_path)
    sheets: list[Sheet] = []
    for i, raw in enumerate(reader.pages):
        imposed, split_y = _is_imposed(raw)
        sheet = Sheet(page=i + 1, texts=[], image_hash=_image_hash(raw), imposed=imposed)
        if unit == "sheet":
            imposed = False
        if imposed and unit in ("auto", "page"):
            chunks = _chunks_with_y(raw)
            top = " ".join(t for y, t in chunks if y >= split_y).strip()
            bottom = " ".join(t for y, t in chunks if y < split_y).strip()
            if top:
                sheet.texts.append(("a", top))
            if bottom:
                sheet.texts.append(("b", bottom))
        if not sheet.texts:
            try:
                text = " ".join((raw.extract_text() or "").split())
            except Exception:
                text = ""
            sheet.texts = [("", text)]
        if ocr and not any(tokens(t) for _, t in sheet.texts):
            sheet.texts = _ocr_sheet(pdf_path, i + 1, imposed, split_y)
            sheet.ocr = True
        sheets.append(sheet)

    _classify(sheets)
    return _expand(sheets)


_COPYRIGHT_HINTS = ("copyright", "all rights reserved", "isbn", "published by")


def _ocr_sheet(pdf_path: str, page_no: int, imposed: bool, split_y: float):
    """OCR a page that has no text layer; split imposed sheets into their halves."""
    from . import ocr as ocr_mod

    if not imposed:
        return [("", ocr_mod.ocr_page(pdf_path, page_no))]
    return [("a", ocr_mod.ocr_half(pdf_path, page_no, "a")),
            ("b", ocr_mod.ocr_half(pdf_path, page_no, "b"))]


def _sheet_words(sheet: Sheet) -> list[str]:
    out: list[str] = []
    for _, text in sheet.texts:
        out.extend(tokens(text))
    return out


def _classify(sheets: list[Sheet]) -> None:
    for idx, sheet in enumerate(sheets):
        low = " ".join(t for _, t in sheet.texts).lower()
        words = _sheet_words(sheet)
        if any(h in low for h in _COPYRIGHT_HINTS):
            sheet.kind = "cover"
        elif not words:
            sheet.kind = "blank"
        else:
            for j in range(idx - 1, max(-1, idx - 4), -1):
                prev = sheets[j]
                if (_sheet_words(prev) == words and prev.image_hash
                        and prev.image_hash == sheet.image_hash):
                    sheet.kind = "duplicate"
                    break


def _expand(sheets: list[Sheet]) -> list[Page]:
    pages: list[Page] = []
    for sheet in sheets:
        for part, text in sheet.texts:
            pages.append(Page(
                page=sheet.page,
                part=part,
                text=text,
                tokens=tokens(text),
                image_hash=sheet.image_hash,
                kind=sheet.kind if sheet.kind != "duplicate" else "duplicate",
                ocr=sheet.ocr,
            ))
    # mark dup_of with the label of the first copy
    seen: dict[tuple, str] = {}
    for p in pages:
        key = (tuple(p.tokens), p.image_hash, p.kind)
        if p.kind == "duplicate":
            p.dup_of = seen.get(key)
        elif p.kind == "content":
            seen.setdefault(key, p.label)
    return pages


def select_content(pages: list[Page], keep_empty: bool = False) -> list[Page]:
    first = next((p for p in pages if p.kind == "content"), None)
    last = next((p for p in reversed(pages) if p.kind == "content"), None)
    if first is None or last is None:
        return []
    selected: list[Page] = []
    for p in pages:
        if p.kind == "content":
            selected.append(p)
        elif p.kind == "blank" and keep_empty and first.page < p.page < last.page:
            selected.append(p)
    return selected


_AUDIO_EXT = {".mp3", ".m4a", ".wav", ".aac", ".flac"}


def pair_book(pdf_dir: str, audio_dir: str) -> list[tuple[str, str, str]]:
    """Match every PDF in *pdf_dir* with an audio file by leading number or stem."""
    pdfs = sorted(f for f in os.listdir(pdf_dir) if f.lower().endswith(".pdf"))
    audios = [f for f in os.listdir(audio_dir)
              if os.path.splitext(f)[1].lower() in _AUDIO_EXT]
    by_num: dict[str, str] = {}
    by_stem: dict[str, str] = {}
    for a in audios:
        stem = os.path.splitext(a)[0]
        head = stem.split("_")[0]
        if head.isdigit():
            by_num.setdefault(head, a)
        by_stem.setdefault(stem.lower(), a)

    pairs = []
    for pdf in pdfs:
        stem = os.path.splitext(pdf)[0]
        head = stem.split("_")[0]
        audio = by_num.get(head) if head.isdigit() else None
        if audio is None:
            audio = by_stem.get(stem.lower())
        if audio:
            pairs.append((os.path.join(pdf_dir, pdf), os.path.join(audio_dir, audio), stem))
    return pairs
