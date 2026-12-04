"""Caption-fetch spike: youtube-transcript-api with optional proxy. Usage: spike.py [proxy_url]"""
import sys, time, json
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api.proxies import GenericProxyConfig

IDS = ["dQw4w9WgXcQ","arj7oStGLkU","iG9CE55wbtY","UF8uR6Z6KLc","H14bBuluwB8",
       "Ks-_Mh1QhMc","qp0HIF3SfI4","aircAruvnKk","rfscVS0vtbw","kJQP7kiw5Fk"]
proxy = sys.argv[1] if len(sys.argv) > 1 else None
api = YouTubeTranscriptApi(proxy_config=GenericProxyConfig(http_url=proxy, https_url=proxy) if proxy else None)
ok = 0; out = []
for vid in IDS:
    t = time.time()
    try:
        tr = api.fetch(vid, languages=["en", "en-US", "en-GB"])
        n = len(tr.snippets); ok += 1
        out.append((vid, "OK", n, round(time.time()-t, 1)))
    except Exception as e:
        out.append((vid, "FAIL", type(e).__name__, round(time.time()-t, 1)))
for r in out: print(*r)
print(f"SUCCESS {ok}/{len(IDS)}")
