import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "eval"))
import run_eval  # noqa: E402


def test_parse_ts_and_overlap():
    assert run_eval.parse_ts("1:23") == 83 and run_eval.parse_ts("1:00:05") == 3605 and run_eval.parse_ts("42.5") == 42.5
    assert run_eval.overlaps((100, 130), (110, 160), 0.5)       # 20 s of the shorter 30 s
    assert not run_eval.overlaps((100, 130), (125, 180), 0.5)   # 5 s only


def test_template_example_rows_are_ignored():
    assert run_eval.load_known(Path(run_eval.HERE) / "known_moments.csv") == {}
