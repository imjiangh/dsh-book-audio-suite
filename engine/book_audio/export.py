"""Re-export every page segment in a chosen audio format."""
from __future__ import annotations

import os
import wave

from . import audio
from .studio import _source_wav, load_report


def _write_wav(track: audio.WavTrack, start: float, end: float, path: str) -> None:
    first = max(0, int(round(start * track.sample_rate)))
    last = min(track.frames, int(round(end * track.sample_rate)))
    data = track.samples[first * track.channels:last * track.channels]
    with wave.open(path, "wb") as handle:
        handle.setnchannels(track.channels)
        handle.setsampwidth(2)
        handle.setframerate(track.sample_rate)
        handle.writeframes(data.tobytes())


def export_all(out_dir: str, fmt: str = "mp3", bitrate: int = 192) -> dict:
    report = load_report(out_dir)
    segments = report.get("segments") or []
    if not segments:
        raise ValueError("还没有切分结果")

    track = audio.WavTrack(_source_wav(out_dir, report["audio"]))
    suffix = f"mp3-{bitrate}" if fmt == "mp3" else fmt
    target = os.path.join(out_dir, f"导出-{suffix}")
    os.makedirs(target, exist_ok=True)
    for stale in os.listdir(target):
        if stale.lower().endswith((".mp3", ".wav")):
            try:
                os.unlink(os.path.join(target, stale))
            except OSError:
                pass

    written: list[str] = []
    for segment in segments:
        page = segment.get("page")
        part = segment.get("part") or ""
        if page:
            stem = f"{int(page):03d}{part}"
        else:
            stem = os.path.splitext(segment["file"])[0]
        if fmt == "mp3":
            path = os.path.join(target, f"{stem}.mp3")
            track.write_mp3(segment["start"], segment["end"], path, bitrate=bitrate)
        else:
            path = os.path.join(target, f"{stem}.wav")
            _write_wav(track, segment["start"], segment["end"], path)
        written.append(os.path.basename(path))

    return {"ok": True, "dir": target, "format": fmt, "bitrate": bitrate,
            "count": len(written), "files": written}
