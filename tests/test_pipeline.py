import pytest

from src import finder, llm
from src.fixtures import Fixtures
from src.main import read_settings
from src.transcript import VideoError


def fm(s, e, share=0.7, standalone=0.8, title="Hook"):
    return llm.FoundMoment(start_s=s, end_s=e, title=title, reason="Because.", shareability=share, hook=0.6,
                           payoff=0.6, standalone=standalone)


def test_rank_snaps_scores_and_dedupes(ted_talk):
    found = [fm(300, 330, 0.9), fm(302, 333, 0.5), fm(600, 615, 0.6), fm(900, 990, 0.4), fm(50, 49)]
    picks = finder.rank(ted_talk, found, 5, (20, 60))
    assert len(picks) == 3  # overlapping duplicate and the zero-length pick are dropped
    assert picks == sorted(picks, key=lambda m: -m.score)
    for m in picks:
        assert 20 <= m.end - m.start <= 60 and m.quote and 0 <= m.score <= 1
        assert set(m.signals["signals"]) >= {"claude", "replay", "reaction"}


def test_signal_helpers(ted_talk):
    assert finder.replay_strength([], 0, 10) is None
    assert 0 <= finder.replay_strength(ted_talk.heatmap, 100, 130) <= 1
    no_tags = type(ted_talk)(**{**ted_talk.to_json(), "has_reaction_tags": False})
    assert finder.reaction_strength(no_tags, 0, 1000) is None
    assert finder.reaction_strength(ted_talk, 0, ted_talk.duration) == 1.0


def test_find_moments_calls_claude_per_chunk(ted_talk, monkeypatch):
    calls = []

    def fake(prompt, ledger, fixtures=None):
        calls.append(prompt)
        ledger.add(8000, 900)
        return [fm(300, 330)]

    monkeypatch.setattr(llm, "find_candidates", fake)
    ledger = llm.Ledger()
    picks = finder.find_moments(ted_talk, 5, (20, 60), ledger)
    assert len(calls) == 1 and "[" in calls[0] and "Pick up to 7 moments" in calls[0]  # 20 min talk = 1 chunk
    assert len(picks) == 1 and ledger.usd == pytest.approx(llm.usd(8000, 900))


def test_too_long_video_is_refused_before_any_call(ted_talk, monkeypatch):
    monkeypatch.setattr(llm, "find_candidates", lambda *a, **k: pytest.fail("must not call Claude"))
    with pytest.raises(VideoError) as e:
        finder.find_moments(ted_talk, 5, (20, 60), llm.Ledger(cap_usd=0.0005))
    assert e.value.code == "too_long"


def test_cost_cap_stops_before_a_call_that_could_cross_it():
    ledger = llm.Ledger(cap_usd=0.002)
    ledger.add(10000, 1000)  # $0.0015 already spent
    with pytest.raises(llm.CostCapReached):
        llm.find_candidates("x" * 3000, ledger)  # raises before any client or network use


def test_cost_cap_mid_video_fails_video_cleanly(ted_talk, monkeypatch):
    def capped(*a, **k):
        raise llm.CostCapReached("cap")

    monkeypatch.setattr(llm, "find_candidates", capped)
    with pytest.raises(VideoError) as e:
        finder.find_moments(ted_talk, 5, (20, 60), llm.Ledger())
    assert e.value.code == "cost_cap" and "not charged" in e.value.message


def test_claude_replay_mode_never_calls_api(tmp_path):
    with pytest.raises(RuntimeError, match="No Claude fixture"):
        llm.find_candidates("prompt", llm.Ledger(), Fixtures(tmp_path, "replay"))


def test_read_settings():
    cfg = read_settings({"videoUrls": [" a ", "a", "b"]})
    assert cfg["urls"] == ["a", "b"] and cfg["want"] == 5 and cfg["length"] == (20, 60) and cfg["language"] is None
    with pytest.raises(ValueError, match="at least one"):
        read_settings({"videoUrls": []})
    with pytest.raises(ValueError, match="smaller"):
        read_settings({"videoUrls": ["a"], "minClipSeconds": 60, "maxClipSeconds": 30})


def test_missing_api_key_is_a_config_error_not_a_video_failure(monkeypatch):
    for name in llm.KEY_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(llm, "_client", None)
    with pytest.raises(llm.ConfigError, match="key missing"):
        llm.find_candidates("x" * 3000, llm.Ledger())  # raises before any network use


def test_api_key_falls_back_to_mf_variable(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("MF_ANTHROPIC_API_KEY", "sk-ant-test-dummy")
    assert llm.api_key() == "sk-ant-test-dummy"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-primary")
    assert llm.api_key() == "sk-ant-primary"


def test_read_settings_proxy_fallback_defaults_on():
    assert read_settings({"videoUrls": ["a"]})["proxyFallback"] is True
    assert read_settings({"videoUrls": ["a"], "proxyFallback": False})["proxyFallback"] is False


def test_blocked_video_retries_through_fallback_proxy(monkeypatch, ted_talk):
    import asyncio

    from src import main
    from src.transcript import VideoError

    seen = []

    def fake_fetch(url, language, proxy_url, fixtures):
        seen.append(proxy_url)
        if proxy_url is None:
            raise VideoError("blocked", "blocked")
        return ted_talk

    class Cfg:
        async def new_url(self):
            return "http://residential.example:8000"

    monkeypatch.setattr(main, "fetch_video", fake_fetch)
    monkeypatch.setattr(main, "find_moments", lambda *a, **k: [])
    ledger = llm.Ledger()
    with pytest.raises(VideoError) as e:  # no moments from the stub: proves the fetch got past the block
        asyncio.run(main.process("u", read_settings({"videoUrls": ["u"]}), None, None, ledger, Cfg()))
    assert e.value.code == "no_moments"
    assert seen == [None, "http://residential.example:8000"]
    assert "residential proxy fallback used" in ledger.notes


def test_free_plan_limit_only_on_platform_for_non_paying_users():
    from src.main import FREE_PLAN_MAX_VIDEOS, free_plan_split
    urls = [f"u{i}" for i in range(5)]
    assert free_plan_split(urls, at_home=False, paying=False) == (urls, [])
    assert free_plan_split(urls, at_home=True, paying=True) == (urls, [])
    keep, skip = free_plan_split(urls, at_home=True, paying=False)
    assert keep == urls[:FREE_PLAN_MAX_VIDEOS] and skip == urls[FREE_PLAN_MAX_VIDEOS:]
