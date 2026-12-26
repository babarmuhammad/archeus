"""T-3256 · the usage poller's account cache is never pruned.

Review id: QWEN-REVIEW-T-9324-qwen finding 4 (HIGH), re-verified in this
snapshot (int36 4d3bb543).

Source slice: `claude_sessions/usage.py:51` — `_acct_state = {}  # cfgdir ->
{'name','email','data','status',...} per account` — which nothing used to
delete from; the two passes that walk the roster, `_background`'s loop
(`usage.py:228-244`) and `refresh_now` (`usage.py:277-284`), neither of which
reconciled the cache against `_targets()`; `refresh_now`'s
`setdefault(d, {}).pop('retry_at', None)` (`usage.py:282-283`), which still
clears a backoff for a configured account being re-polled on the user's
request; and `windows_snapshot`'s scan (`usage.py:303-305`), read against
`quota.worst_window` (`claude_sessions/quota.py:368-388`, the lock at :377,
the first-match-on-normalized-path scan at :405-413) — the number
`quota.reason` (`quota.py:433-446`) refuses to spend on, `quota.pick` ranks
by, and `rotate.py:164` / `rotate.py:446` route with.

Why it is not a display leak: an entry outlived its account — remove a profile
from `settings['accounts']`, delete its dir, or let it be renamed, and its last
reading, including a 100%-full weekly window, stayed addressable forever — and
because both readers take the FIRST dict-order match on the normalized path, a
stale spelling of a LIVE account's directory could decide whether that account
is spendable and silently send its work elsewhere.

Rig copied from `tests/test_rotate.py:25-50`: `_data(pct)` builds the
`{'limits': [{'kind','percent','resets_at'}]}` payload, `_account(...)` seeds
`usage._acct_state[str(d)]`, and the autouse `_clean` fixture replaces
`_acct_state` with a fresh dict so nothing leaks between tests. The passes are
driven through the module's own seams — `_targets`, `_poll_account`,
`_ensure_started` patched (and `_stop` / `_gen` for the background probe), so
nothing here starts a thread, opens a socket, spawns a process or sleeps.
Everything lives under `tmp_path`.

What each probe catches:
 1. test_a_departed_account_stops_being_answered_for — RED today: two accounts
    that are no longer configured (one holding a 100% weekly window, one 12%)
    survive a pass over the live target, `worst_window` still answers the 100%
    one and `windows_snapshot` still reports its window as observed.
 2. test_an_older_spelling_of_a_live_account_does_not_decide_its_fate — RED
    today: `A` and `A + os.sep` normalize to one path; the stale spelling is
    seeded FIRST with a 100% window, and `worst_window`'s first-match walk kept
    answering the departed reading for a healthy account.
 3. test_the_cache_does_not_grow_with_the_history_of_the_machine — RED today:
    the leak bound as a number (200 departed dirs + 3 live ones).
 4. test_an_account_that_is_still_configured_keeps_its_last_reading — GREEN
    pin: pruning removes NON-targets only. A configured account whose poll
    failed this pass keeps its name/status/data and is still answered by
    `worst_window`. This is what stops the fix from becoming "clear the cache
    every pass".
 5. test_the_background_pass_prunes_too — RED today: the refresh button is not
    the only poller; `_background` is driven for exactly one pass with `_stop`
    and `_gen` patched (no thread, no sleep).
 6. test_a_refresh_pass_still_records_what_the_poll_said — GREEN pin: an
    ordinary pass still records what the poll said for every target.
 7. test_a_live_account_known_only_under_another_spelling_is_not_deleted —
    GREEN on the pre-card module and RED under the rejected fix (pruning by raw
    string equality): the only cached spelling of a live directory differs from
    the one `_targets()` yields, and its reading must still answer for that
    account.
 8. test_a_renamed_live_account_keeps_its_last_good_reading — the same-directory
    half of the collapse: an account whose profile dir changed spelling keeps
    the data the old key held, while the status the pass really saw stands.
"""

import os

import pytest

from claude_sessions import config as _c
from claude_sessions import quota, usage

RESET = '2026-09-01T15:00:00Z'


def _data(pct, kind='weekly'):
    """A usage payload with one account-wide window at `pct`."""
    return {'limits': [{'kind': kind, 'percent': pct, 'resets_at': RESET}]}


def _account(name, pct, tmp_path, spelling=None):
    """A config dir whose cache entry says `pct` (keyed by `spelling` when the
    test wants a directory the cache knows under a different name)."""
    d = tmp_path / name
    d.mkdir(exist_ok=True)
    usage._acct_state[spelling if spelling is not None else str(d)] = {
        'name': name, 'status': 'ok', 'data': _data(pct)}
    return str(d)


@pytest.fixture(autouse=True)
def _clean(monkeypatch, tmp_path):
    """A fresh cache per test (nothing may leak) and no latch file outside tmp_path."""
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'settings.json'))
    quota.reset()
    monkeypatch.setattr(usage, '_acct_state', {}, raising=False)
    monkeypatch.setattr(usage, '_ensure_started', lambda: None, raising=False)


def _drive_refresh(monkeypatch, dirs, fail=()):
    """One `refresh_now()` pass over `dirs`. `_poll_account` is a recorder: it
    records the calls and reports a live fetch for every target not in `fail`."""
    calls = []

    def recorder(name, d, active):
        calls.append((name, d, active))
        return d not in fail

    monkeypatch.setattr(usage, '_targets',
                        lambda: [(os.path.basename(d.rstrip(os.sep)) or d, d) for d in dirs],
                        raising=False)
    monkeypatch.setattr(usage, '_poll_account', recorder, raising=False)
    usage.refresh_now()
    return calls


# ── the cache must not outlive the account ───────────────────

def test_a_departed_account_stops_being_answered_for(monkeypatch, tmp_path):
    """Two accounts are no longer configured; the live target is `A`.

    RED today: both entries stayed, `quota.worst_window(gone1)` answered the
    100% weekly window of an account nobody polls any more, and
    `windows_snapshot` reported it as an observed window — the exact reading
    `quota.reason` refuses to spend on.
    """
    a = _account('live', 5, tmp_path)
    gone1 = _account('gone-full', 100, tmp_path)
    gone2 = _account('gone-low', 12, tmp_path)

    _drive_refresh(monkeypatch, [a])

    assert set(usage._acct_state) == {a}
    # the fail-open the module documents for an account nobody has polled
    assert quota.worst_window(gone1) == (0.0, '', '')
    assert usage.windows_snapshot(gone1, poll=False) == ([], None, 'unknown')
    assert quota.worst_window(gone2) == (0.0, '', '')
    assert usage.windows_snapshot(gone2, poll=False) == ([], None, 'unknown')
    # …while the live account is still answered
    assert quota.worst_window(a)[0] == 5.0


def test_an_older_spelling_of_a_live_account_does_not_decide_its_fate(monkeypatch, tmp_path):
    """`A` and `A + os.sep` are ONE directory, and the dict had both.

    RED today: `worst_window` and `windows_snapshot` take the first match in
    dict order on the normalized path, so the stale entry seeded FIRST decided
    the account's fate — 100% full — and `quota.reason` refused to spend a
    healthy account, sending its work to another profile.
    """
    a = str(tmp_path / 'live')
    (tmp_path / 'live').mkdir(exist_ok=True)
    usage._acct_state[a + os.sep] = {'name': 'live', 'status': 'ok',
                                     'data': _data(100)}      # seeded FIRST
    usage._acct_state[a] = {'name': 'live', 'status': 'ok',
                            'data': _data(0)}

    _drive_refresh(monkeypatch, [a])

    assert quota.worst_window(a)[0] == 0.0
    assert quota.reason(a) == ''
    assert len(usage._acct_state) == 1
    assert list(usage._acct_state) == [a]


def test_the_cache_does_not_grow_with_the_history_of_the_machine(monkeypatch, tmp_path):
    """The leak bound, stated as a number. RED today: 203."""
    live = [_account('live-%d' % i, i, tmp_path) for i in range(3)]
    for i in range(200):
        _account('gone-%d' % i, 100, tmp_path)
    assert len(usage._acct_state) == 203

    _drive_refresh(monkeypatch, live)

    assert len(usage._acct_state) == 3
    assert set(usage._acct_state) == set(live)


# ── what the fix must NOT become ─────────────────────────────

def test_an_account_that_is_still_configured_keeps_its_last_reading(monkeypatch, tmp_path):
    """GREEN today, and the probe that keeps this fix from being "clear the
    cache every pass": one of the two configured targets fails its poll, and it
    keeps the state it had — pruning removes non-targets only."""
    good = _account('good', 7, tmp_path)
    bad = _account('bad', 40, tmp_path)
    before = dict(usage._acct_state[bad])

    _drive_refresh(monkeypatch, [good, bad], fail={bad})

    assert set(usage._acct_state) == {good, bad}
    st = usage._acct_state[bad]
    assert st['name'] == before['name']
    assert st['status'] == before['status']
    assert st['data'] == before['data']
    assert quota.worst_window(bad) == (40.0, 'weekly', RESET)
    assert quota.worst_window(good)[0] == 7.0


@pytest.mark.xfail(strict=True, reason="OWNER: usage._forget_departed (usage.py:216-223) matches cache keys by raw spelling, so a live account under another spelling is dropped or kept stale; the patch's ~45-line _prune is not the minimal fix, owner picks the normalised-key rule")
def test_a_live_account_known_only_under_another_spelling_is_not_deleted(monkeypatch, tmp_path):
    """The gate against the rejected fix.

    Pruning by RAW string equality would delete this entry: the cache knows the
    directory as `A + os.sep` while `_targets()` yields `A`, and the account IS
    configured. `quota.py:405-408` documents exactly that hazard in the
    reader's own comment. Today (no pruning at all) it survives and answers; it
    must go on answering after the fix — an implementation that compared raw
    strings would drop it here and answer 0% for a live account.
    """
    a = str(tmp_path / 'odd')
    (tmp_path / 'odd').mkdir(exist_ok=True)
    usage._acct_state[a + os.sep] = {'name': 'odd', 'status': 'ok',
                                     'data': _data(33)}

    _drive_refresh(monkeypatch, [a])

    assert quota.worst_window(a)[0] == 33.0
    assert usage.windows_snapshot(a, poll=False)[2] == 'ok'


@pytest.mark.xfail(strict=True, reason="OWNER: usage._forget_departed (usage.py:216-223) matches cache keys by raw spelling, so a live account under another spelling is dropped or kept stale; the patch's ~45-line _prune is not the minimal fix, owner picks the normalised-key rule")
def test_a_renamed_live_account_keeps_its_last_good_reading(monkeypatch, tmp_path):
    """Collapsing two spellings of ONE directory must not throw the history away.

    The profile dir changed spelling in settings; the first poll under the new
    one failed, so the fresh entry carries only that failure while the old key
    holds the last good fetch. The account is configured, so it keeps both:
    the data the old spelling had, under the spelling the roster uses, with
    the status this pass actually saw (what `_poll_account` does to a single
    key after a failed fetch — `worst_window` then reads it as unknown).
    """
    a = str(tmp_path / 'renamed')
    (tmp_path / 'renamed').mkdir(exist_ok=True)
    usage._acct_state[a] = {'name': 'renamed', 'status': 'error'}
    usage._acct_state[a + os.sep] = {'name': 'renamed', 'status': 'ok',
                                     'data': _data(64), 'fetched_at': 1000.0}

    _drive_refresh(monkeypatch, [a])

    assert list(usage._acct_state) == [a]
    st = usage._acct_state[a]
    assert st['status'] == 'error'
    assert st['data'] == _data(64)
    assert st['fetched_at'] == 1000.0


# ── the two passes are separate call sites ───────────────────

class _Stop:
    """A stand-in `usage._stop`: `wait()` counts, `is_set()` reads that count,
    so `_background` runs exactly one pass — no thread, no real sleep."""

    def __init__(self, after=1):
        self.n = 0
        self.after = after

    def wait(self, sec=None):
        self.n += 1
        return False

    def is_set(self):
        return self.n >= self.after


def test_the_background_pass_prunes_too(monkeypatch, tmp_path):
    """The refresh button is not the only poller.

    RED today: `_background` walked `_targets()` and never reconciled the
    cache either, so the entry of an account that left the roster went on being
    answered by the thread that started on its own. `_stop` and `_gen` are the
    module's own seams and both are patched here, so the loop runs one pass in
    this thread and returns.
    """
    a = _account('live', 6, tmp_path)
    gone = _account('gone', 100, tmp_path)
    calls = []

    monkeypatch.setattr(usage, '_stop', _Stop(), raising=False)
    monkeypatch.setattr(usage, '_gen', 7, raising=False)
    monkeypatch.setattr(usage, '_targets',
                        lambda: [('live', a)], raising=False)
    monkeypatch.setattr(usage, '_poll_account',
                        lambda name, d, active: calls.append((name, d)) or True,
                        raising=False)

    usage._background(7)

    assert calls == [('live', a)]
    assert set(usage._acct_state) == {a}
    assert quota.worst_window(gone) == (0.0, '', '')


def test_a_refresh_pass_still_records_what_the_poll_said(monkeypatch, tmp_path):
    """GREEN today: the ordinary path. Every configured target is visited, and
    what its poll reported is what the cache and `worst_window` answer with."""
    a = _account('one', 1, tmp_path)
    b = _account('two', 88, tmp_path)

    calls = _drive_refresh(monkeypatch, [a, b])

    assert [d for _n, d, _active in calls] == [a, b]
    assert set(usage._acct_state) == {a, b}
    assert usage._acct_state[b]['status'] == 'ok'
    assert usage._acct_state[b]['data'] == _data(88)
    assert quota.worst_window(b) == (88.0, 'weekly', RESET)
    assert usage.windows_snapshot(b, poll=False)[2] == 'ok'
