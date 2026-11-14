"""T-1823 · gap probes for claude_sessions/rotate.py: malformed or wrongly typed
settings read through the real loader, BOM and CRLF settings, the threshold
clamp, mode aliases, account ordering and selection with zero, one and all
accounts limited, the cool-down and window-latch time boundaries, the offer
path in ask and auto, continue_session's guards, recent(), hook install and
removal, and an unreadable settings.json followed by a write.

Source leaned on: rotate.py:89-92 (_settings), 95-116 (threshold, mode),
119-149 (enabled, disabled, is_enabled), 152-204 (used_pct, spent, candidates),
207-223 (elect), 239-284 (offer), 303-309 (_notify), 312-333 (continue_session),
350-364 (ensure_hook), 375-393 (next_account), 396-413 (note), 456-468 (recent);
jsonstore.py:28-57 (load); quota.py:260-290 (worst_window), 316-345 (headroom),
377-383 (window_limited), 165-187 (offer stamp); hooks.py:660-707 (install and
uninstall), 757-762 (_save refuses an unreadable file).

Everything runs under tmp_path. Accounts, settings, latch, offer stamps, events,
notifications, the launch seam and the hook roster are all faked. No real home,
no subprocess, no socket.
"""

import builtins
import json
import os
import time

import pytest

from claude_sessions import config as _c
from claude_sessions import events, hooks, notify, quota, rotate, usage

def _data(pct):
    return {'limits': [{'kind': 'session', 'percent': pct,
                        'resets_at': '2026-09-01T15:00:00Z'}]}


def _account(tmp_path, name, pct):
    d = tmp_path / name
    d.mkdir(exist_ok=True)
    (d / '.credentials.json').write_text(json.dumps(
        {'claudeAiOauth': {'accessToken': 'tok-' + name,
                           'expiresAt': 9999999999000}}), encoding='utf-8')
    usage._acct_state[str(d)] = {'name': name, 'status': 'ok', 'data': _data(pct)}
    return str(d)


def _roster(monkeypatch, dirs):
    monkeypatch.setattr(_c, 'all_config_dirs',
                        lambda: [(os.path.basename(d), d) for d in dirs])


def _live(monkeypatch, d):
    monkeypatch.setattr(_c, 'config_dir', d)


def _settings_bytes(monkeypatch, tmp_path, raw):
    path = tmp_path / 'home' / 'archeus.json'
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(raw if isinstance(raw, bytes) else json.dumps(raw).encode('utf-8'))
    return path


@pytest.fixture(autouse=True)
def _sandbox(monkeypatch, tmp_path):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setattr(_c, 'settings_file', str(home / 'archeus.json'))
    monkeypatch.setattr(_c, 'config_dir', str(home / 'live'))
    monkeypatch.setattr(_c, 'all_config_dirs', lambda: [])
    quota.reset()
    monkeypatch.setattr(events, 'path', lambda: str(tmp_path / 'events.jsonl'))
    events._recent.clear()
    monkeypatch.setattr(usage, '_acct_state', {}, raising=False)
    monkeypatch.setattr(quota, '_interactive', lambda: False)
    monkeypatch.setattr(quota, '_offer_stamp',
                        lambda sid: str(tmp_path / ('s-%s.stamp' % (sid or 'x'))))
    monkeypatch.setattr(hooks, 'account_dirs', lambda: [])
    sent = []
    monkeypatch.setattr(notify, 'enabled', lambda: True)
    monkeypatch.setattr(notify, 'send',
                        lambda title, message='': sent.append((title, message)))
    return sent


def _rotate_msgs():
    return [e['msg'] for e in events.read(200) if e.get('src') == 'rotate']


# --- settings read through the real loader ----------------------------------

def test_bom_and_crlf_settings_are_read_like_any_other(monkeypatch, tmp_path):
    """rotate.py:104, :114 read through config.load_settings -> jsonstore.load,
    which opens with utf-8-sig, so a BOM is stripped and CRLF is plain JSON
    whitespace."""
    _settings_bytes(monkeypatch, tmp_path, b'\xef\xbb\xbf{\r\n"rotate_mode": " AUTO ",\r\n'
                    b'"rotate_threshold": "90"\r\n}\r\n')
    assert rotate.mode() == 'auto'
    assert rotate.hands_off() is True
    assert rotate.threshold() == 90.0


def test_a_truncated_settings_file_falls_back_to_defaults(monkeypatch, tmp_path):
    """rotate.py:89-92, :104-106, :114-116. jsonstore.load quarantines a file it
    cannot parse and hands back the default, so every knob reads its default."""
    _settings_bytes(monkeypatch, tmp_path, b'{"rotate_mode": "auto"')
    assert rotate.mode() == 'ask'
    assert rotate.threshold() == rotate.THRESHOLD_DEFAULT
    assert rotate.enabled() is True


def test_a_settings_file_holding_a_list_is_treated_as_missing(monkeypatch, tmp_path):
    """rotate.py:114-116 with jsonstore.load expect=dict (jsonstore.py:51-54):
    a top-level list is unusable, so the defaults apply."""
    _settings_bytes(monkeypatch, tmp_path, b'["auto", "off"]')
    assert rotate.mode() == 'ask'
    assert rotate.threshold() == rotate.THRESHOLD_DEFAULT


@pytest.mark.parametrize('value, expected', [
    (' AUTO ', 'auto'),
    ('Full', 'auto'),
    ('semi', 'ask'),
    ('never', 'off'),
    ('off', 'off'),
    ('bogus', 'ask'),
    ('', 'ask'),
    (None, 'ask'),
    (5, 'ask'),
    (['auto'], 'ask'),
    (True, 'ask'),
])
def test_mode_values_are_normalised_and_anything_unknown_is_ask(
        monkeypatch, tmp_path, value, expected):
    """rotate.py:114-116. Aliases map through _MODE_ALIASES; a non-string falls
    through str() and then to 'ask' because it is not in MODES."""
    _settings_bytes(monkeypatch, tmp_path, {'rotate_mode': value})
    assert rotate.mode() == expected


@pytest.mark.parametrize('value, expected', [
    ('95', 95.0),
    (' 95 ', 95.0),
    (95, 95.0),
    ('10', 50.0),
    (150, 100.0),
    (49.999, 50.0),
    (100.0001, 100.0),
    ('abc', 98.0),
    ('98,5', 98.0),
    ([98], 98.0),
    ({'a': 1}, 98.0),
    ('inf', 98.0),
    ('1e400', 98.0),
    ('nan', 98.0),
    (0, 98.0),
    ('', 98.0),
    (None, 98.0),
    (False, 98.0),
])
def test_threshold_clamps_numbers_and_defaults_every_other_type(
        monkeypatch, tmp_path, value, expected):
    """rotate.py:104-109. The float() conversion catches TypeError and ValueError
    (:105-106), a non-finite result returns the default (:107-108), and the
    clamp to [50, 100] is at :109."""
    _settings_bytes(monkeypatch, tmp_path, {'rotate_threshold': value})
    assert rotate.threshold() == expected


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/rotate.py:104 float(True) is 1.0, '
                          'so a JSON true clamps to 50.0 (switch at half full); '
                          'other non-number types take the default at :105-106')
def test_a_boolean_true_threshold_is_not_read_as_one_percent(monkeypatch, tmp_path):
    """rotate.py:104 treats a bool as a number because bool subclasses int. The
    module's own rule at :98-101 says a hand-edited value is read defensively,
    and :105-106 already give every other wrong type the default. A JSON true
    reaching the switch at 50% is the same kind of hand-edit mistake."""
    _settings_bytes(monkeypatch, tmp_path, {'rotate_threshold': True})
    assert rotate.threshold() == rotate.THRESHOLD_DEFAULT


def test_a_disabled_entry_with_a_trailing_separator_matches_its_account(
        monkeypatch, tmp_path):
    """rotate.py:135-145 and :148-149. _norm abspath-strips the trailing separator
    before the set lookup, so a hand-typed 'acct\\' still opts that account out."""
    acct = tmp_path / 'acct'
    _settings_bytes(monkeypatch, tmp_path, {'rotate_disabled': [str(acct) + os.sep]})
    assert rotate.is_enabled(str(acct)) is False
    assert rotate.is_enabled(str(tmp_path / 'other')) is True


# --- account ordering and selection -----------------------------------------

def test_ties_keep_roster_order_and_the_emptiest_account_wins(monkeypatch, tmp_path):
    """quota.py:316-345 sorts by pct (stable, so ties keep roster order), and
    rotate.py:203-204 drops anything spent. The spent current account is excluded
    by exclude=, not by the sort."""
    a = _account(tmp_path, 'a', 99.5)
    b = _account(tmp_path, 'b', 40)
    c = _account(tmp_path, 'c', 10)
    d = _account(tmp_path, 'd', 40)
    e = _account(tmp_path, 'e', 10)
    _roster(monkeypatch, [a, b, c, d, e])
    assert [n for n, _d, _p in rotate.candidates(exclude=a)] == ['c', 'e', 'b', 'd']
    assert rotate.elect(a) == _c.resolve_config_dir(c)
    assert rotate.next_account(a) == _c.resolve_config_dir(c)


def test_with_every_other_account_spent_the_current_one_is_kept(monkeypatch, tmp_path):
    """rotate.py:216-223 and :390-393. Nothing eligible means elect answers with
    the current account (never None) and next_account answers ''."""
    a = _account(tmp_path, 'a', 99)
    b = _account(tmp_path, 'b', 99.5)
    c = _account(tmp_path, 'c', 98.0)
    _roster(monkeypatch, [a, b, c])
    assert rotate.candidates(exclude=a) == []
    assert rotate.elect(a) == _c.resolve_config_dir(a)
    assert rotate.next_account(a) == ''


def test_a_single_spent_account_has_nowhere_to_go(monkeypatch, tmp_path):
    """rotate.py:375-393 with one roster entry, and rotate.py:407 via state():
    the only account is both the current one and spent, so it stays, and the
    rotation card says it is not rotating."""
    a = _account(tmp_path, 'a', 99)
    _roster(monkeypatch, [a])
    _live(monkeypatch, a)
    assert rotate.elect(a) == _c.resolve_config_dir(a)
    assert rotate.next_account(a) == ''
    st = rotate.state()
    assert st['rotating'] is False and st['next'] == st['live']


def test_all_accounts_window_latched_leaves_nothing_eligible(monkeypatch, tmp_path):
    """rotate.py:164-182. A window latch makes spent() true at any percentage, so
    a low-percent account that was refused for its window is never chosen."""
    a = _account(tmp_path, 'a', 5)
    b = _account(tmp_path, 'b', 5)
    _roster(monkeypatch, [a, b])
    for d in (a, b):
        quota._window_observed[quota._key(d)] = time.time() + 600
    assert rotate.spent(a) is True and rotate.spent(b) is True
    assert rotate.candidates(exclude=a) == []
    assert rotate.elect(a) == _c.resolve_config_dir(a)


def test_an_expired_window_latch_does_not_block_a_low_account(monkeypatch, tmp_path):
    """rotate.py:377-383 compares the latch against time.time() with '>', so a
    latch that ended a second ago no longer blocks the account."""
    a = _account(tmp_path, 'a', 5)
    _roster(monkeypatch, [a])
    quota._window_observed[quota._key(a)] = time.time() - 1
    assert rotate.spent(a) is False


def test_name_of_ignores_a_trailing_separator_on_an_off_roster_folder(
        monkeypatch, tmp_path):
    """rotate.py:185-191. The basename fallback strips trailing separators before
    taking the name."""
    _roster(monkeypatch, [])
    assert rotate.name_of(str(tmp_path / 'acct-two') + os.sep) == 'acct-two'


# --- the cool-down and the offer -------------------------------------------

def test_the_cooldown_is_inside_599_seconds_and_outside_601(monkeypatch, tmp_path):
    """quota.py:165-187 with OFFER_COOLDOWN 600 (rotate.py:229-236). The margins
    are one second on each side so the test is not timing sensitive."""
    quota.mark_offered('S-edge')
    stamp = quota._offer_stamp('S-edge')
    now = time.time()
    os.utime(stamp, (now - 599, now - 599))
    assert rotate.recently_offered('S-edge') is True
    os.utime(stamp, (now - 601, now - 601))
    assert rotate.recently_offered('S-edge') is False


def test_an_ask_offer_notifies_once_and_the_cooldown_holds(monkeypatch, tmp_path,
                                                           _sandbox):
    """rotate.py:251-275 in ask mode. The first offer names the account and
    marks the stamp; a second offer for the same session inside the cool-down
    returns 'already offered' and sends nothing new."""
    a = _account(tmp_path, 'a', 99)
    b = _account(tmp_path, 'b', 10)
    _roster(monkeypatch, [a, b])
    _live(monkeypatch, a)
    _settings_bytes(monkeypatch, tmp_path, {'rotate_mode': 'ask'})
    t = tmp_path / 'x.jsonl'
    t.write_text('{}\n', encoding='utf-8')
    assert rotate.offer('p', str(t), 'S3') == (False, 'offered b')
    assert rotate.offer('p', str(t), 'S3') == (False, 'already offered')
    assert len(_sandbox) == 1
    assert _sandbox[0][0] == 'a has run out'


def test_a_notification_failure_does_not_break_the_offer(monkeypatch, tmp_path):
    """rotate.py:303-309. _notify swallows a send error, so the offer still
    returns its answer."""
    a = _account(tmp_path, 'a', 99)
    b = _account(tmp_path, 'b', 10)
    _roster(monkeypatch, [a, b])
    _live(monkeypatch, a)
    _settings_bytes(monkeypatch, tmp_path, {'rotate_mode': 'ask'})

    def boom(title, message=''):
        raise RuntimeError('toast unavailable')
    monkeypatch.setattr(notify, 'send', boom)
    assert rotate.offer('p', '', 'S4') == (False, 'offered b')


def test_an_auto_offer_with_no_destination_never_launches(monkeypatch, tmp_path):
    """rotate.py:255-258 returns before continue_session (:276) is reached, even
    in auto mode."""
    a = _account(tmp_path, 'a', 99)
    _roster(monkeypatch, [a])
    _live(monkeypatch, a)
    _settings_bytes(monkeypatch, tmp_path, {'rotate_mode': 'auto'})

    def must_not_run(*_a, **_k):
        raise AssertionError('continue_session called with nowhere to go')
    monkeypatch.setattr(rotate, 'continue_session', must_not_run)
    acted, msg = rotate.offer('p', '', 'S5')
    assert acted is False and msg == 'no other account has headroom'
    assert any('nothing else has headroom' in m for m in _rotate_msgs())


def test_a_successful_auto_continuation_records_one_switch(monkeypatch, tmp_path,
                                                           _sandbox):
    """rotate.py:276-284 and :396-411 on the success branch: one rotate event
    naming the two accounts, and a 'Continued on' notice."""
    a = _account(tmp_path, 'a', 99)
    b = _account(tmp_path, 'b', 10)
    _roster(monkeypatch, [a, b])
    _live(monkeypatch, a)
    _settings_bytes(monkeypatch, tmp_path, {'rotate_mode': 'auto'})
    monkeypatch.setattr(rotate, 'continue_session', lambda *_a, **_k: (True, ''))
    assert rotate.offer('p', 'unused', 'S6') == (True, 'continued on b')
    assert _rotate_msgs().count('account a -> b') == 1
    assert _sandbox[-1][0] == 'Continued on b'


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/rotate.py:276-277 note() is called '
                          'before the ok check, so a failed continuation still logs '
                          "'account a -> b' as a rotation")
def test_a_failed_auto_continuation_is_not_recorded_as_a_rotation(monkeypatch, tmp_path):
    """rotate.py:276 gets (ok, err) from continue_session, and :277 writes the
    rotation event before :278 looks at ok. A refused hand-off did not move
    anyone, and the Logs page and the rotation card both read this event."""
    a = _account(tmp_path, 'a', 99)
    b = _account(tmp_path, 'b', 10)
    _roster(monkeypatch, [a, b])
    _live(monkeypatch, a)
    _settings_bytes(monkeypatch, tmp_path, {'rotate_mode': 'auto'})
    monkeypatch.setattr(rotate, 'continue_session', lambda *_a, **_k: (False, 'boom'))
    rotate.offer('p', 'unused', 'S7')
    assert 'account a -> b' not in _rotate_msgs()


def test_a_notification_failure_is_swallowed_on_the_auto_path_too(monkeypatch,
                                                                  tmp_path):
    """rotate.py:279-284: both notice branches go through _notify, so a broken
    notifier cannot change the answer the caller gets."""
    a = _account(tmp_path, 'a', 99)
    b = _account(tmp_path, 'b', 10)
    _roster(monkeypatch, [a, b])
    _live(monkeypatch, a)
    _settings_bytes(monkeypatch, tmp_path, {'rotate_mode': 'auto'})
    monkeypatch.setattr(rotate, 'continue_session', lambda *_a, **_k: (False, 'no window'))

    def broken_toast(title, message=''):
        raise OSError('toast unavailable')
    monkeypatch.setattr(notify, 'send', broken_toast)
    assert rotate.offer('p', 'unused', 'S8') == (False, 'no window')


# --- continue_session guards -----------------------------------------------

@pytest.mark.parametrize('transcript', ['', None, 'missing'])
def test_continue_session_without_a_real_transcript_never_launches(
        monkeypatch, tmp_path, transcript):
    """rotate.py:328-330. An empty, None or missing transcript returns before
    gui.launch_session is reached."""
    from claude_sessions import gui
    launched = []
    monkeypatch.setattr(gui, 'launch_session',
                        lambda *a, **k: launched.append(a) or (True, ''))
    if transcript == 'missing':
        transcript = str(tmp_path / 'nope.jsonl')
    assert rotate.continue_session('proj', transcript, str(tmp_path / 'b')) == \
        (False, 'no transcript to continue')
    assert launched == []


def test_continue_session_forks_the_transcript_under_the_target_account(
        monkeypatch, tmp_path):
    """rotate.py:312-333. The successor is handed 'fork:<transcript>' (the fork
    is not optional, :318-320) and the target account as cfgdir, resolved."""
    from claude_sessions import gui
    seen = []
    monkeypatch.setattr(gui, 'launch_session',
                        lambda path, enc, choice, opts: seen.append(
                            (path, enc, choice, opts)) or (True, ''))
    t = tmp_path / 'conv.jsonl'
    t.write_text('{}\n', encoding='utf-8')
    target = str(tmp_path / 'b')
    assert rotate.continue_session('proj', str(t), target) == (True, '')
    path, _enc, choice, opts = seen[0]
    assert path == 'proj'
    assert choice == 'fork:' + str(t)
    assert opts['cfgdir'] == _c.resolve_config_dir(target)


# --- recent() ----------------------------------------------------------------

def test_recent_returns_the_newest_rotations_and_ignores_other_sources(monkeypatch,
                                                                       tmp_path):
    """rotate.py:456-468. events.read is newest first and recent() keeps the
    first eight rotate events, so the newest eight come back newest first, and
    interleaved events from other sources are dropped."""
    letters = 'abcdefghij'
    for i, ch in enumerate(letters):
        events.record('rotate', 'rot-' + ch, level='info')
        if i % 4 == 0:
            events.record('other', 'noise-' + ch, level='info')
    got = [e['msg'] for e in rotate.recent()]
    assert got == ['rot-' + c for c in reversed(letters[-8:])]


# --- hooks ---------------------------------------------------------------------

def test_foreign_stop_hooks_survive_install_and_removal(monkeypatch, tmp_path):
    """rotate.py:350-364 through hooks.py:660-707. Our hook is added beside a
    foreign StopFailure entry, the foreign one is kept, and turning rotation off
    removes only ours."""
    acct = tmp_path / 'a'
    acct.mkdir()
    foreign = {'matcher': 'x', 'hooks': [{'type': 'command',
                                          'command': 'python /company/status_hook.py'}]}
    (acct / 'settings.json').write_text(json.dumps(
        {'hooks': {'StopFailure': [foreign]}}), encoding='utf-8')
    monkeypatch.setattr(hooks, 'account_dirs', lambda: [('a', str(acct))])
    _settings_bytes(monkeypatch, tmp_path, {'rotate_mode': 'auto'})
    assert rotate.ensure_hook() == {'a': True}
    s = json.loads((acct / 'settings.json').read_text(encoding='utf-8'))
    cmds = [h['command'] for e in s['hooks']['StopFailure'] for h in e['hooks']]
    assert cmds.count('python /company/status_hook.py') == 1
    assert sum('limit_hook.py' in c for c in cmds) == 1

    _settings_bytes(monkeypatch, tmp_path, {'rotate_mode': 'off'})
    assert rotate.ensure_hook() == {'a': True}
    s = json.loads((acct / 'settings.json').read_text(encoding='utf-8'))
    cmds = [h['command'] for e in s['hooks']['StopFailure'] for h in e['hooks']]
    assert cmds == ['python /company/status_hook.py']


def test_turning_rotation_off_on_a_bare_account_writes_nothing(monkeypatch, tmp_path):
    """rotate.py:361 with hooks.py:690-707. No settings.json and nothing to
    remove, so uninstall reports success and does not create a file."""
    acct = tmp_path / 'bare'
    acct.mkdir()
    monkeypatch.setattr(hooks, 'account_dirs', lambda: [('bare', str(acct))])
    _settings_bytes(monkeypatch, tmp_path, {'rotate_mode': 'off'})
    assert rotate.ensure_hook() == {'bare': True}
    assert not (acct / 'settings.json').exists()


def test_an_unreadable_settings_file_is_not_overwritten_and_a_later_write_works(
        monkeypatch, tmp_path):
    """rotate.py:350-364 through jsonstore.py:44-46 (an OSError on read marks the
    path unreadable) and hooks.py:757-762 (_save refuses a path that was not
    read). The original bytes stay put. Once the read succeeds again, the same
    call installs the hook and keeps the user's other keys."""
    acct = tmp_path / 'a'
    acct.mkdir()
    target = acct / 'settings.json'
    original = b'{"theme": "dark", "hooks": {}}'
    target.write_bytes(original)
    monkeypatch.setattr(hooks, 'account_dirs', lambda: [('a', str(acct))])
    _settings_bytes(monkeypatch, tmp_path, {'rotate_mode': 'auto'})

    real_open = builtins.open
    want = os.path.abspath(str(target))

    def locked_read(file, mode='r', *args, **kwargs):
        if isinstance(file, (str, os.PathLike)) and os.path.abspath(
                os.fspath(file)) == want and 'r' in mode and '+' not in mode:
            raise PermissionError(13, 'locked by another process', str(target))
        return real_open(file, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, 'open', locked_read)
    assert rotate.ensure_hook() == {'a': False}
    assert target.read_bytes() == original

    monkeypatch.setattr(builtins, 'open', real_open)
    assert rotate.ensure_hook() == {'a': True}
    s = json.loads(target.read_text(encoding='utf-8'))
    assert s['theme'] == 'dark'
    assert any('limit_hook.py' in h['command']
               for e in s['hooks']['StopFailure'] for h in e['hooks'])


# --- state ---------------------------------------------------------------------

def test_state_marks_a_disabled_spent_account_and_skips_it_for_next(monkeypatch,
                                                                    tmp_path):
    """rotate.py:416-453. A disabled account is shown as not enabled, a spent one
    as spent, and the next pick is the first enabled account with headroom, not
    the disabled one that happens to be emptier."""
    live = _account(tmp_path, 'live', 99)
    off = _account(tmp_path, 'off', 1)
    ok = _account(tmp_path, 'ok', 10)
    _roster(monkeypatch, [live, off, ok])
    _live(monkeypatch, live)
    _settings_bytes(monkeypatch, tmp_path, {'rotate_mode': 'ask',
                                            'rotate_disabled': [off]})
    st = rotate.state()
    rows = {r['name']: r for r in st['accounts']}
    assert rows['off']['enabled'] is False
    assert rows['live']['spent'] is True and rows['live']['live'] is True
    assert rows['ok']['signed_in'] is True
    assert st['next_name'] == 'ok' and st['rotating'] is True
