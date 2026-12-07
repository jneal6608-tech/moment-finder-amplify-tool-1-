"""Transcript timing helpers: chunking, overlap, de-duplication and snapping clips to whole sentences.

`chunks`, `iou`, `dedupe`, `snap_to_words` and `_ends_sentence` are adapted from the author's own moment finder,
with its app-specific dependencies removed. A Word is {"w": text, "s": start seconds, "e": end seconds}.
"""

from __future__ import annotations

from typing import Protocol, TypedDict, TypeVar

CHUNK_S = 20 * 60
OVERLAP_S = 2 * 60


class Word(TypedDict):
    w: str
    s: float
    e: float


class HasSpan(Protocol):
    start: float
    end: float
    score: float


T = TypeVar("T", bound=HasSpan)


def words_between(words: list[Word], start: float, end: float) -> list[Word]:
    """Words whose start time falls inside [start, end]."""
    return [w for w in words if start <= w["s"] <= end]


def fmt_ts(t: float) -> str:
    t = int(max(0.0, t))
    h, m, s = t // 3600, t % 3600 // 60, t % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def chunks(duration_s: float, chunk_s: float = CHUNK_S, overlap_s: float = OVERLAP_S,
           min_tail_s: float = 0.0) -> list[tuple[float, float]]:
    """Overlapping windows covering the whole video, so a moment on a boundary is seen whole at least once.
    A leftover tail shorter than min_tail_s is folded into the last window instead of getting its own."""
    out, start = [], 0.0
    while start < duration_s:
        end = min(duration_s, start + chunk_s)
        if duration_s - end < min_tail_s:
            end = duration_s
        out.append((start, end))
        if end >= duration_s:
            break
        start = end - overlap_s
    return out


def iou(a: tuple[float, float], b: tuple[float, float]) -> float:
    inter = max(0.0, min(a[1], b[1]) - max(a[0], b[0]))
    union = max(a[1], b[1]) - min(a[0], b[0])
    return inter / union if union > 0 else 0.0


def dedupe(cands: list[T], threshold: float = 0.4) -> list[T]:
    """Keep the best-scoring clip of any group that overlaps by IoU >= threshold."""
    kept: list[T] = []
    for c in sorted(cands, key=lambda c: -c.score):
        if all(iou((c.start, c.end), (k.start, k.end)) < threshold for k in kept):
            kept.append(c)
    return kept


def _ends_sentence(w: Word) -> bool:
    return w["w"].rstrip()[-1:] in ".!?"


def snap_to_words(start: float, end: float, words: list[Word], duration: float, length: tuple[int, int],
                  tail_s: float = 1.2) -> tuple[float, float]:
    """Start at the beginning of a sentence, end after a finished sentence plus a short tail that never runs into
    the next word, inside the length range. Without punctuation (auto-captions) pauses act as sentence breaks.
    Changed from the original: the tail stops at the next word, and the length limits add or cut whole sentences."""
    lo, hi = length
    ws = sorted(words, key=lambda w: w["s"])
    inside = words_between(ws, start, end)
    if inside:
        # start: back up to the start of the sentence (a word after punctuation or a long gap), max 6 s
        first = ws.index(inside[0])
        i = first
        while i > 0 and inside[0]["s"] - ws[i - 1]["s"] <= 6.0 and not _ends_sentence(ws[i - 1]) \
                and ws[i]["s"] - ws[i - 1]["e"] < 0.9:
            i -= 1
        start = max(0.0, min(start, ws[i]["s"]) - 0.15)
        # end: run on to the end of the sentence, as long as the clip stays under the max length
        last = ws.index(inside[-1])
        j = last
        while not _ends_sentence(ws[j]) and j + 1 < len(ws) and ws[j + 1]["e"] - start <= hi - tail_s \
                and ws[j + 1]["s"] - ws[j]["e"] < 1.5:
            j += 1
        # too short: add whole sentences while they fit, rather than padding into the middle of one
        while _end_after(ws, j, tail_s) - start < lo:
            k = _next_break(ws, j + 1)
            if k is None or ws[k]["e"] - start > hi - tail_s:
                break
            j = k
        end = max(end, _end_after(ws, j, tail_s))
    if end - start < lo:
        pad = (lo - (end - start)) / 2
        start, end = max(0.0, start - pad), end + pad
    if end - start > hi:
        # too long: cut after the last whole sentence that fits, else at the max length
        fits = [k for k, w in enumerate(ws) if start + lo <= w["e"] <= start + hi and _ends_sentence(w)]
        end = min(_end_after(ws, fits[-1], tail_s), start + hi) if fits else start + hi
    return round(start, 2), round(min(end, duration), 2)


def _next_break(ws: list[Word], k: int) -> int | None:
    """Index of the next word that ends a sentence or is followed by a long pause."""
    while k < len(ws):
        if _ends_sentence(ws[k]) or (k + 1 < len(ws) and ws[k + 1]["s"] - ws[k]["e"] >= 1.5):
            return k
        k += 1
    return None


def _end_after(ws: list[Word], j: int, tail_s: float) -> float:
    """End time after word j plus a short tail that stops before the next word starts."""
    nxt = ws[j + 1]["s"] - 0.05 if j + 1 < len(ws) else float("inf")
    return max(ws[j]["e"], min(ws[j]["e"] + tail_s, nxt))
