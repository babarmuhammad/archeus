"""Pins for the Qwen rows F5, F6 (q5_measure) and F-F, F-I (q2_fetch) of card fyq1587. Fakes only: no network."""
import importlib
import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
RUN = REPO / "tools" / "v2_research" / "a0c_run"
sys.path.insert(0, str(RUN))

VAD = "@ricky0123/vad-web"


# fyq1587 F5: a median at or over the limit is FAIL even when a run errored beside it.
def test_fyq1587_f5_fail_when_median_over_limit_with_errored_run():
    judge = importlib.import_module("q5_measure").judge
    runs = [{"first_paint_s": 4.0}, {"first_paint_s": 4.0}, {"error": 1}]
    assert judge(100.0, runs)[1].startswith("FAIL")


def test_fyq1587_f5_fail_when_median_at_limit_with_errored_run():
    judge = importlib.import_module("q5_measure").judge
    limit = importlib.import_module("q5_measure").FIRST_PAINT_LIMIT_S
    runs = [{"first_paint_s": float(limit)}, {"first_paint_s": float(limit)}, {"error": 1}]
    assert judge(100.0, runs)[1].startswith("FAIL")


# fyq1587 F-F: version selection uses ASCII digits, the same rule as the VERSION guard.
def test_fyq1587_f_f_pick_range_ignores_non_ascii_digits():
    pick_range = importlib.import_module("q2_fetch").pick_range
    assert pick_range("^1.0.0", ["١.٢.٣", "1.0.0"]) == "1.0.0"


def test_fyq1587_f_f_exact_spec_rejects_non_ascii_digits():
    pick_range = importlib.import_module("q2_fetch").pick_range
    with pytest.raises(SystemExit):
        pick_range("١.٢.٣", ["1.0.0"])


# fyq1587 F-I: a version longer than 256 characters is refused before any download.
def test_fyq1587_f_i_fetch_refuses_overlong_version_before_network(monkeypatch, tmp_path):
    fetch = importlib.import_module("q2_fetch")

    def no_network(url):
        raise AssertionError("network used for an overlong version: %s" % url)

    monkeypatch.setattr(fetch, "get", no_network)
    with pytest.raises(SystemExit, match="too long"):
        fetch.fetch_pkg(VAD, "1.0.0-" + "a" * 300, str(tmp_path), {})


# fyq1587 Q319: two finished paints under the limit beside an errored run stay INCONCLUSIVE (too few paints).
def test_fyq1587_q319_two_paints_under_limit_with_errored_run_is_inconclusive():
    judge = importlib.import_module("q5_measure").judge
    runs = [{"first_paint_s": 1.0}, {"first_paint_s": 1.5}, {"error": 1}]
    assert judge(100.0, runs)[1].startswith("INCONCLUSIVE")
