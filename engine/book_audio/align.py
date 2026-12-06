"""Monotonic sequence alignment between ASR words and per-page book text."""
from __future__ import annotations

from dataclasses import dataclass, field

from .text import similar

MATCH = 2.0
FUZZY = 0.8
MISMATCH = -1.0
GAP = -1.0


@dataclass
class PageAlignment:
    page: int
    first_word: float | None = None
    last_word: float | None = None
    matched: int = 0
    total: int = 0

    @property
    def coverage(self) -> float:
        return self.matched / self.total if self.total else 0.0


@dataclass
class Alignment:
    pages: list[PageAlignment]
    boundaries: list[float] = field(default_factory=list)   # len(pages)+1
    warnings: list[str] = field(default_factory=list)


def _score(a: str, b: str) -> float:
    if a == b:
        return MATCH
    if similar(a, b):
        return FUZZY
    return MISMATCH


def align_words(words: list[dict], page_tokens: list[list[str]],
                duration: float, labels: list[str] | None = None) -> Alignment:
    """Align ASR *words* ({"w","s","e"}) to page token lists.

    Returns per-page first/last spoken times and page boundaries, including the
    silent lead-in before the first page and the tail after the last page.
    """
    words = [w for w in words if not w.get("sfx")]

    flat: list[tuple[str, int]] = []
    for pi, toks in enumerate(page_tokens):
        for t in toks:
            flat.append((t, pi))

    n, m = len(words), len(flat)
    stats = [PageAlignment(page=i, total=len(toks)) for i, toks in enumerate(page_tokens)]
    warnings: list[str] = []

    if n == 0 or m == 0:
        boundaries = _equal_split(len(page_tokens), duration)
        warnings.append("没有可对齐的语音或文本，按时间等分")
        return Alignment(pages=stats, boundaries=boundaries, warnings=warnings)

    # backpointer DP: 0 = diag(match), 1 = up(asr gap), 2 = left(page gap)
    NEG = float("-inf")
    dp = [[NEG] * (m + 1) for _ in range(n + 1)]
    bt = [[0] * (m + 1) for _ in range(n + 1)]
    dp[0][0] = 0.0
    for i in range(1, n + 1):
        dp[i][0] = dp[i - 1][0] + GAP
        bt[i][0] = 1
    for j in range(1, m + 1):
        dp[0][j] = dp[0][j - 1] + GAP
        bt[0][j] = 2
    asr_tokens = [w["w"].lower() for w in words]
    for i in range(1, n + 1):
        a = asr_tokens[i - 1]
        prev = dp[i - 1]
        row = dp[i]
        for j in range(1, m + 1):
            diag = prev[j - 1] + _score(a, flat[j - 1][0])
            up = prev[j] + GAP
            left = row[j - 1] + GAP
            if diag >= up and diag >= left:
                row[j] = diag
                bt[i][j] = 0
            elif up >= left:
                row[j] = up
                bt[i][j] = 1
            else:
                row[j] = left
                bt[i][j] = 2

    pairs: list[tuple[int, int]] = []
    i, j = n, m
    while i > 0 or j > 0:
        step = bt[i][j]
        if step == 0:
            pairs.append((i - 1, j - 1))
            i -= 1
            j -= 1
        elif step == 1:
            i -= 1
        else:
            j -= 1
    pairs.reverse()

    for ai, pj in pairs:
        if _score(asr_tokens[ai], flat[pj][0]) < FUZZY:
            continue
        pi = flat[pj][1]
        st = stats[pi]
        st.matched += 1
        w = words[ai]
        st.first_word = w["s"] if st.first_word is None else min(st.first_word, w["s"])
        st.last_word = w["e"] if st.last_word is None else max(st.last_word, w["e"])

    total_tokens = sum(s.total for s in stats)
    total_matched = sum(s.matched for s in stats)
    if total_tokens and total_matched / total_tokens < 0.2:
        warnings.append(f"整体匹配率只有 {total_matched / total_tokens:.0%}，请检查语言或音频是否对应")

    boundaries = _boundaries_from_stats(stats, words, duration, warnings, labels)
    first_start = min((s.first_word for s in stats if s.first_word is not None), default=None)
    if first_start is not None and first_start > 4.0:
        name = labels[0] if labels else "第1页"
        warnings.append(f"{name} 包含约 {first_start:.1f}s 片头音频（标题/音乐）")
    return Alignment(pages=stats, boundaries=boundaries, warnings=warnings)


def _boundaries_from_stats(stats: list[PageAlignment], words: list[dict],
                           duration: float, warnings: list[str],
                           labels: list[str] | None = None) -> list[float]:
    times: list[float] = [0.0]
    for k in range(len(stats) - 1):
        a, b = stats[k], stats[k + 1]
        if a.last_word is not None and b.first_word is not None:
            gap = b.first_word - a.last_word
            if gap > 1.0:
                cut = a.last_word + gap / 2.0          # 长空白/背景音：前后页均分
            else:
                # 先保证上一页的词读完（留 0.05s 尾音），再尽量给下一页留气口
                tail = min(0.35, max(0.12, gap * 0.5))
                cut = min(a.last_word + tail, b.first_word - 0.04)
                cut = max(cut, a.last_word + 0.08)
            times.append(cut)
        elif k == 0 and b.first_word is not None:
            # 开篇页没匹配到词：切在下一页首词前，把片头留给第 1 页
            times.append(max(0.2, b.first_word - 0.4))
        else:
            times.append(float("nan"))
    times.append(duration)

    # Fill unknown cuts by distributing each anchored span by page word counts.
    known = [(i, t) for i, t in enumerate(times) if t == t]
    for (i0, t0), (i1, t1) in zip(known, known[1:]):
        if i1 <= i0 + 1:
            continue
        span = max(0.0, t1 - t0)
        pages = list(range(i0, i1))
        weights = [max(1, stats[p].total) for p in pages]
        total = float(sum(weights))
        acc = 0.0
        for idx, p in enumerate(pages[:-1]):
            acc += weights[idx]
            cut = t0 + span * acc / total
            times[p + 1] = cut
            name = labels[p + 1] if labels else f"第{p + 2}页"
            warnings.append(f"{name} 没有匹配到语音，切点按前后页词数均分")

    # monotonic + minimum duration
    for i in range(1, len(times)):
        if times[i] <= times[i - 1]:
            times[i] = times[i - 1] + 0.4
            warnings.append("时间轴出现逆序，已做单调修正")
    times[0] = 0.0
    times[-1] = max(times[-1], min(duration, times[-2] + 0.4))
    return times


def _equal_split(pages: int, duration: float) -> list[float]:
    if pages <= 0:
        return [0.0, duration]
    step = duration / pages
    return [round(step * i, 4) for i in range(pages)] + [duration]


def snap_boundaries(times: list[float], stats: list[PageAlignment],
                    env, frame_s: float, duration: float,
                    window: float = 1.0) -> list[float]:
    """Move each interior cut to a nearby energy valley, without crossing words."""
    out = list(times)
    for k in range(1, len(out) - 1):
        lo_guard = stats[k - 1].last_word + 0.08 if stats[k - 1].last_word is not None else out[k] - window
        hi_guard = stats[k].first_word - 0.03 if stats[k].first_word is not None else out[k] + window
        lo = max(out[k] - window, lo_guard, out[k - 1] + 0.2)
        hi = min(out[k] + window, hi_guard, out[k + 1] - 0.2)
        # 不切在音效的高能量段中间：先找最近的谷，再夹回允许区间
        if hi > lo:
            from .audio import valley_time
            out[k] = valley_time(out[k], lo, hi, env, frame_s)
    out[0] = 0.0
    out[-1] = duration
    return enforce_min_durations(out)


def enforce_min_durations(times: list[float], min_s: float = 1.2) -> list[float]:
    """Avoid pathological stubs (a few hundred ms) from bad anchors."""
    t = list(times)
    for i in range(1, len(t) - 1):
        if t[i] - t[i - 1] < min_s:
            t[i] = min(t[i - 1] + min_s, t[-1] - 0.2)
    if len(t) > 2 and t[-1] - t[-2] < min_s:
        t[-2] = max(t[0] + min_s, t[-1] - min_s)
    return t
