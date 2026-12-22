import logging
import os
import posixpath
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools'))


def test_every_e_stop_reader_treats_a_dangling_sentinel_as_armed(monkeypatch):
    from archeus.core import runtime
    from archeus.core.application import authorization
    from archeus.infra import paths
    from archeus.node.local import LocalNode
    sentinel = paths.stop_sentinel()
    real_exists, real_lexists = os.path.exists, os.path.lexists
    monkeypatch.setattr(os.path, 'exists',
                        lambda p: False if p == sentinel else real_exists(p))
    monkeypatch.setattr(os.path, 'lexists',
                        lambda p: True if p == sentinel else real_lexists(p))
    assert authorization.estop_armed()
    assert runtime.paths_disarmed()
    assert LocalNode.disarmed()


@pytest.mark.parametrize('root', ['~/work', 'work/app'])
def test_create_project_refuses_a_root_that_is_not_absolute_without_expanding_it(root):
    from archeus.core.application import world
    with pytest.raises(ValueError, match='not absolute'):
        world.create_project(None, actor=None, name='p', root_paths=[root])


def test_read_only_uri_is_built_by_the_connection_module():
    from archeus.infra.db import connection
    uri = connection.read_only_uri(str(Path(__file__).resolve()))
    assert uri.startswith('file:///') and uri.endswith('?mode=ro')


@pytest.mark.skipif(os.name != 'nt', reason='UNC paths are a Windows form')
def test_read_only_connections_open_a_unc_home_with_four_slashes(monkeypatch):
    from archeus.infra.db import connection
    seen = []

    def fake_connect(target, **_kw):
        seen.append(target)
        raise RuntimeError('stop')

    monkeypatch.setattr(connection.sqlite3, 'connect', fake_connect)
    unc = r'\\nas\profiles\me\archeus.db'
    with pytest.raises(RuntimeError):
        connection.inspect(unc)
    with pytest.raises(RuntimeError):
        connection.connect(unc, readonly=True)
    assert seen == [connection.read_only_uri(unc)] * 2
    assert seen[0].startswith('file:////nas/profiles/')


def test_a_denial_lost_to_a_busy_lock_is_logged(monkeypatch, tmp_path, caplog):
    from claude_sessions import automode, store
    monkeypatch.setattr(store, 'workdir', lambda _p: str(tmp_path))

    def busy(*_a, **_kw):
        raise TimeoutError('lock busy')

    monkeypatch.setattr(automode.proc, 'file_lock', busy)
    with caplog.at_level(logging.WARNING, logger='archeus'):
        assert automode.record(str(tmp_path), 'Bash', 'ls', 'why') is False
    assert any('denial not recorded' in r.getMessage() for r in caplog.records)


def test_append_ledger_writes_under_the_module_append_lock(monkeypatch, tmp_path):
    from archeus.node import isolation

    class SpyLock:
        def __init__(self):
            self.entered = 0

        def __enter__(self):
            self.entered += 1

        def __exit__(self, *_a):
            return False

    lock = SpyLock()
    monkeypatch.setattr(isolation, '_APPEND_LOCK', lock, raising=False)
    monkeypatch.setattr(isolation, 'isolation_dir', lambda: str(tmp_path))
    monkeypatch.setattr(isolation, 'quarantine_log', lambda: str(tmp_path / 'q.jsonl'))
    isolation._append_ledger('{}\n')
    assert lock.entered == 1


def test_generated_sources_are_staged_with_normal_permissions(monkeypatch, tmp_path):
    import gen_ui
    target = tmp_path / 'out.ts'
    monkeypatch.setattr(gen_ui, 'ROOT', str(tmp_path))
    monkeypatch.setattr(gen_ui, 'outputs', lambda: ({str(target): 'x\n'}, []))
    modes = []
    monkeypatch.setattr(gen_ui.os, 'chmod', lambda _p, mode: modes.append(mode))
    assert gen_ui.main([]) == 0
    assert target.read_text(encoding='utf-8') == 'x\n'
    assert modes == [0o644]


def test_enter_on_an_empty_path_dialog_never_returns_the_posix_root(monkeypatch):
    from claude_sessions import ui
    keys = iter([('enter',), ('enter',), ('esc',)])
    monkeypatch.setattr(ui, 'path_completions', lambda _text: ('', '', ['/']))
    monkeypatch.setattr(ui, 'wait_event', lambda: next(keys))
    monkeypatch.setattr(ui, 'flush_input', lambda: None)
    monkeypatch.setattr(ui, 'flash', lambda *_a, **_kw: None)
    monkeypatch.setattr(ui.render, 'render_frame', lambda _frame: None)
    assert ui.path_input('Open') is None


@pytest.mark.skipif(os.name != 'nt', reason='Windows names differ only in case')
def test_prune_removes_a_stale_rule_whose_name_differs_only_in_case(monkeypatch, tmp_path):
    from claude_sessions import config, memrules
    monkeypatch.setattr(os.path, 'normcase', posixpath.normcase)
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    monkeypatch.setattr(os, 'listdir', lambda _d: ['archeus-mem-Repo-api.md',
                                                    'archeus-mem-repo-api.md'])
    removed = []
    monkeypatch.setattr(os, 'remove', removed.append)
    mem = {'entities': [{'name': 'a', 'type': 'module', 'repo': 'repo', 'module': 'api'},
                        {'name': 'b', 'type': 'module', 'repo': 'repo', 'module': 'api'}]}
    memrules.sync_rules(str(tmp_path), 'proj', mem)
    assert [os.path.basename(p) for p in removed] == ['archeus-mem-Repo-api.md']
