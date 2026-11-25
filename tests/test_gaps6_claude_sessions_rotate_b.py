"""T-1285: claude_sessions/rotate.py lines 301-333 and 364-457 at 6bbd3b44.

Selected candidates, not measured coverage. Probes ranked denial/fail-closed
first, then boundaries, then error paths:

1. 318 missing transcript refuses before the GUI launches
   -> test_missing_transcript_refuses_before_the_gui_launches
2. 322 successor forks the absolute transcript into the explicit target
   -> test_successor_forks_the_absolute_transcript_into_the_explicit_target
3. 320 launch opts copied, target injected, shared defaults untouched
   -> test_launch_opts_are_copied_and_the_target_never_leaks_into_the_defaults
4. 379 next_account excludes the current account even on a cold cache
   -> test_next_account_excludes_the_current_on_a_cold_cache
5. 396 same normalised account logs nothing
   -> test_same_account_under_another_spelling_logs_nothing
6. 399 cross-account note carries names and a bounded reason
   -> test_cross_account_note_names_accounts_and_bounds_the_reason
7. 419 token-reader exception marks one row signed out and keeps the rest
   -> test_token_reader_failure_marks_only_that_row_signed_out
8. 427 live row picked by normalised path, numbers from its own account
   -> test_live_row_is_found_by_path_and_carries_its_own_numbers
9. 441 elect equal to live means rotating is False, hook and headless independent
   -> test_rotating_is_false_when_the_live_account_is_kept
10. 454 recent history filters src=rotate before taking the newest eight
    -> test_recent_filters_rotate_before_slicing
11. 455 recent history returns empty when the event reader raises
    -> test_recent_returns_empty_when_the_reader_raises

Closest existing tests. Partly covered, and this file adds the missing
composition only:
1-3 tests/test_rotate_live.py:490 (fork and cfgdir) and :504 (missing transcript
    by one path only); this file adds the None and empty transcript and the
    no-elect assertion (1), and the shared-opts non-mutation (3).
4 tests/test_rotate_live.py:304 and :324 (exclusion, empty answer, warm 0%);
    this file adds the cold cache (no usage entry) and the elect contrast.
5 tests/test_rotate.py:248 (same account, no event); this file adds the
    spelling variant.
6 tests/test_rotate.py:243 (two names logged); this file adds the detail bound.
7 tests/test_rotate.py:289-304 check signed_in on the API, not a raising reader.
8 tests/test_rotate_live.py:515 and tests/test_rotate.py:302 check live and
    enabled; neither checks the blocked reason or the per-row numbers.
9 tests/test_rotate.py:289 checks the cold-cache shape only.
10 and 11 have no direct test.

Every path that would touch a process, a socket or a credential is faked:
gui.launch_session, subprocess.Popen, hooks.across_accounts, events.read and
events.record. Accounts are synthetic dirs under tmp_path.
"""

import json
import os
import subprocess
import time

import pytest

from claude_sessions import config as _c
from claude_sessions import events, gui, hooks, quota, rotate, usage
import urllib.request
from claude_sessions import paths as _paths


def _data(pct):
    return {'limits': [{'kind': 'session', 'percent': pct,
                        'resets_at': '2026-09-01T15:00:00Z'}]}


def _account(tmp_path, name, pct=None, token=True):
    d = tmp_path / name
    d.mkdir(exist_ok=True)
    if token:
        (d / '.credentials.json').write_text(json.dumps(
            {'claudeAiOauth': {'accessToken': 'tok-' + name,
                               'expiresAt': 9999999999000}}), encoding='utf-8')
    if pct is not None:
        usage._acct_state[str(d)] = {'name': name, 'status': 'ok', 'data': _data(pct)}
    return str(d)


def _settings(monkeypatch, accounts=(), **over):
    s = {'headless_quota': 'prompt', 'rotate_mode': 'ask'}
    s.update(over)
    monkeypatch.setattr(_c, 'load_settings', lambda: dict(s))
    monkeypatch.setattr(_c, 'all_config_dirs',
                        lambda: [(os.path.basename(d), d) for d in accounts])


@pytest.fixture(autouse=True)
def _clean(monkeypatch, tmp_path):
    quota.reset()
    monkeypatch.setattr(events, 'path', lambda: str(tmp_path / 'events.jsonl'))
    events._recent.clear()
    monkeypatch.setattr(usage, '_acct_state', {}, raising=False)
    monkeypatch.setattr(quota, '_interactive', lambda: False)
    monkeypatch.setattr(hooks, 'across_accounts', lambda fn, *a, **k: {})
    monkeypatch.setattr(_c, 'config_dir', str(tmp_path / 'live-home'))


# ── continue_session: refuse before launch, fork into the target ──

def test_missing_transcript_refuses_before_the_gui_launches(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(gui, 'launch_session', lambda *a, **k: calls.append(a) or (True, ''))
    monkeypatch.setattr(rotate, 'elect', lambda *a, **k: pytest.fail('elect consulted'))
    target = str(tmp_path / 'work')
    for transcript in (None, '', str(tmp_path / 'gone.jsonl')):
        assert rotate.continue_session(str(tmp_path), transcript, target) == \
            (False, 'no transcript to continue')
    assert calls == []


def test_successor_forks_the_absolute_transcript_into_the_explicit_target(monkeypatch, tmp_path):
    transcript = tmp_path / 's.jsonl'
    transcript.write_text('{}\n', encoding='utf-8')
    target = str(tmp_path / 'work')
    calls = []
    monkeypatch.setattr(gui, 'launch_session',
                        lambda path, enc, choice, opts, **k: calls.append((path, enc, choice, opts)) or (True, ''))
    monkeypatch.setattr(rotate, 'elect', lambda *a, **k: pytest.fail('elect consulted'))
    proj = str(tmp_path / 'proj')
    assert rotate.continue_session(proj, str(transcript), target, encoded='ENC-1') == (True, '')
    (path, enc, choice, opts), = calls
    assert path == proj and enc == 'ENC-1'
    assert choice == 'fork:' + str(transcript) and os.path.isabs(choice[len('fork:'):])
    assert opts['cfgdir'] == _c.resolve_config_dir(target)


def test_launch_opts_are_copied_and_the_target_never_leaks_into_the_defaults(monkeypatch, tmp_path):
    transcript = tmp_path / 's.jsonl'
    transcript.write_text('{}\n', encoding='utf-8')
    shared = {'effort': 'low', 'cfgdir': 'shared-default'}
    monkeypatch.setattr(rotate, '_launch_opts', lambda: shared)
    seen = []
    monkeypatch.setattr(gui, 'launch_session',
                        lambda path, enc, choice, opts, **k: seen.append((enc, opts)) or (True, ''))
    target = str(tmp_path / 'work')
    rotate.continue_session(str(tmp_path), str(transcript), target, encoded='ENC-KEEP')
    assert shared == {'effort': 'low', 'cfgdir': 'shared-default'}
    (enc, opts), = seen
    assert enc == 'ENC-KEEP'
    assert opts is not shared and opts['cfgdir'] == _c.resolve_config_dir(target)
    assert opts['effort'] == 'low'


# ── next_account vs elect on a cold cache ──

def test_next_account_excludes_the_current_on_a_cold_cache(monkeypatch, tmp_path):
    cur = _account(tmp_path, 'a')                  # no usage entry: cold cache
    other = _account(tmp_path, 'b', pct=10)
    _settings(monkeypatch, [cur, other])
    assert rotate.next_account(exclude=cur) == other
    assert rotate.elect(cur) == cur                # sticky: the same question, the other answer


def test_no_alternative_returns_empty_not_the_current_account(monkeypatch, tmp_path):
    cur = _account(tmp_path, 'a', pct=10)
    _settings(monkeypatch, [cur])
    assert rotate.next_account(exclude=cur) == ''
    assert rotate.elect(cur) == cur


# ── note(): same account is silent, cross-account is names and a bounded reason ──

def test_same_account_under_another_spelling_logs_nothing(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(events, 'record', lambda *a, **k: seen.append((a, k)) or True)
    a = str(tmp_path / 'acct')
    _settings(monkeypatch, [a])
    assert rotate.note(a, a + os.sep, 'why') is False
    assert rotate.note(a, a, 'why') is False
    assert seen == []


def test_cross_account_note_names_accounts_and_bounds_the_reason(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(events, 'record',
                        lambda src, msg, **k: seen.append((src, msg, k)) or True)
    a, b = _account(tmp_path, 'a'), _account(tmp_path, 'b')
    _settings(monkeypatch, [a, b])
    assert rotate.note(a, b, 'x' * 500) is True
    (src, msg, kw), = seen
    assert src == 'rotate' and msg == 'account a -> b'
    assert kw['level'] == 'info' and len(kw['detail']) == 200
    assert str(tmp_path) not in msg


# ── state(): the card reads only the cache and the settings file ──

def test_token_reader_failure_marks_only_that_row_signed_out(monkeypatch, tmp_path):
    a = _account(tmp_path, 'a', pct=10)
    b = _account(tmp_path, 'b', pct=20)
    _settings(monkeypatch, [a, b])

    def token(cfgdir=None):
        if os.path.abspath(cfgdir) == os.path.abspath(a):
            raise RuntimeError('credential reader broke')
        return 'tok-b-secret'
    monkeypatch.setattr(usage, '_read_token', token)
    st = rotate.state()
    rows = {r['name']: r for r in st['accounts']}
    assert set(rows) == {'a', 'b'}
    assert rows['a']['signed_in'] is False and rows['a']['pct'] == 10.0
    assert rows['b']['signed_in'] is True and rows['b']['pct'] == 20.0
    assert 'tok-b-secret' not in json.dumps(st, default=str)


def test_live_row_is_found_by_path_and_carries_its_own_numbers(monkeypatch, tmp_path):
    a = _account(tmp_path, 'a', pct=99)
    b = _account(tmp_path, 'b', pct=10)
    _settings(monkeypatch, [a, b])
    monkeypatch.setattr(_c, 'config_dir', b + os.sep)
    quota._observed[quota._key(a)] = time.time() + 600
    st = rotate.state()
    rows = {r['name']: r for r in st['accounts']}
    assert rows['b']['live'] is True and rows['a']['live'] is False
    assert rows['a']['spent'] is True and rows['a']['blocked'] == 'account rate-limited by Claude'
    assert rows['b']['spent'] is False and rows['b']['blocked'] == ''
    assert st['live_name'] == 'b'


def test_rotating_is_false_when_the_live_account_is_kept(monkeypatch, tmp_path):
    a = _account(tmp_path, 'a', pct=10)
    _settings(monkeypatch, [a], rotate_mode='off', headless_quota='auto')
    monkeypatch.setattr(_c, 'config_dir', a)
    seen = []
    monkeypatch.setattr(hooks, 'across_accounts',
                        lambda fn, *args, **k: seen.append(fn.__name__) or {'a': True})

    def no_process(*a, **k):
        raise AssertionError('state() must not start a process')
    monkeypatch.setattr(subprocess, 'Popen', no_process)
    st = rotate.state()
    assert st['rotating'] is False and st['next'] == a
    assert st['mode'] == 'off' and st['hands_off'] is False
    assert st['hook'] == {'a': True} and seen == ['limit_hook_installed']
    assert st['headless_quota'] == 'auto'


# ── recent(): the rotate filter comes before the slice ──

def test_recent_filters_rotate_before_slicing(monkeypatch, tmp_path):
    rows = [{'src': 'other', 'msg': 'x%d' % i} for i in range(10)]
    rows += [{'src': 'rotate', 'msg': 'account a -> b %d' % i} for i in range(9)]
    limits = []

    def read(limit=200):
        limits.append(limit)
        return rows
    monkeypatch.setattr(events, 'read', read)
    got = rotate.recent()
    assert limits == [200]
    assert [r['msg'] for r in got] == ['account a -> b %d' % i for i in range(8)]


def test_recent_returns_empty_when_the_reader_raises(monkeypatch, tmp_path):
    def read(limit=200):
        raise OSError('log unreadable')
    monkeypatch.setattr(events, 'read', read)
    assert rotate.recent() == []


LIVE_HOME = 'live-home-that-must-never-be-named'


def _no_launch(monkeypatch, sink):
    monkeypatch.setattr(gui, 'launch_session',
                        lambda path, encoded, choice, opts, **k:
                        sink.append((path, encoded, choice, opts)) or (True, ''))


def _no_elect(monkeypatch):
    monkeypatch.setattr(rotate, 'elect',
                        lambda *a, **k: pytest.fail('elect consulted'))


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    quota.reset()
    monkeypatch.setattr(events, 'path', lambda: str(tmp_path / 'events.jsonl'))
    events._recent.clear()
    monkeypatch.setattr(usage, '_acct_state', {}, raising=False)
    monkeypatch.setattr(quota, '_interactive', lambda: False)
    monkeypatch.setattr(hooks, 'across_accounts', lambda fn, *a, **k: {})
    monkeypatch.setattr(_c, 'config_dir', str(tmp_path / LIVE_HOME))
    yield
    # the two caches written through the seams are process-global; leave no row
    # behind for whichever rotate test file runs after this one
    quota.reset()
    events._recent.clear()


def test_the_successor_is_bound_to_the_elected_account_and_forks_the_absolute_transcript(monkeypatch, tmp_path):
    """Probe 1 — rotate.py:341 (`to or elect()`) and :345-346 (`fork:` choice).

    Kills: answering the target with the live account instead of the elected one
    (`to or elect()` -> `to or None`), dropping the `fork:` choice (the successor
    would append to the transcript inside the account that just left), and making
    the resume path relative. Also proves the departed store stays untouched.
    """
    departed = _account_r53(tmp_path, 'departed')
    transcript = tmp_path / 'departed' / 'session.jsonl'
    transcript.write_text('{"cwd": "x"}\n', encoding='utf-8')
    before = transcript.read_bytes()
    elected = str(tmp_path / 'elected')
    monkeypatch.setattr(_c, 'config_dir', departed)          # live IS the departed
    monkeypatch.setattr(rotate, 'elect', lambda *a, **k: elected)
    launched = []
    _no_launch(monkeypatch, launched)

    assert rotate.continue_session(str(tmp_path / 'proj'), str(transcript)) == (True, '')

    assert len(launched) == 1
    path, _encoded, choice, opts = launched[0]
    assert path == str(tmp_path / 'proj')
    assert choice == 'fork:' + str(transcript)
    assert os.path.isabs(choice[len('fork:'):])
    assert opts['cfgdir'] == _c.resolve_config_dir(elected)
    assert rotate._norm(opts['cfgdir']) != rotate._norm(_c.resolve_config_dir(departed))
    assert transcript.read_bytes() == before
    assert not (tmp_path / 'departed' / 'projects').exists()


def test_a_raising_token_reader_marks_only_that_row_signed_out(monkeypatch, tmp_path):
    """Probe 2 — rotate.py:442-445 (`except Exception: signed_in = False`).

    Kills: an exception escaping the loop (no card at all), the row being marked
    signed-in on failure, and any credential value reaching the payload. The row
    that raised still carries its OWN percentage, which is what `state()` promises.
    """
    a = _account_r53(tmp_path, 'a', pct=10)
    b = _account_r53(tmp_path, 'b', pct=20)
    _settings(monkeypatch, [a, b])

    def token(cfgdir=None):
        if rotate._norm(cfgdir) == rotate._norm(a):
            raise OSError('credential reader broke')
        return 'SECRET-B-TOKEN-NOT-REAL'

    monkeypatch.setattr(usage, '_read_token', token)
    st = rotate.state()
    rows = {r['name']: r for r in st['accounts']}

    assert set(rows) == {'a', 'b'}
    assert rows['a']['signed_in'] is False and rows['a']['pct'] == 10.0
    assert rows['b']['signed_in'] is True and rows['b']['pct'] == 20.0
    # the rows DO carry their own `dir`/`resolved` (that is what the card renders),
    # but no credential of any kind: neither key nor value may name a token
    blob = json.dumps(st, default=str)
    assert 'SECRET-B-TOKEN-NOT-REAL' not in blob
    assert 'SECRET-A-TOKEN-NOT-REAL' not in blob
    assert 'accessToken' not in blob and '.credentials.json' not in blob
    assert not [v for r in st['accounts'] for v in r.values()
                if isinstance(v, str) and v.startswith('SECRET-')]


def test_next_account_excludes_the_resolved_current_on_a_cold_cache(monkeypatch, tmp_path):
    """Probe 3 — rotate.py:403-405. The account being left has NO usage entry at
    all, which is the statusline case the docstring is about, and `elect()` is
    asked the same question on the same input.

    Kills: `candidates(exclude=cur)` -> `candidates()` (the answer becomes the
    account being left, because on a cold cache it reads 0% and sorts first) and
    making `next_account` sticky like `elect`.
    """
    cur = _account_r53(tmp_path, 'a')                             # cold: no usage entry
    other = _account_r53(tmp_path, 'b', pct=10)
    _settings(monkeypatch, [cur, other])
    assert rotate.next_account(exclude=cur) == other
    assert rotate.next_account(exclude=cur + os.sep) == other
    assert rotate.elect(cur) == cur               # sticky: same input, other answer


def test_no_alternative_is_empty_where_elect_is_sticky(monkeypatch, tmp_path):
    """Probe 3 (other half) — rotate.py:406 `return ''`.

    Kills: answering with the account being left when nothing else is eligible,
    which every caller would act on as a rotation that rotates nothing.
    """
    cur = _account_r53(tmp_path, 'a', pct=10)
    _settings(monkeypatch, [cur])
    assert rotate.next_account(exclude=cur) == ''
    assert rotate.elect(cur) == cur


def test_the_same_account_under_another_spelling_logs_nothing(monkeypatch, tmp_path):
    """Probe 4 — rotate.py:420-421.

    Kills: comparing the two config dirs as typed (the trailing separator makes
    them two accounts and a rotation that never happened gets logged) and
    inverting the comparison.
    """
    seen = []
    monkeypatch.setattr(events, 'record',
                        lambda *a, **k: seen.append((a, k)) or True)
    a = str(tmp_path / 'acct')
    _settings(monkeypatch, [a])
    assert rotate.note(a, a + os.sep, 'why') is False
    assert rotate.note(a, a, 'why') is False
    assert seen == []


def test_the_cross_account_note_carries_names_and_a_bounded_reason(monkeypatch, tmp_path):
    """Probe 5 — rotate.py:422-424.

    Kills: an unbounded `detail` (a flapping account fills the log), a message
    built from config dirs instead of names, a credential or path value inside
    the event, and the level moving off `info`.
    """
    seen = []
    monkeypatch.setattr(events, 'record',
                        lambda src, msg, **k: seen.append((src, msg, k)) or True)
    a = _account_r53(tmp_path, 'a', pct=99)
    b = _account_r53(tmp_path, 'b', pct=10)
    _settings(monkeypatch, [a, b])

    assert rotate.note(a, b, 'x' * 500) is True

    (src, msg, kw), = seen
    assert src == 'rotate' and msg == 'account a -> b'
    assert kw['level'] == 'info'
    assert kw['detail'] == 'x' * 200 and len(kw['detail']) == 200
    blob = json.dumps([src, msg, kw], default=str)
    for secret in (str(tmp_path), 'SECRET-A-TOKEN-NOT-REAL',
                   'SECRET-B-TOKEN-NOT-REAL', '.credentials.json'):
        assert secret not in blob


def test_each_row_reports_its_own_account_and_the_live_row_is_found_by_path(monkeypatch, tmp_path):
    """Probe 6 — rotate.py:440-454 (`rd`, `_norm(rd) == _norm(live)`,
    `spent(rd)`, `is_enabled(rd)`, `quota.reason(rd)`).

    Kills: reading blocked/spent/pct/enabled from the ACTIVE account instead of
    the row's own (`quota.reason(None)` and friends), and comparing the live flag
    on unnormalised paths, which loses the row whose spelling carries a trailing
    separator.
    """
    a = _account_r53(tmp_path, 'a')
    b = _account_r53(tmp_path, 'b')
    usage._acct_state[a] = {'name': 'a', 'status': 'ok', 'data': {'limits': [
        {'kind': 'session', 'percent': 40, 'resets_at': '2026-09-01T10:00:00Z'},
        {'kind': 'weekly_all', 'percent': 99, 'resets_at': '2026-09-01T15:00:00Z'}]}}
    usage._acct_state[b] = {'name': 'b', 'status': 'ok', 'data': {'limits': [
        {'kind': 'session', 'percent': 10, 'resets_at': '2026-09-02T15:00:00Z'}]}}
    _settings(monkeypatch, [a, b], rotate_disabled=[a])
    monkeypatch.setattr(_c, 'config_dir', b + os.sep)         # live, second spelling
    quota._observed[quota._key(a)] = time.time() + 600        # a was refused

    rows = {r['name']: r for r in rotate.state()['accounts']}

    assert rows['b']['live'] is True and rows['a']['live'] is False
    assert rows['a']['blocked'] == 'account rate-limited by Claude'
    assert rows['a']['spent'] is True and rows['a']['enabled'] is False
    assert rows['a']['signed_in'] is True
    assert rows['b']['blocked'] == '' and rows['b']['spent'] is False
    assert rows['b']['enabled'] is True
    # every number on a row is THAT account's: its fullest account-wide window,
    # its own label and its own reset, never the active account's reading
    assert (rows['a']['pct'], rows['a']['window']) == (99.0, 'weekly')
    assert (rows['b']['pct'], rows['b']['window']) == (10.0, 'session')
    assert rows['a']['resets'] and rows['b']['resets']
    assert rows['a']['resets'] != rows['b']['resets']


def test_rotating_is_false_when_the_elected_account_is_the_live_one(monkeypatch, tmp_path):
    """Probe 7 — rotate.py:455, 460, 464, 467.

    Kills: claiming `rotating` regardless of what `elect()` answered, reporting
    the hook roster from the installer instead of the reader, reporting the other
    quota switch from the rotation mode, and a `state()` that spawns a process or
    opens a request to answer a read-only question.
    """
    a = _account_r53(tmp_path, 'a', pct=10)
    _settings(monkeypatch, [a], rotate_mode='off', headless_quota='auto')
    monkeypatch.setattr(_c, 'config_dir', a)
    seen = []
    monkeypatch.setattr(hooks, 'across_accounts',
                        lambda fn, *args, **k: seen.append(fn.__name__) or {'a': True})
    history = [{'src': 'rotate', 'msg': 'account a -> b'}]
    monkeypatch.setattr(rotate, 'recent', lambda limit=8: list(history))

    def no_process(*a, **k):
        raise AssertionError('state() must not start a process')

    def no_request(*a, **k):
        raise AssertionError('state() must not make a request')

    monkeypatch.setattr(subprocess, 'Popen', no_process)
    monkeypatch.setattr(urllib.request, 'urlopen', no_request)

    st = rotate.state()

    assert st['next'] == a and st['rotating'] is False
    assert st['live'] == a and st['live_name'] == 'a' and st['next_name'] == 'a'
    assert st['mode'] == 'off' and st['hands_off'] is False
    assert st['hook'] == {'a': True} and seen == ['limit_hook_installed']
    assert st['headless_quota'] == 'auto'                     # not the rotation mode
    assert st['accounts'][0]['name'] == 'a' and st['threshold'] == 98.0
    assert st['events'] == history                            # wired to recent()


def test_the_encoding_the_caller_already_has_is_kept_exact(monkeypatch, tmp_path):
    """Probe 9 — rotate.py:345 (`encoded or encode_component(abspath(path))`).

    Kills: recomputing the encoding when the caller already got it right from the
    session store (the successor opens a different project folder), and falling
    back to encoding the RAW, possibly relative, project path.
    """
    transcript = tmp_path / 's.jsonl'
    transcript.write_text('{}\n', encoding='utf-8')
    monkeypatch.setattr(rotate, 'elect', lambda *a, **k: str(tmp_path / 'elected'))
    asked = []

    def fake_encode(name):
        asked.append(name)
        return 'ENC-OF-' + name

    monkeypatch.setattr(_paths, 'encode_component', fake_encode)
    launched = []
    _no_launch(monkeypatch, launched)

    rotate.continue_session('proj', str(transcript), str(tmp_path / 'tgt'),
                            encoded='D--proj')
    assert [c[1] for c in launched] == ['D--proj']
    assert asked == []                                   # never recomputed

    launched.clear()
    rotate.continue_session('proj', str(transcript), str(tmp_path / 'tgt'), encoded='')
    assert asked == [os.path.abspath('proj')]            # absolute, not as typed
    assert launched[0][1] == 'ENC-OF-' + os.path.abspath('proj')


def test_recent_reads_a_bounded_log_and_limits_the_filtered_list(monkeypatch, tmp_path):
    """Probe 10 — rotate.py:478-481.

    Kills: slicing before filtering (unrelated rows are returned and the history
    is short or empty), no filter at all, a changed read budget, and a limit that
    is ignored or padded from sources that are not rotations.
    """
    rows = ([{'src': 'other', 'msg': 'noise-%d' % i} for i in range(120)]
            + [{'src': 'rotate', 'msg': 'account a -> b-%d' % i} for i in range(20)])
    budgets = []

    def read(limit=200):
        budgets.append(limit)
        return list(rows)

    monkeypatch.setattr(events, 'read', read)
    want = ['account a -> b-%d' % i for i in range(20)]

    assert [e['msg'] for e in rotate.recent()] == want[:8]
    assert [e['msg'] for e in rotate.recent(limit=3)] == want[:3]
    assert [e['msg'] for e in rotate.recent(limit=50)] == want     # no padding
    assert rotate.recent(limit=0) == []
    assert budgets == [200, 200, 200, 200]


def test_a_transcript_that_is_not_a_file_refuses_before_anything_launches(monkeypatch, tmp_path):
    """rotate.py:342-343 [card 318]. tests/v1/unit/test_gaps27_rotate_a.py:375
    covers '', None and a missing path; this adds a path that exists but is a
    DIRECTORY, and that a refusal writes no event either.

    Kills: dropping the guard, trusting `isfile` away (`if not transcript`), and
    answering a refusal as a success.
    """
    launched, recorded = [], []
    monkeypatch.setattr(gui, 'launch_session',
                        lambda *a, **k: launched.append(a) or (True, ''))
    monkeypatch.setattr(events, 'record',
                        lambda *a, **k: recorded.append(a) or True)
    a = _account_r53(tmp_path, 'a', pct=10)
    _settings(monkeypatch, [a])
    _no_elect(monkeypatch)
    a_dir = tmp_path / 'looks-like-a-transcript.jsonl'
    a_dir.mkdir()

    for transcript in (None, '', str(tmp_path / 'gone.jsonl'), str(a_dir)):
        assert rotate.continue_session(str(tmp_path), transcript,
                                       str(tmp_path / 'tgt')) == \
            (False, 'no transcript to continue')
    assert launched == [] and recorded == []


def test_a_failing_event_writer_silences_the_note_not_the_rotation(monkeypatch, tmp_path):
    """rotate.py:425-426. The rotation has already happened by the time the note
    is written; an unreadable log may cost the history, never the caller.

    Kills: the `except` answering True (a caller that logs on failure would log a
    rotation that was never recorded), and no `except` at all.
    """
    a = _account_r53(tmp_path, 'a', pct=99)
    b = _account_r53(tmp_path, 'b', pct=10)
    _settings(monkeypatch, [a, b])

    def boom(*_a, **_k):
        raise OSError('event log locked by another process')

    monkeypatch.setattr(events, 'record', boom)
    assert rotate.note(a, b, 'session limit full') is False


def test_an_unreadable_event_log_reads_as_no_history(monkeypatch, tmp_path):
    """rotate.py:482-483, in `recent()` and through the card.
    tests/v1/unit/test_gaps27_cs_rotate_a.py:493 covers `recent()` alone; this
    adds the `events` field of `state()`, which is the one that renders.

    Kills: the `except` re-raising (the rotation card would fail to render at all)
    and returning the raw reader result.
    """
    def boom(*_a, **_k):
        raise OSError('events file locked')

    monkeypatch.setattr(events, 'read', boom)
    a = _account_r53(tmp_path, 'a', pct=10)
    _settings(monkeypatch, [a])
    assert rotate.recent() == []
    assert rotate.state()['events'] == []


def _account_r53(tmp_path, name, pct=None):
    """A synthetic account: a credentials file whose token is a printable secret
    and, when asked for, one usage-cache entry (the poller's answer)."""
    d = tmp_path / name
    d.mkdir(exist_ok=True)
    (d / '.credentials.json').write_text(json.dumps(
        {'claudeAiOauth': {'accessToken': 'SECRET-%s-TOKEN-NOT-REAL' % name.upper(),
                           'expiresAt': 9999999999000}}), encoding='utf-8')
    if pct is not None:
        usage._acct_state[str(d)] = {'name': name, 'status': 'ok',
                                     'data': _data(pct)}
    return str(d)
