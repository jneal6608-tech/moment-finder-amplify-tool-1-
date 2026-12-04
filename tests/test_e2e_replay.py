"""End to end: run the real Actor (`python -m src`) on a recorded video, offline and for $0.

The fixtures come from one live `MF_FIXTURES=record apify run` on iG9CE55wbtY (captions + one Claude call). Here the
Actor replays them with no API key and a dead proxy, so any network use would fail the run instead of spending.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from src import llm

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"
RUN = json.loads((FIX / "runs" / "iG9CE55wbtY.json").read_text())


@pytest.fixture(scope="module")
def actor_run(tmp_path_factory):
    work = tmp_path_factory.mktemp("actor")
    store = work / "storage"
    kvs = store / "key_value_stores" / "default"
    kvs.mkdir(parents=True)
    (kvs / "INPUT.json").write_text(json.dumps(RUN["input"]))

    env = {k: v for k, v in os.environ.items() if k not in llm.KEY_VARS and not k.startswith(("APIFY_", "ACTOR_"))}
    dead = "http://127.0.0.1:9"  # nothing listens here: any request that slips past replay fails loudly
    env.update(MF_FIXTURES="replay", MF_FIXTURES_DIR=str(FIX), CRAWLEE_STORAGE_DIR=str(store),
               APIFY_LOCAL_STORAGE_DIR=str(store), PYTHONPATH=str(ROOT), APIFY_DISABLE_TELEMETRY="1",
               HTTPS_PROXY=dead, HTTP_PROXY=dead, https_proxy=dead, http_proxy=dead, NO_PROXY="", no_proxy="")
    proc = subprocess.run([sys.executable, "-m", "src"], cwd=work, env=env, capture_output=True, text=True,
                          timeout=120)
    log = proc.stdout + proc.stderr
    assert proc.returncode == 0, log
    ds = store / "datasets" / "default"
    rows = [json.loads(p.read_text()) for p in sorted(ds.glob("0*.json"))]
    return rows, _ledger(kvs), log


def _ledger(kvs: Path) -> dict:
    path = next(p for p in kvs.iterdir() if p.name.startswith("COST_LEDGER") and "__metadata__" not in p.name)
    return json.loads(path.read_text())


def test_replayed_run_reproduces_recorded_rows(actor_run):
    rows, _, _ = actor_run
    assert rows == RUN["rows"]
    assert [r["rank"] for r in rows] == [1, 2, 3, 4, 5]
    assert [r["score"] for r in rows] == sorted((r["score"] for r in rows), reverse=True)
    for r in rows:
        assert 20 <= r["duration"] <= 60 and r["quote"] and r["title"] and "error" not in r
        assert r["clipUrl"] == f"https://youtu.be/iG9CE55wbtY?t={int(r['start'])}"


def test_replayed_run_spends_nothing_and_charges_after_push(actor_run):
    _, ledger, log = actor_run
    (video,) = ledger["videos"]
    rec = RUN["ledger"]
    assert video["status"] == "ok" and video["clips"] == len(RUN["rows"])
    assert video["calls"] == video["replayedCalls"] == rec["calls"]  # every Claude answer came from a fixture
    assert (video["inputTokens"], video["outputTokens"], video["aiUsd"]) == (
        rec["inputTokens"], rec["outputTokens"], rec["aiUsd"])
    assert video["aiUsd"] <= video["capUsd"] == llm.MAX_AI_USD_PER_VIDEO
    assert ledger["totals"]["succeeded"] == 1 and ledger["totals"]["failed"] == 0
    # Locally there is no pay-per-event pricing, so the SDK logs the charge attempt instead of billing it.
    assert "Ignored attempt to charge" in log


def test_recorded_cost_is_within_budget():
    rec = RUN["ledger"]
    assert rec["replayedCalls"] == 0  # the recording itself made a real call
    assert rec["aiUsd"] == pytest.approx(llm.usd(rec["inputTokens"], rec["outputTokens"]), abs=1e-5)
    assert rec["aiUsd"] < 0.02
