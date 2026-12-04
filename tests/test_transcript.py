import pytest

from src.fixtures import Fixtures
from src.transcript import VideoError, fetch_video, parse_json3, pick_track, video_id


@pytest.mark.parametrize("url", [
    "https://www.youtube.com/watch?v=iG9CE55wbtY", "https://youtu.be/iG9CE55wbtY?t=30",
    "https://www.youtube.com/shorts/iG9CE55wbtY", "https://m.youtube.com/watch?feature=x&v=iG9CE55wbtY",
    "https://www.youtube.com/live/iG9CE55wbtY", "iG9CE55wbtY",
])
def test_video_id(url):
    assert video_id(url) == "iG9CE55wbtY"


@pytest.mark.parametrize("url", ["https://example.com/watch?v=iG9CE55wbtY", "https://www.youtube.com/@channel", ""])
def test_video_id_rejects(url):
    with pytest.raises(VideoError) as e:
        video_id(url)
    assert e.value.code == "invalid_url"


def test_parse_auto_captions_word_times_and_tags():
    data = {"events": [
        {"tStartMs": 1000, "dDurationMs": 3000, "segs": [{"utf8": "so"}, {"utf8": " this", "tOffsetMs": 300},
                                                          {"utf8": " happened", "tOffsetMs": 600}]},
        {"tStartMs": 2500, "dDurationMs": 100, "aAppend": 1, "segs": [{"utf8": "\n"}]},
        {"tStartMs": 3000, "dDurationMs": 2000, "segs": [{"utf8": "[Laughter]"}]},
    ]}
    words, reactions, any_tag = parse_json3(data, "auto")
    assert [w["w"] for w in words] == ["so", "this", "happened"]
    assert words[1]["s"] == 1.3 and words[1]["e"] == 1.6
    assert reactions == [3.0] and any_tag


def test_parse_manual_captions_interpolates_and_strips_tags():
    data = {"events": [{"tStartMs": 0, "dDurationMs": 4000, "segs": [{"utf8": ">> Hello there. (Laughter)\nBye."}]}]}
    words, reactions, _ = parse_json3(data, "manual")
    assert [w["w"] for w in words] == ["Hello", "there.", "Bye."]
    assert words[0]["s"] == 0 and words[-1]["e"] <= 4.0
    assert reactions == [4.0]


def _info(subs=(), auto=(), language=None):
    fmt = [{"ext": "json3", "url": "u"}]
    return {"subtitles": {k: fmt for k in subs}, "automatic_captions": {k: fmt for k in auto}, "language": language}


def test_pick_track_prefers_human_captions_in_spoken_language():
    assert pick_track(_info(subs=["en-eEY6", "fr"], auto=["en-orig", "en", "fr"]), None)[:2] == ("manual", "en-eEY6")
    assert pick_track(_info(subs=["fr"], auto=["es-orig", "es", "en"]), None)[:2] == ("auto", "es-orig")
    assert pick_track(_info(subs=["de"], auto=["en-orig"]), "de")[:2] == ("manual", "de")
    assert pick_track(_info(auto=["en-orig"]), "en-US")[:2] == ("auto", "en-orig")


def test_pick_track_errors_are_clear():
    with pytest.raises(VideoError) as e:
        pick_track(_info(auto=["en-orig"]), "ja")
    assert e.value.code == "no_captions_in_language" and "en" in e.value.message
    with pytest.raises(VideoError) as e:
        pick_track(_info(), None)
    assert e.value.code == "no_captions"


def test_recorded_fixture_loads_offline(ted_talk):
    assert ted_talk.caption_kind == "manual" and len(ted_talk.words) > 3000
    assert len(ted_talk.heatmap) == 100 and ted_talk.has_reaction_tags


def test_replay_mode_never_fetches(tmp_path):
    with pytest.raises(RuntimeError, match="No transcript fixture"):
        fetch_video("aaaaaaaaaaa", None, None, Fixtures(tmp_path, "replay"))
