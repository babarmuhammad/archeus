"""T-1284: claude_sessions/rotate.py:188-273 (rotation candidates, sticky election,
offer policy gates, cool-down stamp and launch replay); candidate gaps, not coverage.

Line numbers are the card's, cited against tip 6bbd3b44. `git` is not installed in
this container so the tip could not be confirmed; in THIS checkout the same code sits
17 lines later — candidates 205-215, elect 218-234, recently_offered 237-247, offer
250-297 — so both numbers are given per probe (card line / this checkout line).

Ranked final probes (denial/fail-closed first, then boundaries, then error paths):
1  :245/262  test_disabled_policy_touches_nothing
2  :213/230  test_sticky_only_while_enabled_and_unspent
3  :215/232  test_no_eligible_alternative_returns_resolved_current
   :215/233  test_elect_re_resolves_the_alternative_before_returning_it
4  :198/214  test_candidates_drops_spent_keeps_headroom_order_and_exclude
   :198/214  test_candidates_keeps_headroom_order_when_it_is_not_ascending
5  :253/272  test_repeated_sid_in_cooldown_never_stamps_notifies_or_launches
   :253/275  test_mark_refused_is_fail_closed_no_notify_and_no_launch
6  :256/271  test_stamp_precedes_auto_launch_so_failed_launch_not_duplicated
7  :258/279  test_ask_mode_notifies_and_logs_never_launches
   :258/285  test_ask_mode_notifies_before_logging_and_records_no_rotation
8  :268/289  test_failed_auto_launch_keeps_failure_result
   :291/294  test_failed_launch_title_does_not_claim_success
   :289/291  test_successful_auto_launch_reports_success
9  :253/271  test_simultaneous_same_sid_offers_launch_once
10 :269/290  test_retry_after_notify_failure_does_not_relaunch
   :269/285  test_retry_after_notify_failure_in_ask_mode_does_not_notify_twice
   :269/290  test_note_failure_after_launch_does_not_relaunch_on_retry

No xfail and no skip is used, deliberately. Probes 9 and 10 ask for a strict xfail only
"if non-atomic" / "when stamp/ordering insufficient", and neither condition holds in
this source: the cooldown check and the stamp run inside the module `_offer_lock`
(rotate.py:271-277) and the stamp is taken BEFORE any notify, note or launch, so the
replay assertions pass as written. An xfail over an assertion that holds is a weaker
signal, and a strict one would report XPASS, so the assertions are kept bare.

Seams: quota.headroom / offered_recently / mark_offered, rotate.enabled / hands_off /
is_enabled / spent / next_account / name_of / _notify / _log / note / continue_session,
and config.resolve_config_dir (identity over synthetic paths). candidates() and
elect() run for real over the faked headroom. No sockets, subprocesses or home reads.
The only threads are the two in probe 9; both are joined in `finally` with a bounded
timeout and released by an Event. Windows-native behaviour is not probed here, so no
skipif is needed and none is used.
"""

import threading
from types import SimpleNamespace

import pytest

from claude_sessions import config as _c
from claude_sessions import quota
from claude_sessions import rotate


@pytest.fixture(autouse=True)
def _isolate(monkeypatch, tmp_path):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'archeus.json'))
    monkeypatch.setattr(_c, 'resolve_config_dir',
                        lambda cfgdir=None: cfgdir or '/synthetic/default')


def _rig(monkeypatch):
    r = SimpleNamespace(
        calls=[], launches=[], notes_sent=[], stamps=set(), spent_set=set(),
        is_enabled_map={}, headroom_list=[], next_to='/s/b', policy_on=True,
        hands=False, continue_result=(True, ''), notify_error=None,
        mark_ok=True, note_error=None,
    )

    def record(*entry):
        r.calls.append(entry)

    def notify(title, message):
        record('notify')
        r.notes_sent.append((title, message))
        if r.notify_error is not None:
            raise r.notify_error

    def continue_session(path, transcript, to=None, encoded=None):
        record('continue')
        r.launches.append(to)
        return r.continue_result

    def mark_offered(sid):
        record('mark', sid)
        if r.mark_ok:
            r.stamps.add(sid)
        return r.mark_ok

    def offered_recently(sid):
        record('recent', sid)
        return sid in r.stamps

    def note(frm, to, why=''):
        record('note', frm, to)
        if r.note_error is not None:
            raise r.note_error

    def headroom(exclude=None):
        record('headroom', exclude)
        return list(r.headroom_list)

    monkeypatch.setattr(rotate, 'enabled', lambda: r.policy_on)
    monkeypatch.setattr(rotate, 'hands_off', lambda: r.hands)
    monkeypatch.setattr(rotate, 'is_enabled', lambda cfgdir=None: r.is_enabled_map.get(cfgdir, True))
    monkeypatch.setattr(rotate, 'spent', lambda cfgdir=None: cfgdir in r.spent_set)
    monkeypatch.setattr(rotate, 'next_account', lambda exclude=None: (record('next'), r.next_to)[1])
    monkeypatch.setattr(rotate, 'name_of',
                        lambda cfgdir=None: {'/s/b': 'acct-b', '/s/c': 'acct-c'}.get(cfgdir, 'acct-a'))
    monkeypatch.setattr(rotate, '_notify', notify)
    monkeypatch.setattr(rotate, '_log', lambda msg, why='': record('log'))
    monkeypatch.setattr(rotate, 'note', note)
    monkeypatch.setattr(rotate, 'continue_session', continue_session)
    monkeypatch.setattr(quota, 'headroom', headroom)
    monkeypatch.setattr(quota, 'offered_recently', offered_recently)
    monkeypatch.setattr(quota, 'mark_offered', mark_offered)
    return r


def test_disabled_policy_touches_nothing(monkeypatch):
    r = _rig(monkeypatch)
    r.policy_on = False
    r.headroom_list = [('acct-b', '/s/b', 0.0)]

    assert rotate.offer('/s/t', '', 'S1') == (False, '')
    assert rotate.elect('/s/a') == '/s/a'

    assert r.calls == []
    assert r.launches == []


@pytest.mark.parametrize('is_enabled, spent, expected', [
    (True, False, '/s/a'),
    (False, False, '/s/b'),
    (True, True, '/s/b'),
])
def test_sticky_only_while_enabled_and_unspent(monkeypatch, is_enabled, spent, expected):
    r = _rig(monkeypatch)
    r.is_enabled_map = {'/s/a': is_enabled}
    r.spent_set = {'/s/a'} if spent else set()
    r.headroom_list = [('acct-b', '/s/b', 0.0)]

    assert rotate.elect('/s/a') == expected

    searched = [c for c in r.calls if c[0] == 'headroom']
    if expected == '/s/a':
        assert searched == []
    else:
        assert searched == [('headroom', '/s/a')]


@pytest.mark.parametrize('current, is_enabled, spent', [
    ('/s/a', False, False),      # the user took this account out of the rotation
    ('/s/a', True, True),        # the other way into the same hole: it is spent
    (None, True, False),         # nothing configured: the resolved default, never None
])
def test_no_eligible_alternative_returns_resolved_current(monkeypatch, current,
                                                           is_enabled, spent):
    """Catches rotate.py:215/232-234 — `return cur` after the candidate loop, and
    the `never None` promise in the function's own docstring: a caller that feeds
    the answer straight into a launch would spawn under no account at all.
    Electing is also a pure read: no stamp, no notification, no window."""
    r = _rig(monkeypatch)
    r.is_enabled_map = {'/s/a': is_enabled}
    if spent:
        r.spent_set = {'/s/a'}
    r.headroom_list = []

    got = rotate.elect(current)

    assert got is not None
    assert got == (current or '/synthetic/default')
    assert [c[0] for c in r.calls
            if c[0] in ('notify', 'log', 'mark', 'continue', 'note')] == []
    assert r.launches == []


def test_elect_re_resolves_the_alternative_before_returning_it(monkeypatch):
    """Catches rotate.py:215/233 — `return _c.resolve_config_dir(d)`. Drop that
    call and the caller gets whatever spelling `quota.headroom` happened to store
    (a relative or unexpanded dir), which is a config dir Claude Code will not
    read; nothing else in this file would notice."""
    r = _rig(monkeypatch)
    r.spent_set = {'/s/a'}
    r.headroom_list = [('acct-b', 'relative/b', 4.0)]
    monkeypatch.setattr(_c, 'resolve_config_dir',
                        lambda cfgdir=None: '/abs/b' if cfgdir == 'relative/b'
                        else (cfgdir or '/synthetic/default'))

    assert rotate.elect('/s/a') == '/abs/b'
    assert ('headroom', '/s/a') in r.calls


def test_candidates_drops_spent_keeps_headroom_order_and_exclude(monkeypatch):
    r = _rig(monkeypatch)
    r.headroom_list = [('acct-a', '/s/a', 10.0), ('acct-b', '/s/b', 20.0),
                       ('acct-c', '/s/c', 30.0)]
    r.spent_set = {'/s/b'}

    got = rotate.candidates(exclude='/s/x')

    assert got == [('acct-a', '/s/a', 10.0), ('acct-c', '/s/c', 30.0)]
    assert ('headroom', '/s/x') in r.calls


def test_candidates_keeps_headroom_order_when_it_is_not_ascending(monkeypatch):
    """Catches rotate.py:198/214 — the comprehension is a FILTER, not a sort.
    `quota.headroom` owns the emptiest-first ranking, so this seam deliberately
    hands back a list that is NOT ascending (which the real headroom never does):
    a `sorted(...)`, a re-key on the pct this layer recomputes, or a reversed()
    here then changes which account gets the work, and only this shape shows it."""
    r = _rig(monkeypatch)
    r.headroom_list = [('acct-c', '/s/c', 30.0), ('acct-b', '/s/b', 20.0),
                       ('acct-a', '/s/a', 5.0)]
    r.spent_set = {'/s/c'}

    assert rotate.candidates(exclude=None) == [('acct-b', '/s/b', 20.0),
                                               ('acct-a', '/s/a', 5.0)]


def test_repeated_sid_in_cooldown_never_stamps_notifies_or_launches(monkeypatch):
    r = _rig(monkeypatch)
    r.stamps = {'S5'}

    assert rotate.offer('/s/t', '', 'S5') == (False, 'already offered')

    r.next_to = ''
    assert rotate.offer('/s/t', '', 'S6') == (False, 'no other account has headroom')

    names = [c[0] for c in r.calls]
    assert 'mark' not in names and 'notify' not in names and 'continue' not in names
    assert r.launches == []


def test_mark_refused_is_fail_closed_no_notify_and_no_launch(monkeypatch):
    """Catches rotate.py:253/275-277 — `if not quota.mark_offered(sid)`. Invert
    or drop that guard and an offer that could NOT be stamped still notifies and,
    in `auto`, still opens a successor: the one path where the cool-down cannot
    protect the user, because nothing was written to cool down on."""
    r = _rig(monkeypatch)
    r.hands = True
    r.mark_ok = False

    assert rotate.offer('/s/t', '/s/t.jsonl', 'S14') == (False, 'could not stamp the offer')

    assert r.launches == []
    names = [c[0] for c in r.calls]
    assert names.count('mark') == 1
    assert 'notify' not in names and 'continue' not in names and 'note' not in names
    assert 'log' in names


def test_stamp_precedes_auto_launch_so_failed_launch_not_duplicated(monkeypatch):
    r = _rig(monkeypatch)
    r.hands = True
    r.continue_result = (False, 'boom')

    assert rotate.offer('/s/t', '', 'S7') == (False, 'boom')
    assert rotate.offer('/s/t', '', 'S7') == (False, 'already offered')

    assert r.launches == ['/s/b']
    order = [c[0] for c in r.calls if c[0] in ('mark', 'continue')]
    assert order == ['mark', 'continue']


def test_ask_mode_notifies_and_logs_never_launches(monkeypatch):
    r = _rig(monkeypatch)
    r.hands = False

    assert rotate.offer('/s/t', '', 'S8') == (False, 'offered acct-b')

    assert r.launches == []
    names = [c[0] for c in r.calls]
    assert 'notify' in names and 'log' in names
    assert 'continue' not in names


def test_ask_mode_notifies_before_logging_and_records_no_rotation(monkeypatch):
    """Catches rotate.py:258/279-288 — the whole `if not hands_off():` block.
    `ask` reaches the user exactly once, logs exactly once, and must NOT reach
    `note()`: nothing rotated, and an event log full of switches that never
    happened is the failure `note()`'s own docstring says has happened here.
    The names also have to be the account being left in the title and the
    account being moved TO in the body."""
    r = _rig(monkeypatch)
    r.hands = False

    assert rotate.offer('/s/t', '/s/t.jsonl', 'S15') == (False, 'offered acct-b')

    assert r.launches == []
    order = [c[0] for c in r.calls if c[0] in ('notify', 'log', 'note', 'continue')]
    assert order == ['notify', 'log']
    assert len(r.notes_sent) == 1
    (title, body), = r.notes_sent
    assert title.startswith('acct-a') and 'acct-b' not in title
    assert 'acct-b' in body


def test_failed_auto_launch_keeps_failure_result(monkeypatch):
    r = _rig(monkeypatch)
    r.hands = True
    r.continue_result = (False, 'could not start')

    assert rotate.offer('/s/t', '', 'S9') == (False, 'could not start')
    assert ('note', None, '/s/b') in r.calls


def test_successful_auto_launch_reports_success(monkeypatch):
    r = _rig(monkeypatch)
    r.hands = True
    r.continue_result = (True, '')

    assert rotate.offer('/s/t', '', 'S10') == (True, 'continued on acct-b')
    assert r.launches == ['/s/b']


def test_failed_launch_title_does_not_claim_success(monkeypatch):
    r = _rig(monkeypatch)
    r.hands = True
    r.continue_result = (False, 'boom')

    rotate.offer('/s/t', '', 'S11')

    assert not any(title.startswith('Continued on') for title, _ in r.notes_sent)


def test_simultaneous_same_sid_offers_launch_once(monkeypatch):
    """Catches rotate.py:253/271-277 — the check and the stamp inside
    `with _offer_lock:`. Take that lock away (the ponytail comment admits it is
    one-process only) and both same-sid offers pass the check, stamp, and open
    TWO successors. The interleaving is forced by explicit Events, not hoped for:
    the first offer is held inside the lock at its check until the second has
    arrived, and both threads are joined in `finally` with a bounded timeout."""
    r = _rig(monkeypatch)
    r.hands = True
    entered = threading.Event()                          # first is at the check
    at_gate = threading.Event()                          # second wants the lock
    release = threading.Event()                          # lets the first stamp
    checks, errors = [], []

    def offered_recently(sid):
        seen = sid in r.stamps
        checks.append(sid)
        if len(checks) == 1:
            entered.set()
            assert release.wait(timeout=2), 'the gate never opened'
        return seen

    monkeypatch.setattr(quota, 'offered_recently', offered_recently)
    inner_next = rotate.next_account

    def next_account(exclude=None):
        if threading.current_thread() is second:
            at_gate.set()
        return inner_next(exclude=exclude)

    monkeypatch.setattr(rotate, 'next_account', next_account)

    def go():
        try:
            rotate.offer('/s/t', '', 'S12')
        except BaseException as exc:                     # a thread may not fail quietly
            errors.append(repr(exc))

    first = threading.Thread(target=go, name='offer-1', daemon=True)
    second = threading.Thread(target=go, name='offer-2', daemon=True)

    first.start()
    try:
        assert entered.wait(timeout=2), 'the first offer never reached the check'
        second.start()
        assert at_gate.wait(timeout=2), 'the second offer never reached the lock'
    finally:
        release.set()
        first.join(timeout=2)
        second.join(timeout=2)

    assert errors == []
    assert not first.is_alive() and not second.is_alive()
    assert checks == ['S12', 'S12']
    assert r.launches == ['/s/b'], 'two same-sid offers opened two successors'


def test_retry_after_notify_failure_does_not_relaunch(monkeypatch):
    r = _rig(monkeypatch)
    r.hands = True
    r.notify_error = RuntimeError('notify down')

    with pytest.raises(RuntimeError):
        rotate.offer('/s/t', '', 'S13')

    r.notify_error = None
    assert rotate.offer('/s/t', '', 'S13') == (False, 'already offered')
    assert r.launches == ['/s/b']


def test_retry_after_notify_failure_in_ask_mode_does_not_notify_twice(monkeypatch):
    """Catches rotate.py:253/269 ordering — the stamp at 271-277 must precede the
    ask-mode `_notify` at 285. Move the stamp after the notification and a notify
    that raises costs the user the offer AND the retry, because the second call
    would re-notify and, in `auto`, re-launch."""
    r = _rig(monkeypatch)
    r.hands = False
    r.notify_error = RuntimeError('notify down')

    with pytest.raises(RuntimeError):
        rotate.offer('/s/t', '', 'S17')

    r.notify_error = None
    assert rotate.offer('/s/t', '', 'S17') == (False, 'already offered')
    assert len(r.notes_sent) == 1
    assert r.launches == []


def test_note_failure_after_launch_does_not_relaunch_on_retry(monkeypatch):
    """Catches rotate.py:269/290 — `note()` sits between the launch and the
    return. If the event log raises, the successor is already open: the stamp
    taken at 275 is the only thing that keeps the retrying caller (a statusline
    re-rendering every turn) from opening a second window under the same sid."""
    r = _rig(monkeypatch)
    r.hands = True
    r.note_error = RuntimeError('event log down')

    with pytest.raises(RuntimeError):
        rotate.offer('/s/t', '/s/t.jsonl', 'S18')

    assert r.launches == ['/s/b']
    r.note_error = None
    assert rotate.offer('/s/t', '/s/t.jsonl', 'S18') == (False, 'already offered')
    assert r.launches == ['/s/b']
    order = [c[0] for c in r.calls if c[0] in ('mark', 'continue', 'note')]
    assert order == ['mark', 'continue', 'note']
