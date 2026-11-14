"""T-1863 · gap probes for claude_sessions/rotate.py and the account-state readers
it leans on: a latch file that is corrupt, locked or missing; credentials with a
BOM or a wrong shape; an empty roster and a roster that names one account twice;
usage values that are not numbers; the switch threshold at its edge; the
statusline's percentage guards; the offer that has nowhere to go; the offer
stamp's file name; the rotation card printing an account name with a control
character.

Source leaned on: rotate.py:104-112 (threshold), 135-149 (disabled), 155-185
(used_pct, spent), 188-226 (name_of, candidates, elect), 378-396 (next_account),
399-416 (note), 419-456 (state), 459-471 (recent); quota.py:179-193 (stamp),
195-220 (note_limit), 265-298 (worst_window), 321-350 (headroom), 382-388
(window_limited); usage.py:49-59 (_creds), 322-363 (_extract_windows); jsonstore.py
28-57 (load); statusline.py:294-306 (_live_pct), 326-352 (_rotate_bit);
accounts.py:169-187 (rotation menu); config.py:902-923 (named_dirs).

Everything runs under tmp_path. Accounts, settings, latch, offer stamps, events,
notifications, the launch seam and the menu are faked. No real home, no
subprocess, no socket.
"""

import builtins
import json
import os
import time

import pytest

from claude_sessions import config as _c
from claude_sessions import events, hooks, notify, quota, rotate, store, usage


def _data(pct):
    return {'limits': [{'kind': 'session', 'percent': pct,
                        'resets_at': '2026-09-01T15:00:00Z'}]}


def _creds_text(name):
    return json.dumps({'claudeAiOauth': {'accessToken': 'tok-' + name,
                                         'expiresAt': 9999999999000}})


def _account(tmp_path, name, pct, creds=None):
    d = tmp_path / name
    d.mkdir(exist_ok=True)
    (d / '.credentials.json').write_text(
        _creds_text(name) if creds is None else creds, encoding='utf-8')
    usage._acct_state[str(d)] = {'name': name, 'status': 'ok', 'data': _data(pct)}
    return str(d)


def _roster(monkeypatch, pairs):
    monkeypatch.setattr(_c, 'all_config_dirs', lambda: list(pairs))


def _live(monkeypatch, d):
    monkeypatch.setattr(_c, 'config_dir', d)


def _set_settings(monkeypatch, tmp_path, obj):
    path = tmp_path / 'home' / 'archeus.json'
    path.write_bytes(json.dumps(obj).encode('utf-8'))


def _write_latch(entries):
    with open(quota.latch_file(), 'w', encoding='utf-8') as f:
        json.dump(entries, f)
    quota._latch = (0.0, {})


def _rotate_msgs():
    return [e['msg'] for e in events.read(200) if e.get('src') == 'rotate']


@pytest.fixture(autouse=True)
def _sandbox(monkeypatch, tmp_path):
    home = tmp_path / 'home'
    home.mkdir()
    temp = tmp_path / 'temp'
    temp.mkdir()
    monkeypatch.setattr(_c, 'settings_file', str(home / 'archeus.json'))
    monkeypatch.setattr(_c, 'config_dir', str(home / 'live'))
    monkeypatch.setattr(_c, 'all_config_dirs', lambda: [])
    monkeypatch.setattr(store, 'temp_root', lambda: str(temp))
    quota.reset()
    monkeypatch.setattr(quota, '_latch', (0.0, {}))
    monkeypatch.setattr(events, 'path', lambda: str(tmp_path / 'events.jsonl'))
    events._recent.clear()
    monkeypatch.setattr(usage, '_acct_state', {}, raising=False)
    monkeypatch.setattr(quota, '_interactive', lambda: False)
    monkeypatch.setattr(hooks, 'account_dirs', lambda: [])
    sent = []
    monkeypatch.setattr(notify, 'enabled', lambda: True)
    monkeypatch.setattr(notify, 'send',
                        lambda title, message='': sent.append((title, message)))
    return sent


# --- latch file as it sits on disk ------------------------------------------

def test_a_corrupt_latch_file_is_moved_aside_and_rotation_still_elects(
        monkeypatch, tmp_path):
    """jsonstore.py:44-57 quarantines an unparseable latch file rather than
    overwriting it, and quota.py:188-197 then reads it as clean, so rotation still
    picks the emptier account and the corrupt bytes survive under a new name."""
    a = _account(tmp_path, 'a', 99)
    b = _account(tmp_path, 'b', 10)
    _roster(monkeypatch, [('a', a), ('b', b)])
    _live(monkeypatch, a)
    with open(quota.latch_file(), 'w', encoding='utf-8') as f:
        f.write('{"' + quota._key(a) + '": {"until": 9')
    quota._latch = (0.0, {})
    assert rotate.elect(a) == _c.resolve_config_dir(b)
    assert rotate.spent(b) is False
    kept = [n for n in os.listdir(os.path.dirname(quota.latch_file()))
            if n.startswith('archeus-limits.json.corrupt-')]
    assert len(kept) == 1


def test_a_latch_file_with_a_bom_is_read_like_any_other(monkeypatch, tmp_path):
    """jsonstore.py:34 opens with utf-8-sig, so a BOM does not hide a latch and
    the account is spent."""
    a = _account(tmp_path, 'a', 5)
    _roster(monkeypatch, [('a', a)])
    raw = json.dumps({quota._key(a): {'until': time.time() + 600, 'window': True}})
    with open(quota.latch_file(), 'wb') as f:
        f.write(b'\xef\xbb\xbf' + raw.encode('utf-8'))
    quota._latch = (0.0, {})
    assert rotate.spent(a) is True


def test_no_latch_file_latches_nothing(monkeypatch, tmp_path):
    """jsonstore.py:36-37 treats an absent file as an empty state, not a fault."""
    a = _account(tmp_path, 'a', 5)
    _roster(monkeypatch, [('a', a)])
    assert not os.path.exists(quota.latch_file())
    assert rotate.spent(a) is False
    assert quota.reason(a) == ''


@pytest.mark.parametrize('entry', [
    'latched',
    None,
    ['until'],
    {'until': 'soon', 'window': True},
    {'until': 'nan', 'window': True},
    {'until': '1e400', 'window': True},
])
def test_a_malformed_latch_entry_latches_nothing(monkeypatch, tmp_path, entry):
    """quota.py:211-236 ignores a non-dict entry, a non-numeric or non-finite
    expiry, and an infinite expiry, so one hand-damaged row cannot spend an
    account or pin it forever."""
    a = _account(tmp_path, 'a', 5)
    _roster(monkeypatch, [('a', a)])
    _write_latch({quota._key(a): entry})
    assert rotate.spent(a) is False


def test_a_bare_429_latch_does_not_spend_the_account(monkeypatch, tmp_path):
    """quota.py:195-220 with window=False: the account is refused for a short
    rate limit, which blocks it (reason) but must not make rotation move work
    off it (rotate.py:167-185). Rotating on a bare 429 would burn another
    account's headroom for a limit that clears in seconds."""
    a = _account(tmp_path, 'a', 5)
    b = _account(tmp_path, 'b', 5)
    _roster(monkeypatch, [('a', a), ('b', b)])
    quota.note_limit(a, window=False)
    assert quota.reason(a) != ''
    assert rotate.spent(a) is False
    _live(monkeypatch, a)
    assert rotate.elect(a) == _c.resolve_config_dir(a)


def test_a_window_latch_spends_the_account_and_is_visible_to_rotation(
        monkeypatch, tmp_path):
    """quota.py:195-220 with window=True feeds window_limited (quota.py:382-388),
    which is the one thing rotate.spent reads besides the percentage."""
    a = _account(tmp_path, 'a', 5)
    _roster(monkeypatch, [('a', a)])
    quota.note_limit(a, window=True)
    assert quota.window_limited(a) is True
    assert rotate.spent(a) is True


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/quota.py:219 writes the latch file '
                          'after quota.py:137 read it as {} because it was locked '
                          '(jsonstore.py:44-46), so the other account latch is erased; '
                          'config.py:851 refuses that write for settings')
def test_a_locked_latch_file_is_not_erased_by_the_next_limit(monkeypatch, tmp_path):
    """quota.py:219 writes the latch file with d built from _latch_read(). When
    that read fails with an OS error, jsonstore.py:44-46 returns {} and records the
    path as unreadable, so note_limit writes a file holding only this account. The
    other account's latch is lost and that account is offered work again.
    save_settings (config.py:851) refuses to write over an unreadable file; the
    latch writer does not."""
    a = _account(tmp_path, 'a', 5)
    b = _account(tmp_path, 'b', 5)
    _roster(monkeypatch, [('a', a), ('b', b)])
    latch = quota.latch_file()
    _write_latch({quota._key(b): {'until': time.time() + 600, 'window': True}})

    real_open = builtins.open
    want = os.path.abspath(latch)

    def locked_read(file, mode='r', *args, **kwargs):
        if isinstance(file, (str, os.PathLike)) and os.path.abspath(
                os.fspath(file)) == want and 'r' in mode and '+' not in mode:
            raise PermissionError(13, 'locked by another process', latch)
        return real_open(file, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, 'open', locked_read)
    quota.note_limit(a, window=True)
    monkeypatch.setattr(builtins, 'open', real_open)
    with real_open(latch, encoding='utf-8') as f:
        on_disk = json.load(f)
    assert quota._key(a) in on_disk
    assert quota._key(b) in on_disk


# --- credentials ----------------------------------------------------------------

def test_a_bom_credentials_file_is_still_an_eligible_account(monkeypatch, tmp_path):
    """usage.py:55 opens with utf-8-sig, so an account whose credentials were
    written with a BOM is offered work like any other."""
    a = _account(tmp_path, 'a', 99)
    b = _account(tmp_path, 'b', 10, creds='\ufeff' + _creds_text('b'))
    _roster(monkeypatch, [('a', a), ('b', b)])
    _live(monkeypatch, a)
    assert rotate.elect(a) == _c.resolve_config_dir(b)


@pytest.mark.parametrize('creds', [
    '',
    '{"claudeAiOauth": {"accessToken": ',
    '[]',
    '{"claudeAiOauth": "tok"}',
    '{"claudeAiOauth": {"expiresAt": 9999999999000}}',
])
def test_a_damaged_credentials_file_drops_only_that_account(monkeypatch, tmp_path,
                                                             creds):
    """usage.py:49-59 returns {} for an empty, truncated, non-object or
    token-less file, and quota.headroom (quota.py:321-350) drops that account
    without a request. The other accounts are still candidates, and the damaged
    one is not chosen."""
    live = _account(tmp_path, 'live', 99)
    bad = _account(tmp_path, 'bad', 0, creds=creds)
    good = _account(tmp_path, 'good', 40)
    _roster(monkeypatch, [('live', live), ('bad', bad), ('good', good)])
    _live(monkeypatch, live)
    assert [n for n, _d, _p in rotate.candidates(exclude=live)] == ['good']
    assert rotate.elect(live) == _c.resolve_config_dir(good)


def test_an_expired_token_is_not_offered_work(monkeypatch, tmp_path):
    """usage.py:66-73: an access token past its expiry is skipped without a
    request (quota.py:340-341), even when the usage cache reads empty."""
    live = _account(tmp_path, 'live', 99)
    dead = _account(tmp_path, 'dead', 0,
                    creds=json.dumps({'claudeAiOauth': {'accessToken': 'x',
                                                        'expiresAt': 1000}}))
    _roster(monkeypatch, [('live', live), ('dead', dead)])
    _live(monkeypatch, live)
    assert rotate.candidates(exclude=live) == []
    assert rotate.elect(live) == _c.resolve_config_dir(live)


# --- empty and duplicated rosters -------------------------------------------

def test_an_empty_roster_keeps_the_live_account_and_reports_nothing_to_go_to(
        monkeypatch, tmp_path):
    """rotate.py:210-226 and :378-396 never return None or an invented default;
    state() on an empty roster is a card with no rows and not rotating."""
    live = str(tmp_path / 'live')
    _live(monkeypatch, live)
    _roster(monkeypatch, [])
    assert rotate.candidates() == []
    assert rotate.elect() == _c.resolve_config_dir(live)
    assert rotate.next_account() == ''
    st = rotate.state()
    assert st['accounts'] == [] and st['rotating'] is False
    assert st['next'] == st['live']


def test_the_same_account_under_a_second_name_is_never_the_next_target(
        monkeypatch, tmp_path):
    """quota.headroom (quota.py:333-335) drops every roster entry whose resolved
    directory equals exclude, not only the first one, so an alias of the account
    being left cannot be picked as its replacement."""
    a = _account(tmp_path, 'a', 99)
    b = _account(tmp_path, 'b', 10)
    _roster(monkeypatch, [('a', a), ('alias', a), ('b', b)])
    _live(monkeypatch, a)
    assert [n for n, _d, _p in rotate.candidates(exclude=a)] == ['b']
    assert rotate.next_account(a) == _c.resolve_config_dir(b)
    assert rotate.elect(a) == _c.resolve_config_dir(b)


def test_a_disabled_current_account_moves_to_the_emptiest_enabled_one(
        monkeypatch, tmp_path):
    """rotate.py:219-226: the current account is kept only while it is enabled and
    not spent. A disabled account at 1% is not kept and is not chosen either."""
    a = _account(tmp_path, 'a', 1)
    b = _account(tmp_path, 'b', 50)
    c = _account(tmp_path, 'c', 10)
    _roster(monkeypatch, [('a', a), ('b', b), ('c', c)])
    _live(monkeypatch, a)
    _set_settings(monkeypatch, tmp_path, {'rotate_mode': 'ask',
                                          'rotate_disabled': [a]})
    assert rotate.elect(a) == _c.resolve_config_dir(c)
    assert rotate.candidates(exclude=a)[0][0] == 'c'


@pytest.mark.parametrize('raw', ['C:/some/where', {'a': 1}, None, 7])
def test_rotate_disabled_that_is_not_a_list_disables_nothing(monkeypatch, tmp_path,
                                                            raw):
    """rotate.py:144-148: anything but a list of strings is read as an empty
    opt-out list, so a mis-typed settings value cannot take every account out of
    rotation or leave one out by accident."""
    a = _account(tmp_path, 'a', 1)
    _roster(monkeypatch, [('a', a)])
    _set_settings(monkeypatch, tmp_path, {'rotate_disabled': raw})
    assert rotate.disabled() == set()
    assert rotate.is_enabled(a) is True


# --- usage values that are not usable numbers ----------------------------------

@pytest.mark.parametrize('payload', [
    [],
    'x',
    None,
    {'limits': 'x'},
    {'limits': [None, 'x', 7]},
    {'limits': [{'kind': 'session', 'percent': 'abc'}]},
    {'limits': [{'kind': 'session', 'percent': float('nan')}]},
    {'limits': [{'kind': 'session'}]},
])
def test_unusable_usage_payloads_read_as_unknown_and_do_not_spend(monkeypatch,
                                                                  tmp_path, payload):
    """usage.py:329-337 and :341-349 skip every value that is not a finite number,
    and quota.py:265-298 reads a payload it cannot use as 'not known', which is a
    pass (rotate.spent is False, the account stays a candidate)."""
    a = _account(tmp_path, 'a', 0)
    _roster(monkeypatch, [('a', a)])
    usage._acct_state[a] = {'name': 'a', 'status': 'ok', 'data': payload}
    assert rotate.used_pct(a) == 0.0
    assert rotate.spent(a) is False


def test_a_nan_session_beside_a_real_weekly_window_counts_the_weekly(monkeypatch,
                                                                     tmp_path):
    """usage.py:346-349 drops the NaN window and keeps its sibling, so one damaged
    window does not hide a full one."""
    a = _account(tmp_path, 'a', 0)
    _roster(monkeypatch, [('a', a)])
    usage._acct_state[a] = {'name': 'a', 'status': 'ok', 'data': {'limits': [
        {'kind': 'session', 'percent': float('nan')},
        {'kind': 'weekly', 'percent': 97.5}]}}
    assert rotate.used_pct(a) == 97.5
    assert rotate.spent(a) is False


def test_an_over_full_window_is_clamped_and_spends_the_account(monkeypatch, tmp_path):
    """usage.py:337 clamps to 100, so a reading of 250 is full and not a number
    that wins every comparison while being wrong."""
    a = _account(tmp_path, 'a', 250)
    _roster(monkeypatch, [('a', a)])
    assert rotate.used_pct(a) == 100.0
    assert rotate.spent(a) is True


def test_an_account_whose_last_poll_failed_reads_as_unknown(monkeypatch, tmp_path):
    """quota.py:265-283 returns 'not known' for any status but ok, by its own
    contract. Pinned so a change to fail closed is a deliberate one."""
    a = _account(tmp_path, 'a', 99)
    _roster(monkeypatch, [('a', a)])
    usage._acct_state[a]['status'] = 'error'
    assert rotate.used_pct(a) == 0.0
    assert rotate.spent(a) is False


def test_the_switch_point_is_inclusive_and_the_setting_moves_it(monkeypatch, tmp_path):
    """rotate.py:185 uses >=: 98.0 is spent under the default, 97.9 is not, and a
    configured threshold of 90 moves the line."""
    a = _account(tmp_path, 'a', 98.0)
    b = _account(tmp_path, 'b', 97.9)
    _roster(monkeypatch, [('a', a), ('b', b)])
    assert rotate.spent(a) is True
    assert rotate.spent(b) is False
    _set_settings(monkeypatch, tmp_path, {'rotate_threshold': 90})
    assert rotate.spent(b) is True


# --- statusline percentage guards -----------------------------------------------

@pytest.mark.parametrize('rate_limits', [
    {'five_hour': {'used_percentage': float('nan')}},
    {'five_hour': {'used_percentage': '99'}},
    {'five_hour': {'used_percentage': True}},
    {'five_hour': {'used_percentage': None}},
    {},
    None,
])
def test_live_pct_ignores_values_it_cannot_trust(rate_limits):
    """statusline.py:294-306. NaN, a string, a bool and a missing value read as
    0.0. A malformed rate_limits that is not a dict is covered by the _rotate_bit
    test below, where the exception is turned into an empty row."""
    from claude_sessions import statusline as sl
    assert sl._live_pct({'rate_limits': rate_limits}) == 0.0


def test_live_pct_takes_the_fuller_of_the_two_windows():
    from claude_sessions import statusline as sl
    data = {'rate_limits': {'five_hour': {'used_percentage': 40},
                            'seven_day': {'used_percentage': 75}}}
    assert sl._live_pct(data) == 75.0


@pytest.mark.parametrize('payload', [[], None, 'x', {'rate_limits': 'x'},
                                     {'rate_limits': {'five_hour': 'x'}},
                                     {'rate_limits': {'five_hour': {
                                         'used_percentage': float('nan')}}}])
def test_rotate_bit_never_offers_on_a_payload_it_cannot_read(monkeypatch, payload):
    """statusline.py:326-352. Whatever shape Claude Code sends, the statusline row
    is empty and nothing is offered, moved or continued."""
    from claude_sessions import statusline as sl
    monkeypatch.setattr(rotate, 'enabled', lambda: True)
    monkeypatch.setattr(rotate, 'threshold', lambda: 98.0)
    monkeypatch.setattr(rotate, 'offer', lambda *a, **k: pytest.fail('offered'))
    monkeypatch.setattr(rotate, 'next_account', lambda *a, **k: pytest.fail('moved'))
    assert sl._rotate_bit(payload) == ''


# --- the offer with nowhere to go ---------------------------------------------

def test_an_offer_with_no_headroom_does_not_burn_the_cooldown(monkeypatch, tmp_path):
    """rotate.py:254-261 returns before recently_offered is consulted or the stamp
    (quota.py:187-193) is written, so when headroom appears a moment later the
    same session can still be offered."""
    a = _account(tmp_path, 'a', 99)
    _roster(monkeypatch, [('a', a)])
    _live(monkeypatch, a)
    _set_settings(monkeypatch, tmp_path, {'rotate_mode': 'ask'})
    assert rotate.offer('p', '', 'S-nowhere') == (False, 'no other account has headroom')
    assert rotate.recently_offered('S-nowhere') is False
    b = _account(tmp_path, 'b', 10)
    _roster(monkeypatch, [('a', a), ('b', b)])
    assert rotate.offer('p', '', 'S-nowhere') == (False, 'offered b')


def test_an_auto_offer_with_nowhere_to_go_writes_a_log_line_and_nothing_else(
        monkeypatch, tmp_path, _sandbox):
    """rotate.py:258-261: the only output is one rotate event and no notice, since
    there is no account to name in a 'Continue on' message."""
    a = _account(tmp_path, 'a', 99)
    _roster(monkeypatch, [('a', a)])
    _live(monkeypatch, a)
    _set_settings(monkeypatch, tmp_path, {'rotate_mode': 'auto'})
    monkeypatch.setattr(rotate, 'continue_session',
                        lambda *a, **k: pytest.fail('launched with nowhere to go'))
    assert rotate.offer('p', '', 'S-none') == (False, 'no other account has headroom')
    assert _sandbox == []
    assert len(_rotate_msgs()) == 1


# --- stamp file name -----------------------------------------------------------

@pytest.mark.parametrize('sid', ['../../escape', 'a/b\\c', 'x' * 200, 'sid with spaces'])
def test_the_offer_stamp_stays_inside_the_temp_root(tmp_path, sid):
    """quota.py:179-184 reduces the session id to [A-Za-z0-9_-] and 64 characters,
    so a hostile or long id cannot step out of the temp root."""
    root = os.path.dirname(quota._offer_stamp('probe'))
    stamp = quota._offer_stamp(sid)
    assert os.path.dirname(stamp) == root
    assert os.path.basename(stamp).startswith('archeus-rotate-')


# --- state() on malformed input -------------------------------------------------

def test_state_reports_a_damaged_account_without_raising(monkeypatch, tmp_path):
    """rotate.py:419-456 with an unparseable reset, a damaged credentials file and
    a valid account beside them. The card gets every row, the damaged one reads as
    signed out, and the good one keeps its percentage."""
    good = _account(tmp_path, 'good', 40)
    bad = _account(tmp_path, 'bad', 0, creds='{"claudeAiOauth": ')
    usage._acct_state[bad] = {'name': 'bad', 'status': 'ok', 'data': {'limits': [
        {'kind': 'session', 'percent': 60, 'resets_at': 'not-a-date'}]}}
    _roster(monkeypatch, [('good', good), ('bad', bad)])
    _live(monkeypatch, good)
    rows = {r['name']: r for r in rotate.state()['accounts']}
    assert rows['good']['pct'] == 40.0 and rows['good']['signed_in'] is True
    assert rows['bad']['signed_in'] is False
    assert rows['bad']['pct'] == 60.0 and rows['bad']['resets'] == '?'


def test_recent_is_empty_when_the_event_log_cannot_be_read(monkeypatch, tmp_path):
    """rotate.py:459-471 swallows a failed read, so the card still renders with an
    empty history."""
    def boom(*_a, **_k):
        raise OSError('events file locked')
    monkeypatch.setattr(events, 'read', boom)
    assert rotate.recent() == []
    a = _account(tmp_path, 'a', 10)
    _roster(monkeypatch, [('a', a)])
    assert rotate.state()['events'] == []


# --- control characters in printed text -----------------------------------------

@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/accounts.py:184 prints '
                          "rotate.state()'s account name raw in the rotation menu; "
                          'the name comes unchanged from config.py:915, while '
                          'accounts.py:108 runs the same kind of name through '
                          'render.clean')
def test_a_control_character_in_an_account_name_is_not_printed_raw(monkeypatch,
                                                                  tmp_path):
    """accounts.py:184 builds each menu label from the name without cleaning it.
    An escape sequence in a hand-edited account name therefore reaches the
    terminal, where it can clear the screen or recolour the rest of the menu."""
    from claude_sessions import accounts
    evil = 'work\x1b[2Jname'
    a = _account(tmp_path, 'a', 10)
    _roster(monkeypatch, [(evil, a)])
    _live(monkeypatch, a)
    shown = []

    def fake_menu(items, title=''):
        shown.append([label for label, _k in items])
        return 'back'
    monkeypatch.setattr(accounts, 'menu', fake_menu)
    accounts._rotation_menu()
    assert shown, 'the rotation menu was not drawn'
    assert not any('\x1b' in label for label in shown[0])


def test_a_plain_account_name_is_printed_as_given(monkeypatch, tmp_path):
    """Pins the accounts.py:184 label for a clean name, so the xfail above fails
    on the escape sequence and not on the label format."""
    from claude_sessions import accounts
    a = _account(tmp_path, 'a', 10)
    _roster(monkeypatch, [('work', a)])
    _live(monkeypatch, a)
    shown = []
    monkeypatch.setattr(accounts, 'menu',
                        lambda items, title='': shown.append(
                            [label for label, _k in items]) or 'back')
    accounts._rotation_menu()
    assert any('work' in label for label in shown[0])
