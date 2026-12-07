from dataclasses import dataclass

from src.timing import chunks, dedupe, fmt_ts, iou, snap_to_words, words_between


@dataclass
class C:
    start: float
    end: float
    score: float


def make_words(text: str, start: float = 0.0, step: float = 0.4, gap_after: dict[int, float] | None = None):
    out, t = [], start
    for i, w in enumerate(text.split()):
        out.append({"w": w, "s": round(t, 2), "e": round(t + step - 0.05, 2)})
        t += step + (gap_after or {}).get(i, 0.0)
    return out


def test_chunks_cover_video_with_overlap():
    assert chunks(600) == [(0.0, 600)]
    cs = chunks(3000)
    assert cs[0] == (0.0, 1200) and cs[1][0] == 1080 and cs[-1][1] == 3000
    assert chunks(0) == []
    assert chunks(1203, min_tail_s=300) == [(0.0, 1203)]
    assert len(chunks(1600, min_tail_s=300)) == 2


def test_iou():
    assert iou((0, 10), (0, 10)) == 1.0
    assert iou((0, 10), (20, 30)) == 0.0
    assert iou((0, 10), (5, 15)) == 5 / 15


def test_dedupe_keeps_best_of_overlapping():
    kept = dedupe([C(0, 30, 0.5), C(2, 32, 0.9), C(100, 130, 0.4)])
    assert [(c.start, c.score) for c in kept] == [(2, 0.9), (100, 0.4)]
    assert len(dedupe([C(0, 30, 0.5), C(20, 50, 0.6)])) == 2  # IoU 0.2 < 0.4


def test_snap_starts_and_ends_on_sentences():
    words = make_words("This is setup. Here comes the big moment that matters a lot. Then more talk follows here.")
    # rough pick from mid "comes" to mid "matters"
    s, e = snap_to_words(words[4]["s"] + 0.1, words[9]["s"], words, 100.0, (1, 60))
    assert s <= words[3]["s"]  # backs up to "Here"
    assert s > words[2]["s"]   # but not into the previous sentence
    assert words[11]["e"] <= e < words[12]["s"]  # runs on to "lot." and stops before "Then"


def test_snap_uses_pauses_without_punctuation():
    words = make_words("so anyway that was the thing and then the dog ran off with it", gap_after={4: 1.5})
    s, e = snap_to_words(words[7]["s"], words[10]["s"], words, 100.0, (1, 60))
    assert s >= words[5]["s"] - 0.2  # does not cross the 1.5 s pause after "the"


def test_snap_respects_length_range():
    words = make_words(" ".join(["word"] * 400))
    s, e = snap_to_words(10, 12, words, 200.0, (20, 30))
    assert 20 <= e - s <= 30
    s, e = snap_to_words(10, 100, words, 200.0, (20, 30))
    assert e - s <= 30


def test_words_between_and_fmt_ts():
    words = make_words("a b c d")
    assert [w["w"] for w in words_between(words, 0.3, 0.9)] == ["b", "c"]
    assert fmt_ts(75) == "1:15" and fmt_ts(3725) == "1:02:05"


def test_tail_never_runs_into_the_next_sentence():
    words = make_words("The payoff line ends here. And the next one starts right away.")
    s, e = snap_to_words(0.0, words[3]["s"], words, 100.0, (1, 60))
    assert e < words[5]["s"]  # stops before "And"
    assert e >= words[4]["e"]  # but keeps "here."


def test_too_long_cuts_after_a_whole_sentence():
    words = make_words(" ".join(["One two three four five six seven eight nine ten."] * 30), step=0.5)
    s, e = snap_to_words(0.0, 200.0, words, 200.0, (20, 30))
    assert 20 <= e - s <= 30
    last = [w for w in words if w["s"] <= e][-1]
    assert last["w"] == "ten."


def test_too_short_adds_whole_sentences():
    words = make_words(" ".join(["Short sentence here."] * 40), step=0.4)
    s, e = snap_to_words(0.0, 1.0, words, 100.0, (10, 30))
    assert e - s >= 10
    last = [w for w in words if w["s"] <= e][-1]
    assert last["w"] == "here."


def test_recorded_ted_clip_two_ends_on_a_sentence(ted_talk):
    # Claude's end (362.5) is the start of the payoff line; the clip must keep that line and stop before "And we run".
    s, e = snap_to_words(335.7, 362.5, ted_talk.words, ted_talk.duration, (20, 60))
    quote = " ".join(w["w"] for w in words_between(ted_talk.words, s, e))
    assert quote.endswith("frightened of being wrong.")
