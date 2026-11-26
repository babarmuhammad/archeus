"""T-1350 · highest-risk test gaps in claude_sessions/loops.py 284-344.

Slice: `_interval_minutes`, `_runner_argv`, `_quote_win`, `schedule` and
`unschedule` (284-344) at tip 10d688c0, checked against worktree 2031f32a.

Candidate branches, ranked (denial and fail-closed first, then boundaries, then
error paths). Each entry: file:line, closest existing test, what that test misses.

 1. 328-330 — a refused `schtasks /create` is (False, stderr[:200]); a None
    result is (False, 'schtasks failed'). Closest: test_loops.py
    test_windows_registers_a_task_with_no_stored_password, success path only.
 2. 341-342 — Windows unschedule with no schtasks answer is (False, ...).
    Closest: none; test_loops.py only covers the POSIX unschedule.
 3. 338-340 — Windows unschedule argv is exactly /delete /tn <task> /f.
    Closest: test_gaps3_claude_sessions_migrate_b.py asserts only that a
    /delete happened, not its argv.
 4. 299-302 — pythonw substitution needs WINDOWS and an existing pythonw.exe.
    Closest: none.
 5. 304-305 — --cfgdir only when cfgdir is truthy. Closest: the truthy case in
    test_windows_registers_...; the falsy case is not asserted.
 6. 309-310 — _quote_win quotes only arguments containing a space.
    Closest: none directly.
 7. 287-289 — an unparseable interval ('soon', None) schedules hourly.
    Closest: test_loops.py test_the_interval_becomes_a_schedule..., which checks
    only '' at the minutes level and never the schedule argv.
 8. 291-292 — the floor for '0m' is one minute. Closest: test_loops.py checks
    '30s' and '999d' but not '0m'.
 9. 321-326 — schedule shape for daily, hourly with /mo, and minute with /mo.
    Closest: test_an_hourly_interval_is_scheduled_hourly checks /sc only.
10. 327-328 — /tr carries the cfgdir argument quoted when it contains a space.
    Closest: test_windows_registers_... asserts '--cfgdir' only.

Premise dropped, not xfailed: 336-337 (unschedule on Windows reports removal
after any non-zero `schtasks /delete`). The docstring pins it on purpose:
"Reporting success when it was already gone is correct: the caller asked for it
not to fire again." A non-zero delete is the already-gone case, so the probe is
not a defect as stated. Not probed here: a delete that fails while the task is
still present would need a query after the delete, which the source never makes.

Seams: loops.proc.run (recorder), loops.proc.WINDOWS, sys.executable pointed at
tmp_path. No schtasks, no crontab, no subprocess.

ROUND 12 (this run, T-1350 re-run on the checkout as delivered)
---------------------------------------------------------------
Line numbers above are the card's; in THIS checkout the block the card names
(task_name / _interval_minutes / _runner_argv / _quote_win / schedule /
unschedule) is claude_sessions/loops.py:315-382, 31 lines lower than the card's
284-344. The ten tests above (they came with this card's earlier round and are
kept untouched) cover the card's candidates 2-10; card candidate 1 is confirmed
by the source at loops.py:379, so it is a plain test here, not an xfail.

The ten tests appended below are the ten highest-risk branches inside
loops.py:315-382 that no existing assertion in this repo covers - denial and
fail-closed first, then boundaries, then error paths. Each docstring names the
source branch whose removal or inversion it catches, and the closest existing
assertion that stays green without it:

 11. 379-381 - a non-zero `schtasks /delete` is still (True, 'Removed from
     Task Scheduler'): only `r is None` is looked at (card candidate 1).
 12. 365-366 - no option that stores a password reaches `schtasks /create`:
     not just /ru (test_loops.py:195) but /rp, /np, /rl and any literal
     password are absent.
 13. 365-366 - the create call is bounded: proc.run gets timeout=30.
 14. 377-378 - the delete call is bounded: proc.run gets timeout=30.
 15. 355/370 - once WINDOWS is set, no crontab call is made at all and no
     file is written: one scheduler, not two.
 16. 337 - `sys.executable or 'python'`: a cleared sys.executable still
     produces a runnable argv[0], never ''.
 17. 329 - the seconds floor is whole minutes at the boundary: 119 s -> 1,
     120 s -> 2, 179 s -> 2, always an int.
 18. 330/369 - the number the user is told is the clamped one: '999d' says
     'Scheduled every 10080 min' next to /sc daily /mo 7.
 19. 365-366 - the create argv is exact and ordered: /tn immediately after
     /create carrying task_name(loop_id), /tr next, /f before /sc.
 20. 326-327/361-362 - a blank interval ('', '   ', '\t') schedules hourly
     through the argv, not only at the minutes level.

Same seams as above, plus loops.os.path.isfile faked where a pythonw.exe must
be absent. No schtasks, no crontab, no subprocess, nothing written outside
tmp_path.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from claude_sessions import loops


class _R:
    def __init__(self, returncode=0, stdout='', stderr=''):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


@pytest.fixture(autouse=True)
def _interpreter_without_pythonw(monkeypatch, tmp_path):
    exe = tmp_path / 'Scripts' / 'python.exe'
    exe.parent.mkdir()
    exe.write_bytes(b'')
    monkeypatch.setattr(sys, 'executable', str(exe))


@pytest.fixture
def schtasks(monkeypatch):
    calls = []
    answer = {'r': _R(0)}

    def fake(argv, **kw):
        calls.append(list(argv))
        return answer['r']
    monkeypatch.setattr(loops.proc, 'WINDOWS', True)
    monkeypatch.setattr(loops.proc, 'run', fake)
    return calls, answer


def _sched_args(argv):
    return argv[argv.index('/sc'):]


def test_a_refused_create_reports_failure_with_bounded_stderr(schtasks, monkeypatch):
    calls, answer = schtasks
    answer['r'] = _R(1, stderr='x' * 500)
    ok, msg = loops.schedule('abc123', '15m', '')
    assert ok is False
    assert msg == 'x' * 200, 'stderr is not trimmed to 200 characters'

    answer['r'] = None
    assert loops.schedule('abc123', '15m', '') == (False, 'schtasks failed')


def test_windows_unschedule_without_a_schtasks_answer_is_refused(schtasks):
    calls, answer = schtasks
    answer['r'] = None
    assert loops.unschedule('abc123') == (False, 'schtasks not available')


def test_windows_unschedule_deletes_only_this_loops_task(schtasks):
    calls, answer = schtasks
    assert loops.unschedule('abc123') == (True, 'Removed from Task Scheduler')
    assert calls == [['schtasks', '/delete', '/tn', 'archeus-loop-abc123', '/f']]


def test_pythonw_runs_the_loop_only_on_windows_with_pythonw_present(monkeypatch, tmp_path):
    exe_dir = tmp_path / 'Python Install'
    exe_dir.mkdir()
    py = exe_dir / 'python.exe'
    pyw = exe_dir / 'pythonw.exe'
    py.write_bytes(b'')
    pyw.write_bytes(b'')
    monkeypatch.setattr(sys, 'executable', str(py))

    monkeypatch.setattr(loops.proc, 'WINDOWS', True)
    assert loops._runner_argv('abc123', '')[0] == str(pyw)

    monkeypatch.setattr(loops.proc, 'WINDOWS', False)
    assert loops._runner_argv('abc123', '')[0] == str(py), 'pythonw used off Windows'

    monkeypatch.setattr(loops.proc, 'WINDOWS', True)
    pyw.unlink()
    assert loops._runner_argv('abc123', '')[0] == str(py), 'a missing pythonw was named'


def test_no_cfgdir_argument_when_the_cfgdir_is_empty_or_none(monkeypatch):
    monkeypatch.setattr(loops.proc, 'WINDOWS', True)
    base = [sys.executable, '-m', 'claude_sessions', '--loop-run', 'abc123']
    assert loops._runner_argv('abc123', '') == base
    assert loops._runner_argv('abc123', None) == base


def test_only_arguments_with_a_space_are_quoted_on_windows():
    assert loops._quote_win(['py', '-m', 'claude_sessions', 'abc123']) == \
        'py -m claude_sessions abc123'
    assert loops._quote_win(['C:/Program Files/py.exe', '--loop-run']) == \
        '"C:/Program Files/py.exe" --loop-run'


def test_an_unparseable_interval_schedules_hourly(schtasks):
    calls, _ = schtasks
    loops.schedule('abc123', 'soon', '')
    loops.schedule('abc123', None, '')
    assert [_sched_args(c) for c in calls] == [
        ['/sc', 'hourly', '/mo', '1'], ['/sc', 'hourly', '/mo', '1']]


def test_zero_and_sub_minute_intervals_floor_to_one_minute_and_the_cap_holds(schtasks):
    calls, _ = schtasks
    loops.schedule('abc123', '0m', '')
    loops.schedule('abc123', '30s', '')
    loops.schedule('abc123', '999d', '')
    assert [_sched_args(c) for c in calls] == [
        ['/sc', 'minute', '/mo', '1'],
        ['/sc', 'minute', '/mo', '1'],
        ['/sc', 'daily', '/mo', '7'],
    ]


def test_schedule_shape_follows_the_interval_unit(schtasks):
    calls, _ = schtasks
    for interval in ('1d', '2d', '120m', '90m'):
        loops.schedule('abc123', interval, '')
    assert [_sched_args(c) for c in calls] == [
        ['/sc', 'daily', '/mo', '1'],
        ['/sc', 'daily', '/mo', '2'],
        ['/sc', 'hourly', '/mo', '2'],
        ['/sc', 'minute', '/mo', '90'],
    ]


def test_a_cfgdir_with_a_space_is_quoted_inside_the_task_command(schtasks):
    calls, _ = schtasks
    loops.schedule('abc123', '15m', 'C:/My Accounts/work')
    tr = calls[0][calls[0].index('/tr') + 1]
    assert tr.endswith('--loop-run abc123 --cfgdir "C:/My Accounts/work"'), tr
    assert '/f' in calls[0] and '/ru' not in calls[0]


# ── round 12: the ten probes no existing assertion covers ─────
#
# recorder of argv AND keyword arguments: every earlier recorder throws **kw
# away, which is exactly how a dropped timeout=30 would stay invisible.


@pytest.fixture
def scheduler_calls(monkeypatch):
    calls, answer = [], {'r': _R(0)}

    def fake(argv, **kw):
        calls.append((list(argv), dict(kw)))
        return answer['r']
    monkeypatch.setattr(loops.proc, 'WINDOWS', True)
    monkeypatch.setattr(loops.proc, 'run', fake)
    return calls, answer


def test_a_failing_delete_is_still_reported_as_removed_on_windows(scheduler_calls):
    """loops.py:379-381. Only `r is None` is checked, so a `schtasks /delete`
    that exits non-zero - the already-gone case the docstring pins on purpose -
    is still (True, 'Removed from Task Scheduler'). Closest existing assertion:
    tests/v1/unit/test_gaps27_cs_loops_a.py:541 feeds returncode 0, so adding
    `or r.returncode` to line 379, or returning the stderr instead, is invisible
    there. Catches: inverting/extending the 379 guard, or a retry after a failed
    delete. The source asks schtasks /query once after the failed delete
    (is_scheduled); with the task gone that query fails too, so the answer is still
    removed. The call list is that delete then that one query, nothing more."""
    calls, answer = scheduler_calls
    answer['r'] = _R(1, stderr='ERROR: The task name "archeus-loop-abc123"'
                              ' cannot be found.')
    assert loops.unschedule('abc123') == (True, 'Removed from Task Scheduler')
    assert [a for a, _kw in calls] == [
        ['schtasks', '/delete', '/tn', 'archeus-loop-abc123', '/f'],
        ['schtasks', '/query', '/tn', 'archeus-loop-abc123']]


def test_a_scheduled_task_option_carries_no_stored_password(scheduler_calls):
    """loops.py:365-366. tests/test_loops.py:195 asserts only `'/ru' not in
    argv`, and /rp is the option that really stores a password, so registering a
    task that runs as another account with its password on the command line (or
    an /xml blob, or the password echoed into the argv the UI shows) passes
    there. Catches: adding /ru, /rp, /np, /rl or any password to the create
    argv."""
    calls, _ = scheduler_calls
    assert loops.schedule('abc123', '15m', 'C:/My Accounts/work')[0] is True
    argv = calls[0][0]
    assert argv[:3] == ['schtasks', '/create', '/tn']
    for banned in ('/ru', '/rp', '/np', '/rl', '/xml', '/ru:SINGLE'):
        assert banned not in argv, '%s stores credentials' % banned
    joined = ' '.join(argv).lower()
    assert 'password' not in joined and '/rp' not in joined


def test_the_create_call_is_bounded_by_a_timeout(scheduler_calls):
    """loops.py:365-366 passes timeout=30. Every earlier recorder keeps argv
    only, so deleting that keyword - leaving the UI blocked on a hung schtasks -
    changes nothing they assert. Catches: dropping or zeroing the timeout, and
    any extra scheduler call (scheduling must be one call, no retries)."""
    calls, _ = scheduler_calls
    loops.schedule('abc123', '15m', '')
    assert len(calls) == 1, 'scheduling made %d scheduler calls' % len(calls)
    argv, kw = calls[0]
    assert argv[:2] == ['schtasks', '/create']
    assert kw.get('timeout') == 30, kw


def test_the_delete_call_is_bounded_by_a_timeout(scheduler_calls):
    """loops.py:377-378 passes timeout=30 to the delete. Closest:
    tests/v1/unit/test_gaps27_cs_loops_a.py:541 records args only, so an
    unbounded delete reads identical there. Catches: dropping the timeout, and
    unschedule reaching for a second scheduler call (query/verify/change)."""
    calls, _ = scheduler_calls
    loops.unschedule('abc123')
    assert len(calls) == 1, 'unschedule made %d scheduler calls' % len(calls)
    argv, kw = calls[0]
    assert argv[:2] == ['schtasks', '/delete']
    assert kw.get('timeout') == 30, kw


def test_scheduling_on_windows_never_touches_the_crontab(scheduler_calls, tmp_path):
    """loops.py:355 and 370. The platform branch decides who owns the loop; no
    earlier test states that the Windows path makes zero crontab calls, so
    dropping the 355 check would register the loop TWICE (schtasks and cron,
    double runs and double spend) and every existing assertion would still
    hold, because they only look at the recorded schtasks argv. Catches: the
    355 inversion/omission, and any stray write next to a Windows schedule."""
    calls, _ = scheduler_calls
    loops.schedule('abc123', '15m', '')
    assert calls and all(argv[0] == 'schtasks' for argv, _kw in calls), calls
    assert calls[0][0][1] == '/create'
    written = sorted(p.name for p in tmp_path.rglob('*') if p.is_file())
    assert written == ['python.exe'], written          # only the fake interpreter


def test_a_missing_interpreter_name_falls_back_to_python(monkeypatch):
    """loops.py:337 `exe = sys.executable or 'python'`. The tests above always
    point sys.executable at a real file, so `exe = sys.executable` - a task
    whose command line starts with an empty argument that fires every interval
    and does nothing - would keep them all green. Catches: dropping the `or
    'python'` fallback, and using pythonw when isfile says it is absent."""
    monkeypatch.setattr(sys, 'executable', '')
    monkeypatch.setattr(loops.os.path, 'isfile', lambda p: False)
    monkeypatch.setattr(loops.proc, 'WINDOWS', True)
    assert loops._runner_argv('abc123', 'C:/acct') == [
        'python', '-m', 'claude_sessions', '--loop-run', 'abc123', '--cfgdir', 'C:/acct']


def test_the_seconds_floor_is_a_whole_minute_at_the_boundary():
    """loops.py:329 `max(1, n // 60)`. The closest assertions
    (tests/v1/unit/test_gaps27_cs_loops_a.py:227) feed '90s' and '3600s', which
    neither straddle the 60 s boundary nor pin the type, so `n / 60` with
    rounding, or an off-by-one in the divisor, survives them. Catches: a
    non-floor seconds conversion, and losing the int at 329-330."""
    for text, want in (('119s', 1), ('120s', 2), ('179s', 2), ('180s', 3), ('0s', 1)):
        got = loops._interval_minutes(text)
        assert got == want, text
        assert isinstance(got, int), text


def test_the_reported_interval_is_the_clamped_one(scheduler_calls):
    """loops.py:330 clamps and loops.py:369 reports. The existing cap tests read
    only /sc and /mo (tests/test_gaps9_loops_a.py
    test_zero_and_sub_minute_intervals_floor_to_one_minute_and_the_cap_holds),
    and the only message assertion lives on the cron path
    (tests/test_gaps9_loops_b.py:164), so a Windows '999d' that scheduled 7 days
    while telling the user 'Scheduled every 1438560 min' - the text a person
    uses to judge what they agreed to - stayed untested. Catches: reporting
    `mins` from before the clamp at 369."""
    calls, _ = scheduler_calls
    assert loops.schedule('abc123', '999d', '') == (True, 'Scheduled every 10080 min')
    assert calls[0][0][calls[0][0].index('/sc'):] == ['/sc', 'daily', '/mo', '7']


def test_the_create_argv_is_exact_and_in_the_documented_order(scheduler_calls):
    """loops.py:365-366. test_loops.py:192 checks membership with `in argv`, so
    /tn losing its adjacency to task_name(loop_id), /f ending up after /sc, or
    the schedule flags landing before /tr are all invisible there - but argv IS
    the contract schtasks consumes. Catches: reordering the create argv, and
    building /tn from anything other than task_name(loop_id)."""
    calls, _ = scheduler_calls
    loops.schedule('abc123', '90m', '')
    assert calls[0][0] == ['schtasks', '/create', '/tn', loops.task_name('abc123'),
                           '/tr', calls[0][0][5], '/f',
                           '/sc', 'minute', '/mo', '90']


def test_a_blank_interval_is_scheduled_hourly_through_the_argv(scheduler_calls):
    """loops.py:326-327 with 361-362. tests/test_loops.py:177 checks
    `_interval_minutes('') == 60` at the minutes level only, and the probe above
    feeds 'soon' and None, never '' or a blank, so a source that let a blank
    through to 0 minutes - a task firing every minute, the exact runaway-spend
    shape the module docstring warns about - would pass everywhere else. Catches:
    the 326 `if not m` guard failing to catch a blank, and the 361 hourly branch
    taking the wrong /mo."""
    calls, _ = scheduler_calls
    for blank in ('', '   ', '\t'):
        assert loops.schedule('abc123', blank, '') == (True, 'Scheduled every 60 min')
    assert [a[a.index('/sc'):] for a, _kw in calls] == [
        ['/sc', 'hourly', '/mo', '1']] * 3
