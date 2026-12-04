"""Moment scoring: blend whichever signals a moment has into one 0-1 score.

Adapted from the author's own scoring blend. The idea: shareability is a weighted blend of the signals present.
A missing signal (None) is left out and the weights re-normalise over the rest, so a video without a
"most replayed" heatmap or caption reaction tags is never penalised for it. Two or more strong non-Claude signals
agreeing earns a small bonus. A moment that needs outside context to make sense is marked down.

SHARE_WEIGHTS are a starting point only: tune them with eval/run_eval.py, not by feel.
"""

from __future__ import annotations

from dataclasses import dataclass

SHARE_WEIGHTS: dict[str, float] = {
    "claude": 0.50,    # Claude's overall read of how shareable the clip is
    "replay": 0.28,    # YouTube "most replayed" heatmap over the clip (viewer signal)
    "reaction": 0.12,  # audience laughter/applause tags in the captions
    "hook": 0.05,      # Claude: do the first seconds grab attention?
    "payoff": 0.05,    # Claude: is there a punchline, reveal or clear takeaway?
}
SHAREABILITY_WEIGHT = 0.60
CONTEXT_WEIGHT = 0.25
AGREEMENT_BONUS = 0.05


@dataclass
class MomentInputs:
    claude: float | None
    context_needed: float = 0.0
    replay: float | None = None    # None = video has no heatmap
    reaction: float | None = None  # None = captions carry no reaction tags at all
    hook: float | None = None
    payoff: float | None = None


def _clamp(v: float | None) -> float:
    return max(0.0, min(1.0, float(v or 0.0)))


def score(inp: MomentInputs, weights: dict[str, float] | None = None) -> tuple[float, dict]:
    """Return (score 0-1, breakdown). Pure function: no I/O."""
    w = weights or SHARE_WEIGHTS
    parts = {"claude": inp.claude, "replay": inp.replay, "reaction": inp.reaction,
             "hook": inp.hook, "payoff": inp.payoff}
    avail = {k: _clamp(v) for k, v in parts.items() if v is not None and w.get(k, 0) > 0}
    total_w = sum(w[k] for k in avail) or 1.0
    share = sum(w[k] * v for k, v in avail.items()) / total_w
    strong = sum(1 for k, v in avail.items() if k in ("replay", "reaction") and v >= 0.5)
    share = _clamp(share + AGREEMENT_BONUS * max(0, strong - 1))
    ctx = _clamp(inp.context_needed)
    raw = SHAREABILITY_WEIGHT * share - CONTEXT_WEIGHT * ctx
    final = round(max(0.0, raw) / SHAREABILITY_WEIGHT, 3)
    breakdown = {
        "shareability": round(share, 3),
        "contextNeeded": round(ctx, 3),
        "signals": {k: round(v, 3) for k, v in avail.items()},
        "missing": sorted(k for k, v in parts.items() if v is None),
    }
    return final, breakdown
