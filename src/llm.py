"""Ask Claude Haiku for candidate clip moments in one transcript chunk, with a per-video cost ledger and hard cap."""

from __future__ import annotations

import hashlib
import logging
import os
from dataclasses import dataclass, field

from pydantic import BaseModel, Field

from .fixtures import Fixtures

log = logging.getLogger(__name__)

MODEL = "claude-haiku-5-5"
PRICE_IN_PER_TOK = 0.10 / 1e6   # USD, prompts up to 100K tokens
PRICE_OUT_PER_TOK = 0.50 / 1e6  # USD, output incl. thinking
MAX_TOKENS = 4000
EFFORT = "low"
# Hard cap on AI spend for one video. A video whose estimate is over this is refused before any call;
# a run that would cross it mid-way stops that video cleanly (and it is not charged).
MAX_AI_USD_PER_VIDEO = float(os.environ.get("MF_MAX_AI_USD_PER_VIDEO", "0.02"))
PROMPT_VERSION = "p1"

SYSTEM = """You are a senior short-form video editor. You find moments in long videos that work as standalone \
vertical clips on TikTok, YouTube Shorts and Instagram Reels.

You get one part of a video's transcript. Each line starts with its start time in seconds, like [123.4].

A strong moment:
- hooks a scrolling viewer in its first 3 seconds: a bold claim, a question, a surprising line, conflict or emotion;
- has a payoff: a punchline, a reveal, the end of a story, a clear insight or a useful tip;
- makes sense to someone who has not seen the rest of the video.

Rules:
- start_s is the time of the line where the hook starts. end_s is just after the line where the payoff ends.
  Use times from the transcript. Keep each moment inside the length range given.
- Skip intros, sponsor reads, requests to like or subscribe, outros and filler.
- title: an on-screen hook a clipper could use, at most 10 words, in the transcript's language. No hashtags or
  emojis. Do not promise more than the clip delivers.
- reason: one plain sentence on why the moment works. No hype words.
- Scores run from 0 to 1. Be strict: an average moment is 0.5, and 0.9 is rare.
- Return fewer moments if this part is weak. Never invent words that are not in the transcript."""


class FoundMoment(BaseModel):
    start_s: float = Field(description="Start time in seconds, from the transcript line where the hook begins")
    end_s: float = Field(description="End time in seconds, just after the payoff line")
    title: str = Field(description="On-screen hook, at most 10 words")
    reason: str = Field(description="One sentence on why this works as a short clip")
    shareability: float = Field(description="0-1: how likely viewers watch to the end and share it")
    hook: float = Field(description="0-1: how strongly the first 3 seconds grab a scrolling viewer")
    payoff: float = Field(description="0-1: how satisfying the punchline, reveal or takeaway is")
    standalone: float = Field(description="0-1: how well it makes sense without the rest of the video")


class FoundMoments(BaseModel):
    moments: list[FoundMoment]


class CostCapReached(Exception):
    pass


class ConfigError(Exception):
    """The Actor itself is misconfigured (e.g. no API key): stop the run, it is not the video's fault."""


def usd(input_tokens: int, output_tokens: int) -> float:
    return input_tokens * PRICE_IN_PER_TOK + output_tokens * PRICE_OUT_PER_TOK


def estimate_input_tokens(text: str) -> int:
    return len(text) // 3 + 400  # transcripts with timestamps run ~3-4 chars per token; +system prompt


@dataclass
class Ledger:
    """Tokens and dollars spent on one video."""

    cap_usd: float = MAX_AI_USD_PER_VIDEO
    calls: int = 0
    replayed_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    usd: float = 0.0
    notes: list[str] = field(default_factory=list)

    def add(self, input_tokens: int, output_tokens: int, replayed: bool = False) -> None:
        self.calls += 1
        self.replayed_calls += replayed
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        self.usd = round(self.usd + usd(input_tokens, output_tokens), 6)

    def to_json(self) -> dict:
        return {"model": MODEL, "calls": self.calls, "replayedCalls": self.replayed_calls,
                "inputTokens": self.input_tokens, "outputTokens": self.output_tokens,
                "aiUsd": round(self.usd, 5), "capUsd": self.cap_usd, "notes": self.notes}


_client = None


def _get_client():
    global _client
    if _client is None:
        import anthropic

        if not os.environ.get("ANTHROPIC_API_KEY", "").strip():
            # Without this the SDK raises a TypeError per request, which would report every video as "internal".
            raise ConfigError("ANTHROPIC_API_KEY is not set")
        # Pin the real API: an inherited ANTHROPIC_BASE_URL (e.g. from a dev sandbox) must not redirect the calls.
        kwargs = {"base_url": os.environ.get("MF_ANTHROPIC_BASE_URL", "https://api.anthropic.com")}
        if proxy := os.environ.get("MF_ANTHROPIC_PROXY"):  # local dev only: route through an HTTPS proxy
            kwargs["http_client"] = anthropic.DefaultHttpxClient(proxy=proxy)
        _client = anthropic.Anthropic(max_retries=3, timeout=120, **kwargs)
    return _client


def find_candidates(prompt: str, ledger: Ledger, fixtures: Fixtures | None = None) -> list[FoundMoment]:
    """One Claude call for one transcript chunk. Raises CostCapReached before a call that could cross the cap."""
    key = hashlib.sha256(f"{MODEL}|{EFFORT}|{PROMPT_VERSION}|{SYSTEM}|{prompt}".encode()).hexdigest()[:24]
    if fixtures and (cached := fixtures.get("llm", key)):
        ledger.add(cached["usage"]["input_tokens"], cached["usage"]["output_tokens"], replayed=True)
        return [FoundMoment(**m) for m in cached["moments"]]
    if fixtures and fixtures.mode == "replay":
        raise RuntimeError(f"No Claude fixture {key} (MF_FIXTURES=replay); re-record with MF_FIXTURES=record")

    worst_case = usd(estimate_input_tokens(prompt), MAX_TOKENS)
    if ledger.usd + worst_case > ledger.cap_usd:
        raise CostCapReached(f"next call could cost up to ${worst_case:.4f}; ${ledger.usd:.4f} of "
                             f"${ledger.cap_usd:.2f} cap already spent")

    import anthropic

    try:
        resp = _get_client().messages.parse(
            model=MODEL, max_tokens=MAX_TOKENS, system=SYSTEM,
            messages=[{"role": "user", "content": prompt}],
            output_config={"effort": EFFORT}, output_format=FoundMoments,
        )
    except anthropic.AuthenticationError as e:
        raise ConfigError("Anthropic API key missing or invalid (set ANTHROPIC_API_KEY)") from e
    ledger.add(resp.usage.input_tokens, resp.usage.output_tokens)
    if resp.stop_reason in ("refusal", "max_tokens") or resp.parsed_output is None:
        ledger.notes.append(f"chunk skipped: stop_reason={resp.stop_reason}")
        log.warning("Claude returned no moments for a chunk (stop_reason=%s)", resp.stop_reason)
        return []
    moments = resp.parsed_output.moments
    if fixtures:
        fixtures.put("llm", key, {"model": MODEL, "prompt_version": PROMPT_VERSION,
                                  "usage": {"input_tokens": resp.usage.input_tokens,
                                            "output_tokens": resp.usage.output_tokens},
                                  "moments": [m.model_dump() for m in moments],
                                  "prompt_head": prompt[:300]})
    return moments

