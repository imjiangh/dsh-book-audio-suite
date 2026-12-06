"""Studio operations: render one page, preview and re-cut a page segment."""
from __future__ import annotations

import csv
import json
import os
import tempfile


def load_report(out_dir: str) -> dict:
    path = os.path.join(out_dir, "report.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_report(out_dir: str, report: dict) -> None:
    path = os.path.join(out_dir, "report.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)


def write_timeline(out_dir: str, segments: list[dict]) -> None:
    path = os.path.join(out_dir, "timeline.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["page", "part", "label", "file", "start_s", "end_s", "duration_s",
                    "words", "matched", "coverage", "text"])
        for s in segments:
            w.writerow([s.get("page"), s.get("part", ""), s.get("label"), s.get("file"),
                        s.get("start"), s.get("end"), s.get("duration"),
                        s.get("words"), s.get("matched"), s.get("coverage"), s.get("text", "")])


def _source_wav(out_dir: str, audio_path: str) -> str:
    from . import audio

    cache = os.path.join(out_dir, ".cache")
    os.makedirs(cache, exist_ok=True)
    stat = os.stat(audio_path)
    name = f"source-{int(stat.st_mtime)}-{stat.st_size}.wav"
    path = os.path.join(cache, name)
    if not os.path.exists(path):
        info = audio.probe(audio_path)
        audio.decode_wav(audio_path, path, info)
    return path


def _track(out_dir: str):
    from . import audio

    report = load_report(out_dir)
    return audio.WavTrack(_source_wav(out_dir, report["audio"])), report


def preview(out_dir: str, start: float, end: float, output: str) -> dict:
    track, report = _track(out_dir)
    duration = float(report.get("duration_s") or track.duration)
    start = max(0.0, min(float(start), duration - 0.05))
    end = max(start + 0.05, min(float(end), duration))
    track.write_mp3(start, end, output, bitrate=192)
    return {"start": round(start, 2), "end": round(end, 2),
            "duration": round(end - start, 2), "output": output}


def recut(out_dir: str, label: str, start: float, end: float) -> dict:
    track, report = _track(out_dir)
    segments = report.get("segments") or []
    segment = next((s for s in segments if s.get("label") == label), None)
    if segment is None:
        raise SystemExit(f"没有这一页：{label}")
    duration = float(report.get("duration_s") or track.duration)
    start = max(0.0, min(float(start), duration - 0.05))
    end = max(start + 0.05, min(float(end), duration))
    target = os.path.join(out_dir, segment["file"])
    track.write_mp3(start, end, target, bitrate=192)
    segment.update(start=round(start, 2), end=round(end, 2),
                   duration=round(end - start, 2))
    save_report(out_dir, report)
    write_timeline(out_dir, segments)
    return segment


def render_page(pdf: str, page_no: int, width: int, output: str, part: str = "") -> dict:
    from . import ocr

    if not part:
        ocr.render_page(pdf, page_no, output, size=width)
        return {"path": output}

    from PIL import Image

    tmp = tempfile.mkdtemp(prefix="page-half-")
    full = os.path.join(tmp, "full.png")
    ocr.render_page(pdf, page_no, full, size=max(width * 2, 1600))
    image = Image.open(full).convert("RGBA")
    background = Image.new("RGBA", image.size, (255, 255, 255, 255))
    background.alpha_composite(image)
    image = background.convert("RGB")
    w, h = image.size
    if part == "a":
        image = image.crop((0, 0, w, h // 2))
    else:
        image = image.crop((0, h // 2, w, h)).rotate(180)
    image.save(output)
    return {"path": output}
