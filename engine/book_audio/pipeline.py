"""Single-book and batch orchestration."""
from __future__ import annotations

import csv
import json
import os
import shutil
import tempfile
import time
from dataclasses import dataclass, field

from . import align, asr, audio, pdf
from .text import join_words


@dataclass
class Options:
    language: str | None = "en"
    unit: str = "auto"           # auto | sheet | page
    keep_empty: bool = False
    dedupe: bool = True
    snap: bool = True
    ocr: bool = True
    preview: bool = False
    bitrate: int = 192
    model: str | None = None


@dataclass
class BookResult:
    book: str
    pdf: str
    audio: str
    output_dir: str
    ok: bool = True
    error: str | None = None
    duration: float = 0.0
    pdf_pages: int = 0
    segments: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    asr: dict = field(default_factory=dict)
    elapsed: float = 0.0


def process_book(pdf_path: str, audio_path: str, out_root: str,
                 opts: Options | None = None, book_name: str | None = None) -> BookResult:
    opts = opts or Options()
    name = book_name or os.path.splitext(os.path.basename(pdf_path))[0]
    out_dir = os.path.join(out_root, name)
    res = BookResult(book=name, pdf=pdf_path, audio=audio_path, output_dir=out_dir)
    t0 = time.time()
    try:
        os.makedirs(out_dir, exist_ok=True)
        pages = pdf.read_pages(pdf_path, unit=opts.unit, ocr=opts.ocr)
        res.pdf_pages = len({p.page for p in pages})
        content = pdf.select_content(pages, keep_empty=opts.keep_empty)
        if not content:
            raise RuntimeError("PDF 里没有可用的文字页（可能是扫描版）")
        if not opts.dedupe:
            content = [p for p in pages if p.kind in ("content", "duplicate")]
        res.warnings.extend(_page_warnings(pages))

        info = audio.probe(audio_path)
        res.duration = info["duration"]
        with tempfile.TemporaryDirectory(prefix="book-audio-") as tmp:
            asr_wav = os.path.join(tmp, "asr16k.wav")
            full_wav = os.path.join(tmp, "full.wav")
            _decode_16k(audio_path, asr_wav)
            audio.decode_wav(audio_path, full_wav, info)
            pcm = audio.read_wav_mono16k(asr_wav)
            tr = asr.transcribe(pcm, language=opts.language, model_path=opts.model)
            res.asr = {"language": tr["language"], "probability": tr["language_probability"],
                       "words": tr["words"]}
            res.warnings.extend(_asr_warnings(tr, content))

            al = align.align_words(tr["words"], [p.tokens for p in content], info["duration"],
                                   labels=[p.label for p in content])
            res.warnings.extend(al.warnings)
            times = al.boundaries
            if opts.snap:
                env, frame_s = audio.rms_envelope(full_wav)
                times = align.snap_boundaries(times, al.pages, env, frame_s, info["duration"])
            content, al, times = _trim_matter(content, al, times, info["duration"], res)
            _validate_times(times, info["duration"], res)

            track = audio.WavTrack(full_wav)
            for i, page in enumerate(content):
                start, end = times[i], times[i + 1]
                fname = f"{page.label}.mp3"
                track.write_mp3(start, end, os.path.join(out_dir, fname), bitrate=opts.bitrate)
                st = al.pages[i]
                res.segments.append({
                    "page": page.page,
                    "part": page.part,
                    "label": page.label,
                    "file": fname,
                    "start": round(start, 2),
                    "end": round(end, 2),
                    "duration": round(end - start, 2),
                    "words": st.total,
                    "matched": st.matched,
                    "coverage": round(st.coverage, 2),
                    "text": page.text[:200],
                })

        if opts.preview:
            _write_preview(pdf_path, content, res, out_dir)

        res.elapsed = round(time.time() - t0, 1)
        _write_reports(res, pages, out_dir)
    except Exception as exc:  # keep batch running
        res.ok = False
        res.error = f"{type(exc).__name__}: {exc}"
        res.elapsed = round(time.time() - t0, 1)
    return res


def _trim_matter(content: list[pdf.Page], al, times: list[float],
                 duration: float, res: BookResult):
    """Drop leading/trailing pages that got no narration (front/back matter).

    Their audio is merged into the nearest kept page so nothing goes missing.
    """
    if len(content) <= 2:
        return content, al, times
    cov = [p.coverage for p in al.pages]
    good = [i for i, c in enumerate(cov) if c >= 0.5]
    if not good:
        return content, al, times
    first, last = good[0], good[-1]
    if first == 0 and last == len(content) - 1:
        return content, al, times
    dropped_head = [p.label for p in content[:first]]
    dropped_tail = [p.label for p in content[last + 1:]]
    new_times = [0.0] + times[first + 1:last + 1] + [duration]
    kept = content[first:last + 1]
    if dropped_head:
        res.warnings.append(f"前置页无旁白，跳过并并入 {kept[0].label}：{dropped_head}")
    if dropped_tail:
        res.warnings.append(f"末尾页无旁白，跳过并并入 {kept[-1].label}：{dropped_tail}")
    al.pages = al.pages[first:last + 1]
    return kept, al, new_times


def _decode_16k(src: str, dst: str) -> None:
    import subprocess

    subprocess.run(
        [audio.ffmpeg_bin(), "-v", "error", "-y", "-i", src,
         "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", dst],
        check=True,
    )


def _page_warnings(pages: list[pdf.Page]) -> list[str]:
    warn = []
    dups = [p.label for p in pages if p.kind == "duplicate"]
    if dups:
        warn.append(f"跳过重复页：{dups}")
    blanks = [p.label for p in pages if p.kind == "blank"]
    if blanks:
        warn.append(f"跳过空白/无文字页：{blanks}")
    covers = [p.label for p in pages if p.kind == "cover"]
    if covers:
        warn.append(f"跳过封面/版权页：{covers}")
    ocrd = [p.label for p in pages if p.ocr and p.kind == "content"]
    if ocrd:
        warn.append(f"无文字层，已用 OCR 识别：{ocrd}")
    return warn


def _asr_warnings(tr: dict, content: list[pdf.Page]) -> list[str]:
    warn = []
    spoken = len(tr["words"])
    expected = sum(len(p.tokens) for p in content)
    if expected and spoken < expected * 0.35:
        warn.append(f"识别到的词数明显偏少（{spoken}/{expected}），检查语言或音质")
    return warn


def _validate_times(times: list[float], duration: float, res: BookResult) -> None:
    if len(times) < 2:
        raise RuntimeError("时间轴生成失败")
    if abs(times[-1] - duration) > 1.0:
        res.warnings.append(f"末段结束 {times[-1]:.1f}s 与音频时长 {duration:.1f}s 不一致")
    for i in range(1, len(times)):
        if times[i] - times[i - 1] < 0.8:
            res.warnings.append(f"第 {i} 段过短（{times[i] - times[i - 1]:.2f}s），可能是对齐错误")


def _write_reports(res: BookResult, pages: list[pdf.Page], out_dir: str) -> None:
    with open(os.path.join(out_dir, "timeline.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["page", "part", "label", "file", "start_s", "end_s", "duration_s",
                    "words", "matched", "coverage", "text"])
        for s in res.segments:
            w.writerow([s["page"], s["part"], s["label"], s["file"], s["start"], s["end"],
                        s["duration"], s["words"], s["matched"], s["coverage"], s["text"]])

    report = {
        "book": res.book,
        "ok": res.ok,
        "error": res.error,
        "pdf": res.pdf,
        "audio": res.audio,
        "duration_s": round(res.duration, 2),
        "pdf_pages": res.pdf_pages,
        "kept_pages": [s["label"] for s in res.segments],
        "elapsed_s": res.elapsed,
        "warnings": res.warnings,
        "pages": [p.as_dict() for p in pages],
        "segments": res.segments,
        "asr": res.asr,
    }
    with open(os.path.join(out_dir, "report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)


def _render_sheet(reader, page_no: int, tmp: str):
    """Render one PDF page (whole imposed sheet) to an RGB image on white."""
    import subprocess
    import pypdf
    from PIL import Image

    writer = pypdf.PdfWriter()
    src = reader.pages[page_no - 1]
    try:
        src.mediabox = src.cropbox
    except Exception:
        pass
    writer.add_page(src)
    single = os.path.join(tmp, f"sheet{page_no}.pdf")
    with open(single, "wb") as f:
        writer.write(f)
    png = os.path.join(tmp, f"sheet{page_no}.png")
    subprocess.run(["sips", "-s", "format", "png", "-Z", "1500", single, "--out", png],
                   check=False, capture_output=True)
    if not os.path.exists(png):
        return None
    im = Image.open(png).convert("RGBA")
    bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
    bg.alpha_composite(im)
    return bg.convert("RGB")


def _write_preview(pdf_path: str, content: list[pdf.Page],
                   res: BookResult, out_dir: str) -> None:
    """Contact sheet: one thumbnail per kept book page with its cut time."""
    try:
        from PIL import Image, ImageDraw, ImageFont
        import pypdf
    except Exception:
        return
    reader = pypdf.PdfReader(pdf_path)
    thumbs = []
    cache: dict[int, object] = {}
    with tempfile.TemporaryDirectory(prefix="book-prev-") as tmp:
        for page in content:
            full = cache.get(page.page)
            if full is None:
                full = _render_sheet(reader, page.page, tmp)
                cache[page.page] = full
            if full is None:
                continue
            img = full
            w, h = img.size
            if page.part == "a":
                img = img.crop((0, 0, w, h // 2))
            elif page.part == "b":
                img = img.crop((0, h // 2, w, h)).rotate(180)
            thumbs.append((page, img))
        if not thumbs:
            return
        cols = min(3, len(thumbs))
        rows = (len(thumbs) + cols - 1) // cols
        cw, ch = 560, 700
        sheet = Image.new("RGB", (cols * cw, rows * ch), (250, 250, 248))
        draw = ImageDraw.Draw(sheet)
        font = ImageFont.load_default(size=26)
        for idx, (page, im) in enumerate(thumbs):
            im = im.copy()
            im.thumbnail((cw - 20, ch - 70))
            x = (idx % cols) * cw + 10
            y = (idx // cols) * ch + 44
            sheet.paste(im, (x, y))
            seg = next((s for s in res.segments if s["label"] == page.label), None)
            label = page.label.upper()
            if seg:
                label += f"   {seg['start']:.1f}-{seg['end']:.1f}s"
            draw.text((x, (idx // cols) * ch + 8), label, fill=(20, 40, 60), font=font)
        sheet.save(os.path.join(out_dir, "preview.jpg"), quality=88)
