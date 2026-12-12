"""T-3414: a quarantine that loses the race keeps the path refused.

When `os.replace` in `jsonstore._quarantine` raises FileNotFoundError (the
file vanished between the read and the move), the arm used to mark nothing:
the path was not in `unreadable`, so a later `save()` wrote over a file that
had reappeared — the exact case this module exists to stop. The arm must
still mark the path refused, with the OS-error flag so `save()` clears it
only once the file is really absent.
"""

import os

import pytest

from claude_sessions import jsonstore

CORRUPT = '{ this is not json'


@pytest.fixture(autouse=True)
def _fresh_jsonstore_state():
    for state in (jsonstore.unreadable, jsonstore._os_error,
                  jsonstore._reason, jsonstore.last_corruption):
        state.clear()
    yield
    for state in (jsonstore.unreadable, jsonstore._os_error,
                  jsonstore._reason, jsonstore.last_corruption):
        state.clear()


def test_lost_quarantine_race_keeps_the_path_refused(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg'))
    p = tmp_path / 'state.json'
    p.write_text(CORRUPT, encoding='utf-8')
    key = os.path.abspath(str(p))
    real_replace = os.replace

    def vanishing_replace(src, dst):
        # only the state file "vanishes" after the read; any other replace
        # (an atomic write's temp-file rename, for one) proceeds normally
        if os.path.abspath(src) == key:
            raise FileNotFoundError(2, 'No such file or directory')
        return real_replace(src, dst)
    monkeypatch.setattr(os, 'replace', vanishing_replace)

    assert jsonstore.load(p) == {}

    # the file is still there and was never moved: it must stay refused
    assert key in jsonstore.unreadable
    assert key in jsonstore._os_error

    assert jsonstore.save(p, {'ok': True}) is False
    assert p.read_text(encoding='utf-8') == CORRUPT

    # only the file being absent releases the refusal
    p.unlink()
    assert jsonstore.save(p, {'ok': True}) is True
    assert key not in jsonstore.unreadable
    assert key not in jsonstore._os_error
    assert jsonstore.load(p) == {'ok': True}
