"""Text-driven splitting: transcribe an audio, split at arbitrary symbols, zip."""
from __future__ import annotations

import json
import os
import re
import subprocess
import uuid
import zipfile

from . import align, asr, audio
from .text import tokens

PROJECTS = os.path.expanduser("~/Library/Application Support/dsh-book-audio/projects")
SEPARATORS = set("|｜/\n\r")


def project_dir(pid: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{8,32}", pid or ""):
        raise ValueError("非法的项目 id")
    return os.path.join(PROJECTS, pid)


def _decode_16k(src: str, dst: str) -> None:
    subprocess.run(
        [audio.ffmpeg_bin(), "-v", "error", "-y", "-i", src,
         "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", dst],
        check=True,
    )


def transcribe(audio_path: str, language: str = "en", pid: str | None = None) -> dict:
    pid = pid or uuid.uuid4().hex[:12]
    directory = project_dir(pid)
    os.makedirs(directory, exist_ok=True)
    info = audio.probe(audio_path)
    wav = os.path.join(directory, "asr16k.wav")
    _decode_16k(audio_path, wav)

    import wave
    import numpy as np

    with wave.open(wav, "rb") as handle:
        rate = handle.getframerate()
        frames = handle.getnframes()
        pcm = np.frombuffer(handle.readframes(frames), dtype=np.int16).astype(np.float32) / 32768.0
    payload = asr.transcribe(pcm, language=None if language == "auto" else language)
    text = " ".join(segment["text"] for segment in payload["segments"])

    meta = {
        "project": pid,
        "audio": audio_path,
        "duration": info["duration"],
        "language": payload["language"],
        "text": text,
        "words": payload["words"],
    }
    with open(os.path.join(directory, "project.json"), "w", encoding="utf-8") as handle:
        json.dump(meta, handle, ensure_ascii=False, indent=2)
    return {
        "project": pid,
        "duration": info["duration"],
        "language": payload["language"],
        "text": text,
        "word_count": len(payload["words"]),
    }


def _load_project(pid: str) -> dict:
    path = os.path.join(project_dir(pid), "project.json")
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _source_wav(pid: str, audio_path: str) -> str:
    directory = project_dir(pid)
    stat = os.stat(audio_path)
    path = os.path.join(directory, f"source-{int(stat.st_mtime)}-{stat.st_size}.wav")
    if not os.path.exists(path):
        audio.decode_wav(audio_path, path, audio.probe(audio_path))
    return path


def split_text(pid: str, text: str, language: str | None = None) -> dict:
    meta = _load_project(pid)
    words = meta["words"]
    duration = float(meta["duration"])

    groups: list[str] = []
    current: list[str] = []
    for char in text:
        if char in SEPARATORS:
            groups.append("".join(current))
            current = []
        else:
            current.append(char)
    groups.append("".join(current))

    segments = [group.strip() for group in groups if tokens(group)]
    if not segments:
        raise ValueError("没有可切分的句子：请检查文字稿")

    page_tokens = [tokens(segment) for segment in segments]
    labels = [f"seg-{index + 1:03d}" for index in range(len(segments))]
    result = align.align_words(words, page_tokens, duration, labels=labels)
    times = result.boundaries
    times[-1] = duration

    out_dir = os.path.join(project_dir(pid), "segments")
    os.makedirs(out_dir, exist_ok=True)
    for old in os.listdir(out_dir):
        if old.endswith(".mp3"):
            os.unlink(os.path.join(out_dir, old))

    track = audio.WavTrack(_source_wav(pid, meta["audio"]))
    records = []
    for index, segment in enumerate(segments):
        start, end = times[index], times[index + 1]
        if end <= start:
            continue
        filename = f"seg-{index + 1:03d}.mp3"
        track.write_mp3(start, end, os.path.join(out_dir, filename), bitrate=192)
        stat = result.pages[index]
        records.append({
            "index": index + 1,
            "label": labels[index],
            "file": filename,
            "start": round(start, 2),
            "end": round(end, 2),
            "duration": round(end - start, 2),
            "coverage": round(stat.coverage, 2),
            "text": segments[index],
        })

    with open(os.path.join(project_dir(pid), "segments.json"), "w", encoding="utf-8") as handle:
        json.dump({"segments": records}, handle, ensure_ascii=False, indent=2)
    return {"segments": records, "count": len(records)}


def resplit_book(out_dir: str, text: str) -> dict:
    """Re-cut a PDF book from a line-per-segment transcript.

    Lines may be added, merged or removed; pages are assigned by position from
    the previous result, and extra lines get a plain sequential label.
    """
    from .studio import _source_wav, load_report, save_report, write_timeline

    report = load_report(out_dir)
    old = report.get("segments") or []
    words = (report.get("asr") or {}).get("words") or []
    if not words:
        raise ValueError("这份报告没有转写数据，请重新切分")
    duration = float(report.get("duration_s") or 0)

    lines: list[str] = []
    for raw in re.split(r"[\n\r]+", text):
        for part in re.split(r"[|｜]", raw):
            if tokens(part):
                lines.append(part.strip())
    if not lines:
        raise ValueError("文字稿是空的")

    page_tokens = [tokens(line) for line in lines]
    labels: list[str] = []
    files: list[str] = []
    pages: list[int | None] = []
    parts: list[str] = []
    for index, _ in enumerate(lines):
        if index < len(old):
            source = old[index]
            labels.append(source.get("label") or f"seg-{index + 1:03d}")
            files.append(source.get("file") or f"seg-{index + 1:03d}.mp3")
            pages.append(source.get("page"))
            parts.append(source.get("part", ""))
        else:
            label = f"seg-{index + 1:03d}"
            labels.append(label)
            files.append(f"{label}.mp3")
            pages.append(None)
            parts.append("")

    result = align.align_words(words, page_tokens, duration, labels=labels)
    times = result.boundaries
    times[-1] = duration

    track = audio.WavTrack(_source_wav(out_dir, report["audio"]))
    segments: list[dict] = []
    for index, line in enumerate(lines):
        start, end = times[index], times[index + 1]
        if end <= start:
            continue
        track.write_mp3(start, end, os.path.join(out_dir, files[index]), bitrate=192)
        stat = result.pages[index]
        segments.append({
            "page": pages[index],
            "part": parts[index],
            "label": labels[index],
            "file": files[index],
            "start": round(start, 2),
            "end": round(end, 2),
            "duration": round(end - start, 2),
            "words": len(page_tokens[index]),
            "matched": stat.matched,
            "coverage": round(stat.coverage, 2),
            "text": line,
        })

    keep = {segment["file"] for segment in segments}
    for name in os.listdir(out_dir):
        if name.endswith(".mp3") and name not in keep:
            try:
                os.unlink(os.path.join(out_dir, name))
            except OSError:
                pass

    report["segments"] = segments
    save_report(out_dir, report)
    write_timeline(out_dir, segments)
    return {"segments": segments, "count": len(segments)}


def export_zip(pid: str, output: str) -> str:
    directory = project_dir(pid)
    segments = os.path.join(directory, "segments")
    if not os.path.isdir(segments):
        raise ValueError("还没有切分结果")
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(os.listdir(segments)):
            if name.endswith(".mp3"):
                archive.write(os.path.join(segments, name), f"segments/{name}")
        for extra in ("segments.json", "project.json"):
            path = os.path.join(directory, extra)
            if os.path.exists(path):
                archive.write(path, extra)
    return output
