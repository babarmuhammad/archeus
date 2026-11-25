"""T-1280: claude_sessions/automode.py lines 45-143 at tip 6bbd3b44 — the CLI
runner `_run`, the account `autoMode` block and the `permissions.defaultMode`
delegation. These are SELECTED PROBES, not measured coverage.

This checkout numbers the same slice at claude_sessions/automode.py:43-152
(card line -> this file), so every line cited below is the line as numbered
HERE: 53->55, 58->59, 62->63-65, 88->89, 101->101-104, 117->124-125,
119->128/136, 123->132, 128->137-138, 143->152.

Final ten probes, denial/fail-closed first, then boundaries, then error paths,
each with the source branch whose removal/inversion its assertion catches:

1. :124-125 (card 117) malformed non-dict `autoMode` refuses BEFORE any write,
   and `dict(cur or {})` must not raise for the shapes a settings.json can hold.
   Catches: dropping the guard, or inverting `not isinstance(cur, dict)`.
2. :137-138 (card 128) `hooks._save` returning False is a refusal; the success
   message never appears, and the explicit cfgdir reaches both `_load` and `_save`.
   Catches: `ok = True`, or `_save(s)` without cfgdir.
3. :152 (card 143) `set_default_mode` delegates enum validation and sibling
   preservation to `ccsettings.write`, for the EXACT account asked for.
   Catches: dropping/altering the key, the value or the cfgdir argument, or
   answering for itself instead of returning ccsettings' verdict.
4. :54-55 (card 53) no executable means no `proc.run` and no settings write.
   Catches: removing the `if not exe` bail-out.
5. :60-65 (card 62) a None result is its own refusal and a nonzero result never
   parses as success; stderr wins over stdout, cut at 400 characters.
   Catches: `if r is None:` inverted, the returncode test inverted, the cut removed.
6. :132 (card 123) duplicate/whitespace/`$defaults` inputs leave exactly ONE
   leading sentinel and the soft_deny/hard_deny/allow siblings untouched.
   Catches: sentinel dropped from the front, de-dup removed, siblings rebuilt.
7. :128/:136 (card 119) clearing removes ONLY `environment`; non-empty autoMode
   siblings stay, an emptied section is removed rather than left as `{}`.
   Catches: `am.pop('environment', None)` neutered, or `s.pop('autoMode', None)`
   replaced by `s['autoMode'] = am` (an empty husk that still reads as configured).
8. :101-104 (card 101) a non-list `environment` reads as [] and scalars inside a
   valid list stringify without any content being evaluated; a non-dict autoMode
   reads as [] instead of raising.
   Catches: the `isinstance(env, list)` guard inverted/removed, `str()` dropped.
9. :59 (card 58) exact argv, cfgdir override, fixed 25 s timeout, and the CLI
   environment as an ALLOW-LIST: a synthetic unrelated secret in the parent
   environment must not be forwarded (:56 copies all of os.environ today, so
   that assertion is kept as a strict xfail instead of being weakened).
   Catches: argv reordering, `env['CLAUDE_CONFIG_DIR']` override dropped,
   `timeout=_TIMEOUT` replaced, and the whole-environment copy at :56.
10. :89 (card 88) `reset` sends `--yes` for the requested account only, touches
    no settings file itself (managed/project settings stay as they are), and a
    non-JSON success line is accepted as the source document.
    Catches: `extra=('--yes',)` dropped, `--yes` leaking into the read-only subs,
    cfgdir not reaching `_run`, or the non-JSON fallback reinterpreted as failure.

Seams: `_claude`, `proc.run`, `hooks._load/_save/_unreadable` and
`ccsettings.write` are faked here, and `automode.os.environ` is a synthetic
mapping. No subprocess, no real HOME/APPDATA read, no real settings.json, no
CLI, no network.
"""

import copy
import os
from types import SimpleNamespace

import pytest

from claude_sessions import automode, ccsettings, hooks, proc


@pytest.fixture
def settings(monkeypatch):
    """Fake account store keyed by cfgdir; records which account was touched."""
    store = {}
    saves = []
    loads = []
    state = SimpleNamespace(store=store, saves=saves, loads=loads, save_ok=True)

    def load(cfgdir=None):
        loads.append(cfgdir)
        return copy.deepcopy(store.get(cfgdir, {}))

    def save(d, cfgdir=None):
        saves.append(cfgdir)
        if state.save_ok:
            store[cfgdir] = copy.deepcopy(d)
        return state.save_ok

    monkeypatch.setattr(hooks, '_load', load)
    monkeypatch.setattr(hooks, '_save', save)
    # keeps ccsettings.write away from any real path/credential lookup
    monkeypatch.setattr(hooks, '_unreadable', lambda cfgdir=None: False)
    return state


@pytest.fixture
def runs(monkeypatch):
    """Fake `claude auto-mode <sub>`: argv, env and timeout are recorded, never run."""
    calls = []
    reply = {'value': SimpleNamespace(returncode=0, stdout='{}', stderr='')}

    def run(args, env=None, timeout=None, **kw):
        calls.append({'args': list(args), 'env': env, 'timeout': timeout})
        return reply['value']

    monkeypatch.setattr(automode, '_claude', lambda: '/fake/claude')
    monkeypatch.setattr(proc, 'run', run)
    return SimpleNamespace(calls=calls, reply=reply)


@pytest.fixture
def fake_environ(monkeypatch):
    """`automode.os.environ` -> synthetic mapping; the real environment is not read."""
    environ = {'PATH': '/fake/bin',
               'COMSPEC': '/fake/cmd',
               'CLAUDE_CONFIG_DIR': '/real/user/home/.claude',
               'SYNTHETIC_UNRELATED_SECRET': 'synthetic-value-not-for-the-cli'}

    class _Shim:
        def __getattr__(self, name):
            return getattr(os, name)

    shim = _Shim()
    shim.environ = environ
    monkeypatch.setattr(automode, 'os', shim)
    return environ


# ── denial / fail-closed first ───────────────────────────────────────────────

def test_non_dict_auto_mode_refuses_without_saving(settings):
    """:124-125 — a malformed autoMode blocks the write instead of replacing it."""
    for bad in ('oops', ['a', 'b'], 7, True):
        settings.store['acct'] = {'autoMode': bad, 'model': 'keep'}
        ok, msg = automode.set_environment(['a'], 'acct')
        assert ok is False
        assert 'not an object' in msg
        assert settings.saves == [], bad                      # nothing was written
        assert settings.store['acct'] == {'autoMode': bad, 'model': 'keep'}, bad


def test_save_failure_is_a_refusal_and_cfgdir_is_forwarded(settings):
    """:137-138 — a False save is never reported as a save, and the account is honoured."""
    settings.save_ok = False
    ok, msg = automode.set_environment(['a'], 'explicit-acct')
    assert ok is False
    assert 'saved' not in msg
    assert settings.loads == ['explicit-acct']
    assert settings.saves == ['explicit-acct']
    assert 'explicit-acct' not in settings.store              # no partial state either


def test_default_mode_delegates_to_ccsettings_and_keeps_rules(settings):
    """:152 (card 143) — enum validation and siblings survive via the real editor."""
    settings.store['acct'] = {'permissions': {'allow': ['Bash(ls)'], 'defaultMode': 'default'}}
    ok, _ = automode.set_default_mode('auto', 'acct')
    assert ok
    assert settings.store['acct']['permissions'] == {'allow': ['Bash(ls)'], 'defaultMode': 'auto'}
    before = copy.deepcopy(settings.store['acct'])
    assert automode.set_default_mode('turbo', 'acct')[0] is False
    assert settings.store['acct'] == before
    assert settings.saves == ['acct']                          # only the asked-for account


def test_default_mode_delegation_passes_the_exact_account_to_ccsettings(monkeypatch):
    """:152 — nothing is normalised or answered locally: ccsettings gets key/value/account."""
    calls = []

    def write(key, value, cfgdir=None):
        calls.append((key, value, cfgdir))
        return False, 'refused by the typed editor'

    monkeypatch.setattr(ccsettings, 'write', write)
    assert automode.set_default_mode('acceptEdits', 'acct-two') == \
        (False, 'refused by the typed editor')
    assert calls == [('permissions.defaultMode', 'acceptEdits', 'acct-two')]
    automode.set_default_mode('', None)                        # clearing is delegated too
    assert calls[1] == ('permissions.defaultMode', '', None)


def test_missing_executable_runs_nothing_and_writes_nothing(settings, runs, monkeypatch):
    """:54-55 — no claude.exe: refusal, no process, no settings write, for every sub."""
    monkeypatch.setattr(automode, '_claude', lambda: None)
    assert automode.reset('acct') == (False, 'claude.exe not found')
    assert automode.config_json('acct') == (False, 'claude.exe not found')
    assert automode.defaults_json('acct') == (False, 'claude.exe not found')
    assert runs.calls == []
    assert settings.saves == []
    assert settings.loads == []


def test_nonzero_result_falls_back_to_bounded_text_and_none_is_refused(runs):
    """:60-65 — None is its own refusal; a nonzero exit never parses as success."""
    runs.reply['value'] = SimpleNamespace(returncode=2, stdout='{"ok": true}\n', stderr='')
    ok, msg = automode.config_json('acct')
    assert ok is False
    assert msg == '{"ok": true}'

    runs.reply['value'] = SimpleNamespace(returncode=2, stdout='', stderr='e' * 900)
    ok, msg = automode.config_json('acct')
    assert ok is False
    assert msg == 'e' * 400

    runs.reply['value'] = None
    assert automode.config_json('acct') == (False, 'auto-mode config did not complete')
    assert automode.reset('acct') == (False, 'auto-mode reset did not complete')


# ── boundaries ───────────────────────────────────────────────────────────────

def test_environment_keeps_one_leading_sentinel_and_sibling_rules(settings):
    """:132 — exactly one leading sentinel however the caller spells the input."""
    settings.store['acct'] = {'autoMode': {'environment': ['$defaults', 'old'],
                                           'soft_deny': ['$defaults', 'x'],
                                           'hard_deny': ['$defaults', 'z'], 'allow': ['y']}}
    ok, _ = automode.set_environment(['  $defaults ', ' a ', '', 'a', '$defaults', '\tb\n'], 'acct')
    assert ok
    am = settings.store['acct']['autoMode']
    assert am['environment'] == ['$defaults', 'a', 'b']        # one sentinel, deduped, stripped
    assert am['soft_deny'] == ['$defaults', 'x']               # siblings kept as they were
    assert am['hard_deny'] == ['$defaults', 'z']
    assert am['allow'] == ['y']


def test_clearing_entries_removes_only_environment(settings):
    """:128/:136 — clearing drops only `environment`, and an empty section goes away."""
    settings.store['acct'] = {'autoMode': {'environment': ['$defaults', 'a'], 'allow': ['y']},
                              'model': 'keep'}
    assert automode.set_environment([], 'acct')[0]
    assert settings.store['acct'] == {'autoMode': {'allow': ['y']}, 'model': 'keep'}

    settings.store['acct'] = {'autoMode': {'environment': ['$defaults', 'a']}}
    assert automode.set_environment([], 'acct')[0]
    assert 'autoMode' not in settings.store['acct']            # no empty husk left behind


def test_non_list_environment_is_empty_and_scalars_are_stringified(settings):
    """:101-104 — a non-list reads as [], scalars stringify, content is never evaluated."""
    settings.store['bad'] = {'autoMode': {'environment': 'not-a-list'}}
    assert automode.environment('bad') == []
    settings.store['ok'] = {'autoMode': {'environment': ['a', 1, None, True]}}
    assert automode.environment('ok') == ['a', '1', 'None', 'True']
    for bad in ('oops', ['a'], 5):
        settings.store['weird'] = {'autoMode': bad}
        assert automode.environment('weird') == []             # :101-102, no AttributeError


# ── error paths / the CLI call itself ────────────────────────────────────────

def test_argv_cfgdir_and_timeout_are_fixed(runs):
    """:59 — exact argv, the cfgdir override and the fixed timeout."""
    runs.reply['value'] = SimpleNamespace(returncode=0, stdout='{"rules": []}', stderr='')
    ok, data = automode.config_json('explicit-acct')
    assert ok and data == {'rules': []}
    call = runs.calls[0]
    assert call['args'] == ['/fake/claude', 'auto-mode', 'config']
    assert call['env']['CLAUDE_CONFIG_DIR'] == 'explicit-acct'
    assert call['timeout'] == automode._TIMEOUT == 25


@pytest.mark.xfail(strict=True,
                   reason="defect: _run copies the ENTIRE parent environment for the CLI "
                          "(claude_sessions/automode.py:56) instead of building an "
                          "allow-list, so unrelated secrets reach claude.exe")
def test_cli_environment_is_an_allow_list_without_unrelated_secrets(runs, fake_environ):
    """:56-59 — the CLI gets a named allow-list plus CLAUDE_CONFIG_DIR, nothing else."""
    runs.reply['value'] = SimpleNamespace(returncode=0, stdout='{}', stderr='')
    ok, _ = automode.defaults_json('explicit-acct')
    assert ok
    env = runs.calls[0]['env']
    assert env['CLAUDE_CONFIG_DIR'] == 'explicit-acct'          # :57-58 wins over the stale one
    assert 'SYNTHETIC_UNRELATED_SECRET' not in env
    assert set(env) <= {'PATH', 'COMSPEC', 'CLAUDE_CONFIG_DIR'}


def test_reset_sends_yes_only_for_the_requested_account(runs, settings):
    """:89 — --yes for reset only, for that account only, with no settings edit."""
    runs.reply['value'] = SimpleNamespace(returncode=0, stdout='Removed autoMode settings\n',
                                          stderr='')
    ok, msg = automode.reset('explicit-acct')
    assert (ok, msg) == (True, 'Removed autoMode settings')    # plain text, not JSON
    call = runs.calls[0]
    assert call['args'] == ['/fake/claude', 'auto-mode', 'reset', '--yes']
    assert call['env']['CLAUDE_CONFIG_DIR'] == 'explicit-acct'
    assert settings.saves == [] and settings.loads == []        # nothing read or rewritten here

    automode.config_json('explicit-acct')
    assert '--yes' not in runs.calls[1]['args']                 # reads are never auto-confirmed
