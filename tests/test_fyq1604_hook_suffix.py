"""fyq1604 (Q23 addendum, fyq993 S1): non-gate hook commands end `|| exit 0` so a
missing interpreter or script never blocks; guards keep `|| exit 2`; PowerShell
payloads never carry `||`; an old command without the suffix raises a one-time
reinstall notice and is picked up by the purge."""
import json
import os
import re
import shutil
import subprocess
import sys

import pytest

from claude_sessions import config, hooks

PKG = os.path.dirname(os.path.abspath(hooks.__file__))
PAYLOAD = '{"tool_name":"Bash","tool_input":{"command":"ls"}}'
SUFFIX_OPEN = ' || exit 0'

needs_sh = pytest.mark.skipif(shutil.which('sh') is None, reason='needs a POSIX sh')


def _template_commands():
    for name, t in hooks.TEMPLATES.items():
        for h in t['entry']['hooks']:
            if h.get('command'):
                yield name, h['command']


def _non_gate_template_commands():
    return [(n, c) for n, c in _template_commands()
            if 'guard_hook.py' not in c and not c.startswith('command -v')]


def _builder_commands():
    return [hooks._memory_hook_command(), hooks._worklog_hook_command(),
            hooks._limit_hook_command(), hooks._status_hook_command()]


def test_every_non_gate_template_command_ends_with_fail_open_suffix():
    cmds = [c for _, c in _non_gate_template_commands()]
    assert cmds
    for c in cmds:
        if c.startswith('powershell'):
            continue
        assert c.endswith(SUFFIX_OPEN), c


@pytest.mark.parametrize('cmd', _builder_commands())
def test_builder_commands_end_with_fail_open_suffix(cmd):
    assert cmd.endswith(SUFFIX_OPEN), cmd


@pytest.mark.parametrize('times', [1, 2])
def test_beep_command_ends_with_fail_open_suffix(times):
    cmd = hooks._beep(times)
    assert cmd.endswith(SUFFIX_OPEN), cmd


def test_guard_commands_keep_fail_closed_suffix_and_never_exit_0():
    guards = [c for _, c in _template_commands() if 'guard_hook.py' in c]
    assert guards
    for c in guards:
        assert c.endswith(' || exit 2'), c
        assert 'exit 0' not in c, c
    assert hooks._guard('command', r'\bsudo\b', 'sudo blocked').endswith(' || exit 2')


def test_powershell_payload_never_contains_double_pipe():
    for c in [hooks._beep(1), hooks._beep(2)]:
        m = re.match(r'powershell -c "(.*)"(?: \|\| exit 0)?$', c)
        if m:
            assert '||' not in m.group(1), c
    for _, c in _template_commands():
        if c.startswith('powershell'):
            assert '||' not in c.split(' || exit')[0].split('-c', 1)[1], c


@needs_sh
@pytest.mark.parametrize('cmd', _builder_commands()[:3])
def test_sh_builder_command_exits_0_when_script_is_gone(cmd, tmp_path):
    script = next(s for s in os.listdir(PKG) if s.endswith('_hook.py') and s in cmd)
    gone = cmd.replace(os.path.join(PKG, script), str(tmp_path / 'moved' / script))
    r = subprocess.run(['sh', '-c', gone], input=PAYLOAD.encode(), capture_output=True, timeout=60)
    assert r.returncode == 0


def _old(script):
    return f'"{sys.executable}" "{os.path.join(PKG, script)}"'


def test_old_non_gate_command_without_suffix_is_recognised_by_purge_and_recogniser():
    old = _old('recall_hook.py')
    assert hooks._is_broken(old) is True
    assert hooks._archeus_wrote({'command': old}) is True
    assert hooks._is_ours({'command': old}, 'recall_hook.py') is True


def test_current_command_with_suffix_is_recognised_as_ours():
    new = _old('recall_hook.py') + SUFFIX_OPEN
    assert hooks._OUR_CMD.fullmatch(new)
    assert hooks._is_ours({'command': new}, 'recall_hook.py') is True
    assert hooks._is_broken(new) is False


def test_guard_command_is_not_flagged_as_old():
    guard = hooks._guard('command', r'\bsudo\b', 'sudo blocked')
    assert hooks._is_broken(guard) is False


@pytest.fixture
def archeus_settings(tmp_path, monkeypatch):
    path = tmp_path / 'archeus.json'
    monkeypatch.setattr(config, 'settings_file', str(path))
    return path


def _cfg_with(tmp_path, command):
    cfg = tmp_path / 'cfg'
    cfg.mkdir(exist_ok=True)
    (cfg / 'settings.json').write_text(json.dumps(
        {'hooks': {'UserPromptSubmit': [{'hooks': [{'type': 'command', 'command': command}]}]}}))
    return str(cfg)


def test_reinstall_notice_shows_once_for_an_old_command(tmp_path, archeus_settings):
    cfg = _cfg_with(tmp_path, _old('recall_hook.py'))
    assert hooks.reinstall_notice_due(cfg) is True
    assert hooks.reinstall_notice_due(cfg) is False
    assert json.loads(archeus_settings.read_text())['hooks_reinstall_noticed'] is True


def test_no_reinstall_notice_for_a_current_command(tmp_path, archeus_settings):
    cfg = _cfg_with(tmp_path, _old('recall_hook.py') + SUFFIX_OPEN)
    assert hooks.reinstall_notice_due(cfg) is False
    assert not archeus_settings.exists() or \
        not json.loads(archeus_settings.read_text()).get('hooks_reinstall_noticed')


def test_no_reinstall_notice_for_a_guard_command(tmp_path, archeus_settings):
    guard = hooks._guard('command', r'\bsudo\b', 'sudo blocked')
    cfg = _cfg_with(tmp_path, guard)
    assert hooks.reinstall_notice_due(cfg) is False


def test_bare_form_of_script_and_beep_templates_is_recognised_as_stale():
    for name, c in _non_gate_template_commands():
        if '_hook.py' not in c and c != hooks._beep(1) and c != hooks._beep(2):
            continue
        bare = c[:-len(SUFFIX_OPEN)]
        assert hooks._is_stale(bare) is True, (name, bare)
        assert hooks._is_stale(c) is False, (name, c)


def test_bare_plain_template_commands_are_not_stale():
    for cmd in ('git status -sb', 'echo "subagent finished"'):
        assert hooks._is_stale(cmd) is False
