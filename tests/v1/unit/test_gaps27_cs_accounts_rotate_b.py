"""T-2049 — round-2 probes for claude_sessions/accounts.py, rotate.py, limit_hook.py and the account
selection in config.py (all_config_dirs, named_dirs, resolve_config_dir).

Earlier rounds own roster shapes, duplicate names, relative login dirs, control characters in names, refused
switch/remove saves, the latch file, NaN session data, threshold clamping, the offer stamp and the limit-hook
stdin cases. Nothing here repeats those.

Branches probed (source lines at worktree HEAD a8fa8836):
 1. accounts.py:49            `"accounts": null` makes opening a login row raise TypeError (strict xfail)
 2. accounts.py:352           a non-dict entry in accounts breaks the rename prompt (strict xfail)
 3. accounts.py:278           a non-dict entry in accounts breaks Add login (strict xfail)
 4. accounts.py:215-220       toggling rotation splits a string rotate_disabled into characters (strict xfail)
 5. accounts.py:204           a typed 'nan' or 'inf' threshold is written to the settings file (strict xfail)
 6. accounts.py:145-146       a NaN usage figure prints as 'nan%' in the login row (strict xfail)
 7. accounts.py:183           a NaN usage figure prints as 'nan%' in the rotation menu (strict xfail)
 8. rotate.py:185             a text usage figure raises from spent() and so from every candidate (strict xfail)
 9. rotate.py:440             state() passes NaN through; strict JSON rejects it (strict xfail)
10. accounts.py:312-317       the built-in default row cannot be switched to when an account is also named
                              'default' (strict xfail)
11. accounts.py:49, 352       a non-dict entry is skipped by the switch path (passes)
12. accounts.py:204           a typed number is saved as the float (passes)
13. accounts.py:215-220       toggling keeps unknown settings keys (passes)
14. rotate.py:185             an infinite usage figure counts as spent (passes)
15. accounts.py:137-148       a zero usage figure draws no tag (passes)
16. limit_hook.py:76-89       malformed, truncated, UTF-16 and unreadable stdin exit 0 quietly and latch nothing
                              (passes)

Fakes only: HOME, USERPROFILE, config.config_dir and config.settings_file point under tmp_path; the menu, prompts,
flash, the usage poller's token read and the quota reads are seamed. No account home, no credential file, no
subprocess, no network.
"""

import io
import json
import sys

import pytest

from claude_sessions import accounts, config, harnesses, jsonstore, limit_hook, quota, rotate, usage


@pytest.fixture
def home(monkeypatch, tmp_path):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('USERPROFILE', str(tmp_path))
    monkeypatch.setattr(config, '_USERPROFILE', str(tmp_path))
    monkeypatch.setattr(config, 'config_dir', str(tmp_path / '.claude'))
    settings = tmp_path / 'archeus.json'
    monkeypatch.setattr(config, 'settings_file', str(settings))
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    return settings


def _patch_ui(monkeypatch, texts=()):
    flashes, texts = [], list(texts)
    monkeypatch.setattr(accounts, 'flash', lambda m, ok=True, secs=0: flashes.append(m))
    monkeypatch.setattr(accounts, 'text_input', lambda *a, **k: texts.pop(0) if texts else None)
    monkeypatch.setattr(accounts, 'confirm', lambda *a, **k: False)
    monkeypatch.setattr(accounts, '_cls', lambda: None)
    monkeypatch.setattr(accounts, 'pause', lambda *a, **k: None)
    return flashes


def _menu(monkeypatch, answers):
    """Scripted ui.menu: returns the answers in order and keeps every entries list it was shown."""
    shown, seq = [], list(answers)

    def fake(entries, title, *a, **k):
        shown.append(list(entries))
        return seq.pop(0) if seq else None

    monkeypatch.setattr(accounts, 'menu', fake)
    return shown


def _state(rows=(), threshold=98.0, mode='ask'):
    return {'threshold': threshold, 'mode': mode, 'accounts': list(rows)}


def _row(name, resolved, pct=0.0, enabled=True):
    return {'name': name, 'resolved': resolved, 'pct': pct, 'enabled': enabled,
            'spent': False, 'signed_in': True, 'live': False}


def _write(home, obj):
    home.write_text(json.dumps(obj), encoding='utf-8')


def _strict(raw):
    def refuse(token):
        raise ValueError(f'non-JSON constant {token}')
    return json.loads(raw, parse_constant=refuse)


# ── login rows and the accounts list ─────────────────────────

@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: accounts.py:49 _claude_row iterates s.get("accounts", []); a file holding '
                          '"accounts": null (kept by config.py load_settings) raises TypeError on any login row')
def test_opening_a_login_row_survives_accounts_null(home, monkeypatch, tmp_path):
    _write(home, {'accounts': None})
    _patch_ui(monkeypatch)
    _menu(monkeypatch, ['cancel'])
    s = config.load_settings()
    assert s['accounts'] is None

    accounts._account_actions(s, 'work')


def test_switch_skips_a_string_entry_in_accounts(home, monkeypatch, tmp_path):
    """accounts.py:49 filters to dict rows, so a stray string beside a real login does not stop the switch."""
    acct = tmp_path / 'acct-w'
    s = {'accounts': ['stray-string', {'name': 'w', 'dir': str(acct)}]}
    config.save_settings(s)
    flashes = _patch_ui(monkeypatch)
    _menu(monkeypatch, ['switch'])

    accounts._account_actions(config.load_settings(), 'w')

    assert config.load_settings()['claude_config_dir'] == str(acct)
    assert flashes and 'Active account' in flashes[-1]


@pytest.mark.xfail(strict=True, raises=AttributeError,
               reason='defect: accounts.py:352 the rename prompt reads a.get("name") for every entry in '
                      'accounts, so one string entry raises AttributeError')
def test_rename_survives_a_string_entry_in_accounts(home, monkeypatch, tmp_path):
    s = {'accounts': ['stray-string', {'name': 'w', 'dir': str(tmp_path / 'acct-w')}]}
    flashes = _patch_ui(monkeypatch, texts=['renamed'])
    _menu(monkeypatch, ['rename'])

    accounts._account_actions(s, 'w')

    assert flashes and 'Renamed' in flashes[-1]


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: accounts.py:278 Add login reads a.get("name") for every entry in accounts; '
                          'one string entry raises AttributeError before anything is saved')
def test_add_login_survives_a_string_entry_in_accounts(home, monkeypatch, tmp_path):
    s = {'accounts': ['stray-string']}
    _patch_ui(monkeypatch, texts=['new', str(tmp_path / '.claude-new')])

    accounts._add_account(s)

    assert [a for a in config.load_settings()['accounts'] if isinstance(a, dict)
            and a.get('name') == 'new']


# ── rotation menu writes ─────────────────────────────────────

@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: accounts.py:215-220 the rotation toggle iterates s.get("rotate_disabled") '
                          'without a list check, so a string value is split into single characters and saved')
def test_toggling_a_login_keeps_a_string_disable_list_whole(home, monkeypatch, tmp_path):
    d = str(tmp_path / 'acct-w')
    _write(home, {'rotate_disabled': 'work'})
    monkeypatch.setattr(rotate, 'state', lambda: _state([_row('w', d)]))
    _patch_ui(monkeypatch)
    _menu(monkeypatch, [f'acct:{d}', 'back'])

    accounts._rotation_menu()

    assert config.load_settings()['rotate_disabled'] == [d]


def test_toggling_a_login_keeps_unknown_settings_keys(home, monkeypatch, tmp_path):
    d = str(tmp_path / 'acct-w')
    _write(home, {'rotate_disabled': [], 'my_note': {'keep': [1, 2]}})
    monkeypatch.setattr(rotate, 'state', lambda: _state([_row('w', d)]))
    _patch_ui(monkeypatch)
    _menu(monkeypatch, [f'acct:{d}', 'back'])

    accounts._rotation_menu()

    saved = config.load_settings()
    assert saved['rotate_disabled'] == [d]
    assert saved[config._UNKNOWN_KEYS] == {'my_note': {'keep': [1, 2]}}


@pytest.mark.parametrize('typed', ['nan', 'inf', '-inf'])
@pytest.mark.xfail(strict=True, raises=ValueError,
                   reason='defect: accounts.py:204 float() accepts nan and inf and save_settings writes them as '
                          'bare NaN / Infinity, which is not JSON; the threshold is only defaulted on read')
def test_a_non_finite_threshold_is_not_written_to_the_settings_file(home, monkeypatch, typed):
    monkeypatch.setattr(rotate, 'state', lambda: _state())
    _patch_ui(monkeypatch, texts=[typed])
    _menu(monkeypatch, ['__thr__', 'back'])

    accounts._rotation_menu()

    _strict(home.read_text(encoding='utf-8') if home.exists() else '{}')


def test_a_typed_threshold_is_saved_as_a_float(home, monkeypatch):
    monkeypatch.setattr(rotate, 'state', lambda: _state())
    _patch_ui(monkeypatch, texts=['75'])
    _menu(monkeypatch, ['__thr__', 'back'])

    accounts._rotation_menu()

    assert config.load_settings()['rotate_threshold'] == 75.0


# ── usage figures in the UI ──────────────────────────────────

def test_a_zero_usage_figure_draws_no_rotation_tag(home, monkeypatch, tmp_path):
    monkeypatch.setattr(rotate, 'used_pct', lambda d=None: 0.0)
    monkeypatch.setattr(rotate, 'is_enabled', lambda d=None: True)

    assert accounts._rotation_tag(str(tmp_path / 'w')) == ''


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: accounts.py:145-146 a NaN usage figure is truthy and formats as "nan%" '
                          'in the login row; neither the truthiness check nor the format guards it')
def test_a_nan_usage_figure_never_prints_as_a_percent(home, monkeypatch, tmp_path):
    monkeypatch.setattr(rotate, 'used_pct', lambda d=None: float('nan'))
    monkeypatch.setattr(rotate, 'is_enabled', lambda d=None: True)
    monkeypatch.setattr(rotate, 'spent', lambda d=None: False)

    assert 'nan' not in accounts._rotation_tag(str(tmp_path / 'w')).lower()


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: accounts.py:183 the rotation menu formats a.pct with :.0f, so a NaN pct '
                          'from rotate.state (rotate.py:440) is shown as "nan%"')
def test_a_nan_pct_in_the_rotation_menu_is_not_shown_as_nan(home, monkeypatch, tmp_path):
    d = str(tmp_path / 'w')
    monkeypatch.setattr(rotate, 'state', lambda: _state([_row('w', d, pct=float('nan'))]))
    _patch_ui(monkeypatch)
    shown = _menu(monkeypatch, ['back'])

    accounts._rotation_menu()

    labels = [lbl for lbl, v in shown[0] if isinstance(v, str) and v.startswith('acct:')]
    assert labels and not any('nan' in lbl.lower() for lbl in labels)


# ── rotation choice ──────────────────────────────────────────

@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: rotate.py:185 spent() compares used_pct() with >= and no type check; a text '
                          'usage figure raises TypeError, which escapes candidates() and elect() for the roster')
def test_a_text_usage_figure_does_not_raise_out_of_spent(home, monkeypatch, tmp_path):
    monkeypatch.setattr(quota, 'window_limited', lambda cfgdir=None: False)
    monkeypatch.setattr(quota, 'worst_window', lambda cfgdir=None: ('99', 'session', None))

    assert isinstance(rotate.spent(str(tmp_path / 'w')), bool)


def test_an_infinite_usage_figure_counts_as_spent(home, monkeypatch, tmp_path):
    monkeypatch.setattr(quota, 'window_limited', lambda cfgdir=None: False)
    monkeypatch.setattr(quota, 'worst_window', lambda cfgdir=None: (float('inf'), 'session', None))

    assert rotate.spent(str(tmp_path / 'w')) is True


@pytest.mark.xfail(strict=True, raises=ValueError,
               reason='defect: rotate.py:440 state() rounds a NaN pct and keeps it; gui.py:543 serialises it '
                      'with json.dumps, which emits a bare NaN that a browser JSON.parse rejects')
def test_state_stays_strict_json_when_an_account_reads_nan(home, monkeypatch, tmp_path):
    _write(home, {'accounts': [{'name': 'w', 'dir': str(tmp_path / 'acct-w')}]})
    monkeypatch.setattr(quota, 'worst_window', lambda cfgdir=None: (float('nan'), 'session', None))
    monkeypatch.setattr(quota, 'window_limited', lambda cfgdir=None: False)
    monkeypatch.setattr(quota, 'reason', lambda cfgdir=None: None)
    monkeypatch.setattr(quota, 'headroom', lambda exclude=None: [])
    monkeypatch.setattr(rotate, 'hook_installed', lambda: {})
    monkeypatch.setattr(rotate, 'recent', lambda limit=8: [])
    monkeypatch.setattr(usage, '_read_token', lambda d=None: None)

    json.dumps(rotate.state(), allow_nan=False)


# ── built-in default row ─────────────────────────────────────

@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: accounts.py:312-317 with an account also named "default" both rows get the '
                          'menu key of their dir, so the built-in row sends the key "" and _account_actions '
                          'reads it as an unknown login, not the default')
def test_the_default_row_switches_back_when_an_account_is_also_named_default(home, monkeypatch, tmp_path):
    acct_d = tmp_path / 'acct-d'
    config.save_settings({'claude_config_dir': str(acct_d),
                          'accounts': [{'name': 'default', 'dir': str(acct_d)}]})
    _patch_ui(monkeypatch)
    monkeypatch.setattr(accounts, '_rotation_tag', lambda d: '')
    monkeypatch.setattr(accounts, '_rotation_summary', lambda: 'off')
    shown = _menu(monkeypatch, ['back'])
    accounts._homes_menu(harnesses.DEFAULT)
    default_value = next(v for _lbl, v in shown[0] if v == 'acct:')
    _menu(monkeypatch, ['switch'])

    accounts._account_actions(config.load_settings(), default_value[len('acct:'):])

    assert config.load_settings()['claude_config_dir'] == ''


# ── limit hook stdin ─────────────────────────────────────────

class _Stdin:
    def __init__(self, raw):
        self.buffer = io.BytesIO(raw) if isinstance(raw, bytes) else raw


class _Unreadable:
    def read(self, *a):
        raise OSError('stdin closed')


@pytest.mark.parametrize('raw', [
    b'{"session_id": "a", "cwd"',
    b'\xff\xfe\x00{\x00}\x00',
    '{"cwd": "x"}'.encode('utf-16'),
    b'',
    'not json at all'.encode('utf-8'),
    'NaN'.encode('utf-8'),
], ids=['truncated', 'utf16-bom-garbage', 'utf16-valid', 'empty', 'plain-text', 'bare-nan'])
def test_limit_hook_exits_quietly_on_malformed_stdin_and_latches_nothing(monkeypatch, capsys, raw):
    latched = []
    monkeypatch.setattr(quota, 'note_limit', lambda *a, **k: latched.append(a))
    monkeypatch.setattr(sys, 'stdin', _Stdin(raw))

    assert limit_hook.main() == 0
    assert capsys.readouterr().out == ''
    assert latched == []


def test_limit_hook_exits_quietly_when_stdin_cannot_be_read(monkeypatch, capsys):
    latched = []
    monkeypatch.setattr(quota, 'note_limit', lambda *a, **k: latched.append(a))
    monkeypatch.setattr(sys, 'stdin', _Stdin(_Unreadable()))

    assert limit_hook.main() == 0
    assert capsys.readouterr().out == ''
    assert latched == []
