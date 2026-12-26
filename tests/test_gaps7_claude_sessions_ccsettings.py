"""T-1314 — gap tests for `claude_sessions/ccsettings.py` lines 204-269
inclusive at card tip 51f4af3f: the typed setter `write()` and `_coerce()`,
which in THIS checkout (master @ 52b77ac0) sit at :218-253 and :256-305.
Integer coercion and setter refusal; branch ownership stays inside those two
functions. ONE new test file; no source file edited.

Closest existing coverage read first: tests/test_gaps3_claude_sessions_ccsettings.py
(unknown key before IO, already-unset no-op, save-failure on the flat 'theme'
key, '4.5'/'soon'/['7'] refusals on autoCompactWindow, a single +4.5 refusal,
the bool-key 1/'OFF' table, json passthrough, str stringify, _del_path prune)
and the settings-editor section of tests/test_clientstate.py (enum round-trip
:270, False-is-a-value and ''-clear :294-297, unknown key :315-317, clean list
split :321-322, nested non-clobber :325-342, enum 'yolo' :367-368, fallback
chain :380-381). Card probe 7 (unknown key, card :212) is fully covered by
test_gaps3's test_unknown_key_is_refused_before_io (load/save counters,
message, no file) and was REPLACED, per the accept clause, with the uncovered
list-kind composition at :279-287 of this slice. Every other probe survived
the comparison: the existing int/float tests assert flag+message only, on
single positive inputs, never count I/O, and nobody passes a bool, None, 0,
4.0, '4.0', '1e3', {}, NaN/+-inf, a case-variant enum or a list with blank or
non-text items to write() anywhere in the suite.

The final ten — denial/fail-closed first, then boundaries, then error paths.
Line numbers are this tip's, with the card's (51f4af3f) numbering in
parentheses; the test function bodies keep the card's probe order.
 1. :269            (card :244) bool for an int key refused by the
    `isinstance(value, bool)` term of the guard, not stored as 1/0. The
    source AGREES with the typed contract at this tip, so this stays a
    passing control, unmarked (the card's strict xfail applies only "if
    disagreement").  test_bool_for_an_int_key_is_refused
 2. :269-270        (card :241) +4.5 and -4.5 refused before any load or
    save.  test_fractional_float_refused_before_any_io
 3. :275-278        (card :248) enum: exact choice accepted; 'High', 'HIGH',
    'hi', 'high ' refused, no save.
    test_enum_key_accepts_exact_choice_and_refuses_variants
 4. :249-253        (card :225) coerced nested write changes only its dotted
    key, siblings survive, a False save is reported as False.
    test_coerced_nested_write_touches_only_its_key_and_reports_save_failure
 5. :231, :238-241  (card :215) None and '' clear; False and 0 are values.
    test_none_and_empty_string_clear_while_false_and_zero_are_values
 6. :269-274        (card :244) float 4.0 stored as the int 4; '4.0' refused.
    test_integer_valued_float_is_stored_as_int_and_string_float_is_refused
 7. :271-272        (card :244) huge Python int kept exactly; no float round
    trip, no new bound.  test_huge_python_int_is_preserved_exactly
 8. :279-287        (replaces card :212) list: comma/newline split, blank
    items dropped, non-text items refused.
    test_list_key_splits_text_and_drops_empty_items
 9. :269-274        (card :241) NaN and +-inf refused before int() can raise
    an escaping OverflowError.
    test_nan_and_infinity_are_refused_without_overflow
10. :271-274        (card :245) '1e3' and {} refused with the whole-number
    message; zero load, zero save.
    test_invalid_integer_forms_refused_without_partial_mutation

Isolation: same seams as T-1183. harness.Sandbox repoints the config root
into tmp_path before any entry; hooks.settings_path is repointed so the
cfgdir=None fallback can never reach a real ~/.claude; hooks._load/_save are
wrapped by counters that keep the real tmp-file behaviour. Every call passes
an explicit tmp_path cfgdir. No subprocess, no network, no environment read,
no real home, no sibling gap test imported, no skip markers.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from harness import Sandbox  # noqa: E402
from claude_sessions import ccsettings, hooks  # noqa: E402


@pytest.fixture
def acct(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    d = tmp_path / 'cfg'
    d.mkdir(exist_ok=True)
    monkeypatch.setattr(hooks, 'settings_path', str(d / 'settings.json'))
    return d


def _spy(monkeypatch):
    calls = {'load': 0, 'save': 0}
    real_load, real_save = hooks._load, hooks._save

    def load(cfgdir=None):
        calls['load'] += 1
        return real_load(cfgdir)

    def save(payload, cfgdir=None):
        calls['save'] += 1
        return real_save(payload, cfgdir)

    monkeypatch.setattr(hooks, '_load', load)
    monkeypatch.setattr(hooks, '_save', save)
    return calls


def _seed(acct, payload):
    text = json.dumps(payload)
    (acct / 'settings.json').write_text(text, encoding='utf-8')
    return text


def _raw(acct):
    return (acct / 'settings.json').read_text(encoding='utf-8')


def _file(acct):
    return json.loads(_raw(acct))


# ── card probe 1 (final rank 2) — denial: the fractional guard, both signs ───

def test_fractional_float_refused_before_any_io(acct, monkeypatch):
    """Branch :269-270 `isinstance(value, float) and not value.is_integer()`
    (card :241). Closest existing: test_gaps3 test_int_key_refuses_a_real_float
    hands one POSITIVE 4.5 to autoCompactWindow and asserts only the flag, so
    a version that loaded, saved the stale copy, then refused still passes it,
    and its positive-only input misses int(-4.5) == -4 (int() truncates toward
    zero, so only the negative half proves the guard, not a stray clamp).
    Catches: deleting the float term stores int(4.5)=4 and int(-4.5)=-4 and
    touches the file; here both signs are refused with zero load/save."""
    calls = _spy(monkeypatch)
    before = _seed(acct, {'alwaysThinkingEnabled': True})
    for bad in (4.5, -4.5):
        ok, msg = ccsettings.write('cleanupPeriodDays', bad, str(acct))
        assert not ok and msg == 'expected a whole number', bad
    assert calls == {'load': 0, 'save': 0}
    assert _raw(acct) == before


# ── card probe 2 (final rank 6) — boundary: 4.0 is an int, '4.0' is not ─────

def test_integer_valued_float_is_stored_as_int_and_string_float_is_refused(acct):
    """Branches :271-272 (card :244) and :273-274 (card :245). Closest
    existing: test_gaps3 test_int_key_refuses_fractions_and_non_numbers accepts
    only the plain string '4500'; nobody ever hands an int key a float. A
    mutation returning the float unchanged (`return True, value`) stores JSON
    4.0 and passes the whole current suite — so the type identity below pins
    that Claude Code parses an int. '4.0' must stay refused: an
    int(float(value)) 'fix' would accept it and break the type distinction
    the schema exists for (it would also swallow probe 10's '1e3')."""
    ok, msg = ccsettings.write('cleanupPeriodDays', 4.0, str(acct))
    assert ok, msg
    value = _file(acct)['cleanupPeriodDays']
    assert value == 4 and type(value) is int
    before = _raw(acct)
    ok, msg = ccsettings.write('cleanupPeriodDays', '4.0', str(acct))
    assert not ok and msg == 'expected a whole number'
    assert _raw(acct) == before


# ── card probe 3 (final rank 1) — denial: bool is not an int ─────────────────

def test_bool_for_an_int_key_is_refused(acct):
    """Branch :269 first term `isinstance(value, bool)` (card :244). Schema
    evidence: SCHEMA declares cleanupPeriodDays as kind 'int' (ccsettings.py:91),
    and the card's justified contract is that an int key refuses bool instead
    of storing 1/0. Compare-with-source (notes): at THIS tip the guard already
    refuses bool, so the source agrees with the premise — the card's strict
    xfail ("if disagreement") does not apply and, per the notes, a passing
    control stays unmarked. Catches: dropping the `isinstance(value, bool) or`
    term lets True/False fall to int() and store 1/0 (bool inherits from int),
    which silently rewrites a cleanup policy; both values must refuse and the
    seeded file must not move."""
    before = _seed(acct, {'cleanupPeriodDays': 7})
    for bad in (True, False):
        ok, _msg = ccsettings.write('cleanupPeriodDays', bad, str(acct))
        assert not ok, f'{bad!r} must not be stored for an int key'
    assert _raw(acct) == before


# ── card probe 4 (final rank 7) — boundary: no float round trip, no new bound ─

def test_huge_python_int_is_preserved_exactly(acct):
    """Branch :271-272 `return True, int(value)` (card :244) for an int beyond
    2**53. Closest existing: test_gaps3 writes only '4500'. A float round trip
    (`int(float(value))`) turns 10**30 into 1e+30 and loses digits, and an
    invented upper bound (a clamp or a refusal past some limit) refuses a
    value the schema never bounds — json serializes arbitrary precision, so
    either mutation fails on the byte-level check below."""
    big = 10 ** 30
    ok, msg = ccsettings.write('cleanupPeriodDays', big, str(acct))
    assert ok, msg
    value = _file(acct)['cleanupPeriodDays']
    assert value == big and type(value) is int
    assert str(big) in _raw(acct)


# ── card probe 5 (final rank 9) — error path: NaN/inf must not escape ────────

def test_nan_and_infinity_are_refused_without_overflow(acct, monkeypatch):
    """Branch :269-270 (card :241) as the ERROR-PATH half: nan.is_integer()
    and inf.is_integer() are False, so the guard refuses before int(inf) can
    raise OverflowError at :272 — and the handler at :273 catches only
    (TypeError, ValueError), so an escaped OverflowError is a crash, not the
    (False, message) contract. No existing test passes a non-finite float to
    any int key (test_clientstate.py never leaves clean values; the NaN/inf
    message at :299-301 belongs to the 'json' kind, not 'int'). Inverting the
    guard to accept only non-integers, or deleting it, fails here — int(inf)
    raises before any save."""
    calls = _spy(monkeypatch)
    before = _seed(acct, {'cleanupPeriodDays': 7})
    for bad in (float('nan'), float('inf'), float('-inf')):
        ok, msg = ccsettings.write('cleanupPeriodDays', bad, str(acct))
        assert not ok and msg == 'expected a whole number', bad
    assert calls == {'load': 0, 'save': 0}
    assert _raw(acct) == before


# ── card probe 6 (final rank 3) — denial: the enum is exact-membership ───────

def test_enum_key_accepts_exact_choice_and_refuses_variants(acct, monkeypatch):
    """Branch :275-278 `value in choices` (card :248). Closest existing:
    test_clientstate.py:270 already accepts the exact 'high' (that half is
    covered and doubles here as the seed), :367-368 and test_gaps3 refuse
    'yolo'/'turbo' — but every refused value there is neither a case variant
    nor a prefix, and none pins the saved bytes. A lenient mutation
    (`value.lower() in choices`, or startswith) stores 'High'/'hi', which
    Claude Code reads as a broken effortLevel at startup; 'high ' (trailing
    space) is the strip-mutation probe. Refusals must not load or save."""
    ok, msg = ccsettings.write('effortLevel', 'high', str(acct))
    assert ok, msg
    assert _file(acct)['effortLevel'] == 'high'
    calls = _spy(monkeypatch)
    before = _raw(acct)
    for bad in ('High', 'HIGH', 'hi', 'high '):
        ok, msg = ccsettings.write('effortLevel', bad, str(acct))
        assert not ok and msg.startswith('expected one of: low, medium'), bad
    assert calls == {'load': 0, 'save': 0}
    assert _raw(acct) == before


# ── card probe 7, REPLACED (final rank 8) — the unknown-key probe is covered ─

def test_list_key_splits_text_and_drops_empty_items(acct):
    """Branch :279-287 (replaces card :212: the unknown-key refusal is already
    pinned by test_gaps3 test_unknown_key_is_refused_before_io with load/save
    counters, so the accept clause says replace it — this composition is inside
    the same slice and unpinned). Closest existing: test_clientstate.py:321-322
    splits 'sonnet, opus\\nhaiku' and :380-381 a comma chain — both with only
    clean items, so the blank filter at :286 and the all-text check at
    :281-282 are unreached. Catches: deleting `if v` stores '' entries Claude
    Code parses as model ids; deleting the all() check stores the number 7.
    A refusal must leave the last good value in place."""
    ok, msg = ccsettings.write('fallbackModel', 'opus, sonnet\n\n haiku,,', str(acct))
    assert ok, msg
    assert _file(acct)['fallbackModel'] == ['opus', 'sonnet', 'haiku']
    ok, msg = ccsettings.write('fallbackModel', ['a', '', 'b'], str(acct))
    assert ok, msg
    assert _file(acct)['fallbackModel'] == ['a', 'b']
    ok, msg = ccsettings.write('fallbackModel', ['a', 7], str(acct))
    assert not ok and msg == 'expected a list of text items'
    assert _file(acct)['fallbackModel'] == ['a', 'b']


# ── card probe 8 (final rank 5) — fail-closed: clear means None/'' only ──────

def test_none_and_empty_string_clear_while_false_and_zero_are_values(acct):
    """Branches :231 (`value is not None and value != ''`) and :238
    (`coerced in (None, [], {})`) (card :215). Clearing means REMOVING, and
    False/absent mean different things to Claude Code (write()'s docstring).
    Closest existing: test_clientstate.py:294-297 sets False and clears with
    '' on a bool key — so None (never passed to write() anywhere in the
    suite) and the int key's 0 are unpinned. Widening either guard to
    `not value` makes False and 0 REMOVE the key instead of storing it, and
    only the None/0 assertions below notice. Also pins the exact
    'cleared X'/'already unset' messages at :240-241."""
    _seed(acct, {'cleanupPeriodDays': 7, 'axScreenReader': True})
    ok, msg = ccsettings.write('cleanupPeriodDays', None, str(acct))
    assert ok and msg == 'cleared cleanupPeriodDays'
    assert 'cleanupPeriodDays' not in _file(acct)
    ok, msg = ccsettings.write('cleanupPeriodDays', '', str(acct))
    assert ok and msg == 'already unset'
    ok, msg = ccsettings.write('axScreenReader', False, str(acct))
    assert ok, msg
    assert _file(acct)['axScreenReader'] is False
    ok, msg = ccsettings.write('cleanupPeriodDays', 0, str(acct))
    assert ok, msg
    assert _file(acct)['cleanupPeriodDays'] == 0


# ── card probe 9 (final rank 4) — fail-closed: nested set + the save result ──

def test_coerced_nested_write_touches_only_its_key_and_reports_save_failure(acct,
                                                                             monkeypatch):
    """Branches :249-253 (card :225): the _set_path call, the blocked guard and
    `return bool(hooks._save(...))` for the SET path, exercised through a dotted
    key. Closest existing: test_gaps3 test_a_failed_save_is_reported_not_claimed
    fails a save on the FLAT 'theme' key only, and test_clientstate.py:325-342
    nests but never fails a save — the composition (nested set keeps allow AND
    defaultMode AND a top-level key across the copy at _set_path, and a False
    save must never be reported as success at :253) is unpinned."""
    _seed(acct, {'permissions': {'allow': ['Bash(ls)'], 'defaultMode': 'plan'},
                 'alwaysThinkingEnabled': True})
    ok, msg = ccsettings.write('permissions.disableAutoMode', 'disable', str(acct))
    assert ok and msg == 'set permissions.disableAutoMode'
    got = _file(acct)
    assert got['permissions'] == {'allow': ['Bash(ls)'], 'defaultMode': 'plan',
                                  'disableAutoMode': 'disable'}
    assert got['alwaysThinkingEnabled'] is True
    monkeypatch.setattr(hooks, '_save', lambda payload, cfgdir=None: False)
    ok, msg = ccsettings.write('alwaysThinkingEnabled', False, str(acct))
    assert ok is False and msg == 'set alwaysThinkingEnabled'


# ── card probe 10 (final rank 10) — error path: int()'s two exception arms ───

def test_invalid_integer_forms_refused_without_partial_mutation(acct, monkeypatch):
    """Branch :273-274 `except (TypeError, ValueError)` (card :245). Closest
    existing: test_gaps3 test_int_key_refuses_fractions_and_non_numbers passes
    '4.5', 'soon', ['7'] — but never a dict (the TypeError arm with a mapping,
    the shape the 'json' keys tempt users with) and never a numeric-LOOKING
    string: '1e3' is exactly what int(float(value)) would start accepting, so
    this is the probe that keeps int() pure on the ValueError arm. It is also
    the only refusal in the suite that counts I/O on the int path: a version
    that loads, mutates the dict in memory, and only then refuses is caught
    by the zero counters and the byte-identical file."""
    calls = _spy(monkeypatch)
    before = _seed(acct, {'cleanupPeriodDays': 7})
    for bad in ('1e3', {}):
        ok, msg = ccsettings.write('cleanupPeriodDays', bad, str(acct))
        assert not ok and msg == 'expected a whole number', bad
    assert calls == {'load': 0, 'save': 0}
    assert _raw(acct) == before
