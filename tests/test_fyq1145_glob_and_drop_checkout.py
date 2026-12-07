"""fyq1145 (P24): two leftovers of fyq1140 and fyq1134.

1. Grep reads a file by its glob as well as its path: a Grep with path "." and glob ".env"
   reaches .env content, so protect-env-read must guard the glob field too.
2. LocalNode.drop_checkout ran `worktree remove -f -f` with no junction check, so a
   junction inside a worktree let git delete the files of the folder it points to.
Nothing is executed beyond git and mklink in tmp_path; the guard only matches text.
"""

import io
import json
import os
import re
import subprocess
from types import SimpleNamespace

import pytest

from archeus.node.local import LocalNode
from claude_sessions import guard_hook, hooks, worktrees

WINDOWS_ONLY = pytest.mark.skipif(os.name != 'nt', reason='directory junctions are Windows only')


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
        m = re.search(r' (command|file_path|path|glob) "([^"]*)"', h['command'])
        if m and m.group(1) == field:
            return m.group(2)
    raise AssertionError('no %s hook in template %s' % (field, template))


def _guard(streams, field, payload):
    streams.argv = ['guard_hook.py', field, _pattern('protect-env-read', field), 'blocked']
    streams.stdin = io.TextIOWrapper(io.BytesIO(json.dumps(payload).encode('utf-8')),
                                     encoding='utf-8')
    return guard_hook.main()


# ── 1. Grep glob guarded by protect-env-read ─────────────────────────────────

@pytest.mark.parametrize('glob', ['.env', '**/.env*', '.env.local'])
def test_grep_glob_naming_a_dotenv_file_is_refused(streams, glob):
    payload = {'tool_name': 'Grep', 'tool_input': {'pattern': 'KEY', 'path': '.', 'glob': glob}}
    assert _guard(streams, 'glob', payload) == 2


@pytest.mark.parametrize('tool_input', [
    {'pattern': 'KEY', 'path': '.', 'glob': '*.py'},
    {'pattern': 'KEY', 'path': '.'},                   # no glob: the path hook decides
    {'pattern': 'KEY'},                                # no path and no glob
])
def test_grep_without_a_dotenv_glob_stays_allowed(streams, tool_input):
    payload = {'tool_name': 'Grep', 'tool_input': tool_input}
    assert _guard(streams, 'glob', payload) == 0
    assert _guard(streams, 'path', payload) == 0


def test_protect_env_read_template_guards_the_grep_glob():
    fields = [re.search(r' (command|file_path|path|glob) "', h['command']).group(1)
              for h in hooks.TEMPLATES['protect-env-read']['entry']['hooks']]
    assert 'glob' in fields


def test_place_template_replaces_an_installed_protect_env_read_with_the_glob_guard(tmp_path, monkeypatch):
    cfg = tmp_path / 'claude'
    cfg.mkdir()
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(cfg))
    old_entry = {'matcher': 'Read|Grep|Bash|PowerShell',
                 'hooks': [h for h in hooks.TEMPLATES['protect-env-read']['entry']['hooks']
                           if ' path "' in h['command'] or ' file_path "' in h['command']]}
    assert old_entry['hooks']
    s = {'hooks': {'PreToolUse': [old_entry]}}
    new_entry = hooks.TEMPLATES['protect-env-read']['entry']
    assert hooks.place_template(s, 'PreToolUse', new_entry) is True
    held = s['hooks']['PreToolUse']
    assert len(held) == 1 and held[0] is new_entry
    assert any(' glob "' in h['command'] for h in held[0]['hooks'])


# ── 2. drop_checkout refuses to remove through a junction ───────────────────

def _git(cwd, *args):
    subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', *args], cwd=cwd,
                   check=True, capture_output=True)


def _repo_with_worktree(tmp_path):
    repo = tmp_path / 'repo'
    repo.mkdir()
    _git(repo, 'init', '-q')
    _git(repo, 'commit', '-q', '--allow-empty', '-m', 'init')
    wt = tmp_path / 'wt'
    _git(repo, 'worktree', 'add', '-q', '-b', 'wt', str(wt))
    return repo, wt


def _junction_inside(wt, tmp_path):
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'keep.txt').write_text('keep')
    made = subprocess.run(['cmd', '/c', 'mklink', '/J', str(wt / 'link'), str(outside)],
                          capture_output=True)
    if made.returncode != 0:
        pytest.skip('cannot create a directory junction here')
    return outside


@WINDOWS_ONLY
def test_drop_checkout_refuses_a_worktree_holding_a_junction(tmp_path):
    repo, wt = _repo_with_worktree(tmp_path)
    outside = _junction_inside(wt, tmp_path)
    assert LocalNode.drop_checkout(str(repo), str(wt)) is False
    assert (outside / 'keep.txt').exists() and wt.exists()


@WINDOWS_ONLY
def test_base_checkout_raises_instead_of_deleting_through_a_junction(tmp_path):
    repo, wt = _repo_with_worktree(tmp_path)
    outside = _junction_inside(wt, tmp_path)
    with pytest.raises(OSError):
        LocalNode.base_checkout(str(repo), str(wt), 'HEAD')
    assert (outside / 'keep.txt').exists()


def test_drop_checkout_still_removes_a_clean_worktree(tmp_path):
    repo, wt = _repo_with_worktree(tmp_path)
    assert LocalNode.drop_checkout(str(repo), str(wt)) is True
    assert not wt.exists()


def test_drop_checkout_asks_the_shared_link_check_before_git(tmp_path, monkeypatch):
    repo, wt = _repo_with_worktree(tmp_path)
    monkeypatch.setattr(worktrees, 'link_refusal', lambda path: 'refused')
    assert LocalNode.drop_checkout(str(repo), str(wt)) is False
    assert wt.exists()
