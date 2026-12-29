"""T-9133 F2, T-9292 F3/F4 (provision.py), T-9130 F7 (health.py), T-9131 F9 (mcp.py).

Every test points ARCHEUS_HOME and CLAUDE_CONFIG_DIR at tmp_path before it
touches a config, so none of them can reach a real account home.
"""

import json
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from claude_sessions import config as cfg
from claude_sessions import health
from claude_sessions import hooks
from claude_sessions import mcp as mcp_mod
from claude_sessions import provision
from claude_sessions import proc
from claude_sessions import store


@pytest.fixture(autouse=True)
def _isolated_homes(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-default'))


def _two_accounts(monkeypatch, tmp_path):
    a, b = tmp_path / 'acct-a', tmp_path / 'acct-b'
    a.mkdir()
    b.mkdir()
    monkeypatch.setattr(hooks, 'account_dirs', lambda: [('a', str(a)), ('b', str(b))])
    return a, b


def _write_hooks(d, command):
    (d / 'settings.json').write_text(json.dumps({'hooks': {'Stop': [
        {'hooks': [{'type': 'command', 'command': command}]}]}}), encoding='utf-8')


# ── provision.report: hook command text is printed raw (T-9292 F3) ──

def test_report_hook_line_has_no_escape_sequence():
    row = {'name': 'acct', 'dir': '',
           'have': {'marketplaces': 0, 'plugins': 0, 'hooks': 0, 'agents': 0,
                    'skills': 0, 'statusline': False, 'claude_md': False},
           'missing': {'marketplaces': [], 'plugins': [], 'hooks': ['Stop evil\x1b[2J\x1b]0;x\x07 cmd'],
                       'agents': [], 'skills': [], 'statusline': False, 'claude_md': False},
           'todo': 1}
    text = '\n'.join(provision.report({'accounts': [row], 'clean': False}))
    assert '\x1b' not in text and '\x07' not in text
    assert 'Stop evil' in text and 'cmd' in text


# ── provision.apply: zero hooks to add reported as OK (T-9133 F2) ──

def test_apply_hooks_already_present_is_not_reported_ok(monkeypatch, tmp_path):
    a, b = _two_accounts(monkeypatch, tmp_path)
    _write_hooks(a, 'echo one')
    d = provision.diff()
    assert d['accounts'][1]['missing']['hooks'], 'precondition: b misses the hook'
    _write_hooks(b, 'echo one')          # b gains it between diff and apply
    done = provision.apply(d, kinds=('hooks',))
    assert not [s for s in done if s[0] == 'b' and s[1] == 'hooks' and s[3]], done


# ── provision.apply: symlinked CLAUDE.md fanned out to every account (T-9292 F4) ──

def test_symlinked_claude_md_is_not_fanned_out(monkeypatch, tmp_path):
    # this machine cannot create symlinks (WinError 1314), so the link is simulated
    a, b = _two_accounts(monkeypatch, tmp_path)
    (a / 'CLAUDE.md').write_text('TOP SECRET INSTRUCTIONS', encoding='utf-8')
    link = os.path.normcase(str(a / 'CLAUDE.md'))
    real_islink = os.path.islink
    monkeypatch.setattr(os.path, 'islink',
                        lambda p: os.path.normcase(str(p)) == link or real_islink(p))
    provision.apply(provision.diff(), kinds=('claude_md',))
    assert not (b / 'CLAUDE.md').exists()


# ── health.append_session_log: RMW without lock, non-atomic final write (T-9130 F7) ──

def test_session_log_write_is_atomic_and_locked(monkeypatch, tmp_path):
    monkeypatch.setattr(health, 'SESSION_LOG', os.path.join('.archeus', 'session-log.md'))
    proj = tmp_path / 'proj'
    proj.mkdir()
    jsonl = tmp_path / 'sid.jsonl'
    jsonl.write_text('{}\n', encoding='utf-8')
    from claude_sessions import sessions
    monkeypatch.setattr(store, 'transcript_path', lambda folder, sid: str(jsonl))
    monkeypatch.setattr(sessions, 'get_session_info', lambda p: ('goal', 1))
    monkeypatch.setattr(sessions, 'session_changed_files', lambda p: [])
    events = []

    class Lock:
        def __init__(self, path, **kw):
            self.path = path

        def __enter__(self):
            events.append(('lock', self.path))

        def __exit__(self, *exc):
            events.append(('unlock', self.path))

    monkeypatch.setattr(proc, 'file_lock', Lock)
    real_write = cfg.write_atomic

    def spy_write(path, text, mode=None):
        events.append(('write', path))
        return real_write(path, text)

    monkeypatch.setattr(cfg, 'write_atomic', spy_write)
    assert health.append_session_log(str(proj), str(tmp_path), 'abcdef1234567890') is True
    target = str(proj / '.archeus' / 'session-log.md')
    assert ('write', target) in events, events
    assert ('lock', target + '.lock') == events[0], events
    assert events[-1] == ('unlock', target + '.lock'), events


# ── mcp status cache not busted after add/remove (T-9131 F9) ──

def _mcp_stub(monkeypatch, listing):
    monkeypatch.setattr(mcp_mod, '_status_cache', {})
    monkeypatch.setattr(mcp_mod, 'get_claude_exe', lambda: 'claude.exe')
    state = {'servers': listing}

    def fake_run(argv, env=None, timeout=None, **kw):
        if 'list' in argv:
            text = ''.join('%s: x - ✔ Connected\n' % s for s in state['servers'])
            return SimpleNamespace(stdout=text, stderr='', returncode=0)
        state['servers'] = state['servers'] + [argv[-1]]
        return SimpleNamespace(stdout='', stderr='', returncode=0)

    monkeypatch.setattr(proc, 'run', fake_run)
    return state


def test_mcp_add_then_list_shows_server(monkeypatch):
    _mcp_stub(monkeypatch, ['alpha'])
    assert [n for n, _s in mcp_mod.get_mcp_status()] == ['alpha']
    mcp_mod.mcp_cli(['add', '-s', 'user', '-t', 'stdio', 'beta', '--', 'npx', 'beta'])
    assert 'beta' in [n for n, _s in mcp_mod.get_mcp_status()]


def test_mcp_tui_remove_then_list_drops_server(monkeypatch):
    state = _mcp_stub(monkeypatch, ['alpha', 'beta'])
    assert 'beta' in [n for n, _s in mcp_mod.get_mcp_status()]
    monkeypatch.setattr(mcp_mod, 'run_with_progress',
                        lambda argv, *a, **k: (state.update(servers=['alpha']) or 'ok', False))
    mcp_mod._mcp_run(['remove', 'beta', '-s', 'user'], 'Removing beta...')
    assert [n for n, _s in mcp_mod.get_mcp_status()] == ['alpha']
