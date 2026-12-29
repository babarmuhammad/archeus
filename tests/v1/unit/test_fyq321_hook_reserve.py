"""fyq321 (triage r53 T-9010.3): the hook's request reservation is bounded.

`hook._reserve` takes the next sequence number by creating `<seq>.lock` with O_EXCL and
retries when another writer took it. Without a cap, an execution that keeps taking the
next number under the hook can hold the hook in that loop for ever. The retry count is
capped and the reservation then fails, so the hook halts (fail closed) instead.

The OS calls are faked; a counter stops the fake after a fixed number of attempts so a
missing cap makes the test fail instead of hang.
"""

import errno
import os

import pytest

from archeus.harnesses import hook

#: a fake that refuses every exclusive create; the guard stops it long before this
RUNAWAY = 10000


def test_reserve_gives_up_after_bounded_attempts(tmp_path, monkeypatch):
    box = str(tmp_path / 'req')
    real_open = os.open
    calls = {'n': 0}

    def contended(path, flags, *a, **kw):
        if path.endswith('.lock'):
            calls['n'] += 1
            if calls['n'] > RUNAWAY:
                raise AssertionError('reservation loop was not bounded')
            raise FileExistsError(errno.EEXIST, 'taken', path)
        return real_open(path, flags, *a, **kw)

    monkeypatch.setattr(hook.os, 'open', contended)
    with pytest.raises(OSError):
        hook._reserve(box, {'tool': 'Bash'})
    assert calls['n'] < RUNAWAY
