"""T-3164: term.lock_file must give up after its deadline, not spin forever.

Base already bounds the wait (claude_sessions/term.py:261-282): LOCK_WAIT,
non-blocking lock, returns False on expiry.
"""
import time

from claude_sessions import term


def test_fyq633_t3164_contended_lock_gives_up_after_its_deadline(tmp_path, monkeypatch):
    monkeypatch.setattr(term, 'LOCK_WAIT', 0.2)
    p = tmp_path / 'x.lock'
    a = open(p, 'a+b')
    b = open(p, 'a+b')
    try:
        assert term.lock_file(a) is True
        t0 = time.monotonic()
        assert term.lock_file(b) is False
        assert time.monotonic() - t0 < 2
    finally:
        a.close()
        b.close()
