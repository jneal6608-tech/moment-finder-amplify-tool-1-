"""Pipeline: transcript -> chunks -> Claude candidates -> snap to sentences -> blend signals -> dedupe -> top N."""

from __future__ import annotations

import bisect
from dataclasses import dataclass, field

from . import llm
from .fixtures import Fixtures
from .scoring import MomentInputs, score
from .timing import Word, chunks, dedupe, snap_to_words, words_between
from .transcript import VideoData, VideoError

REACTION_TAIL_S = 3.0  # laughter/applause lands just after the line
UPFRONT_SHARE_OF_CAP = 0.6
MIN_TAIL_S = 5 * 60  # don't spend a Claude call on a short leftover tail


@dataclass
class Moment:
    start: float
    end: float
    score: float
    title: str
    reason: str
    quote: str
    signals: dict = field(default_factory=dict)


def transcript_lines(words: list[Word], max_words: int = 14, pause_s: float = 0.7) -> list[tuple[float, str]]:
    """Group words into short timed lines: break at sentence ends, pauses, or every max_words."""
    lines: list[tuple[float, str]] = []
    cur: list[Word] = []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        if nxt is None or len(cur) >= max_words or w["w"][-1:] in ".!?" or nxt["s"] - w["e"] >= pause_s:
            lines.append((cur[0]["s"], " ".join(x["w"] for x in cur)))
            cur = []
    return lines


def chunk_prompt(video: VideoData, start: float, end: float, n: int, length: tuple[int, int]) -> str:
    body = "\n".join(f"[{t:.1f}] {txt}" for t, txt in transcript_lines(words_between(video.words, start, end)))
    return (f"Video title: {video.title or 'unknown'}\n"
            f"Clip length range: {length[0]}-{length[1]} seconds\n"
            f"Pick up to {n} moments between {start:.0f}s and {end:.0f}s.\n\n"
            f"Transcript:\n{body}")


def replay_strength(heatmap: list[dict], start: float, end: float) -> float | None:
    """Percentile of the clip's peak 'most replayed' value among all of the video's heatmap bins."""
    if not heatmap:
        return None
    vals = sorted(h["value"] for h in heatmap)
    inside = [h["value"] for h in heatmap if h["end_time"] > start and h["start_time"] < end]
    if not inside:
        return 0.0
    return bisect.bisect_right(vals, max(inside)) / len(vals)


def reaction_strength(video: VideoData, start: float, end: float) -> float | None:
    if not video.has_reaction_tags:
        return None
    n = sum(1 for t in video.reactions if start <= t <= end + REACTION_TAIL_S)
    return min(1.0, n / 2)


def plan_prompts(video: VideoData, want: int, length: tuple[int, int]) -> list[str]:
    per_chunk = max(3, min(8, want + 2))
    return [chunk_prompt(video, a, b, per_chunk, length) for a, b in chunks(video.duration, min_tail_s=MIN_TAIL_S)
            if len(words_between(video.words, a, b)) >= 20]


def find_moments(video: VideoData, want: int, length: tuple[int, int], ledger: llm.Ledger,
                 fixtures: Fixtures | None = None, weights: dict[str, float] | None = None) -> list[Moment]:
    prompts = plan_prompts(video, want, length)
    estimate = sum(llm.usd(llm.estimate_input_tokens(p), 1500) for p in prompts)
    # Leave headroom under the hard cap so a video that passes this check rarely hits the cap mid-way.
    if estimate > UPFRONT_SHARE_OF_CAP * ledger.cap_usd:
        hours = video.duration / 3600
        max_h = hours * UPFRONT_SHARE_OF_CAP * ledger.cap_usd / estimate
        raise VideoError("too_long", f"This video is too long to analyse ({hours:.1f} h of speech). "
                                     f"Moment Finder handles videos up to about {max_h:.0f} h.")

    found: list[llm.FoundMoment] = []
    for p in prompts:
        try:
            found += llm.find_candidates(p, ledger, fixtures)
        except llm.CostCapReached as e:
            ledger.notes.append(f"cost cap reached: {e}")
            raise VideoError("cost_cap", "This video needed more analysis than the per-video limit allows, so it "
                                         "was stopped and not charged.") from None
    return rank(video, found, want, length, weights)


def rank(video: VideoData, found: list[llm.FoundMoment], want: int, length: tuple[int, int],
         weights: dict[str, float] | None = None) -> list[Moment]:
    """Pure step (no network): snap, score, dedupe and keep the top `want`. Re-run cheaply when tuning weights."""
    cands: list[Moment] = []
    for m in found:
        s, e = max(0.0, m.start_s), min(video.duration, m.end_s)
        if e - s < 1:
            continue
        s, e = snap_to_words(s, e, video.words, video.duration, length)
        quote = " ".join(w["w"] for w in words_between(video.words, s, e)).strip()
        if not quote:
            continue
        sc, bd = score(MomentInputs(claude=m.shareability, context_needed=1 - m.standalone,
                                    replay=replay_strength(video.heatmap, s, e),
                                    reaction=reaction_strength(video, s, e), hook=m.hook, payoff=m.payoff),
                       weights)
        cands.append(Moment(s, e, sc, m.title.strip(), m.reason.strip(), quote, bd))
    return dedupe(cands, 0.4)[:want]
