import os
import threading
from types import SimpleNamespace

from claude_sessions import config as _c
from claude_sessions import hooks, usage
from claude_sessions import worktrees as w


def test_a_poller_from_an_earlier_start_exits_instead_of_polling(monkeypatch):
    calls = []
    monkeypatch.setattr(usage, '_targets', lambda: [('a', 'da'), ('b', 'db')])
    monkeypatch.setattr(usage, '_poll_account', lambda name, d, active: calls.append(name) or True)
    monkeypatch.setattr(usage, '_stop', threading.Event())
    monkeypatch.setattr(usage, '_gen', 5)
    usage._background(4)
    assert calls == []


def test_uninstall_reads_the_worklog_events_under_the_settings_lock(monkeypatch):
    held = []
    doc = {'hooks': {'SessionEnd': [{'hooks': [{'type': 'command', 'timeout': 10,
                       'command': hooks._worklog_hook_command()}]}]}}
    monkeypatch.setattr(hooks, '_load', lambda cfgdir=None: held.append(_c.SETTINGS_EDIT._is_owned()) or doc)
    monkeypatch.setattr(hooks, '_save', lambda d, cfgdir=None: True)
    monkeypatch.setattr(hooks, '_unreadable', lambda cfgdir=None: False)
    hooks.uninstall_worklog_hook(cfgdir='synthetic-cfg')
    assert held and all(held)


def test_install_removes_a_stale_stop_entry_left_by_an_older_build(monkeypatch):
    stale = {'hooks': [{'type': 'command', 'timeout': 10, 'command': hooks._worklog_hook_command()}]}
    doc = {'hooks': {'Stop': [stale]}}
    monkeypatch.setattr(hooks, '_load', lambda cfgdir=None: doc)
    monkeypatch.setattr(hooks, '_save', lambda d, cfgdir=None: True)
    monkeypatch.setattr(hooks, '_unreadable', lambda cfgdir=None: False)
    assert hooks.install_worklog_hook(cfgdir='synthetic-cfg') is True
    assert 'Stop' not in doc['hooks']
    assert set(doc['hooks']) >= {'SessionStart', 'SessionEnd'}


def test_merge_rollback_runs_when_the_project_is_a_subfolder_of_the_repo(monkeypatch, tmp_path):
    repo = tmp_path / 'repo'
    (repo / '.git').mkdir(parents=True)
    sub = repo / 'app'
    sub.mkdir()
    calls = []

    def fake_git(args, cwd, timeout=15):
        calls.append(args)
        if args[:2] == ['merge', '--no-ff']:
            (repo / '.git' / 'MERGE_HEAD').write_text('abc\n')
            return None
        if args[0] == 'rev-parse':
            return 'abc\n'
        return ''

    monkeypatch.setattr(w, '_git', fake_git)
    ok, _msg = w.merge_into_main(str(sub), 'feature')
    assert ok is False
    assert ['merge', '--abort'] in calls


def test_create_project_expands_a_home_path_typed_in_the_tui(monkeypatch):
    from archeus.cli.tui import screens
    seen = []
    acts = {}

    class Doc:
        title = ''

        def __getattr__(self, name):
            return lambda *a, **k: None

        def load(self, *a, **k):
            return {'projects': []}

        def act(self, key, label, group, fn, **k):
            acts[key] = fn

    app = SimpleNamespace(route={}, ui={}, st=SimpleNamespace(paint=lambda *a, **k: ''),
                          core=SimpleNamespace(post=lambda path, body: seen.append(body)))
    screens.world(app, Doc())
    acts['N']('key-1', {'name': 'p', 'path': '~/work'})
    assert seen[0]['root_paths'] == [os.path.expanduser('~/work')]
