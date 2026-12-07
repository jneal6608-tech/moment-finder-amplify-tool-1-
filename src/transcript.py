"""Fetch a YouTube video's captions (with timings) and its "most replayed" heatmap, using yt-dlp.

Captions only: no audio or video is downloaded. Human captions are preferred (punctuated, so clips can snap to
sentences); their word times are interpolated inside each caption line. Auto-captions give real word times but no
punctuation. Audience tags such as [Laughter] or (Applause) are pulled out of the text as a reaction signal.
"""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import asdict, dataclass, field

import yt_dlp

from .fixtures import Fixtures
from .timing import Word

log = logging.getLogger(__name__)

_ID_RE = re.compile(r"(?:v=|youtu\.be/|/shorts/|/live/|/embed/|/v/)([A-Za-z0-9_-]{11})(?![A-Za-z0-9_-])")
_TAG_RE = re.compile(r"[\[(]([^\])]{1,40})[\])]")
_REACTION_RE = re.compile(r"laugh|applau|cheer|clap", re.I)
_JUNK_TOKENS = {">>", "-", "♪", "♪♪", "&gt;&gt;"}
MIN_WORDS = 30


class VideoError(Exception):
    """A per-video failure whose message is shown to the user as-is."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class VideoData:
    video_id: str
    url: str
    title: str
    duration: float
    language: str
    caption_kind: str  # "manual" or "auto"
    words: list[Word]
    heatmap: list[dict] = field(default_factory=list)  # [{start_time, end_time, value}]
    reactions: list[float] = field(default_factory=list)  # times of [Laughter]/(Applause) tags
    has_reaction_tags: bool = False

    def to_json(self) -> dict:
        return asdict(self)

    @classmethod
    def from_json(cls, d: dict) -> VideoData:
        return cls(**d)


def video_id(url: str) -> str:
    url = (url or "").strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", url):
        return url
    if "youtube.com" in url or "youtu.be" in url:
        m = _ID_RE.search(url)
        if m:
            return m.group(1)
    raise VideoError("invalid_url", f"Not a YouTube video link: {url!r}. Use a link like "
                                    "https://www.youtube.com/watch?v=VIDEO_ID (playlists and channels are not supported).")


def _clean(text: str, t: float, reactions: list[float]) -> tuple[str, bool]:
    """Strip [tags]/(tags) from text, recording reaction tags at time t. Returns (clean text, saw any tag)."""
    saw = False
    for m in _TAG_RE.finditer(text):
        saw = True
        if _REACTION_RE.search(m.group(1)):
            reactions.append(round(t, 2))
    text = _TAG_RE.sub(" ", text)
    return " ".join(tok for tok in text.split() if tok not in _JUNK_TOKENS), saw


def parse_json3(data: dict, kind: str) -> tuple[list[Word], list[float], bool]:
    """YouTube json3 captions -> (words, reaction times, captions contain any [tag])."""
    words: list[Word] = []
    reactions: list[float] = []
    any_tag = False
    for ev in data.get("events", []):
        segs = ev.get("segs")
        if not segs:
            continue
        t0 = ev.get("tStartMs", 0) / 1000
        dur = ev.get("dDurationMs", 0) / 1000
        if kind == "auto":  # one seg per word, each with its own offset
            starts = [t0 + s.get("tOffsetMs", 0) / 1000 for s in segs]
            for k, s in enumerate(segs):
                end = starts[k + 1] if k + 1 < len(segs) else t0 + dur
                text, saw = _clean(s.get("utf8", ""), starts[k], reactions)
                any_tag |= saw
                for tok in text.split():
                    words.append({"w": tok, "s": round(starts[k], 2), "e": round(min(end, starts[k] + 1.0), 2)})
        else:  # one caption line: spread its duration over its words by length
            raw = "".join(s.get("utf8", "") for s in segs).replace("\n", " ")
            text, saw = _clean(raw, t0 + dur, reactions)
            any_tag |= saw
            toks = text.split()
            total = sum(len(t) + 1 for t in toks)
            t = t0
            for tok in toks:
                d = dur * (len(tok) + 1) / total
                words.append({"w": tok, "s": round(t, 2), "e": round(t + d, 2)})
                t += d
    words.sort(key=lambda w: w["s"])
    for a, b in zip(words, words[1:]):  # caption lines overlap on screen: end each word by the next one's start
        a["e"] = round(max(a["s"] + 0.05, min(a["e"], b["s"])), 2)
    return words, sorted(reactions), any_tag


def _json3_url(formats: list[dict]) -> str | None:
    return next((f["url"] for f in formats or [] if f.get("ext") == "json3" and f.get("url")), None)


def pick_track(info: dict, language: str | None) -> tuple[str, str, str]:
    """Choose (kind, lang, url). Human captions in the wanted language first, then auto-captions."""
    subs = {k: v for k, v in (info.get("subtitles") or {}).items() if k != "live_chat"}
    auto = info.get("automatic_captions") or {}
    spoken = next((k[:-5] for k in auto if k.endswith("-orig")), None) or info.get("language")

    def manual(lang: str) -> tuple[str, str, str] | None:
        for k in sorted(subs, key=lambda k: (k != lang, k)):
            if (k == lang or k.startswith(lang + "-")) and (u := _json3_url(subs[k])):
                return "manual", k, u
        return None

    def automatic(lang: str) -> tuple[str, str, str] | None:
        for k in (f"{lang}-orig", lang):
            if k in auto and (u := _json3_url(auto[k])):
                return "auto", k, u
        return None

    wanted = [language.lower(), language.lower().split("-")[0]] if language else []
    for lang in dict.fromkeys(wanted or [spoken or "en", "en"]):
        if lang and (hit := manual(lang) or automatic(lang)):
            return hit
    if language:
        have = sorted(set(subs) | {k[:-5] for k in auto if k.endswith("-orig")})
        raise VideoError("no_captions_in_language",
                         f"This video has no captions in '{language}'. Available: {', '.join(have) or 'none'}. "
                         "Leave the language empty to use the video's own language.")
    for k in subs:
        if u := _json3_url(subs[k]):
            return "manual", k, u
    raise VideoError("no_captions", "This video has no captions (the creator turned them off or YouTube has not "
                                    "made auto-captions yet). Moment Finder needs captions to read the video.")


def _map_error(msg: str) -> VideoError:
    m = msg.lower()
    if "private video" in m:
        return VideoError("private", "This video is private. Moment Finder can read public and unlisted videos.")
    if "confirm your age" in m or "age-restricted" in m:
        return VideoError("age_restricted", "This video is age-restricted, so its captions can't be read.")
    if "not available in your country" in m or "geo" in m and "block" in m:
        return VideoError("region_blocked", "This video is blocked in the region the request came from. "
                                            "Try again with a proxy in another country (Advanced > Proxy).")
    if "not a bot" in m or "429" in m or "too many requests" in m:
        return VideoError("blocked", BLOCKED_MSG)
    if "members-only" in m or "join this channel" in m:
        return VideoError("members_only", "This video is for channel members only. Moment Finder can read public and "
                                            "unlisted videos.")
    if "unavailable" in m or "removed" in m or "does not exist" in m:
        return VideoError("unavailable", "This video is unavailable (removed, or the link is wrong).")
    return VideoError("fetch_failed", "Could not read this video from YouTube. Check the link and try again.")


_BLOCK_RE = re.compile(r"not a bot|login_required|sign in to confirm|unusual traffic|too many requests|http error 429",
                       re.I)
BLOCKED_MSG = ("YouTube blocked the request from this server. Try again later, or turn on Apify Proxy "
               "(Advanced > Proxy).")


class _Collect:
    """yt-dlp logger that keeps warnings, so a soft bot-check ("sign in to confirm") isn't mistaken for no captions."""

    def __init__(self) -> None:
        self.warnings: list[str] = []

    def debug(self, msg: str) -> None:
        pass

    info = debug

    def warning(self, msg: str) -> None:
        self.warnings.append(msg)

    def error(self, msg: str) -> None:
        self.warnings.append(msg)

    def blocked(self) -> bool:
        return any(_BLOCK_RE.search(w) for w in self.warnings)


def _ydl_opts(proxy_url: str | None, logger: _Collect | None = None) -> dict:
    opts: dict = {
        "quiet": True, "no_warnings": False, "skip_download": True, "noplaylist": True, "logger": logger or _Collect(),
        "ignore_no_formats_error": True, "socket_timeout": 20,
        "extractor_args": {"youtube": {"skip": ["hls", "dash"]}},  # captions only, no format manifests
    }
    try:
        import deno  # ships the JS runtime yt-dlp needs for YouTube
        opts["js_runtimes"] = {"deno": {"path": deno.find_deno_bin()}}
    except Exception:  # noqa: BLE001 - fall back to a deno on PATH
        pass
    if proxy_url:
        opts["proxy"] = proxy_url
    return opts


def fetch_video(url: str, language: str | None = None, proxy_url: str | None = None,
                fixtures: Fixtures | None = None, attempts: int = 3) -> VideoData:
    vid = video_id(url)
    key = f"{vid}.{(language or 'auto').lower()}"
    if fixtures and (cached := fixtures.get("transcripts", key)):
        return VideoData.from_json(cached)
    if fixtures and fixtures.mode == "replay":
        raise RuntimeError(f"No transcript fixture for {key} (MF_FIXTURES=replay)")

    err: VideoError | None = None
    for attempt in range(attempts):
        try:
            logger = _Collect()
            with yt_dlp.YoutubeDL(_ydl_opts(proxy_url, logger)) as ydl:
                info = ydl.extract_info(f"https://www.youtube.com/watch?v={vid}", download=False)
                if logger.blocked() and not info.get("subtitles") and not info.get("automatic_captions"):
                    err = VideoError("blocked", BLOCKED_MSG)
                    log.warning("YouTube bot check for %s (attempt %d)", vid, attempt + 1)
                    time.sleep(3 * (attempt + 1))
                    continue
                if info.get("live_status") in ("is_live", "is_upcoming"):
                    raise VideoError("live", "This video is live or hasn't started yet. Run it after the stream ends.")
                if not info.get("subtitles") and not info.get("automatic_captions") and attempt + 1 < attempts:
                    # YouTube sometimes answers with no caption tracks at all; usually transient, so retry
                    log.info("No caption tracks listed for %s; retrying", vid)
                    time.sleep(2 * (attempt + 1))
                    continue
                kind, lang, cap_url = pick_track(info, language)
                data = json.loads(ydl.urlopen(cap_url).read())
            break
        except yt_dlp.utils.DownloadError as e:
            err = _map_error(str(e))
            log.warning("yt-dlp failed for %s (attempt %d): %s", vid, attempt + 1, str(e)[:300])
            if err.code not in ("blocked", "fetch_failed"):
                raise err from None
            time.sleep(3 * (attempt + 1))
        except (OSError, ValueError) as e:  # caption download / JSON problems
            err = VideoError("fetch_failed", "Could not download this video's captions. Try again.")
            log.warning("caption download failed for %s: %s", vid, e)
            time.sleep(3 * (attempt + 1))
    else:
        raise err or VideoError("fetch_failed", "Could not read this video from YouTube.")

    words, reactions, _ = parse_json3(data, kind)
    if len(words) < MIN_WORDS:
        raise VideoError("no_speech", "This video's captions have almost no speech, so there are no moments to find.")
    duration = float(info.get("duration") or words[-1]["e"])
    video = VideoData(
        video_id=vid, url=f"https://www.youtube.com/watch?v={vid}", title=info.get("title") or "",
        duration=duration, language=lang, caption_kind=kind, words=words,
        heatmap=[{k: h[k] for k in ("start_time", "end_time", "value")} for h in info.get("heatmap") or []],
        reactions=reactions, has_reaction_tags=bool(reactions),  # no laughter/applause at all = signal missing
    )
    if fixtures:
        fixtures.put("transcripts", key, video.to_json())
    return video
