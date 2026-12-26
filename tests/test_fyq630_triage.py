"""fyq630: red tests for triage findings 2378-F5, F8 and F9.

F5  automode.record() must return False, not raise, when archeus is not importable.
F8  worklog file list must keep two paths that share a 300-char prefix apart.
F9  worktrees.merge_into_main() must refuse control characters and '..' before git runs.
"""

import json
import sys

import pytest

from claude_sessions import automode, store, worktrees as w, worklog


# ── F5 ──────────────────────────────────────────────────────────────────────

def test_record_returns_false_when_archeus_is_not_importable(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, 'archeus.core.redact', None)
    monkeypatch.setattr(store, 'workdir', lambda project: str(tmp_path))
    assert automode.record(str(tmp_path), 'Bash', 'ls', 'why') is False
    assert not (tmp_path / 'denied.jsonl').exists()


# ── F8 ──────────────────────────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason='OWNER: test_fyq432_rows pins every worklog file '
                   'to <= 300 chars; the cut collapses paths sharing a 300-char prefix')
def test_files_sharing_a_300_char_prefix_stay_separate(tmp_path):
    # the relative path is ~364 chars and the two files first differ after 300
    prefix = tmp_path / ('a' * 120) / ('b' * 120) / ('c' * 120)
    paths = [str(prefix / 'one.py'), str(prefix / 'two.py')]
    t = tmp_path / 'session.jsonl'
    lines = [{'type': 'assistant', 'message': {'role': 'assistant', 'content': [
                {'type': 'tool_use', 'name': 'Edit', 'input': {'file_path': p}}]}}
             for p in paths]
    t.write_text('\n'.join(json.dumps(x) for x in lines) + '\n', encoding='utf-8')
    _summary, files, _marks = worklog.summarize_transcript(str(t), root=str(tmp_path))
    assert len(files) == 2
    assert files[0].endswith('one.py') and files[1].endswith('two.py')


# ── F9 ──────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize('branch', ['feat\x01x', 'feat\nx', 'a..b', 'x\x7f'])
def test_merge_refuses_control_chars_and_dotdot_before_any_git_call(monkeypatch, tmp_path, branch):
    calls = []
    monkeypatch.setattr(w, '_git', lambda args, cwd, **kw: calls.append(args))
    assert w.merge_into_main(str(tmp_path), branch) == (False, 'not a branch name')
    assert calls == []


@pytest.mark.xfail(strict=True, reason='OWNER: 200-char cap pinned at 300 in '
                   'test_fyq432_rows; a 201-255 char name is valid per git')
def test_merge_accepts_a_valid_name_longer_than_200_chars(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(w, '_git', lambda args, cwd, **kw: calls.append(args) or 'ok')
    assert w.merge_into_main(str(tmp_path), 'f' * 210)[0] is True
