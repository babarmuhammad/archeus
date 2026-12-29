"""R52 owner decisions (fyq228): probes for the findings that had no probe.

A probe flips to a plain test in the fix commit that lands its guard.
"""
import json
from types import SimpleNamespace

import pytest

from claude_sessions import config, loops, memory, proc, quota, rotate, hooks


def test_loop_run_is_turn_capped_under_accept_edits(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(config, 'get_claude_exe', lambda: 'C:/bin/claude.exe')
    monkeypatch.setattr(config, 'account_env', lambda *a, **k: {})
    monkeypatch.setattr(memory, '_budget_args', lambda: [])
    monkeypatch.setattr(quota, 'preflight', lambda args, env=None: ({}, ''))
    monkeypatch.setattr(proc, 'run', lambda argv, **kw: calls.append((list(argv), kw))
                        or SimpleNamespace(stdout='', stderr='', returncode=0))
    row = loops.record(str(tmp_path), 'enc', str(tmp_path), '15m', 'check CI', 0,
                       name='alpha', kind='schedule', perm='acceptEdits')
    loops._run_claude(row)
    argv, _kw = calls[0]
    assert '--max-turns' in argv, 'no --max-turns on an unattended loop'


def test_offer_refuses_when_the_stamp_cannot_be_written(monkeypatch):
    seen = []
    monkeypatch.setattr(rotate, 'enabled', lambda: True)
    monkeypatch.setattr(rotate, 'next_account', lambda exclude=None: 'acct2')
    monkeypatch.setattr(rotate, 'name_of', lambda cfgdir=None: 'acct1')
    monkeypatch.setattr(rotate, 'recently_offered', lambda sid: False)
    monkeypatch.setattr(rotate, 'hands_off', lambda: False)
    monkeypatch.setattr(rotate, '_notify', lambda *a, **k: seen.append(a))
    monkeypatch.setattr(rotate, '_log', lambda *a, **k: None)
    monkeypatch.setattr(quota, 'mark_offered', lambda sid: False)
    assert rotate.offer('', '', 'sid-x') == (False, 'could not stamp the offer')
    assert seen == [], 'the user was notified about an offer that was never recorded'


def test_purge_keeps_a_user_hook_archeus_did_not_write(tmp_path, monkeypatch):
    monkeypatch.setattr(hooks, 'flash', lambda *a, **k: None)
    monkeypatch.setattr(hooks, 'confirm', lambda *a, **k: True)
    user = {'type': 'command', 'command': 'ruff check .'}
    (tmp_path / 'settings.json').write_text(json.dumps(
        {'hooks': {'PreToolUse': [{'matcher': 'Bash', 'hooks': [user]}]}}), encoding='utf-8')
    hooks._purge_legacy(str(tmp_path))
    kept = json.loads((tmp_path / 'settings.json').read_text(encoding='utf-8'))
    assert kept['hooks']['PreToolUse'] == [{'matcher': 'Bash', 'hooks': [user]}]


def test_non_dict_project_defaults_is_ignored():
    from claude_sessions import main
    assert main.project_defaults_of({'project_defaults': ['x']}, 'enc') == {}
    assert main.project_defaults_of({'project_defaults': {'enc': 'x'}}, 'enc') == {}
