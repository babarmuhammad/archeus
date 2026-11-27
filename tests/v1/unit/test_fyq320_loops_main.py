"""fyq320 (r53 triage T-9018 F2, F5, F6): the registry pid and the choice file are not trusted.

  1 loops.py:267 stop() kills the registry pid unless pid_alive is exactly False, so an
    unknown verdict (None) kills. Only a confirmed-alive process may be killed.
  2 loops.py:500-506 run_once passes the registry perm to --permission-mode with no
    membership check. Creation checks against loops.PERMS, which excludes
    bypassPermissions; the scheduler must refuse the same set.
  3 main.py:1034 launch_from_choice hands a choice-file cfgdir to _direct_launch without
    the cfgdir check the GUI applies (gui_api._cfgdir_ok).
"""

import pytest

from claude_sessions import loops, main, proc


@pytest.fixture
def registry(tmp_path):
    cfgdir = str(tmp_path / 'cfg')
    return cfgdir


def _loop(cfgdir, **fields):
    row = {'id': 'L1', 'kind': 'session', 'pid': 4242, 'cfgdir': cfgdir, 'prompt': 'x'}
    row.update(fields)
    loops._save([row], cfgdir)
    return row


def test_stop_does_not_kill_a_pid_whose_liveness_is_unknown(monkeypatch, registry):
    _loop(registry)
    killed = []
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: None)
    monkeypatch.setattr(proc, 'kill_tree', lambda p: killed.append(p.pid))
    ok, _msg = loops.stop('L1', registry)
    assert killed == []
    assert ok is False


def test_stop_still_kills_a_pid_confirmed_alive(monkeypatch, registry):
    _loop(registry)
    killed, dead = [], []
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: pid not in dead)
    monkeypatch.setattr(proc, 'kill_tree', lambda p: (killed.append(p.pid), dead.append(p.pid)))
    assert loops.stop('L1', registry)[0] is True
    assert killed == [4242]


def test_run_once_refuses_a_permission_mode_outside_the_picker_list(monkeypatch, registry):
    _loop(registry, perm='bypassPermissions')
    ran = []
    monkeypatch.setattr(loops, '_run_claude', lambda row: ran.append(row) or ('', '', 0))
    assert loops.run_once('L1', registry) != 0
    assert ran == []


def test_run_once_still_runs_a_picker_mode(monkeypatch, registry):
    _loop(registry, perm='acceptEdits')
    ran = []
    monkeypatch.setattr(loops, '_run_claude', lambda row: ran.append(row) or ('', '', 0))
    loops.run_once('L1', registry)
    assert len(ran) == 1


def test_a_choice_file_cfgdir_outside_the_known_homes_is_not_launched(monkeypatch, tmp_path):
    elsewhere = tmp_path / 'elsewhere'
    elsewhere.mkdir()
    choice = tmp_path / 'choice.txt'
    fields = ['v8', str(tmp_path), 'enc', 'new'] + [''] * 5 + [str(elsewhere)]
    choice.write_text('|'.join(fields) + '\n', encoding='utf-8')
    launched = []
    monkeypatch.setattr(main, 'choice_file', str(choice))
    monkeypatch.setattr(main, '_direct_launch', lambda *a, **k: launched.append(a))
    monkeypatch.setattr('claude_sessions.gui_api.known_repo_dir', lambda p: True)
    monkeypatch.setattr(main, 'pause', lambda *a, **k: None)
    main.launch_from_choice()
    assert launched == []
