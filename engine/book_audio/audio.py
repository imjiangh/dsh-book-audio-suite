"""Audio decoding, energy envelope, silence-aware snapping, MP3 segment export."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import wave

import numpy as np

_TOPAZ_FFMPEG = "/Applications/Topaz Video.app/Contents/MacOS/ffmpeg"
_TOPAZ_FFPROBE = "/Applications/Topaz Video.app/Contents/MacOS/ffprobe"
_LAME_RATES = {8000, 11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000}


def ffmpeg_bin() -> str:
    for candidate in (os.environ.get("BOOK_AUDIO_FFMPEG"), shutil.which("ffmpeg"), _TOPAZ_FFMPEG):
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    raise RuntimeError("找不到 ffmpeg：请安装 ffmpeg，或设置 BOOK_AUDIO_FFMPEG")


def ffprobe_bin() -> str:
    ff = ffmpeg_bin()
    sibling = os.path.join(os.path.dirname(ff), "ffprobe")
    for candidate in (os.environ.get("BOOK_AUDIO_FFPROBE"), shutil.which("ffprobe"), sibling, _TOPAZ_FFPROBE):
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    raise RuntimeError("找不到 ffprobe：请安装 ffmpeg，或设置 BOOK_AUDIO_FFPROBE")


def probe(path: str) -> dict:
    out = subprocess.run(
        [ffprobe_bin(), "-v", "error", "-show_entries",
         "format=duration:stream=codec_type,sample_rate,channels,bit_rate",
         "-of", "json", path],
        capture_output=True, text=True, check=True,
    ).stdout
    data = json.loads(out)
    audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), {})
    return {
        "duration": float(data.get("format", {}).get("duration") or 0.0),
        "sample_rate": int(audio.get("sample_rate") or 0),
        "channels": int(audio.get("channels") or 0),
        "bit_rate": int(audio.get("bit_rate") or 0),
    }


def decode_wav(src: str, dst: str, info: dict | None = None) -> dict:
    """Decode to 16-bit PCM WAV, keeping source rate/channels when LAME supports it."""
    info = info or probe(src)
    sr = info["sample_rate"] or 44100
    if sr not in _LAME_RATES:
        sr = 44100
    ch = info["channels"] or 1
    if ch > 2:
        ch = 2
    subprocess.run(
        [ffmpeg_bin(), "-v", "error", "-y", "-i", src,
         "-vn", "-ac", str(ch), "-ar", str(sr), "-c:a", "pcm_s16le", dst],
        check=True,
    )
    return {"sample_rate": sr, "channels": ch}


def read_wav_mono16k(path: str) -> np.ndarray:
    """Mono float32 at 16 kHz, for ASR."""
    with wave.open(path, "rb") as w:
        sr = w.getframerate()
        n = w.getnframes()
        ch = w.getnchannels()
        raw = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        raw = raw.reshape(-1, ch).mean(axis=1)
    if sr != 16000:
        raise ValueError(f"expected 16 kHz wav, got {sr}")
    return raw


def rms_envelope(path: str, frame_s: float = 0.01) -> tuple[np.ndarray, float]:
    with wave.open(path, "rb") as w:
        sr = w.getframerate()
        n = w.getnframes()
        ch = w.getnchannels()
        raw = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        raw = raw.reshape(-1, ch).mean(axis=1)
    step = max(1, int(round(sr * frame_s)))
    usable = len(raw) // step * step
    if usable == 0:
        return np.zeros(0, dtype=np.float32), frame_s
    frames = raw[:usable].reshape(-1, step)
    return np.sqrt((frames ** 2).mean(axis=1)), frame_s


def valley_time(t: float, lo: float, hi: float, env: np.ndarray, frame_s: float) -> float:
    """Snap *t* to the quietest frame inside [lo, hi]."""
    if env.size == 0 or hi <= lo:
        return t
    i0 = max(0, int(lo / frame_s))
    i1 = min(env.size, int(hi / frame_s) + 1)
    if i1 <= i0:
        return t
    window = env[i0:i1]
    idx = int(np.argmin(window))
    return round((i0 + idx) * frame_s + frame_s / 2, 4)


class WavTrack:
    """Whole decoded track in memory; writes MP3 slices with LAME."""

    def __init__(self, path: str):
        with wave.open(path, "rb") as w:
            self.sample_rate = w.getframerate()
            self.channels = w.getnchannels()
            self.width = w.getsampwidth()
            if self.width != 2:
                raise ValueError("only 16-bit PCM is supported")
            self.samples = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        self.frames = len(self.samples) // self.channels
        self.duration = self.frames / self.sample_rate

    def pcm_bytes(self, start: float, end: float) -> bytes:
        f0 = max(0, int(round(start * self.sample_rate)))
        f1 = min(self.frames, int(round(end * self.sample_rate)))
        if f1 <= f0:
            return b""
        return self.samples[f0 * self.channels:f1 * self.channels].tobytes()

    def write_mp3(self, start: float, end: float, dst: str, bitrate: int = 192) -> float:
        import lameenc

        enc = lameenc.Encoder()
        enc.set_bit_rate(bitrate)
        enc.set_in_sample_rate(self.sample_rate)
        enc.set_channels(self.channels)
        enc.set_quality(2)
        data = enc.encode(self.pcm_bytes(start, end))
        data += enc.flush()
        os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
        with open(dst, "wb") as f:
            f.write(data)
        return (min(end, self.duration) - max(0.0, start))
