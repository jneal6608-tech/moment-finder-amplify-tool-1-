# Moment Finder: YouTube Clip & Highlight Finder

**Paste a YouTube link. Get the best short-clip moments**: start and end times, a score, a hook title, the exact
quote and why each moment works. Find TikTok, YouTube Shorts and Instagram Reels clips without watching hours of
video.

## What it does

Moment Finder reads a video's captions and finds the parts that work as standalone short clips. Each moment:

- **hooks a scrolling viewer** in its first seconds: a bold claim, a question, a surprising line;
- **pays off**: a punchline, a reveal, the end of a story or a clear takeaway;
- **makes sense on its own**, without the rest of the video.

Clips start and end on whole sentences, inside the length range you choose (20–60 seconds by default). Where
YouTube has viewer data, it also uses the video's **"Most replayed"** graph and the audience's laughter and
applause marked in the captions.

## Who it's for

- **Clippers** finding moments to post from podcasts, streams and interviews
- **Video editors** cutting Shorts and Reels from long-form uploads
- **Agencies and creators** repurposing a back catalogue at scale

## How to use it

1. Paste one or more YouTube links into **YouTube video URLs**.
2. Optionally change **Clips per video** (default 5) and the clip length range (default 20–60 s).
3. Click **Start**. Results appear in the **Output** tab as each video finishes.

Watch, `youtu.be`, Shorts and live-replay links all work. The video needs captions; YouTube's automatic captions
are fine.

### Input example

```json
{
  "videoUrls": ["https://www.youtube.com/watch?v=iG9CE55wbtY"],
  "clipsPerVideo": 5,
  "minClipSeconds": 20,
  "maxClipSeconds": 60
}
```

## Output

One row per moment, best first. This is a real result for Sir Ken Robinson's TED talk *Do schools kill
creativity?* (a 20-minute video):

```json
{
  "videoUrl": "https://www.youtube.com/watch?v=iG9CE55wbtY",
  "videoTitle": "Do schools kill creativity? | Sir Ken Robinson | TED",
  "rank": 1,
  "start": 224.85,
  "end": 251.27,
  "duration": 26.42,
  "score": 0.793,
  "title": "A girl draws God: they will in a minute",
  "quote": "I heard a great story recently -- I love telling it -- of a little girl who was in a drawing lesson. [...] And the girl said, \"They will in a minute.\"",
  "reason": "A short story with a surprising twist line gives a complete, self-contained payoff.",
  "signals": {
    "shareability": 0.834,
    "contextNeeded": 0.1,
    "signals": { "claude": 0.75, "replay": 0.98, "reaction": 0.5, "hook": 0.7, "payoff": 0.8 },
    "missing": []
  },
  "clipUrl": "https://youtu.be/iG9CE55wbtY?t=224",
  "startTimestamp": "3:44",
  "captions": "manual"
}
```

| Field | Meaning |
|---|---|
| `rank` | 1 = best moment in the video |
| `start`, `end`, `duration` | Clip times in seconds |
| `score` | 0–1. Higher is more clip-worthy |
| `title` | A short on-screen hook for the clip |
| `quote` | The exact caption text of the clip |
| `reason` | Why the moment works |
| `signals` | The score breakdown. `replay` is the "Most replayed" graph, `reaction` is audience laughter or applause in the captions. Signals a video doesn't have are listed under `missing` and don't lower its score |
| `clipUrl` | Opens the video at the clip's start |
| `captions` | `manual` (creator's captions) or `auto` (YouTube's automatic captions) |

You can download the results as JSON, CSV or Excel, or get them through the Apify API.

## Pricing

**$0.20 per analysed video**, however many clips you ask for. You pay only when a video succeeds. Failed videos
(no captions, private, removed and so on) are **free**, and every failure is explained in the results.

## Limits

- **Captions are required.** Most YouTube videos have automatic captions. If a creator has turned them off,
  the video can't be read.
- **Length:** up to about 2 hours of speech per video. Longer videos are refused before any work starts, and
  you are not charged.
- **Public and unlisted videos only.** Private, members-only and age-restricted videos can't be read.
- **Live streams** can be analysed once the stream has ended.
- **Apify free plan:** up to 3 videos per run. Extra videos are skipped (and not charged); paid plans have no
  per-run limit.
- **Languages:** any language YouTube has captions for. Leave **Caption language** empty to use the video's own
  language.
- **Moments come from what is said.** Moment Finder reads captions, not pictures, so purely visual moments
  (a silent trick shot, a reaction face) can be missed unless the audience reacts or viewers replay them.

## Errors

Each failed video gets a row with `error` and `errorCode`, and is not charged.

| `errorCode` | What it means |
|---|---|
| `invalid_url` | Not a YouTube video link (playlists and channels aren't supported) |
| `no_captions`, `no_captions_in_language` | The video has no captions, or none in the language you asked for |
| `private`, `members_only`, `age_restricted`, `unavailable` | The video can't be read |
| `region_blocked`, `blocked` | YouTube refused the request. Try again, or turn on Apify Proxy (Advanced > Proxy) |
| `live` | The stream hasn't ended yet |
| `too_long` | Over the length limit above |
| `no_moments` | Nothing in the video was strong enough to clip |
| `spending_limit` | Skipped because the run reached the maximum charge you set |
| `free_plan_limit` | Skipped: over 3 videos in one run on Apify's free plan |

## FAQ

**Does it download the video?** No. It reads only the captions and YouTube's public viewer data, which is why it's
fast and cheap.

**Can it cut the clips for me?** Not yet. Use the `start` and `end` times in your editor, or with any clipping tool.

**How are moments picked?** Claude, an AI model, reads the transcript like an editor would and suggests moments.
Moment Finder then scores them with the viewer signals, removes overlaps and snaps each clip to whole sentences.
