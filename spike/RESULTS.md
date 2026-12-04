# Risk spike: fetching YouTube captions from a data-center IP

Run 2026-12-04 from a cloud container (data-center IP, no proxy). **Not yet run on Apify's servers.**

| Method | Result (10 videos) | Notes |
|---|---|---|
| youtube-transcript-api (plain) | 1/10 | `RequestBlocked` after the first request |
| yt-dlp, human captions + heatmap | 10/10 | Segment-level timing; "most replayed" heatmap on 10/10 |
| yt-dlp, auto-captions (`en-orig`), right after | 8/10 | Word-level timing; 2 videos have auto-captions disabled (human captions fetched OK) |

- 20 back-to-back requests caused no rate limiting. An earlier run hit HTTP 429 when it asked for many translated tracks, so fetch one track only.
- yt-dlp needs a JS runtime (`pip install deno "yt-dlp[default]"`) and `extractor_args youtube:skip=hls,dash` to avoid format requests.
- Data per video: about 2 MB uncompressed. The player JS (about 2.5 MB) loads once per run.

Still to do: re-run `spike_ytdlp.py` on Apify with no proxy, then datacenter proxy, then residential proxy.
