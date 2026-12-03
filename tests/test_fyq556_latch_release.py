"""fyq556 T-2423 #2: releasing the latch lock must not drop a newer holder's lock when the
put-back link fails."""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture(autouse=True)
def _isolated_homes(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))


def test_a_newer_holders_lock_is_put_back_when_linking_it_back_is_refused(tmp_path, monkeypatch):
    from claude_sessions import quota
    latch = str(tmp_path / 'archeus-limits.json')
    lock = latch + '.lock'
    monkeypatch.setattr(quota, 'latch_file', lambda: latch)
    real_replace = os.replace

    def replace(src, dst, *a, **kw):
        if os.path.abspath(src) == os.path.abspath(lock):
            # a stale takeover got in after our holder check: its lock is the one moved aside
            with open(lock, 'w') as f:
                f.write('newer holder')
        return real_replace(src, dst, *a, **kw)

    def link(src, dst, *a, **kw):
        raise PermissionError(13, 'denied')

    monkeypatch.setattr(os, 'replace', replace)
    monkeypatch.setattr(os, 'link', link)
    with quota._latch_lock():
        pass
    with open(lock) as f:
        assert f.read() == 'newer holder'
    assert [p for p in os.listdir(tmp_path) if p.startswith('archeus-limits.json.lock.')] == []
