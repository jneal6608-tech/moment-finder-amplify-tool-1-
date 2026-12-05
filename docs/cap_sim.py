"""Where does the "too long" refusal start, and what does a video really cost, under each cap? Run from the repo root."""
import sys; sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))
from src import finder, llm
from src.fixtures import Fixtures
from src.transcript import fetch_video, VideoData
base = fetch_video("iG9CE55wbtY", None, None, Fixtures("tests/fixtures", "replay"))
toks = [w["w"] for w in base.words]
MEASURED_CHARS_PER_TOKEN = 20065 / 8756   # whole request incl. system prompt + schema
MEASURED_OUT_PER_CALL = 775

def video(minutes, wpm):
    n = int(minutes * wpm); step = 60 / wpm
    words = [{"w": toks[i % len(toks)], "s": round(i * step, 2), "e": round(i * step + step * 0.9, 2)} for i in range(n)]
    return VideoData("x"*11, "u", "t", minutes * 60, "en", "manual", words)

def analyse(minutes, wpm, cap):
    v = video(minutes, wpm); ps = finder.plan_prompts(v, 5, (20, 60))
    upfront = sum(llm.usd(llm.estimate_input_tokens(p), 1500) for p in ps)
    refused = upfront > finder.UPFRONT_SHARE_OF_CAP * cap
    real = [llm.usd(int(len(p) / MEASURED_CHARS_PER_TOKEN), MEASURED_OUT_PER_CALL) for p in ps]
    spent, stopped = 0.0, False
    for p, r in zip(ps, real):  # mid-video hard cap: worst case of the next call must fit
        if spent + llm.usd(llm.estimate_input_tokens(p), llm.MAX_TOKENS) > cap: stopped = True; break
        spent += r
    return len(ps), upfront, sum(real), refused, stopped

for wpm in (156, 190):
    for cap in (0.02, 0.05):
        lim = next((m for m in range(10, 900, 5) if analyse(m, wpm, cap)[3]), None)
        print(f"wpm {wpm} cap ${cap}: refused from {lim/60:.2f} h ({lim} min)")
print()
print("min  wpm calls est_upfront  projected_real  refused@0.02 stop@0.02 refused@0.05 stop@0.05")
for m in (20, 60, 90, 120, 180, 240, 300):
    for wpm in (156, 190):
        n, up, real, r2, s2 = analyse(m, wpm, 0.02); _, _, _, r5, s5 = analyse(m, wpm, 0.05)
        print(f"{m:4d} {wpm} {n:4d}   ${up:.4f}      ${real:.4f}        {r2!s:5} {s2!s:5}   {r5!s:5} {s5!s:5}")

print("\nheadroom  cap   wpm  refused_from  any_mid_stop_before_refusal")
for share in (0.6, 0.8, 1.0):
    finder.UPFRONT_SHARE_OF_CAP = share
    for cap in (0.02, 0.05):
        for wpm in (156, 190):
            lim = next(m for m in range(10, 900, 5) if analyse(m, wpm, cap)[3])
            mid = [m for m in range(10, lim, 5) if analyse(m, wpm, cap)[4]]
            print(f"  {share:.1f}   ${cap}  {wpm}   {lim/60:.2f} h        {mid[:3] or 'none'}")
