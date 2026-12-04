# Moment Finder (Apify Actor, Python)

YouTube URL -> best short-clip moments. Sold on the Apify Store, pay-per-event `video-analyzed`.

- Layout: `src/` (Actor: `python -m src`), `tests/` (offline, from fixtures), `eval/` (hit-rate harness), `.actor/` (schemas).
- Run locally: `apify run` (no login needed). Tests: `python -m pytest -q`. Must stay offline and $0.
- Charge `video-analyzed` only after a video's rows are pushed. Never charge failed videos.
- AI: Claude Haiku (`claude-haiku-5-5`) only. Cost budget is $0.02 per video; keep the per-video cap in `src/llm.py`.
- Secrets come from env (`ANTHROPIC_API_KEY`; in Claude Code cloud sessions `MF_ANTHROPIC_API_KEY`, because the
  session withholds `ANTHROPIC_API_KEY`). Never write keys into files or commits.
- `src/scoring.py` and `src/timing.py` are adapted from the author's own Clip Studio. Copy nothing else from it
  (no chat/viewer-clip signals, bible, core.llm, audio/video pipeline or prompts).
- Tune `SHARE_WEIGHTS` with `eval/`, not by feel.
- Do not `apify push` publicly or set the Actor public without explicit approval.
