"""fyq993 (P24 review R1, S1, S3): guards fail closed, other hooks never block, foreign statusline is not ours."""
import json
import os
import shutil
import subprocess
import sys

import pytest

from claude_sessions import hooks, statusline

PKG = os.path.dirname(os.path.abspath(hooks.__file__))
PAYLOAD = '{"tool_name":"Bash","tool_input":{"command":"ls"}}'
BLOCKED = '{"tool_name":"Bash","tool_input":{"command":"sudo ls"}}'

needs_sh = pytest.mark.skipif(shutil.which('sh') is None, reason='needs a POSIX sh')


def _run_sh(cmd, stdin):
    return subprocess.run(['sh', '-c', cmd], input=stdin.encode(),
                          capture_output=True, timeout=60).returncode


def _guard_cmd():
    return hooks._guard('command', r'\bsudo\b', 'sudo blocked')


def _gone_interpreter(monkeypatch, tmp_path):
    missing = str(tmp_path / 'no_venv' / 'python.exe')
    monkeypatch.setattr(sys, 'executable', missing)
    return missing


def _template_hook_commands():
    for name, t in hooks.TEMPLATES.items():
        for h in t['entry']['hooks']:
            c = h.get('command', '')
            if '_hook.py' in c:
                yield name, c


@needs_sh
def test_guard_blocks_when_interpreter_is_gone(monkeypatch, tmp_path):
    _gone_interpreter(monkeypatch, tmp_path)
    assert _run_sh(_guard_cmd(), PAYLOAD) == 2


@needs_sh
def test_guard_blocks_when_script_is_gone(tmp_path):
    gone = str(tmp_path / 'moved' / 'guard_hook.py')
    cmd = _guard_cmd().replace(os.path.join(PKG, 'guard_hook.py'), gone)
    assert _run_sh(cmd, PAYLOAD) == 2


@needs_sh
def test_guard_still_allows_and_blocks_with_a_live_interpreter():
    assert _run_sh(_guard_cmd(), PAYLOAD) == 0
    assert _run_sh(_guard_cmd(), BLOCKED) == 2


@pytest.mark.skipif(os.name != 'nt', reason='cmd.exe only')
def test_guard_blocks_when_interpreter_is_gone_under_cmd(monkeypatch, tmp_path):
    _gone_interpreter(monkeypatch, tmp_path)
    r = subprocess.run(_guard_cmd(), shell=True, input=PAYLOAD.encode(),
                       capture_output=True, timeout=60)
    assert r.returncode == 2


def test_every_guard_command_ends_with_exit_2():
    guards = [c for n, c in _template_hook_commands() if 'guard_hook.py' in c]
    assert guards
    assert all(c.endswith(' || exit 2') for c in guards)
    assert _guard_cmd().endswith(' || exit 2')


OWNER_S1 = pytest.mark.xfail(
    strict=True,
    reason='OWNER: S1 non-gate hooks exit 2 when their script is gone; fixing it adds "|| exit 0" '
           'to every hook command, which breaks the exact-command pins in '
           'test_gaps27_cs_hooks_a/b. Recommendation: accept the suffix and update those pins.')


@needs_sh
@OWNER_S1
@pytest.mark.parametrize('name', sorted({n for n, _ in _template_hook_commands()}))
def test_non_gate_template_does_not_block_when_script_is_gone(name, tmp_path):
    cmds = [c for n, c in _template_hook_commands() if n == name and 'guard_hook.py' not in c]
    if not cmds:
        pytest.skip('guard template')
    for cmd in cmds:
        script = next(p for p in (os.path.join(PKG, s) for s in os.listdir(PKG)
                                  if s.endswith('_hook.py') and s in cmd)
                      )
        gone = str(tmp_path / 'moved' / os.path.basename(script))
        assert _run_sh(cmd.replace(script, gone), PAYLOAD) == 0, cmd


@needs_sh
@OWNER_S1
@pytest.mark.parametrize('builder', [hooks._memory_hook_command, hooks._worklog_hook_command,
                                     hooks._limit_hook_command])
def test_builder_commands_do_not_block_when_script_is_gone(builder, tmp_path):
    cmd = builder()
    script = next(s for s in os.listdir(PKG) if s.endswith('_hook.py') and s in cmd)
    gone = str(tmp_path / 'moved' / script)
    assert _run_sh(cmd.replace(os.path.join(PKG, script), gone), PAYLOAD) == 0


@needs_sh
def test_status_hook_does_not_block_when_script_is_gone(tmp_path):
    cmd = hooks._status_hook_command()
    gone = str(tmp_path / 'moved' / 'status_hook.py')
    assert cmd.endswith(' || exit 0')
    assert _run_sh(cmd.replace(os.path.join(PKG, 'status_hook.py'), gone), PAYLOAD) == 0


def test_denied_template_keeps_its_argument_before_any_suffix():
    denied = next(h['command'] for t in hooks.TEMPLATES.values() for h in t['entry']['hooks']
                  if 'logbash_hook.py' in h.get('command', '') and '--denied' in h['command'])
    assert denied.endswith('logbash_hook.py" --denied')


def test_foreign_statusline_with_our_tail_is_refused_and_kept(tmp_path):
    theirs = tmp_path / 'claude_sessions' / 'statusline_cli.py'
    theirs.parent.mkdir()
    theirs.write_text('# theirs, live\n')
    cmd = f'"{sys.executable}" "{theirs}"'
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    sp = cfg / 'settings.json'
    sp.write_text(json.dumps({'statusLine': {'type': 'command', 'command': cmd}}))

    assert statusline.is_installed(str(cfg)) is False
    ok, msg = statusline.install(str(cfg))
    assert ok is False and 'different statusline' in msg
    assert statusline.remove(str(cfg)) == (False, 'Not installed')
    assert json.loads(sp.read_text())['statusLine']['command'] == cmd


def test_our_own_statusline_is_still_recognised_after_install(tmp_path):
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    assert statusline.install(str(cfg))[0] is True
    assert statusline.is_installed(str(cfg)) is True
    assert statusline.remove(str(cfg))[0] is True
