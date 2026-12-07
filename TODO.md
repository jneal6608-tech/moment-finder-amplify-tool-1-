# Moment Finder: shared to-do list

One list for every session. It lives on the default branch (`claude/amazing-davinci-xupojl`), so the newest copy is
always `origin/claude/amazing-davinci-xupojl:TODO.md`. The rules for working from it are in `CLAUDE.md`.

Tags: `[ ]` open · `[~ <branch> <date>]` claimed, in progress · `[x <date>]` done · `★` stop and report to the
owner before going past it · `$` spends real money (Claude API or Apify).

## Up next: a session may do these without asking, top to bottom

- [ ] **Too-short clips: add the sentence before or after?** When Claude's pick is under `minClipSeconds`,
  `snap_to_words` now adds whole sentences *after* the payoff (TED clip #4 gains an unrelated line). Try adding the
  setup sentence *before* instead, and keep whichever scores better in the eval. Needs the eval data first.
- [ ] **Give Claude line end times.** The transcript Claude reads shows only each line's start, so it sets `end_s` to the
  start of the payoff line, and snapping has to run on to the sentence end. Showing `[start-end]` per line may give
  tighter picks. It changes `PROMPT_VERSION`, so it needs a new recording: test it with the eval.

- [ ] **Add more videos to the demo** (`demo/build_demo.py`, published at
  https://claude.ai/artifact/QihKJrAhXh9iyuy8yqnedK). Blocked on 2026-12-07: YouTube rate-limits this dev server's
  IP ("sign in to confirm you're not a bot"), so live runs fail here. Retry in a later session; if it's still blocked,
  wait for Apify's proxy.

## Waiting on the owner

- [ ] **Decide the per-video cap and up-front headroom.** See `docs/cost-and-caps.md`. Now: cap $0.02, headroom 0.6
  (≈2 h max). Options: headroom 0.8 (≈2.6–2.8 h at $0.02) or cap $0.05 (≈5 h).
- [ ] **Fill `eval/known_moments.csv`** with about 30 videos (see `eval/README.md`).
- [ ] **Create the Apify account**, then tell a session it exists (it will then ask for the token).
- [ ] **Confirm the free-plan limit** (now 3 videos per run for buyers on Apify's free plan; they pay nothing but
  still cost AI spend). See `docs/cost-and-caps.md`.
- [ ] **Decide whether to hide `COST_LEDGER` from buyers.** It sits in the run's own key-value store, so whoever runs
  the Actor can see the AI cost per video.
- [ ] **Optional tidy-up:** rename the default branch to `main`, and delete the leftover branches
  `claude/lucid-meitner-dv4lls` and `claude/blissful-faraday-a32uha` (both are already covered by the default branch).

## Unblocks when the owner's items above are done

- [ ] ★ $ **Run the evaluation** (needs the filled CSV, and `ANTHROPIC_API_KEY` or `MF_ANTHROPIC_API_KEY` in the
  session): `python eval/run_eval.py --record`, then `--tune`. Report the hit-rate and cost table to the owner. Change
  `SHARE_WEIGHTS` only if the held-out half also improves.
- [ ] ★ $ **Caption fetch on Apify's servers** (needs the Apify account): 10 videos with no proxy, datacenter proxy and
  residential proxy. Report the success rate and cost per video. Set the proxy default from the result.
- [ ] $ **Measure the platform cost and run time per video on Apify.** Pick the default memory in `.actor/actor.json`
  and check the README's speed and cost claims against the result.
- [ ] ★ **Prepare publishing** (steps in `docs/launch-day.md`): a private `apify push`, `ANTHROPIC_API_KEY` as a secret
  Actor environment variable, pay-per-event pricing with one event `video-analyzed` at $0.20, the `apify-actor-start`
  synthetic event on, minimum run limit $0.20. Never make the Actor public or run a public push
  without the owner's explicit go-ahead.
- [ ] ★ $ **Definition of done:** run on the Apify platform on the 30 eval videos. Report a table of hit rate and
  cost per video. Average AI + platform cost must be ≤ $0.02. Show that the cost cap works.

## Done

- [x 2026-12-07] Actor schemas valid (`apify validate-schema`: input, dataset, output).
- [x 2026-12-07] Docker build not checked: the Docker CLI exists but no Docker daemon runs in cloud sessions. Apify builds
  the image on push instead.
- [x 2026-12-07] Apify PPE billing researched (`docs/cost-and-caps.md`): developer pays platform costs; profit = 0.8 ×
  revenue − platform costs; free-plan buyers bring no revenue, so free-plan runs are now capped at 3 videos;
  account holders must be 18+; payouts need ID verification. Launch steps in `docs/launch-day.md`.

- [x 2026-12-07] Demo page for the owner's parents: real TED-talk result on a timeline with YouTube's "most replayed"
  curve, how it works, cost against price, status. Source `demo/`, page https://claude.ai/artifact/QihKJrAhXh9iyuy8yqnedK.
- [x 2026-12-07] **YouTube now blocks data-center IPs here** (0/3 videos; redirect to google.com/sorry). The Actor
  reports this as `blocked` (it used to say "no captions") and retries once through Apify residential proxy when one
  is available (`proxyFallback`, on by default). Expect proxy costs on Apify: measure them in the Apify spike.

- [x 2026-12-07] Clip ends never run into the next sentence. The tail stops before the next word; too-long clips are
  cut after a whole sentence; too-short ones gain whole sentences. TED clips #2 and #5 are fixed (re-ranked offline).

- [x 2026-12-04] Step 1 (local part): caption-fetch spike from a data-center IP. yt-dlp got 10/10;
  youtube-transcript-api got 1/10. See `spike/RESULTS.md`.
- [x 2026-12-04] Step 2: scaffold (Actor files, schemas, Dockerfile, CLAUDE.md, .gitignore).
- [x 2026-12-04] Step 3: ported the score blend and timing helpers, with tests.
- [x 2026-12-05] Step 4 ★: pipeline end to end. Live run on the TED talk: 5 clips, 1 Haiku call, 8,756 in / 775 out
  tokens, $0.00126. Recorded and replayed offline in `tests/test_e2e_replay.py`.
- [x 2026-12-05] Step 5: eval harness built (`eval/`). The run itself waits on the owner's CSV.
- [x 2026-12-05] Cap analysis: `docs/cost-and-caps.md`. The input-token estimate was recalibrated to the measured
  2.3 chars/token.
- [x 2026-12-05] Step 6: Store README drafted; clearer error messages; videos skipped by the spending limit now get a
  row.
