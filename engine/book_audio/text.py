"""Text normalisation and tokenisation shared by PDF and ASR sides."""
from __future__ import annotations

import re
import unicodedata

_QUOTES = str.maketrans({
    "\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"',
    "\u2013": "-", "\u2014": "-", "\u00a0": " ",
})

# English words (with apostrophes) or single CJK characters.
_TOKEN_RE = re.compile(r"[a-z]+(?:'[a-z]+)?|[\u4e00-\u9fff]")
_SENT_SPLIT_RE = re.compile(r"(?<=[.!?\u3002\uff01\uff1f\u2026])\s+")


def normalize(text: str) -> str:
    if not text:
        return ""
    return unicodedata.normalize("NFKC", text).translate(_QUOTES)


_REPEAT_RE = re.compile(r"(.)\1{2,}")


def tokens(text: str) -> list[str]:
    """Lower-case word tokens; digits are dropped (page numbers, years)."""
    out = []
    for tok in _TOKEN_RE.findall(normalize(text).lower()):
        out.append(_REPEAT_RE.sub(r"\1\1", tok))   # buzzzzz -> buzz
    return out


def sentences(text: str) -> list[str]:
    text = " ".join(normalize(text).split())
    if not text:
        return []
    parts = [p.strip() for p in _SENT_SPLIT_RE.split(text) if p.strip()]
    return parts or [text]


def similar(a: str, b: str) -> bool:
    """Cheap fuzzy match for ASR/PDF spelling drift."""
    if a == b:
        return True
    if len(a) >= 3 and len(b) >= 3 and a.rstrip("s") == b.rstrip("s"):
        return True
    if len(a) >= 5 and len(b) >= 5:
        if a[:4] == b[:4] and abs(len(a) - len(b)) <= 2:
            return True
        # common suffix variants: bat/bats, jump/jumps, jump/jumped
        if a.rstrip("s") == b.rstrip("s"):
            return True
        for suf in ("ing", "ed", "s"):
            if a == b + suf or b == a + suf:
                return True
    return False


def join_words(words: list[str]) -> str:
    return " ".join(words)
