"""yt-dlp spike: one English caption track + heatmap per video, no video formats. Usage: spike_ytdlp.py [proxy_url]"""
import sys, time, json
import yt_dlp

IDS = ["dQw4w9WgXcQ","arj7oStGLkU","iG9CE55wbtY","UF8uR6Z6KLc","H14bBuluwB8",
       "Ks-_Mh1QhMc","qp0HIF3SfI4","aircAruvnKk","rfscVS0vtbw","WUvTyaaNkzM"]
opts = {"quiet": True, "no_warnings": True, "skip_download": True,
        "extractor_args": {"youtube": {"skip": ["hls", "dash"]}},
        "ignore_no_formats_error": True}
if len(sys.argv) > 1: opts["proxy"] = sys.argv[1]

def pick_track(info):
    for src in ("subtitles", "automatic_captions"):
        tracks = info.get(src) or {}
        for lang in ("en", "en-US", "en-GB", "en-orig"):
            for f in tracks.get(lang, []):
                if f.get("ext") == "json3": return src, lang, f["url"]
        for lang, fl in tracks.items():          # e.g. "en-eEY6OEpapPo" (named manual track)
            if lang.startswith("en") and "-" in lang and src == "subtitles":
                for f in fl:
                    if f.get("ext") == "json3": return src, lang, f["url"]
    return None

ok = 0
with yt_dlp.YoutubeDL(opts) as ydl:
    for vid in IDS:
        t = time.time()
        try:
            info = ydl.extract_info(f"https://www.youtube.com/watch?v={vid}", download=False)
            tr = pick_track(info)
            if not tr: raise RuntimeError("no English track")
            data = json.loads(ydl.urlopen(tr[2]).read())
            events = [e for e in data.get("events", []) if e.get("segs")]
            words = sum(len(e["segs"]) for e in events)
            ok += 1
            print(vid, "OK", tr[0][:4], tr[1], f"events={len(events)} segs={words}",
                  f"heatmap={len(info.get('heatmap') or [])}", f"{time.time()-t:.1f}s")
        except Exception as e:
            print(vid, "FAIL", type(e).__name__, str(e)[:120].replace("\n", " "), f"{time.time()-t:.1f}s")
        time.sleep(2)
print(f"SUCCESS {ok}/{len(IDS)}")
