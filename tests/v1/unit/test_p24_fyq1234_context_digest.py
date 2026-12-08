"""P24 fyq1234 (owner Q71 option B): rule-built digest before the hand-off tail.

Goal, files touched, last errors and open todos are read from the raw transcript lines
(iter_transcript drops tool traffic), each section capped, the whole digest under 4000
characters, the tail given the rest of the 60000-character budget, redaction before any
cut. A transcript with nothing to digest keeps today's output.
"""

import json
from types import SimpleNamespace

import pytest

from harness import Sandbox
from claude_sessions import context_inject as ci, stats, store
from claude_sessions import sessions as sessions_mod

SID = 'abcdef1234567890'
SECRET = 'AKIAIOSFODNN7EXAMPLE'


@pytest.fixture
def cw(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    proj = tmp_path / 'proj'
    proj.mkdir()
    folder = tmp_path / 'cfg' / 'projects' / 'enc-name'
    folder.mkdir(parents=True)
    jsonl = tmp_path / 'session.jsonl'
    monkeypatch.setattr(ci, 'CTX_FILE', str(tmp_path / 'ctx' / 'injected-context.md'))
    monkeypatch.setattr(store, 'transcript_path', lambda f, s: str(jsonl))
    monkeypatch.setattr(sessions_mod, 'load_name', lambda f, s: 'T')
    monkeypatch.setattr(stats, 'get_session_stats_cached', lambda p: {})
    return SimpleNamespace(proj=str(proj), folder=str(folder), jsonl=jsonl)


def _user(text):
    return {'type': 'user', 'message': {'role': 'user', 'content': text}}


def _assistant(*blocks):
    return {'type': 'assistant', 'message': {'role': 'assistant', 'content': list(blocks)}}


def _tool(name, **inp):
    return {'type': 'tool_use', 'id': 'x', 'name': name, 'input': inp}


def _result(text, error=True):
    return {'type': 'user', 'message': {'role': 'user', 'content': [
        {'type': 'tool_result', 'tool_use_id': 'x', 'is_error': error, 'content': text}]}}


def _lines(cw, lines):
    cw.jsonl.write_text('\n'.join(json.dumps(x) for x in lines) + '\n', encoding='utf-8')


def _out(cw):
    path, _ = ci._write_context_file(cw.proj, cw.folder, SID, 'src')
    with open(path, encoding='utf-8', newline='') as f:
        return f.read().replace('\r\n', '\n')


def _section(text, title):
    body = text.split(f'### {title}\n', 1)[1]
    return body.split('\n### ', 1)[0]


def test_each_section_is_built_from_the_transcript(cw):
    _lines(cw, [
        _user('Fix the login bug in auth.py'),
        _assistant(_tool('Read', file_path='/p/auth.py')),
        _assistant(_tool('Edit', file_path='/p/auth.py')),
        _assistant(_tool('Write', file_path='/p/new.py')),
        _assistant(_tool('MultiEdit', file_path='/p/m.py')),
        _assistant(_tool('NotebookEdit', notebook_path='/p/n.ipynb')),
        _assistant(_tool('Read', path='/p/readpath.py')),
        _assistant(_tool('Grep', path='/p/not-a-file-tool.py')),
        _result('first error'),
        _result('an ok result', error=False),
        _result('second error'),
        _assistant(_tool('TodoWrite', todos=[
            {'content': 'write tests', 'status': 'pending'},
            {'content': 'old step', 'status': 'completed'},
            {'content': 'ship', 'status': 'in_progress'}])),
        _result('third error'),
    ])
    out = _out(cw)
    assert '## Digest' not in out
    assert _section(out, 'Goal') == 'Fix the login bug in auth.py'
    files = _section(out, 'Files touched')
    assert files == '- /p/readpath.py\n- /p/n.ipynb\n- /p/m.py\n- /p/new.py\n- /p/auth.py'
    assert _section(out, 'Last errors') == '- third error\n- second error\n- first error'
    todos = _section(out, 'Open todos')
    assert '- [ ] write tests' in todos and '- [ ] ship' in todos
    assert 'old step' not in todos
    assert out.index('### Goal') < out.index('### User')


def test_the_digest_sits_before_the_tail(cw):
    _lines(cw, [_user('goal here'), _assistant({'type': 'text', 'text': 'TAIL-LINE'})])
    out = _out(cw)
    assert out.index('### Goal') < out.index('TAIL-LINE')


def test_each_section_and_the_whole_digest_are_capped(cw):
    many = [_user('g' * 5000)]
    many += [_assistant(_tool('Edit', file_path=f'/p/f{i:04d}.py')) for i in range(400)]
    many += [_result('e' * 2000) for _ in range(10)]
    many += [_assistant(_tool('TodoWrite', todos=[
        {'content': f'todo {i:04d} ' + 't' * 100, 'status': 'pending'} for i in range(200)]))]
    _lines(cw, many)
    digest = ci._digest(str(cw.jsonl))
    assert len(digest) <= 4000
    goal = _section(digest, 'Goal')
    assert len(goal) <= 600
    files = _section(digest, 'Files touched')
    assert len(files) <= 1200 and files.startswith('- /p/f0399.py\n')
    errors = _section(digest, 'Last errors')
    assert errors.count('- ') == 3 and all(len(l) <= 302 for l in errors.splitlines())
    todos = _section(digest, 'Open todos')
    assert len(todos) <= 700 and todos.startswith('- [ ] todo 0000')


def test_the_budget_holds_with_the_digest_included(cw):
    msgs = [_user('u' * 1000 + f' {i:04d}') for i in range(200)]
    msgs.append(_user('needle'))
    _lines(cw, [_assistant(_tool('Edit', file_path='/p/a.py'))] + msgs)
    out = _out(cw)
    assert '### Files touched' in out
    assert len(out) <= ci._BUDGET_CHARS + 200
    assert out.endswith('needle\n\n')


def test_a_secret_in_a_file_path_is_redacted(cw):
    _lines(cw, [_user('go'), _assistant(_tool('Edit', file_path=f'/p/{SECRET}.py'))])
    out = _out(cw)
    assert SECRET not in out and 'IOSFODNN' not in out


def test_a_secret_in_error_text_is_redacted_before_the_cut(cw):
    text = 'x' * 290 + f' {SECRET} ' + 'y' * 50
    _lines(cw, [_user('go'), _result(text)])
    out = _out(cw)
    assert 'AKIA' not in out and 'IOSFODNN' not in out


def test_a_transcript_with_nothing_to_digest_gives_todays_output(cw):
    _lines(cw, [_assistant({'type': 'text', 'text': 'hi there'})])
    assert ci._digest(str(cw.jsonl)) == ''
    out = _out(cw)
    assert out == '# Prior session context — T\n(account: src)\n\n' \
        + ci._hand_off_body([{'role': 'assistant', 'text': 'hi there'}]) + '\n'


def test_a_missing_transcript_gives_an_empty_digest(cw):
    assert ci._digest(str(cw.jsonl)) == ''
