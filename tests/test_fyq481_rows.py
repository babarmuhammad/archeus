import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
FILTER = REPO / 'claude_sessions' / 'testfilter_filter.py'


def _isolate(monkeypatch, tmp_path):
    home = tmp_path / 'archeus-home'
    monkeypatch.setenv('ARCHEUS_HOME', str(home))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    monkeypatch.setenv('TEMP', str(tmp_path))
    monkeypatch.setenv('TMP', str(tmp_path))
    monkeypatch.setenv('USERPROFILE', str(tmp_path))
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.delenv('CHOICE_FILE', raising=False)


def test_choice_file_default_differs_per_process(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    env = dict(os.environ, PYTHONPATH=str(REPO))
    code = 'from claude_sessions.config import choice_file; print(choice_file)'
    paths = [subprocess.run([sys.executable, '-c', code], cwd=str(REPO), env=env,
                            capture_output=True, text=True, timeout=120).stdout.strip()
             for _ in range(2)]
    assert all(paths) and paths[0] != paths[1]
    assert all(str(tmp_path) in p for p in paths)


def test_bat_gives_each_run_its_own_choice_file():
    bat = (REPO / 'Open Repo cmd.bat').read_text(encoding='ascii', errors='replace')
    set_lines = [ln for ln in bat.splitlines() if ln.lower().lstrip().startswith('set "choice_file=')]
    assert set_lines and '%RANDOM%' in set_lines[0]


def test_choice_write_keeps_previous_file_when_replace_fails(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    from claude_sessions import main
    target = tmp_path / 'choice_claude.txt'
    target.write_bytes(b'OLD LINE\r\n')
    monkeypatch.setattr(main, 'choice_file', str(target))

    def boom(src, dst):
        raise OSError('disk full')
    monkeypatch.setattr(main.os, 'replace', boom)
    with pytest.raises(OSError):
        main._write_choice_file('v8|x')
    assert target.read_bytes() == b'OLD LINE\r\n'


def test_choice_write_replaces_file_with_whole_line(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    from claude_sessions import main
    target = tmp_path / 'choice_claude.txt'
    monkeypatch.setattr(main, 'choice_file', str(target))
    main._write_choice_file('v8|a|b')
    assert target.read_bytes() == b'v8|a|b\r\n'
    assert not (tmp_path / 'choice_claude.txt.tmp').exists()


def test_direct_launch_without_bat_leaves_no_choice_file(monkeypatch, tmp_path):
    from harness import Sandbox, run_flow, ENTER
    from claude_sessions import main
    sb = Sandbox(monkeypatch, tmp_path)
    sb.add_project('alpha', n_sessions=0)
    monkeypatch.delenv('ARCHEUS_BAT', raising=False)
    launched = []
    monkeypatch.setattr(main, 'sessions_menu', lambda *a, **k: ('new', None))
    monkeypatch.setattr(main, 'launch_options_menu', lambda *a, **k: {
        'effort': '', 'model': '', 'perm': '', 'name': '', 'worktree': '', 'agent': ''})
    monkeypatch.setattr(main, '_direct_launch', lambda *a, **k: launched.append(a))

    def fn():
        try:
            main.run()
        except SystemExit:
            pass
    run_flow(monkeypatch, ENTER + ENTER, fn)
    assert launched
    assert not os.path.exists(main.choice_file)


def test_go_assertion_line_kept_under_fail_header():
    passes = [f'--- PASS: TestP{i} (0.00s)' for i in range(12)]
    failure = ['--- FAIL: TestX (0.00s)', '    main_test.go:15: expected 2, got 3']
    tail = [f'=== RUN   TestN{i}' for i in range(10)] + ['FAIL', 'FAIL\texample/pkg\t0.012s']
    data = '\n'.join(passes + failure + tail) + '\n'
    res = subprocess.run([sys.executable, str(FILTER)], input=data.encode('utf-8'),
                         capture_output=True, timeout=120)
    assert res.returncode == 0
    assert b'main_test.go:15: expected 2, got 3' in res.stdout
