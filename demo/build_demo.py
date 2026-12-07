"""Build demo/index.html from recorded real runs (no network, $0). Run from the repo root: python demo/build_demo.py"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = [("tests/fixtures/runs/iG9CE55wbtY.json", "tests/fixtures/transcripts/iG9CE55wbtY.auto.json")]

videos = []
for run_path, tr_path in RUNS:
    run = json.loads((ROOT / run_path).read_text())
    tr = json.loads((ROOT / tr_path).read_text())
    videos.append({
        "title": run["rows"][0]["videoTitle"], "url": run["rows"][0]["videoUrl"], "duration": tr["duration"],
        "heatmap": [round(h["value"], 3) for h in tr["heatmap"]],
        "aiUsd": run["ledger"]["aiUsd"], "tokensIn": run["ledger"]["inputTokens"],
        "tokensOut": run["ledger"]["outputTokens"],
        "clips": [{k: r[k] for k in ("rank", "start", "end", "duration", "score", "title", "quote", "reason",
                                     "clipUrl", "startTimestamp")} | {"signals": r["signals"]["signals"]}
                  for r in run["rows"]],
    })
data = json.dumps(videos, ensure_ascii=False).replace("</", "<\\/")
html = (ROOT / "demo" / "template.html").read_text().replace("__DATA__", data)
(ROOT / "demo" / "index.html").write_text(html)
print(f"wrote demo/index.html with {len(videos)} video(s)")
