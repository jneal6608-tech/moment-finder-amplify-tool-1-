# Evaluation harness

Measures **hit rate**: how many known best moments overlap Moment Finder's top 5 picks.

## 1. Fill in `known_moments.csv` (about 30 videos)

One row per known moment. Several rows per video is fine.

| column | meaning |
|---|---|
| `video_url` | YouTube link |
| `start`, `end` | the known moment, as `m:ss`, `h:mm:ss` or seconds |
| `source` | `creator_clip` (the creator's own Short/clip of this video), `most_replayed` (the peak of YouTube's "Most replayed" graph), or `own` (your pick) |
| `notes` | anything |

Mix the genres buyers bring: podcasts, interviews, talks, streams, vlogs, tutorials. Prefer `creator_clip`
moments. `most_replayed` moments are fine, but they are also an input signal, so the harness reports them
separately (they flatter the score).

## 2. Record once (costs real money, about $0.005 per video)

```bash
python eval/run_eval.py --record
```

This fetches the captions and asks Claude once per transcript chunk. Everything is saved under
`eval/fixtures/`.

## 3. Re-run and tune for $0

```bash
python eval/run_eval.py              # replay from fixtures: no network, no spend
python eval/run_eval.py --tune       # search SHARE_WEIGHTS on half the videos, check on the other half
```

Results are written to `eval/results.md`. Change the prompt (`PROMPT_VERSION` in `src/llm.py`) and you must
record again, because the saved Claude answers no longer match.
