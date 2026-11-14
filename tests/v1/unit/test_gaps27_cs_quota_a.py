"""T-1846: claude_sessions/quota.py wrong-shaped inputs, settings types, offer
stamps, latch file and reset().

Scope set by the coordinator (no card file). Every probe names the source lines
it leans on in its docstring. Fakes: usage._acct_state is a dict, _c.load_settings
returns a dict, quota._ask and quota._report are recorded, events.path and
store.temp_root point under tmp_path. No real config dir, home, credentials,
subprocess, socket or HTTP call.

Strict xfails (source defects, each with file:line in its reason):
  test_separator_in_session_id_keeps_the_stamp_flat        quota.py:169-171
  test_traversal_in_session_id_cannot_leave_the_temp_root  quota.py:169-171
  test_capitalised_auto_mode_is_read_as_auto               quota.py:469-471, :512
  test_infinite_latch_expiry_is_capped_at_observation_ttl  quota.py:143-149
  test_reset_clears_the_disk_latch_or_says_so              quota.py:421-438
"""

import json
import math
import os
import time

import pytest

from claude_sessions import config as _c
from claude_sessions import events, memory, quota, store, usage

EXE = os.path.join('C:', 'bin', 'claude.exe')


@pytest.fixture
def qenv(monkeypatch, tmp_path):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'archeus.json'))
    monkeypatch.setattr(store, 'temp_root', lambda: str(tmp_path))
    monkeypatch.setattr(events, 'path', lambda: str(tmp_path / 'events.jsonl'))
    monkeypatch.setattr(usage, '_acct_state', {})
    monkeypatch.setattr(quota, '_interactive', lambda: False)
    monkeypatch.setattr(quota, '_job', lambda: None)
    monkeypatch.setattr(quota, '_latch', (0.0, {}))
    monkeypatch.setattr(memory, 'last_call_error', '')
    quota.reset()
    yield tmp_path
    quota.reset()


def _cfg(tmp_path, name='acct'):
    return str(tmp_path / name)


def _acct(cfg, limits):
    usage._acct_state[cfg] = {'name': 'acct', 'status': 'ok', 'fetched_at': time.time(),
                              'data': {'limits': limits}}


def _settings(monkeypatch, **values):
    monkeypatch.setattr(_c, 'load_settings', lambda: dict(values))


def _spend_env(cfg):
    return {'CLAUDE_CONFIG_DIR': cfg}


def _record_asks(monkeypatch, answer=None):
    asked = []

    def ask(why, alts, mode):
        asked.append((why, alts, mode))
        return answer
    monkeypatch.setattr(quota, '_ask', ask)
    monkeypatch.setattr(quota, '_report', lambda why: None)
    return asked


# ── usage data of the wrong shape (usage.py:314-345, quota.py:260-289) ──────

def test_a_boolean_percent_is_a_number_and_does_not_block(qenv):
    """usage.py:322-327 norm() calls float(), so JSON true reads as 1.0; quota.py:280-289
    must not treat that as a full window."""
    cfg = _cfg(qenv)
    _acct(cfg, [{'kind': 'session', 'percent': True}, {'kind': 'weekly', 'percent': False}])
    assert quota.worst_window(cfg)[0] <= 1.0
    assert quota.reason(cfg) == ''


@pytest.mark.parametrize('percent', [250, 1e9, '100', ' 100.0 '])
def test_percent_above_100_or_numeric_text_still_blocks_at_the_cap(qenv, percent):
    """usage.py:322-327 clamps to 100 and accepts numeric strings; quota.py:304
    compares against LIMIT_PCT, so a clamped or textual 100 is a full window."""
    cfg = _cfg(qenv)
    _acct(cfg, [{'kind': 'weekly', 'percent': percent}])
    assert quota.worst_window(cfg) == (100.0, 'weekly', '')
    assert quota.reason(cfg) == 'weekly limit full'


@pytest.mark.parametrize('percent', [math.nan, 'nan', None, [], {}, 'x'])
def test_unreadable_percent_is_skipped_not_full(qenv, percent):
    """usage.py:322-327 norm() returns None for NaN and non-numbers; the loop at
    usage.py:330-333 then skips the item, so quota.py:280-289 sees no window."""
    cfg = _cfg(qenv)
    _acct(cfg, [{'kind': 'weekly', 'percent': percent}])
    assert quota.worst_window(cfg) == (0.0, '', '')
    assert quota.reason(cfg) == ''


def test_a_window_without_resets_at_gives_the_bare_reason(qenv):
    """quota.py:307-312 adds the parenthetical only when reset is truthy, so a
    missing resets_at must not produce a stray '(resets ...)'."""
    cfg = _cfg(qenv)
    _acct(cfg, [{'kind': 'weekly', 'percent': 100}])
    assert quota.reason(cfg) == 'weekly limit full'


def test_a_bad_reset_timestamp_reads_as_question_mark(qenv):
    """usage.py:269-276 _fmt_reset returns '?' on an unparseable stamp, and
    quota.py:306-313 appends it rather than raising."""
    cfg = _cfg(qenv)
    _acct(cfg, [{'kind': 'weekly', 'percent': 100, 'resets_at': 'soon'}])
    assert quota.reason(cfg) == 'weekly limit full (resets ?)'


@pytest.mark.parametrize('limits', [
    ['x', None, 7, {'kind': 'weekly', 'percent': 100}],
    [{'kind': 'session', 'percent': 'n/a'}, {'kind': 'weekly', 'percent': 100}],
])
def test_non_dict_items_are_skipped_and_a_valid_sibling_counts(qenv, limits):
    """usage.py:325-327 skips non-dict limit items; quota.py:284-289 still sees
    the valid weekly entry."""
    cfg = _cfg(qenv)
    _acct(cfg, limits)
    assert quota.reason(cfg) == 'weekly limit full'


@pytest.mark.parametrize('data', ['oops', ['limits'], {'limits': 'nope'}, {'limits': {'a': 1}}])
def test_wrong_top_level_or_limits_shape_fails_open(qenv, data):
    """usage.py:314-320 returns [] for a non-dict payload or a non-list limits;
    quota.py:280-281 treats the empty result as 'not known', which is a pass."""
    cfg = _cfg(qenv)
    usage._acct_state[cfg] = {'name': 'acct', 'status': 'ok', 'fetched_at': time.time(),
                              'data': data}
    assert quota.reason(cfg) == ''


def test_a_poll_that_is_not_ok_never_blocks(qenv):
    """quota.py:280 requires status == 'ok'; an error poll carrying 100 is ignored."""
    cfg = _cfg(qenv)
    usage._acct_state[cfg] = {'name': 'acct', 'status': 'error', 'fetched_at': time.time(),
                              'data': {'limits': [{'kind': 'weekly', 'percent': 100}]}}
    assert quota.reason(cfg) == ''


# ── settings values of the wrong type (quota.py:466-484) ────────────────────

@pytest.mark.parametrize('mode', [5, True, ['auto'], {'m': 'auto'}, None, ''])
def test_non_string_headless_quota_is_read_as_prompt(qenv, monkeypatch, mode):
    """quota.py:469-471: .strip() on a non-string raises inside the try and falls
    back to 'prompt'; a missing or empty value is 'prompt' by the `or` at :469."""
    cfg = _cfg(qenv)
    _settings(monkeypatch, headless_quota=mode)
    _acct(cfg, [{'kind': 'weekly', 'percent': 100}])
    asked = _record_asks(monkeypatch, answer=None)
    env, blocked = quota.preflight(['claude', '-p', 'x'], _spend_env(cfg))
    assert asked and asked[0][2] == 'prompt'
    assert blocked != ''


def test_padded_off_still_disables_the_guard(qenv, monkeypatch):
    """quota.py:469 strips whitespace before the == 'off' test at :472."""
    cfg = _cfg(qenv)
    _settings(monkeypatch, headless_quota='  off ')
    _acct(cfg, [{'kind': 'weekly', 'percent': 100}])
    asked = _record_asks(monkeypatch)
    assert quota.preflight(['claude', '-p', 'x'], _spend_env(cfg)) == (_spend_env(cfg), '')
    assert asked == []


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: claude_sessions/quota.py:469-471 strips but does not lower '
           'the mode, so a hand-edited "Auto" fails the == \'auto\' test at :512 '
           'and reaches the unattended branch, which blocks; the settings UI writes '
           'lowercase (web/app.js:6190), so this needs a hand edit to show')
def test_capitalised_auto_mode_is_read_as_auto(qenv, monkeypatch):
    cfg = _cfg(qenv)
    _settings(monkeypatch, headless_quota='Auto')
    _acct(cfg, [{'kind': 'weekly', 'percent': 100}])
    asked = _record_asks(monkeypatch)
    quota.preflight(['claude', '-p', 'x'], _spend_env(cfg))
    assert asked and asked[0][2] == 'auto'


# ── offer stamps (quota.py:168-187) ─────────────────────────────────────────

def test_a_plain_session_id_gives_a_flat_stamp_in_the_temp_root(qenv):
    """quota.py:168-171 joins one file name onto store.temp_root(); a plain id
    must land directly in that root."""
    stamp = quota._offer_stamp('6f1c2a90-session')
    assert os.path.normcase(os.path.dirname(os.path.abspath(stamp))) == \
        os.path.normcase(os.path.abspath(str(qenv)))


def test_a_long_session_id_is_capped_so_the_name_stays_short(qenv):
    """quota.py:171 slices the id to 64 characters before it builds the name."""
    name = os.path.basename(quota._offer_stamp('x' * 500))
    assert len(name) <= len('archeus-rotate-') + 64 + len('.stamp')


def test_a_missing_or_unstattable_stamp_is_not_recent(qenv, monkeypatch):
    """quota.py:174-179 turns an OSError from getmtime into False, so a stamp
    that cannot be read never suppresses an offer."""
    def boom(path):
        raise PermissionError(13, 'denied')
    monkeypatch.setattr(os.path, 'getmtime', boom)
    assert quota.offered_recently('any') is False


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: claude_sessions/quota.py:169-171 puts the session id into the '
           'stamp name unchecked; a separator makes the stamp a sub-path, and the '
           'name is not kept flat in store.temp_root()')
def test_separator_in_session_id_keeps_the_stamp_flat(qenv):
    stamp = quota._offer_stamp('a/b')
    assert os.path.normcase(os.path.dirname(os.path.abspath(stamp))) == \
        os.path.normcase(os.path.abspath(str(qenv)))


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: claude_sessions/quota.py:169-171 accepts ".." in the session id; '
           'the stamp path resolves outside store.temp_root() (lexically, see '
           'os.path.abspath, which is how Windows resolves it too)')
def test_traversal_in_session_id_cannot_leave_the_temp_root(qenv):
    stamp = quota._offer_stamp('a/../../escape')
    assert os.path.normcase(os.path.dirname(os.path.abspath(stamp))) == \
        os.path.normcase(os.path.abspath(str(qenv)))


# ── latch file as it sits on disk (quota.py:118-149) ────────────────────────

def test_a_latch_file_holding_a_list_is_read_as_clean(qenv):
    """quota.py:129-140 reads through jsonstore.load(expect=dict); a list where a
    dict belongs is quarantined and treated as empty, so nothing is latched."""
    cfg = _cfg(qenv)
    with open(quota.latch_file(), 'w', encoding='utf-8') as f:
        json.dump([1, 2], f)
    quota._latch = (0.0, {})
    assert quota.reason(cfg) == ''


def test_a_latch_entry_with_a_non_dict_value_is_ignored(qenv):
    """quota.py:145-146 treats a non-dict entry as no entry."""
    cfg = _cfg(qenv)
    with open(quota.latch_file(), 'w', encoding='utf-8') as f:
        json.dump({quota._key(cfg): 'latched'}, f)
    quota._latch = (0.0, {})
    assert quota.reason(cfg) == ''


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: claude_sessions/quota.py:149 takes "until" as written, and '
           'json reads Infinity as float inf, so one latch entry blocks the '
           'account for ever, past the _OBSERVED_TTL that quota.py:44 says a '
           'seen refusal is trusted for')
def test_infinite_latch_expiry_is_capped_at_observation_ttl(qenv):
    cfg = _cfg(qenv)
    with open(quota.latch_file(), 'w', encoding='utf-8') as f:
        json.dump({quota._key(cfg): {'until': math.inf, 'window': True}}, f)
    quota._latch = (0.0, {})
    assert quota.reason(cfg) == ''


def test_a_write_failure_still_blocks_this_process_only(qenv, monkeypatch):
    """quota.py:214-218 returns False on a failed latch write; the in-process
    dict at :202 still answers for this process."""
    cfg = _cfg(qenv)

    def failing(path, obj, indent=2, mode=None):
        raise OSError(28, 'disk full')
    monkeypatch.setattr(_c, 'write_json_atomic', failing)
    assert quota.note_limit(cfg) is False
    assert quota.reason(cfg) == 'account rate-limited by Claude'
    assert not os.path.exists(quota.latch_file())


def test_expired_latch_entries_are_pruned_on_the_next_write(qenv):
    """quota.py:205-213: an expired entry for another account is dropped the next
    time any account is refused, since nothing else rewrites the file."""
    other, cfg = _cfg(qenv, 'other'), _cfg(qenv, 'acct')
    with open(quota.latch_file(), 'w', encoding='utf-8') as f:
        json.dump({quota._key(other): {'until': time.time() - 60, 'window': True}}, f)
    quota._latch = (0.0, {})
    quota.note_limit(cfg)
    with open(quota.latch_file(), encoding='utf-8') as f:
        on_disk = json.load(f)
    assert quota._key(other) not in on_disk
    assert quota._key(cfg) in on_disk


# ── reset() (quota.py:421-438) ──────────────────────────────────────────────

def test_reset_leaves_no_state_behind(qenv):
    """quota.py:430-438: reset clears both dicts, the cache and the file, so a
    fresh read after it sees nothing from the refusal or the decision."""
    cfg = _cfg(qenv)
    quota.note_limit(cfg, window=True)
    quota._decided[quota._key(cfg)] = ('', time.time() + 900)
    assert os.path.exists(quota.latch_file())
    quota.reset()
    assert quota._observed == {}
    assert quota._decided == {}
    assert quota._window_observed == {}
    assert quota._latch == (0.0, {})
    assert not os.path.exists(quota.latch_file())
    assert quota.reason(cfg) == ''
    assert quota.window_limited(cfg) is False


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: claude_sessions/quota.py:435-438 swallows the os.remove failure '
           'while the docstring at quota.py:422-423 promises the disk is cleared; '
           'the latch survives for every other process and reset() reports nothing')
def test_reset_clears_the_disk_latch_or_says_so(qenv, monkeypatch):
    cfg = _cfg(qenv)
    quota.note_limit(cfg)
    latch = os.path.abspath(quota.latch_file())
    real_remove = os.remove

    def stubborn(path, *a, **k):
        if os.path.abspath(path) == latch:
            raise PermissionError(32, 'file in use by another process')
        return real_remove(path, *a, **k)
    monkeypatch.setattr(os, 'remove', stubborn)
    quota.reset()
    assert quota.reason(cfg) == ''
