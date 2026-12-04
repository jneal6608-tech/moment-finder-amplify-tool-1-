"""Hit-rate evaluation: do the known best moments overlap Moment Finder's top picks?

    python eval/run_eval.py            # replay from eval/fixtures (offline, $0)
    python eval/run_eval.py --record   # fetch captions + call Claude once, save fixtures (costs money)
    python eval/run_eval.py --tune     # grid-search SHARE_WEIGHTS on half the videos, check on the other half
"""

from __future__ import annotations

import argparse
import csv
import itertools
import json
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import finder, llm  # noqa: E402
from src.fixtures import Fixtures  # noqa: E402
from src.scoring import SHARE_WEIGHTS  # noqa: E402
from src.transcript import VideoData, VideoError, fetch_video, video_id  # noqa: E402

HERE = Path(__file__).resolve().parent
LENGTH = (20, 60)
FLATTERING_SOURCES = {"most_replayed"}  # also an input signal: reported apart from the rest


@dataclass
class Known:
    start: float
    end: float
    source: str


def parse_ts(s: str) -> float:
    parts = [float(p) for p in str(s).strip().split(":")]
    out = 0.0
    for p in parts:
        out = out * 60 + p
    return out


def load_known(path: Path) -> dict[str, list[Known]]:
    out: dict[str, list[Known]] = defaultdict(list)
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            url = (row.get("video_url") or "").strip()
            if not url or "EXAMPLE_ID" in url:
                continue
            out[video_id(url)].append(Known(parse_ts(row["start"]), parse_ts(row["end"]),
                                            (row.get("source") or "own").strip()))
    return dict(out)


def overlaps(a: tuple[float, float], b: tuple[float, float], min_frac: float) -> bool:
    inter = max(0.0, min(a[1], b[1]) - max(a[0], b[0]))
    return inter >= min_frac * min(a[1] - a[0], b[1] - b[0])


@dataclass
class VideoRun:
    vid: str
    video: VideoData | None
    found: list[llm.FoundMoment]
    ledger: llm.Ledger
    error: str = ""


def collect(vid: str, fixtures: Fixtures, want: int) -> VideoRun:
    ledger = llm.Ledger()
    try:
        video = fetch_video(vid, None, None, fixtures)
        found: list[llm.FoundMoment] = []
        for p in finder.plan_prompts(video, want, LENGTH):
            found += llm.find_candidates(p, ledger, fixtures)
        return VideoRun(vid, video, found, ledger)
    except (VideoError, RuntimeError, llm.CostCapReached) as e:
        return VideoRun(vid, None, [], ledger, str(e))


def score_runs(runs: list[VideoRun], known: dict[str, list[Known]], want: int, weights: dict | None,
               min_frac: float, sources: set[str] | None = None) -> dict:
    hits = total = videos_hit = videos = 0
    rows = []
    for r in runs:
        ks = [k for k in known[r.vid] if sources is None or k.source in sources]
        if not ks or r.video is None:
            continue
        picks = finder.rank(r.video, r.found, want, LENGTH, weights)
        h = sum(1 for k in ks if any(overlaps((k.start, k.end), (p.start, p.end), min_frac) for p in picks))
        hits, total, videos = hits + h, total + len(ks), videos + 1
        videos_hit += h > 0
        rows.append((r, h, len(ks)))
    return {"hits": hits, "total": total, "rate": hits / total if total else 0.0,
            "videos": videos, "video_rate": videos_hit / videos if videos else 0.0, "rows": rows}


def tune(runs: list[VideoRun], known: dict[str, list[Known]], want: int, min_frac: float,
         sources: set[str] | None) -> tuple[dict, float, float]:
    ok = [r for r in runs if r.video is not None]
    half_a, half_b = ok[0::2], ok[1::2]
    grid = {"claude": [0.3, 0.5, 0.7], "replay": [0.0, 0.15, 0.28, 0.45], "reaction": [0.0, 0.12, 0.25],
            "hook": [0.0, 0.05, 0.15], "payoff": [0.0, 0.05, 0.15]}
    best, best_rate = dict(SHARE_WEIGHTS), -1.0
    for combo in itertools.product(*grid.values()):
        w = dict(zip(grid, combo))
        if w["claude"] == 0:
            continue
        rate = score_runs(half_a, known, want, w, min_frac, sources)["rate"]
        if rate > best_rate + 1e-9:
            best, best_rate = w, rate
    check = score_runs(half_b, known, want, best, min_frac, sources)["rate"]
    return best, best_rate, check


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=str(HERE / "known_moments.csv"))
    ap.add_argument("--fixtures", default=str(HERE / "fixtures"))
    ap.add_argument("--record", action="store_true", help="fetch live and call Claude (costs money)")
    ap.add_argument("--tune", action="store_true")
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--min-overlap", type=float, default=0.5,
                    help="hit = overlap >= this share of the shorter of the two spans")
    ap.add_argument("--weights", help='JSON, e.g. {"claude":0.5,"replay":0.3}')
    args = ap.parse_args()

    known = load_known(Path(args.csv))
    if not known:
        sys.exit(f"No known moments in {args.csv} yet. Fill it in first (see eval/README.md).")
    fixtures = Fixtures(args.fixtures, "record" if args.record else "replay")
    runs = [collect(vid, fixtures, args.top) for vid in known]
    weights = json.loads(args.weights) if args.weights else None

    clean_sources = {k.source for ks in known.values() for k in ks} - FLATTERING_SOURCES
    overall = score_runs(runs, known, args.top, weights, args.min_overlap)
    clean = score_runs(runs, known, args.top, weights, args.min_overlap, clean_sources or None)

    lines = ["# Eval results", "",
             f"Top {args.top} picks, hit = overlap of at least {args.min_overlap:.0%} of the shorter span. "
             f"Weights: `{json.dumps(weights or SHARE_WEIGHTS)}`", "",
             "| Video | Title | Known | Hits | AI calls | AI cost | Note |", "|---|---|---|---|---|---|---|"]
    by_vid = {r.vid: (h, n) for r, h, n in overall["rows"]}
    costs = []
    for r in runs:
        h, n = by_vid.get(r.vid, (0, len(known[r.vid])))
        title = (r.video.title[:40] if r.video else "").replace("|", "/")
        if r.ledger.calls:
            costs.append(r.ledger.usd)
        lines.append(f"| {r.vid} | {title} | {n} | {h if r.video else '-'} | {r.ledger.calls} | "
                     f"${r.ledger.usd:.4f} | {r.error[:60]} |")
    avg = sum(costs) / len(costs) if costs else 0.0
    lines += ["", f"**Hit rate (all known moments): {overall['hits']}/{overall['total']} = {overall['rate']:.0%}**  ",
              f"Videos with at least one hit: {overall['video_rate']:.0%} of {overall['videos']}  ",
              f"Hit rate excluding most-replayed labels: {clean['hits']}/{clean['total']} = {clean['rate']:.0%}  ",
              f"Average AI cost per video: ${avg:.4f} (max ${max(costs, default=0):.4f})"]
    if args.tune:
        best, rate_a, rate_b = tune(runs, known, args.top, args.min_overlap, clean_sources or None)
        lines += ["", "## Weight search", f"Best on half A: {rate_a:.0%}; same weights on held-out half B: "
                  f"{rate_b:.0%}", f"`{json.dumps(best)}`",
                  "Adopt only if half B also beats the current weights."]
    report = "\n".join(lines)
    (HERE / "results.md").write_text(report + "\n")
    print(report)


if __name__ == "__main__":
    main()
