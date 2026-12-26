"""The inspection failure text in the status answer goes through the same home-path
scrub as the knowledge reason (Qwen T-2451 F4)."""
from types import SimpleNamespace

from archeus.core.world import status


def test_a_home_path_in_an_inspection_failure_is_scrubbed(monkeypatch):
    row = SimpleNamespace(entity=SimpleNamespace(
        id='i1', state='failed', revision='r', inspected_at=None, complete=False,
        dirty=False, failure='git: cannot read /home/someone/work/repo', attempts=1))
    monkeypatch.setattr(status.rows, 'where', lambda conn, kind, **kw: [row])
    got = status._last_inspection(None, 'repo1')
    assert '/home/someone' not in got['failure']
