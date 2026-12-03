"""fyq568: restoring a displaced latch lock must not overwrite a lock that took the name
after the existence check."""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture(autouse=True)
def _isolated_homes(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))


def test_a_competing_lock_survives_the_restore_of_a_displaced_claim(tmp_path, monkeypatch):
    from claude_sessions import quota
    latch = str(tmp_path / 'archeus-limits.json')
    lock = latch + '.lock'
    monkeypatch.setattr(quota, 'latch_file', lambda: latch)
    real_replace, real_open = os.replace, os.open
    state = {'stale': False, 'armed': False}

    def same(a, b):
        return os.path.abspath(a) == os.path.abspath(b)

    def compete():
        # a third process takes the lock name after our existence check, before the restore
        with open(lock, 'w') as f:
            f.write('third holder')

    def replace(src, dst, *a, **kw):
        if same(src, lock) and not state['stale']:
            # a stale takeover moved a newer holder's lock aside: we release its claim
            state['stale'] = True
            with open(lock, 'w') as f:
                f.write('newer holder')
        elif state['armed'] and same(dst, lock):
            compete()
        return real_replace(src, dst, *a, **kw)

    def link(src, dst, *a, **kw):
        state['armed'] = True
        raise PermissionError(13, 'denied')

    def open_(path, flags, *a, **kw):
        if state['armed'] and same(path, lock) and flags & os.O_EXCL:
            compete()
        return real_open(path, flags, *a, **kw)

    monkeypatch.setattr(os, 'replace', replace)
    monkeypatch.setattr(os, 'link', link)
    monkeypatch.setattr(os, 'open', open_)
    with quota._latch_lock():
        pass
    with open(lock) as f:
        assert f.read() == 'third holder'
