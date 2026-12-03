"""fyq585 F2: a read error on our own latch lock at release must not skip the release."""

import builtins
import errno
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture(autouse=True)
def _isolated_homes(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))


def test_a_read_error_on_our_lock_at_release_still_removes_it(tmp_path, monkeypatch):
    from claude_sessions import quota
    latch = str(tmp_path / 'archeus-limits.json')
    lock = latch + '.lock'
    monkeypatch.setattr(quota, 'latch_file', lambda: latch)
    real_open = builtins.open

    def failing_open(path, *a, **kw):
        if os.path.abspath(str(path)) == os.path.abspath(lock):
            raise OSError(errno.EMFILE, 'too many open files')
        return real_open(path, *a, **kw)

    with quota._latch_lock():
        # the read of our own lock fails at release time (EMFILE in a long-lived GUI process)
        monkeypatch.setattr(builtins, 'open', failing_open)
    assert not os.path.exists(lock)
