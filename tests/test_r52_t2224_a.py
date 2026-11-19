import os
import sys
import json
import subprocess

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import claude_md, conventions, agents
from claude_sessions.config import _CONV_START, _CONV_END


def _token():
    return 'ghp_' + 'Zq9' + 'Xv2' + 'Lm7' + 'Kt4' + 'Rb8' + 'Wn3' + 'Hy6' + 'Ce1' + 'Ud5' + 'Pa0'


def _user():
    return 'fake' + 'user'


def _password():
    return 'fake' + 'pass' + 'word' + '42'


def _git_repo(path, origin):
    path.mkdir(parents=True)
    subprocess.run(['git', 'init', '-q'], cwd=str(path), check=True)
    subprocess.run(['git', 'remote', 'add', 'origin', origin], cwd=str(path), check=True)
    return str(path)


def test_ai_context_origin_has_no_userinfo(tmp_path):
    secret = _password()
    origin = f'https://{_user()}:{secret}@example.invalid/owner/repo.git'
    project = _git_repo(tmp_path / 'proj', origin)
    ctx = claude_md._build_ai_context(project, None)
    assert 'Origin:' in ctx
    assert secret not in ctx


def test_ai_context_readme_is_redacted(tmp_path):
    tok = _token()
    project = _git_repo(tmp_path / 'proj', 'https://example.invalid/owner/repo.git')
    with open(os.path.join(project, 'README.md'), 'w', encoding='utf-8') as f:
        f.write(f'# Demo\n\nexport TOKEN={tok}\n')
    ctx = claude_md._build_ai_context(project, None)
    assert 'Demo' in ctx
    assert tok not in ctx


def test_ai_context_session_prompts_are_redacted(tmp_path, monkeypatch):
    tok = _token()
    project = _git_repo(tmp_path / 'proj', 'https://example.invalid/owner/repo.git')
    folder = tmp_path / 'folder'
    folder.mkdir()
    (folder / 'abc12345.jsonl').write_text('', encoding='utf-8')
    monkeypatch.setattr(claude_md, 'get_session_rich_summary',
                        lambda p: ('', [f'deploy with {tok} please']))
    ctx = claude_md._build_ai_context(project, str(folder))
    assert 'deploy with' in ctx
    assert tok not in ctx


def test_conventions_block_is_redacted(monkeypatch):
    tok = _token()
    monkeypatch.setattr(conventions, 'collect_conventions',
                        lambda: [{'text': f'always pass the key {tok} to the deploy script'}])
    block = conventions.build_block()
    assert 'always pass the key' in block
    assert tok not in block


def test_sync_to_global_keeps_prose_that_quotes_markers(tmp_path, monkeypatch):
    monkeypatch.setattr(conventions, 'build_block', lambda: '## Conventions\n- new rule')
    from claude_sessions import config
    monkeypatch.setattr(config, 'load_settings', lambda: {'conventions_to_global': True})
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    target = cfg / 'CLAUDE.md'
    target.write_text(
        'Notes: the block is delimited by ' + _CONV_START + ' markers, see below.\n'
        'KEEP-ME line of the user\n\n'
        + _CONV_START + '\nold body\n' + _CONV_END + '\n', encoding='utf-8')
    conventions.sync_to_global(str(cfg))
    got = target.read_text(encoding='utf-8')
    assert 'KEEP-ME line of the user' in got
    assert 'new rule' in got


def test_sync_to_global_strip_keeps_prose_that_quotes_markers(tmp_path, monkeypatch):
    monkeypatch.setattr(conventions, 'build_block', lambda: '')
    from claude_sessions import config
    monkeypatch.setattr(config, 'load_settings', lambda: {'conventions_to_global': True})
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    target = cfg / 'CLAUDE.md'
    target.write_text(
        'Notes: the block is delimited by ' + _CONV_START + ' markers, see below.\n'
        'KEEP-ME line of the user\n\n'
        + _CONV_START + '\nold body\n' + _CONV_END + '\n', encoding='utf-8')
    assert conventions.sync_to_global(str(cfg)) is True
    got = target.read_text(encoding='utf-8')
    assert 'KEEP-ME line of the user' in got
    assert 'old body' not in got
    assert got.count(_CONV_START) == 1 and _CONV_END not in got


@pytest.mark.xfail(strict=True, reason='sync_project_agents deletes a user file named by a repo-forged manifest')
def test_forged_manifest_does_not_delete_user_agent(tmp_path):
    project = tmp_path / 'proj'
    dest = project / '.claude' / 'agents'
    dest.mkdir(parents=True)
    (dest / 'my-reviewer.md').write_text('USER AGENT', encoding='utf-8')
    (dest / '.archeus-managed.json').write_text(json.dumps(['my-reviewer.md']), encoding='utf-8')
    agents.sync_project_agents(str(project), [], routed=False)
    assert (dest / 'my-reviewer.md').read_text(encoding='utf-8') == 'USER AGENT'
