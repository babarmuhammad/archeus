"""T-3250: stop / forget / renew promise the loop board what the registry write refused.

`_save` is the only writer of the loop registry and it returns False in two real
cases, and every one of the five board-mutation sites below threw that answer
away and reported success.

Source slices under test:
- claude_sessions/loops.py:118-127  _save(): False when _unreadable(cfgdir)
  (loops.py:98-99, jsonstore.py:45-46, jsonstore.py:86-88) and False when
  `_c.write_json_atomic(...)` fails — a locked `.tmp`, a full volume, a
  read-only tree.
- claude_sessions/loops.py:261-332  the three discarded `_save` calls inside
  stop() (the scheduled branch, the already-ended branch, the confirmed-kill
  branch), the one inside forget(), and the one inside renew().

NOT touched here, by the card: `_save`, `_load`, `_unreadable`, `record`
(loops.py:156 keeps its own discarded `_save`) and the scheduled-run
bookkeeping at loops.py:526-556, whose return values are exit codes.

The five probes:
1. test_forget_reports_a_registry_it_could_not_write — and both rows are still
   in the file, read back without `board()`.
2. test_renew_reports_a_registry_it_could_not_write — the ON-DISK `expires` is
   still the original, not the in-memory mutation.
3. test_stop_reports_a_registry_it_could_not_write — the kill happened, and the
   stored row carries no `stopped` stamp, which is exactly why the ack refuses.
4. the green controls (test_forget_returns_true_when_the_registry_accepts_the_write,
   test_renew_returns_true_and_stores_the_new_expiry,
   test_stop_reports_an_ended_session_when_the_registry_accepts_the_write) —
   owner-pinned behaviours restated so the fix cannot trade them.
5. test_a_second_account_registry_path_is_not_the_faulted_one — the guard is per
   path, exactly like `_unreadable`.

Plus two fixture/self-check probes that pass on purpose: a fixture self-check
that the fault really is armed, and the two remaining stop sites (scheduled,
already-ended), which are also fixed and are otherwise untested here.

Rig copied (never imported) from tests/v1/unit/test_gaps27_cs_loops_a.py: the
`clock` fixture, the `isolated_unreadable` fixture at :68-70, the
`pid_alive`/`kill_tree` patching of test_stopping_a_session_twice_is_quiet_the_
second_time at :445-457, a `cfg = str(tmp_path)` registry and
`row = loops.record(cfg, 'enc', cfg, '', 'x', 4242)`.

HOW THE FAULT IS ARMED, and why both halves are needed. `_save` returns False
for two reasons, so both are armed for ONE path only, the way each arms itself
in the real world: (a) the registry path goes into `jsonstore.unreadable` — a
fresh set per test, never the module's real set, and `_unreadable` itself is
never patched; (b) `config.write_json_atomic` returns False for that path only,
which is exactly what a locked `.tmp` / full volume / read-only tree does.
(b) is not a shortcut around (a): every one of these five sites calls `_load()`
first and `jsonstore.load` clears the unreadable flag on a successful read
(jsonstore.py:55), and the read MUST succeed here — otherwise `forget` would
have no rows to keep, `renew`/`stop` would answer 'No such loop', and the
registry file would have to be deleted, which this file forbids because the
probes assert on the bytes that survive. The registry file is never deleted and
never rewritten by the rig: the only writer is `_save`, and it refuses.

Nothing is real: `proc.pid_alive` / `proc.kill_tree` / `proc.kill_pid_tree` /
`proc.process_create_time` are patched, `loops.unschedule` is patched so
crontab/schtasks are never reached, no sleep is reachable (the kill is
confirmed on the first poll), and every registry lives under tmp_path.
"""

import json
import os
import time
from types import SimpleNamespace

import pytest

from claude_sessions import config as _c
from claude_sessions import jsonstore, loops, proc

BASE = 1_800_000_000
REFUSAL = 'archeus could not write the loop registry; the board still shows the old state'


@pytest.fixture
def clock(monkeypatch):
    now = [float(BASE)]
    monkeypatch.setattr(loops, 'time', SimpleNamespace(
        time=lambda: now[0], strftime=time.strftime, localtime=time.localtime))
    return now


@pytest.fixture
def isolated_unreadable(monkeypatch):
    monkeypatch.setattr(jsonstore, 'unreadable', set())


@pytest.fixture
def faulty_registry(monkeypatch, isolated_unreadable):
    """Arm both real reasons `_save` returns False, for one cfgdir only.

    arm(cfgdir) -> the absolute registry path that is now un-writable. The
    module's own `jsonstore.unreadable` set is replaced, never mutated, and
    every other path still writes for real, so the guard is per path.
    """
    armed = []
    real_write = _c.write_json_atomic

    def arm(cfgdir):
        reg = os.path.abspath(loops.registry_path(cfgdir))
        armed.append(reg)
        monkeypatch.setattr(jsonstore, 'unreadable', set(armed))

        def refuse(path, *a, **kw):
            if os.path.abspath(str(path)) in armed:
                return False          # a locked .tmp, a full volume, a read-only tree
            return real_write(path, *a, **kw)

        monkeypatch.setattr(_c, 'write_json_atomic', refuse)
        return reg

    return arm


def _stored(cfgdir):
    """The rows as the board and `_running` will read them: straight off the file."""
    with open(loops.registry_path(str(cfgdir)), encoding='utf-8') as f:
        return json.loads(f.read())['loops']


def _bytes_of(cfgdir):
    with open(loops.registry_path(str(cfgdir)), 'rb') as f:
        return f.read()


def _killed(monkeypatch, pid=4242):
    """test_gaps27_cs_loops_a.py:445-457. The kill is confirmed on the first
    poll, so no sleep is ever reached; both kill branches are patched so the
    probe does not depend on whether the row kept a create time."""
    alive = [True]
    killed = []
    monkeypatch.setattr(proc, 'process_create_time', lambda pid: None)
    monkeypatch.setattr(proc, 'pid_alive',
                        lambda p: alive[0] if p == pid else False)

    def kill_tree(p):
        killed.append(p.pid)
        alive[0] = False

    def kill_pid_tree(p, create_time):
        killed.append(p)
        alive[0] = False

    monkeypatch.setattr(proc, 'kill_tree', kill_tree)
    monkeypatch.setattr(proc, 'kill_pid_tree', kill_pid_tree)
    return alive, killed


# ── the fault really is a fault (passes on purpose) ──────────

def test_the_fault_is_really_injected(tmp_path, clock, faulty_registry):
    """Fixture self-check. Premise: with the fault armed, `_save` — the writer
    the five sites ignored — says False, and the file on disk is untouched, so
    the probes below test loops.py and not a broken fake."""
    cfg = str(tmp_path)
    loops.record(cfg, 'enc', cfg, '', 'x', 0)
    reg = faulty_registry(cfg)
    before = _bytes_of(cfg)
    assert reg == os.path.abspath(loops.registry_path(cfg))
    assert loops._save(loops._load(cfg), cfg) is False
    assert _bytes_of(cfg) == before


# ── 1. forget ────────────────────────────────────────────────

def test_forget_reports_a_registry_it_could_not_write(tmp_path, clock, faulty_registry):
    """loops.py:326. A forget whose write was refused still said True, so the
    board — which re-reads through `_load` — kept showing a loop the operator
    was told was gone. It must refuse, and refuse without destroying anything."""
    cfg = str(tmp_path)
    keep = loops.record(cfg, 'enc', cfg, '', 'x', 0)
    gone = loops.record(cfg, 'enc', cfg, '', 'x', 0)
    faulty_registry(cfg)
    assert loops.forget(gone['id'], cfg) is False
    rows = _stored(cfg)                       # board-free: the file itself
    assert [r['id'] for r in rows] == [keep['id'], gone['id']]


# ── 2. renew ─────────────────────────────────────────────────

def test_renew_reports_a_registry_it_could_not_write(tmp_path, clock, faulty_registry):
    """loops.py:339. The in-memory row is mutated before the write, so a refused
    write used to be reported as 'Renewed for 1 days' while the store still
    carried the old, near expiry. The ON-DISK value is what the board reads."""
    cfg = str(tmp_path)
    row = loops.record(cfg, 'enc', cfg, '15m', 'x', 0, kind='schedule')
    original = row['expires']
    assert _stored(cfg)[0]['expires'] == original
    faulty_registry(cfg)
    ok, msg = loops.renew(row['id'], cfg, ttl=86400)
    assert ok is False
    assert msg == 'Could not save the renewal: the loop keeps its old expiry'   # base wording, already refused
    stored = _stored(cfg)[0]
    assert stored['expires'] == original          # not BASE + 86400
    assert stored['expires'] != BASE + 86400


# ── 3. stop ──────────────────────────────────────────────────

def test_stop_reports_a_registry_it_could_not_write(tmp_path, clock, monkeypatch,
                                                     faulty_registry):
    """loops.py:318. The kill is confirmed, the stamp is only in memory, and the
    ack used to be 'Session ended'. The kill is not retried and not undone; only
    the ack changes, and it changes to a refusal because `_running` still treats
    that row as live."""
    _alive, killed = _killed(monkeypatch)
    cfg = str(tmp_path)
    row = loops.record(cfg, 'enc', cfg, '', 'x', 4242)
    before = _bytes_of(cfg)
    faulty_registry(cfg)
    ok, msg = loops.stop(row['id'], cfg)
    assert killed == [4242]                        # the kill still happened
    assert ok is False
    assert msg == REFUSAL
    stored = _stored(cfg)[0]
    assert not stored['stopped']                   # no stamp survived: the board still shows it
    assert _bytes_of(cfg) == before                # and nothing else aged out either


def test_stopping_a_scheduled_loop_reports_a_registry_it_could_not_write(
        tmp_path, clock, monkeypatch, faulty_registry):
    """loops.py:269. Same refusal on the scheduled branch: unschedule ran and is
    not retried, but the row is not stamped on disk, so saying 'Removed from
    cron' would leave the board claiming a stopped loop."""
    cfg = str(tmp_path)
    row = loops.record(cfg, 'enc', cfg, '15m', 'x', 0, kind='schedule')
    unscheduled = []
    monkeypatch.setattr(loops, 'unschedule',
                        lambda i: unscheduled.append(i) or (True, 'Removed from cron'))
    faulty_registry(cfg)
    ok, msg = loops.stop(row['id'], cfg)
    assert unscheduled == [row['id']]              # the unschedule still happened first
    assert ok is False
    assert msg == REFUSAL
    assert not _stored(cfg)[0]['stopped']


def test_stopping_an_already_gone_loop_reports_a_registry_it_could_not_write(
        tmp_path, clock, monkeypatch, faulty_registry):
    """loops.py:279. The already-ended branch reported 'That session had already
    ended' off a stamp that never reached the store; the row kept reading as
    running for a session row whose pid is gone."""
    cfg = str(tmp_path)
    row = loops.record(cfg, 'enc', cfg, '', 'x', 4242)
    monkeypatch.setattr(proc, 'process_create_time', lambda pid: None)
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: False)
    monkeypatch.setattr(proc, 'kill_tree',
                        lambda p: pytest.fail('nothing to kill: the session is already gone'))
    faulty_registry(cfg)
    ok, msg = loops.stop(row['id'], cfg)
    assert ok is False
    assert msg == REFUSAL
    assert not _stored(cfg)[0]['stopped']


# ── 4. green controls: the healthy registry is unchanged ─────

def test_forget_returns_true_when_the_registry_accepts_the_write(tmp_path, clock):
    """loops.py:326 with a writable registry: today's `is True` restated, so the
    fix cannot trade it (tests/v1/unit/test_gaps27_cs_loops_a.py:502-504)."""
    cfg = str(tmp_path)
    a = loops.record(cfg, 'enc', cfg, '', 'x', 0)
    b = loops.record(cfg, 'enc', cfg, '', 'x', 0)
    assert loops.forget(a['id'], cfg) is True
    assert [r['id'] for r in _stored(cfg)] == [b['id']]


def test_renew_returns_true_and_stores_the_new_expiry(tmp_path, clock):
    """loops.py:339 with a writable registry: the ack is only honest because the
    new expiry is actually on disk."""
    cfg = str(tmp_path)
    row = loops.record(cfg, 'enc', cfg, '15m', 'x', 0, kind='schedule')
    original = row['expires']
    ok, msg = loops.renew(row['id'], cfg, ttl=86400)
    assert ok is True
    assert msg == 'Renewed for %d days' % (86400 // 86400)
    stored = _stored(cfg)[0]
    assert stored['expires'] == BASE + 86400 != original


def test_stop_reports_an_ended_session_when_the_registry_accepts_the_write(
        tmp_path, clock, monkeypatch):
    """loops.py:318 with a writable registry: the owner-pinned
    (True, 'Session ended') and the stamp that makes it true."""
    _alive, killed = _killed(monkeypatch)
    cfg = str(tmp_path)
    row = loops.record(cfg, 'enc', cfg, '', 'x', 4242)
    assert loops.stop(row['id'], cfg) == (True, 'Session ended')
    assert killed == [4242]
    assert _stored(cfg)[0]['stopped'] == BASE


# ── 5. the guard is per path, like _unreadable ───────────────

def test_a_second_account_registry_path_is_not_the_faulted_one(tmp_path, clock,
                                                               faulty_registry):
    """loops.py:98-99 keys on one absolute path, so a locked account A must not
    make account B's write fail. A blanket fake would hide the difference."""
    bad = str(tmp_path / 'account-a')
    good = str(tmp_path / 'account-b')
    bad_row = loops.record(bad, 'enc', bad, '', 'x', 0)
    good_row = loops.record(good, 'enc', good, '', 'x', 0)
    faulty_registry(bad)
    assert loops.forget(bad_row['id'], bad) is False
    assert loops.forget(good_row['id'], good) is True
    assert [r['id'] for r in _stored(good)] == []          # account B really wrote
    assert [r['id'] for r in _stored(bad)] == [bad_row['id']]
