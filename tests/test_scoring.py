from src.scoring import MomentInputs, score


def test_missing_signals_do_not_count_against_a_moment():
    only_claude, _ = score(MomentInputs(claude=0.8))
    with_missing, bd = score(MomentInputs(claude=0.8, replay=None, reaction=None))
    assert only_claude == with_missing == 0.8
    assert bd["missing"] == ["hook", "payoff", "reaction", "replay"]


def test_present_but_weak_signal_lowers_score():
    base, _ = score(MomentInputs(claude=0.8))
    weak, _ = score(MomentInputs(claude=0.8, replay=0.0))
    assert weak < base


def test_agreeing_viewer_signals_earn_bonus():
    one, _ = score(MomentInputs(claude=0.6, replay=0.9, reaction=0.0))
    both, _ = score(MomentInputs(claude=0.6, replay=0.9, reaction=0.9))
    assert both > one


def test_context_needed_penalises_and_score_stays_in_range():
    clear, _ = score(MomentInputs(claude=0.9, context_needed=0.0))
    vague, _ = score(MomentInputs(claude=0.9, context_needed=1.0))
    assert 0.0 <= vague < clear <= 1.0
    assert score(MomentInputs(claude=0.0, context_needed=1.0))[0] == 0.0
    assert score(MomentInputs(claude=5.0, replay=5.0))[0] == 1.0  # inputs are clamped


def test_custom_weights_can_switch_a_signal_off():
    s, bd = score(MomentInputs(claude=0.5, replay=1.0), weights={"claude": 1.0, "replay": 0.0})
    assert s == 0.5 and "replay" not in bd["signals"]
