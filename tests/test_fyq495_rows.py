"""fyq495 rows G70 (context_inject) and G71 (claude_md): each test fails on the defect its row names.

Every probe is faked: no claude process is started, nothing outside tmp_path is written.
"""

import json
import os
import re
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))

from test_fyq385_rows import _MD, _result, _scaffold  # noqa: E402

from claude_sessions import claude_md as cm  # noqa: E402
from claude_sessions import context_inject as ci  # noqa: E402
from claude_sessions import sessions, stats, transcript  # noqa: E402

CTX_NAME = re.compile(r'injected-context-[0-9a-f]{8}\.md')


@pytest.fixture
def home(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))
    return tmp_path


def _deltas(text, size=9):
    return [json.dumps({'type': 'content_block_delta',
                        'delta': {'type': 'text_delta', 'text': text[i:i + size]}}) + '\n'
            for i in range(0, len(text), size)]


def _no_fallback(monkeypatch, cm_):
    fallbacks = []
    monkeypatch.setattr(cm_, 'scaffold_claude_md',
                        lambda project_path, proj_folder=None: fallbacks.append(project_path))
    monkeypatch.setattr(cm_, 'open_in_editor', lambda path: None, raising=False)
    return fallbacks


# ── G70: injected transcripts are written atomically and pruned to the newest files

@pytest.fixture
def inject_stubs(monkeypatch):
    monkeypatch.setattr(transcript, 'iter_transcript', lambda p: [{'role': 'user', 'text': 'hi'}])
    monkeypatch.setattr(stats, 'get_session_stats_cached', lambda p: {})
    monkeypatch.setattr(sessions, 'load_name', lambda folder, sid: 'title')


def test_g70_injected_transcripts_are_pruned_to_the_newest(home, inject_stubs):
    project = home / 'proj'
    project.mkdir()
    paths = [ci._write_context_file(str(project), str(project / 'src'), 'sid00001', 'default')[0]
             for _ in range(25)]
    workdir = os.path.dirname(paths[-1])
    left = [f for f in os.listdir(workdir) if CTX_NAME.fullmatch(f)]
    assert 0 < len(left) <= 20
    assert os.path.exists(paths[-1])


def test_g70_failed_injection_write_raises_instead_of_pointing_at_a_missing_file(
        monkeypatch, home, inject_stubs):
    project = home / 'proj'
    project.mkdir()
    monkeypatch.setattr(ci, 'write_atomic', lambda path, text, mode=None: False)
    with pytest.raises(OSError):
        ci._write_context_file(str(project), str(project / 'src'), 'sid00001', 'default')


# ── G71: the stream reader concatenates content_block_delta chunks

def test_g71_delta_only_stream_is_concatenated_not_reduced_to_the_longest_chunk(monkeypatch, home):
    cm_, project, _ = _scaffold(monkeypatch, home, _deltas(_MD), rc=0)
    fallbacks = _no_fallback(monkeypatch, cm_)

    cm_.ai_scaffold_claude_md(str(project))

    assert fallbacks == []
    assert 'FYQ385-MARK' in (project / 'CLAUDE.md').read_text(encoding='utf-8')


def test_g71_deltas_followed_by_the_full_message_give_the_text_once(monkeypatch, home):
    full = {'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': _MD}]}}
    cm_, project, _ = _scaffold(monkeypatch, home, _deltas(_MD) + [json.dumps(full) + '\n'], rc=0)
    _no_fallback(monkeypatch, cm_)

    cm_.ai_scaffold_claude_md(str(project))

    assert (project / 'CLAUDE.md').read_text(encoding='utf-8').count('## Stack') == 1


# ── G71: analyze keeps the previous CLAUDE.md as CLAUDE.md.bak before overwriting it

def test_g71_analyze_backs_up_an_existing_claude_md_before_overwriting(monkeypatch, home):
    cm_, project, _ = _scaffold(monkeypatch, home, [_result(_MD)], rc=0)
    _no_fallback(monkeypatch, cm_)
    (project / 'CLAUDE.md').write_text('# Old\n\nhand written notes\n', encoding='utf-8')

    cm_.ai_scaffold_claude_md(str(project))

    assert (project / 'CLAUDE.md.bak').read_text(encoding='utf-8') == '# Old\n\nhand written notes\n'
    assert 'FYQ385-MARK' in (project / 'CLAUDE.md').read_text(encoding='utf-8')


def test_g71_analyze_writes_no_backup_when_there_was_no_claude_md(monkeypatch, home):
    cm_, project, _ = _scaffold(monkeypatch, home, [_result(_MD)], rc=0)
    _no_fallback(monkeypatch, cm_)

    cm_.ai_scaffold_claude_md(str(project))

    assert not (project / 'CLAUDE.md.bak').exists()


# ── G71: a killed analyze child is escalated to a SIGKILL on its group, not only the leader

def test_g71_stuck_analyze_child_escalates_to_sigkill_on_the_group(monkeypatch, home):
    sigs = []

    def group_kill(p, sig=15):
        sigs.append(sig)      # a group that ignores TERM

    cm_, project, _ = _scaffold(monkeypatch, home, [], linger=True, group_kill=group_kill)
    _no_fallback(monkeypatch, cm_)

    cm_.ai_scaffold_claude_md(str(project))

    assert 9 in sigs


# ── G71: a symlinked README is not read into the generated CLAUDE.md block

def test_g71_symlinked_readme_is_not_read_into_the_autogen_block(monkeypatch, home):
    repo = home / 'repo'
    repo.mkdir()
    (repo / 'README.md').write_text('FYQ495-README-BODY\n', encoding='utf-8')
    real_islink = os.path.islink
    monkeypatch.setattr(os.path, 'islink',
                        lambda p: real_islink(p) or os.path.basename(p).lower() == 'readme.md')
    monkeypatch.setattr(cm, 'find_git_repos', lambda root, max_depth=2: [str(repo)])
    monkeypatch.setattr(cm, '_git', lambda args, cwd: None)

    block = cm._build_autogen_block(str(repo), str(home / 'no-such-folder'), commits=0)

    assert 'FYQ495-README-BODY' not in block


def test_g71_symlinked_readme_is_not_read_into_the_ai_context(monkeypatch, home):
    repo = home / 'repo'
    repo.mkdir()
    (repo / 'README.md').write_text('FYQ495-README-BODY\n', encoding='utf-8')
    real_islink = os.path.islink
    monkeypatch.setattr(os.path, 'islink',
                        lambda p: real_islink(p) or os.path.basename(p).lower() == 'readme.md')
    monkeypatch.setattr(cm, 'find_git_repos', lambda root, max_depth=2: [str(repo)])
    monkeypatch.setattr(cm, '_git', lambda args, cwd: None)

    ctx = cm._build_ai_context(str(repo), None)

    assert 'FYQ495-README-BODY' not in ctx
