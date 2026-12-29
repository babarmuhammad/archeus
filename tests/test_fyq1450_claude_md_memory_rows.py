"""fyq1450 (Codex design review r83b, phase P24): CLAUDE.md secrets, marker refusal, memory bound.

r83b-1  a session name or commit subject holding a token-shaped value must not reach CLAUDE.md
r83b-2  a stray or doubled archeus marker must make the writer refuse, file untouched (owner r52:345)
r83b-3  the memory digest must fit max_tokens even when one repo name is very long

Fake secrets are assembled from fragments at run time. Everything lives under tmp_path.
"""

import os

import pytest

from claude_sessions import claude_md as cm
from claude_sessions import config as cfg
from claude_sessions import memory, sessions
from claude_sessions.config import (_AUTOGEN_START as AS, _AUTOGEN_END as AE,
                                    _SESSIONS_START as SS, _SESSIONS_END as SE,
                                    _MEMORY_START as MS, _MEMORY_END as ME)

FAKE_KEY = 'sk-' + 'ant-' + 'x' * 20


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(home / '.claude'))
    monkeypatch.setattr(cm, 'find_git_repos', lambda root, max_depth=2: [])
    monkeypatch.setattr(cm, 'read_extra_paths', lambda proj_folder: [])


def _get(path):
    with open(path, encoding='utf-8', newline='') as f:
        return f.read()


def _folder_with_name(tmp_path, monkeypatch, name):
    folder = tmp_path / 'sessions'
    folder.mkdir()
    (folder / 'abcdef12.jsonl').write_text('', encoding='utf-8')
    (folder / 'abcdef12.name').write_text(name, encoding='utf-8')
    monkeypatch.setattr(sessions, 'project_session_folders', lambda proj: [str(folder)])
    monkeypatch.setattr(sessions, 'get_session_stats',
                        lambda p: {'preview': 'deploy notes', 'count': 1, 'headless': False})
    return str(folder)


# ── r83b-1: session name is redacted with the rendered entry ──────────────────

def test_session_name_token_is_redacted_before_the_sessions_block_is_built(tmp_path, monkeypatch):
    folder = _folder_with_name(tmp_path, monkeypatch, 'ship ' + FAKE_KEY)
    block = cm._build_sessions_block(str(tmp_path), {}, cap=10)
    assert 'deploy notes' in block
    assert FAKE_KEY not in block


# ── r83b-1: AUTOGEN commit subjects get the same redaction ────────────────────

def test_commit_subject_token_is_redacted_in_the_autogen_block(tmp_path, monkeypatch):
    log = 'abc1234 rotate ' + FAKE_KEY + '\n'
    monkeypatch.setattr(cm, '_git', lambda args, repo: log if args[0] == 'log' else '')
    monkeypatch.setattr(cm, 'find_git_repos', lambda root, max_depth=2: [root])
    text = cm._build_autogen_block(str(tmp_path), None, commits=3)
    assert 'rotate' in text
    assert FAKE_KEY not in text


# ── r83b-2: a malformed marker set is refused, the file is not touched ────────

BAD_LAYOUTS = {
    'stray AUTOGEN end': f'# P\n\nUSER\n{AE}\n',
    'stray SESSIONS end': f'# P\n\nUSER\n{SE}\n',
    'two AUTOGEN starts': f'# P\n\n{AS}\n{AS}\n{AE}\n',
}


@pytest.mark.parametrize('layout', sorted(BAD_LAYOUTS), ids=sorted(BAD_LAYOUTS))
def test_upsert_refuses_to_append_a_block_next_to_a_stray_marker(tmp_path, layout):
    original = BAD_LAYOUTS[layout]
    path = tmp_path / 'CLAUDE.md'
    path.write_text(original, encoding='utf-8', newline='')
    ok = cm.upsert_block(str(tmp_path), MS, ME, f"{MS}\nmemo\n{ME}\n")[0]
    assert ok is False
    assert _get(path) == original


@pytest.mark.parametrize('layout', sorted(BAD_LAYOUTS), ids=sorted(BAD_LAYOUTS))
def test_write_claude_md_refuses_a_final_with_a_stray_marker(tmp_path, layout):
    original = '# P\n\nold\n'
    path = tmp_path / 'CLAUDE.md'
    path.write_text(original, encoding='utf-8', newline='')
    final = BAD_LAYOUTS[layout]
    assert cm.write_claude_md(str(path), original, final, str(tmp_path), None, 'test') is False
    assert _get(path) == original


# ── r83b-3: the memory digest respects max_tokens with one huge repo name ─────

def test_digest_with_one_huge_repo_name_fits_the_token_bound():
    mem = {'entities': [{'repo': 'r' * 4000, 'module': 'core', 'name': 'f', 'type': 'function',
                         'valid': True, 'hits': 1}],
           'summaries': {}}
    text = memory.build_digest_micro(mem, max_tokens=250)
    assert memory.tokens_estimate(text) <= 250
    assert 'archeus recall' in text
