"""T-3358 (finding F3 of .collab/QWEN-REVIEW-T-9476-qwen.md): a spawn that RAISED
is reported, not left saying `STARTING`, and `stop()` warns about a held home lock
even when the launch never got a child.

Slices under test: `tools/v1_env.py:141-157` (`Env.start`, the single
`subprocess.Popen` at :152-153, no `try` in it today) and `:231-251`
(`Env.stop`, whose `if self.child is None: return None` at :233-234 returns
before the `discovery.lock_is_held()` warning at :249-250). The lifecycle this
has to agree with is the class's own docstring at `:126-127`:
`STARTING -> HEALTHY -> RUNNING -> STOPPING -> STOPPED (or FAILED)` — every other
way a launch goes wrong already lands in FAILED with a reason, the two pins the
owner file holds: `test_a_core_that_exits_at_start_fails_the_launch_and_says_why`
(`tests/v1/integration/test_dev_launcher.py:196-203`) and
`test_a_core_that_never_becomes_healthy_times_out_and_is_stopped` (`:205-213`).
The spawn itself was the one path with no report at all, so the launcher's last
word was `STARTING: archeus core, from …` — and the operator-facing sentence
"warning: this home is still locked by another process" was unreachable for a
launch that never spawned, which is exactly when a home refusing the next launch
needs explaining (`archeus/infra/discovery.py`'s `lock_is_held`, fail-closed per
`tests/v1/unit/test_gaps_infra_discovery.py:146-149`).

RED before the fix: probes 1, 2 and 3 (state stays `STARTING`, nothing is said by
a no-child `stop()`). GREEN control quoted green before the fix too: probes 4 and
5 (a normal launch still reports STOPPING/STOPPED and still warns after the
`_warn_lock` hoist; a clean no-start still says nothing).

The no-kill pin is kept: this file adds no process killing anywhere, and the
owner file reads the source and pins it (`test_stopping_is_cores_own_signal_and_never_a_tree_kill`,
`tests/v1/integration/test_dev_launcher.py:215-224`). `Popen` is patched in every
probe, so nothing here starts a process.
"""

import os
import signal
import sys

import pytest

from archeus.infra import discovery
from v1.judge.http import CHILD, ROOT, free_port  # noqa: F401  (the owner file's block, kept
# so the module under test is the one file the owner test drives; probes never spawn)

sys.path.insert(0, os.path.join(ROOT, 'tools'))
import v1_env  # noqa: E402

WINDOWS = sys.platform.startswith('win')
LOCKED = 'this home is still locked by another process'
FAKE_PID = 424242


def _raises(exc):
    """A stand-in for `subprocess.Popen` that raises `exc` instead of forking/execing,
    and records that a spawn was attempted."""
    calls = []

    def fake(argv, **kw):
        calls.append((argv, kw))
        raise exc
    fake.calls = calls
    return fake


class _Child:
    """A Core child that behaves: alive until the launcher's stop signal, then exit
    `code`. Only the fake is signalled here — no probe starts a real process."""

    def __init__(self, code=0):
        self.pid, self._code, self.returncode = FAKE_PID, code, None
        self.signals, self.waits, self.kills = [], [], 0

    def poll(self):
        return self.returncode

    def send_signal(self, sig):
        self.signals.append(sig)
        self.returncode = self._code

    def wait(self, timeout=None):
        self.waits.append(timeout)
        return self.returncode

    def kill(self):
        self.kills += 1
        self.returncode = self._code


# ── probe 1: the spawn that raised says FAILED with a reason (RED today) ──

@pytest.mark.parametrize('exc', [
    pytest.param(KeyboardInterrupt(), id='ctrl-c-during-the-spawn'),
    pytest.param(FileNotFoundError(2, 'No such file or execution: python'), id='python-is-gone'),
    pytest.param(OSError(11, 'Try again'), id='fork-exec-exhaustion'),
])
def test_a_spawn_that_raises_is_reported_as_failed_and_not_left_starting(monkeypatch,
                                                                         capsys, exc):
    """RED today: `Popen` at :152-153 is a real fork/exec and can raise (gone Python,
    a volume that forbids exec, fork/thread exhaustion, and the ordinary Ctrl+C), so
    `state` stays 'STARTING' and the launcher's last line is a lie."""
    boom = _raises(exc)
    monkeypatch.setattr(v1_env.subprocess, 'Popen', boom)
    env = v1_env.Env([sys.executable, '-c', 'pass'], echo=False)
    with pytest.raises(type(exc)):
        env.start()
    out = capsys.readouterr().out
    assert boom.calls, 'the probe never reached the spawn'
    assert env.state == 'FAILED'                       # RED today: 'STARTING'
    assert env.child is None                           # no handle: nothing to signal, ever
    assert 'FAILED: the Core spawn raised %s' % type(exc).__name__ in out
    assert out.index('STARTING') < out.index('FAILED')  # STARTING stays, the truth follows
    assert os.path.exists(env.log_path)                # the `with open(...)` at :149 still closed


# ── probe 2: a launch that never had a child still says who holds the home (RED today) ──

def test_a_launch_that_never_had_a_child_still_says_who_holds_the_home(monkeypatch, capsys):
    """RED today: `stop()` returns at :233-234 before the check at :249, so a home
    locked by some OTHER process (an earlier interrupted launch, another terminal,
    another checkout on the same ARCHEUS_HOME) goes unexplained exactly when the
    next launch will refuse for it."""
    monkeypatch.setattr(v1_env.discovery, 'lock_is_held', lambda: True)
    assert v1_env.discovery is discovery                # the same fail-closed probe the CLI trusts
    env = v1_env.Env([sys.executable, '-c', 'pass'], echo=False)
    assert env.stop() is None                          # the return contract is unchanged
    assert LOCKED in capsys.readouterr().out


# ── probe 3: the end-to-end shape, Ctrl+C during a spawn inside main (RED today) ──

def test_ctrl_c_during_the_spawn_leaves_the_truth_on_the_screen(monkeypatch, capsys):
    """The developer's experience: `main` starts the launch, Ctrl+C lands in the
    spawn, the `finally: env.stop()` runs. Both halves are one bug — the state write
    (start) and the warning (stop) are reporting the failed spawn skips. RED today:
    the output holds only `STARTING`."""
    monkeypatch.setattr(v1_env.discovery, 'discover', lambda: ('not_running', None))
    monkeypatch.setattr(v1_env, 'spa_problem', lambda: (None, None))
    monkeypatch.setattr(v1_env.discovery, 'lock_is_held', lambda: True)
    monkeypatch.setattr(v1_env.subprocess, 'Popen', _raises(KeyboardInterrupt()))
    # `main` handles a Ctrl+C of its own launch (`except KeyboardInterrupt` at :309)
    # and its `finally` stops the child that never was: it returns, as it always did.
    assert v1_env.main(['--no-browser', '--timeout', '5'], opener=lambda u: True) == 0
    out = capsys.readouterr().out
    assert 'FAILED: the Core spawn raised KeyboardInterrupt' in out
    assert LOCKED in out
    assert out.index('STARTING') < out.index('FAILED')


# ── probe 4: the green control, both sides of the hoist (GREEN today) ──

def test_a_normal_launch_still_reports_and_still_warns_after_the_hoist(monkeypatch, capsys):
    monkeypatch.setattr(v1_env.discovery, 'lock_is_held', lambda: True)
    child = _Child()
    monkeypatch.setattr(v1_env.subprocess, 'Popen', lambda argv, **kw: child)
    env = v1_env.Env([sys.executable, '-c', 'pass'], echo=False)
    env.start()
    assert env.state == 'STARTING' and env.child is child
    assert env.child.pid == FAKE_PID
    assert env.stop() == 0                             # Core's exit code, as before
    assert child.signals == [signal.CTRL_BREAK_EVENT if WINDOWS else signal.SIGTERM]  # :240
    assert child.kills == 0                            # graceful stop only, never a kill
    out = capsys.readouterr().out
    assert 'STOPPING' in out and 'STOPPED: Core exited 0' in out
    assert LOCKED in out                               # the hoist loses nothing it printed


# ── probe 5: the anti-noise pin (GREEN today) ──

def test_a_clean_no_start_still_says_nothing(monkeypatch, capsys):
    """No lock held, no child: a no-start `stop()` still says nothing. A launcher that
    nagged every developer who never started a Core would be reverted in a week."""
    monkeypatch.setattr(v1_env.discovery, 'lock_is_held', lambda: False)
    env = v1_env.Env([sys.executable, '-c', 'pass'], echo=False)
    assert env.stop() is None
    assert 'locked' not in capsys.readouterr().out
