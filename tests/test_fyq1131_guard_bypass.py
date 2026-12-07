"""fyq1131 (P24): PreToolUse guard bypasses from the P24 guard-rules review.

Each bypass sample is fed to guard_hook.main() as the hook JSON payload, using the
pattern the template in hooks.TEMPLATES writes. Nothing is executed: the guard only
matches text. The samples are assembled from fragments, as the sibling guard tests do.
"""

import base64
import io
import json
import re
from types import SimpleNamespace

import pytest

from claude_sessions import guard_hook, hooks

RM = 'r' + 'm'
REMOVE_ITEM = 'Remove' + '-Item'
ENC = base64.b64encode((REMOVE_ITEM + ' -Recurse -Force X').encode('utf-16-le')).decode()


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus'))


@pytest.fixture
def streams(monkeypatch):
    s = SimpleNamespace(argv=[], stdin=io.StringIO(''), stdout=io.StringIO(),
                        stderr=io.StringIO())
    monkeypatch.setattr(guard_hook, 'sys', s)
    return s


def _pattern(template, field):
    for h in hooks.TEMPLATES[template]['entry']['hooks']:
        m = re.search(r' (command|file_path) "([^"]*)"', h['command'])
        if m and m.group(1) == field:
            return m.group(2)
    raise AssertionError('no %s hook in template %s' % (field, template))


def _guard(streams, template, field, payload):
    streams.argv = ['guard_hook.py', field, _pattern(template, field), 'blocked']
    streams.stdin = io.TextIOWrapper(io.BytesIO(json.dumps(payload).encode('utf-8')),
                                     encoding='utf-8')
    return guard_hook.main()


def _bash(streams, template, command, tool='Bash'):
    return _guard(streams, template, 'command', {'tool_name': tool, 'tool_input': {'command': command}})


# ── R2 / R3 / R1 / R4 / R5 / S1: bypasses that must now block (exit 2) ───────

@pytest.mark.parametrize('command', [
    '"%s" -rf X' % RM,                      # quoted command name
    "r''m -rf X",                           # quote split inside the name
    RM + '.exe -rf X',                      # .exe suffix on the command word
    'cmd /c rd /s /q D:\\X',                # R2 cmd rd with /s
    'cmd //c "rmdir /s /q D:\\X"',          # R2 cmd rmdir with /s (Git Bash)
    'ri -Recurse -Force X',                 # R2 ri alias
    REMOVE_ITEM + ' -r -fo X',              # R2 abbreviated Remove-Item parameters
    'powershell -EncodedCommand ' + ENC,    # R3 encoded command
    'pwsh -enc ' + ENC,                     # R3 prefix of EncodedCommand
    'powershell.exe -e ' + ENC,             # R3 prefix and .exe
    'powershell -ec ' + ENC,                # R3 -ec
    'Remove`-Item -Recurse -Force X',       # PowerShell backtick escape
])
def test_block_rm_rf_blocks_quote_exe_alias_and_encoded_bypasses(streams, command):
    assert _bash(streams, 'block-rm-rf', command) == 2


@pytest.mark.parametrize('command', [
    'ri -Recurse -Force X',
    REMOVE_ITEM + ' -r -fo X',
])
def test_block_rm_rf_blocks_powershell_tool_calls(streams, command):
    assert _bash(streams, 'block-rm-rf', command, tool='PowerShell') == 2


@pytest.mark.parametrize('command', [
    'git reset --hard',
    'git -C D:/repo reset --hard',
    'git --no-pager reset --hard',
    'git -c user.name=x reset --hard',
    'git.exe reset --hard',
    '"git" reset --hard',
])
def test_block_git_reset_hard_blocks_global_options_and_names(streams, command):
    assert _bash(streams, 'block-git-reset-hard', command) == 2


@pytest.mark.parametrize('command', [
    'git push origin +main',
    'git push origin +HEAD:main',
])
def test_block_force_push_blocks_plus_refspec(streams, command):
    assert _bash(streams, 'block-force-push', command) == 2


@pytest.mark.parametrize('command', [
    'cat .e*',
    "cat .e''nv",
    'cat .en?',
    'cat .e[n]v',
])
def test_protect_env_read_blocks_glob_and_quote_split(streams, command):
    assert _bash(streams, 'protect-env-read', command) == 2


@pytest.mark.parametrize('command', [
    'echo K=1 > .env',
    'tee .env',
    'Set-Content -Path .env -Value K=1',
])
def test_protect_secret_write_guards_shell_writes_to_secret_names(streams, command):
    assert _bash(streams, 'protect-secret-write', command) == 2


# ── S3: a guarded call whose field is missing or not a string is refused ─────

@pytest.mark.xfail(strict=True, reason='OWNER: a payload with no tool_name and a renamed field is '
                   'allowed by test_gaps6_claude_sessions_guard_hook.py test_08; '
                   'refusing it needs the owner to change that pin')
def test_missing_field_without_tool_name_is_refused(streams):
    payload = {'tool_input': {'cmd': RM + ' -rf X'}}
    assert _guard(streams, 'block-rm-rf', 'command', payload) == 2


def test_missing_field_on_the_hook_own_tool_is_refused(streams):
    payload = {'tool_name': 'Read', 'tool_input': {}}
    assert _guard(streams, 'protect-env-read', 'file_path', payload) == 2


def test_non_string_field_is_refused(streams):
    payload = {'tool_name': 'Bash', 'tool_input': {'command': ['git', 'status']}}
    assert _guard(streams, 'block-sudo', 'command', payload) == 2


def test_field_hook_ignores_a_call_from_another_tool(streams):
    # protect-env-read runs its file_path hook on Bash calls too: those carry no file_path
    assert _guard(streams, 'protect-env-read', 'file_path',
                  {'tool_name': 'Bash', 'tool_input': {'command': 'git status'}}) == 0
    assert _guard(streams, 'protect-env-read', 'command',
                  {'tool_name': 'Read', 'tool_input': {'file_path': 'README.md'}}) == 0


# ── ordinary commands that must stay allowed ─────────────────────────────────

@pytest.mark.parametrize('template, command', [
    ('block-rm-rf', 'Remove-Item one.txt'),
    ('block-rm-rf', RM + ' one.txt'),
    ('block-rm-rf', 'cat README.md'),
    ('block-rm-rf', 'echo hello > notes.txt'),
    ('block-rm-rf', 'powershell -ExecutionPolicy Bypass -File x.ps1'),
    ('block-rm-rf', 'pwsh -Command Get-Date -Encoding utf8 -ErrorAction Stop'),
    ('block-git-reset-hard', 'git status'),
    ('block-git-reset-hard', 'git -C dir log'),
    ('block-git-reset-hard', 'git reset HEAD~1 -- x'),
    ('block-force-push', 'git push origin main'),
    ('block-force-push', 'git push -u origin feature-f'),
    ('protect-env-read', 'cat README.md'),
    ('protect-env-read', 'git status'),
    ('protect-secret-write', 'cat credentials.md'),
    ('protect-secret-write', 'pytest > out.log 2>&1'),
    ('protect-secret-write', 'echo hello > notes.txt'),
    ('block-rm-rf', RM + ' -i -f notes.txt'),
])
def test_ordinary_bash_commands_stay_allowed(streams, template, command):
    assert _bash(streams, template, command) == 0
