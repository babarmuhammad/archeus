"""fyq1719: signalling pid 1's group on POSIX is kill(-1), every process the user owns.
The first full run of the suite on Linux ended there: a fake child with pid 1 took the
CI runner down."""
import os
from types import SimpleNamespace

import pytest

from claude_sessions import proc


@pytest.fixture
def posix(monkeypatch):
    sent = []
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(os, 'getpgid', lambda pid: pid, raising=False)
    monkeypatch.setattr(os, 'killpg', lambda pid, sig: sent.append((pid, sig)), raising=False)
    return sent


@pytest.mark.parametrize('pid, group', [(1, []), (4242, [(4242, 15)])])
def test_a_child_with_pid_1_never_gets_a_group_signal(posix, pid, group):
    direct = []
    proc.kill_group(SimpleNamespace(pid=pid, kill=lambda: direct.append(pid)))
    assert posix == group
    assert direct == ([] if group else [pid])


def test_a_recorded_pid_1_is_refused(posix):
    with pytest.raises(ValueError):
        proc._signal_pid(1, 15)
    assert posix == []
