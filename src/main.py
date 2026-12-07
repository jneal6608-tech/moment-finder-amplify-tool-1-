"""Moment Finder Actor: YouTube URLs in, ranked short-clip moments out. Charges `video-analyzed` per success."""

from __future__ import annotations

import asyncio
import os
import time

from apify import Actor

from . import llm
from .finder import find_moments
from .fixtures import Fixtures
from .timing import fmt_ts
from .transcript import VideoError, fetch_video, video_id

EVENT = "video-analyzed"
NOT_CHARGED = "You were not charged for this video."
# Buyers on Apify's free plan pay nothing, but each video still costs us AI spend. Stated in the README and input form.
FREE_PLAN_MAX_VIDEOS = 3
FREE_PLAN_MSG = (f"Skipped: on Apify's free plan, Moment Finder analyses up to {FREE_PLAN_MAX_VIDEOS} videos per run. "
                 "Upgrade your Apify plan to analyse more at once.")


def free_plan_split(urls: list[str], at_home: bool, paying: bool) -> tuple[list[str], list[str]]:
    """(urls to analyse, urls skipped by the free-plan limit). Local runs are never limited."""
    if not at_home or paying:
        return urls, []
    return urls[:FREE_PLAN_MAX_VIDEOS], urls[FREE_PLAN_MAX_VIDEOS:]
PLATFORM_USD_PER_CU = 0.30  # assumption: Apify compute unit price; check against the account's plan


def read_settings(inp: dict) -> dict:
    urls = inp.get("videoUrls") or []
    if isinstance(urls, str):
        urls = [urls]
    urls = list(dict.fromkeys(u.strip() for u in urls if isinstance(u, str) and u.strip()))
    if not urls:
        raise ValueError("Add at least one YouTube video URL in 'videoUrls'.")
    lo, hi = int(inp.get("minClipSeconds") or 20), int(inp.get("maxClipSeconds") or 60)
    if lo >= hi:
        raise ValueError(f"'minClipSeconds' ({lo}) must be smaller than 'maxClipSeconds' ({hi}).")
    return {"urls": urls, "want": max(1, min(20, int(inp.get("clipsPerVideo") or 5))), "length": (lo, hi),
            "proxyFallback": inp.get("proxyFallback", True) is not False,
            "language": (inp.get("language") or "").strip() or None}


def platform_usd(seconds: float) -> float:
    gb = int(os.environ.get("ACTOR_MEMORY_MBYTES", "1024")) / 1024
    return gb * seconds / 3600 * PLATFORM_USD_PER_CU


async def residential_fallback(cfg: dict, inp_proxy: dict | None):
    """Apify residential proxy for retrying blocked videos, unless off, already in use, or unavailable (local runs)."""
    if not cfg["proxyFallback"] or "RESIDENTIAL" in ((inp_proxy or {}).get("apifyProxyGroups") or []):
        return None
    if not (os.environ.get("APIFY_PROXY_PASSWORD") or os.environ.get("APIFY_TOKEN")):
        return None
    try:
        return await Actor.create_proxy_configuration(groups=["RESIDENTIAL"])
    except Exception as e:  # noqa: BLE001 - no residential access on this account: run without the fallback
        Actor.log.warning("Residential proxy fallback unavailable: %s", e)
        return None


async def process(url: str, cfg: dict, proxy_cfg, fixtures: Fixtures | None, ledger: llm.Ledger,
                  fallback_cfg=None) -> list[dict]:
    proxy_url = await proxy_cfg.new_url() if proxy_cfg else None
    try:
        video = await asyncio.to_thread(fetch_video, url, cfg["language"], proxy_url, fixtures)
    except VideoError as e:
        if e.code not in ("blocked", "region_blocked") or fallback_cfg is None:
            raise
        # YouTube blocks data-center IPs from time to time: retry once through residential proxy
        Actor.log.info("YouTube blocked %s; retrying through Apify residential proxy", url)
        ledger.notes.append("residential proxy fallback used")
        video = await asyncio.to_thread(fetch_video, url, cfg["language"], await fallback_cfg.new_url(), fixtures)
    moments = await asyncio.to_thread(find_moments, video, cfg["want"], cfg["length"], ledger, fixtures)
    if not moments:
        raise VideoError("no_moments", "No moment in this video was strong enough to clip (it may be mostly music, "
                                        "silence or filler).")
    rows = [{
        "videoUrl": video.url, "videoTitle": video.title, "rank": i, "start": m.start, "end": m.end,
        "duration": round(m.end - m.start, 2), "score": m.score, "title": m.title, "quote": m.quote,
        "reason": m.reason, "signals": m.signals,
        "clipUrl": f"https://youtu.be/{video.video_id}?t={int(m.start)}", "startTimestamp": fmt_ts(m.start),
        "captions": video.caption_kind,
    } for i, m in enumerate(moments, 1)]
    return rows


async def main() -> None:
    async with Actor:
        try:
            cfg = read_settings(await Actor.get_input() or {})
        except (ValueError, TypeError) as e:
            await Actor.fail(status_message=f"Invalid input: {e}")
            return
        fixtures = Fixtures.from_env()
        inp_proxy = (await Actor.get_input() or {}).get("proxyConfiguration")
        proxy_cfg = await Actor.create_proxy_configuration(actor_proxy_input=inp_proxy)
        fallback_cfg = await residential_fallback(cfg, inp_proxy)
        charging = Actor.get_charging_manager()
        run_id = Actor.configuration.actor_run_id or "local"
        ledger_out: dict = {"videos": [], "totals": {"aiUsd": 0.0, "platformUsdEst": 0.0, "succeeded": 0, "failed": 0}}
        cfg["urls"], over_limit = free_plan_split(cfg["urls"], Actor.is_at_home(),
                                                  bool(Actor.configuration.user_is_paying))
        if over_limit:
            Actor.log.warning(FREE_PLAN_MSG)
            await Actor.push_data([{"videoUrl": u, "errorCode": "free_plan_limit", "error": f"{FREE_PLAN_MSG} {NOT_CHARGED}"}
                                   for u in over_limit])
        Actor.log.info("Analysing %d video(s)", len(cfg["urls"]))

        for idx, url in enumerate(cfg["urls"]):
            limit = charging.calculate_max_event_charge_count_within_limit(EVENT)
            if limit is not None and limit <= 0:
                skipped = cfg["urls"][idx:]
                Actor.log.warning("Your maximum charge for this run is reached, so %d video(s) were skipped.",
                                  len(skipped))
                await Actor.push_data([{"videoUrl": u, "errorCode": "spending_limit",
                                        "error": "Skipped: this run reached the maximum charge you set. "
                                                 f"{NOT_CHARGED}"} for u in skipped])
                break
            await Actor.set_status_message(f"Video {idx + 1}/{len(cfg['urls'])}: {url}")
            t0 = time.monotonic()
            entry: dict = {"videoUrl": url}
            ledger = llm.Ledger()
            try:
                rows = await process(url, cfg, proxy_cfg, fixtures, ledger, fallback_cfg)
                await Actor.push_data(rows)
                vid = video_id(url)
                await Actor.charge(EVENT, idempotency_key=f"{run_id}:{idx}:{vid}")  # only after a success
                entry.update(status="ok", clips=len(rows))
                ledger_out["totals"]["succeeded"] += 1
                Actor.log.info("%s: %d clips, AI cost $%.4f", url, len(rows), ledger.usd)
            except VideoError as e:
                entry.update(status="failed", errorCode=e.code, error=e.message)
                await Actor.push_data({"videoUrl": url, "error": f"{e.message} {NOT_CHARGED}", "errorCode": e.code})
                ledger_out["totals"]["failed"] += 1
                Actor.log.warning("%s: %s", url, e.message)
            except llm.ConfigError as e:
                Actor.log.error("Configuration error: %s", e)
                await Actor.set_value("COST_LEDGER", ledger_out)
                await Actor.fail(status_message="The Actor is misconfigured on our side; nothing was charged. "
                                                "Please report this issue.")
                return
            except Exception as e:  # noqa: BLE001 - one bad video must not stop the run
                Actor.log.exception("Unexpected error on %s", url)
                entry.update(status="failed", errorCode="internal", error=str(e)[:300])
                await Actor.push_data({"videoUrl": url, "errorCode": "internal",
                                       "error": "Something went wrong on our side with this video. You were not "
                                                "charged for it. Please try again."})
                ledger_out["totals"]["failed"] += 1
            secs = time.monotonic() - t0
            entry.update(**ledger.to_json())
            entry.update(seconds=round(secs, 1), platformUsdEst=round(platform_usd(secs), 5))
            ledger_out["videos"].append(entry)
            ledger_out["totals"]["aiUsd"] = round(ledger_out["totals"]["aiUsd"] + entry.get("aiUsd", 0.0), 5)
            ledger_out["totals"]["platformUsdEst"] = round(
                ledger_out["totals"]["platformUsdEst"] + entry["platformUsdEst"], 5)
            await Actor.set_value("COST_LEDGER", ledger_out)

        t = ledger_out["totals"]
        msg = f"Done: {t['succeeded']} video(s) analysed, {t['failed']} failed (failed videos are not charged)."
        if t["succeeded"] == 0 and t["failed"] > 0:
            await Actor.fail(status_message=msg)
        else:
            await Actor.set_status_message(msg, is_terminal=True)
