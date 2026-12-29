"""T-2554 F1: resources.observe must skip a malformed usage reading, not raise.

A feed reading with a string epoch, or with no source, used to raise TypeError or KeyError
inside observe; the ceiling pass calls it outside the per-execution guard, so one bad reading
stopped every execution's pass. observe now applies the same gate _registered applies."""
from types import SimpleNamespace

from archeus.core.application import resources


def _tx():
    return SimpleNamespace(conn=None)


def test_observe_skips_a_string_epoch_reading(monkeypatch):
    monkeypatch.setattr(resources, 'latest_usage', lambda conn, aid: None)
    resources.observe(_tx(), actor='core', readings={
        'acc': {'observed_at': '1730000000', 'windows': {'5h': 95}, 'source': 'x'}})


def test_observe_skips_a_reading_without_source(monkeypatch):
    monkeypatch.setattr(resources, 'latest_usage', lambda conn, aid: None)
    resources.observe(_tx(), actor='core', readings={
        'acc': {'observed_at': 1730000000, 'windows': {'5h': 10}}})
