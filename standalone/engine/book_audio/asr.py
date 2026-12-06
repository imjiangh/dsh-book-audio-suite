"""faster-whisper wrapper with word-level timestamps."""
from __future__ import annotations

import os

import numpy as np

from .text import tokens as text_tokens

_MODEL = None
_MODEL_KEY = None


def model_dir() -> str:
    env = os.environ.get("BOOK_AUDIO_MODEL")
    if env:
        return env
    base = os.path.expanduser("~/Library/Application Support/dsh-book-audio/models/faster-whisper-small")
    if os.path.isdir(base):
        return base
    raise RuntimeError("找不到语音模型：设置 BOOK_AUDIO_MODEL 指向 faster-whisper 模型目录")


def get_model(path: str | None = None):
    global _MODEL, _MODEL_KEY
    path = path or model_dir()
    if _MODEL is None or _MODEL_KEY != path:
        from faster_whisper import WhisperModel

        device = os.environ.get("BOOK_AUDIO_DEVICE", "cpu")
        compute = os.environ.get("BOOK_AUDIO_COMPUTE", "int8" if device == "cpu" else "float16")
        _MODEL = WhisperModel(path, device=device, compute_type=compute,
                              cpu_threads=int(os.environ.get("BOOK_AUDIO_THREADS", "6")))
        _MODEL_KEY = path
    return _MODEL


def transcribe(pcm: np.ndarray, language: str | None = "en",
               model_path: str | None = None) -> dict:
    model = get_model(model_path)
    segments, info = model.transcribe(
        pcm,
        language=language or None,
        beam_size=5,
        word_timestamps=True,
        condition_on_previous_text=False,
        vad_filter=False,
        temperature=0.0,
    )
    words: list[dict] = []
    segs: list[dict] = []
    for seg in segments:
        segs.append({"start": round(float(seg.start), 2), "end": round(float(seg.end), 2),
                     "text": seg.text.strip()})
        for w in (seg.words or []):
            start, end = float(w.start), float(w.end)
            sfx = (end - start) > 3.0
            if sfx:
                # Whisper sometimes emits one token spanning a whole sound effect;
                # it must not become a page boundary anchor.
                end = start + 1.0
            for token in text_tokens(w.word):
                words.append({"w": token, "s": round(start, 3), "e": round(end, 3),
                              "sfx": sfx})
    return {
        "words": words,
        "segments": segs,
        "language": info.language,
        "language_probability": round(float(info.language_probability), 3),
    }
