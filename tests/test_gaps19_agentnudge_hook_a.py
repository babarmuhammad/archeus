"""Gap tests for claude_sessions/agentnudge_hook.py: the index reader, the matcher and the hook output."""

import io
import json
import os
import runpy
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from claude_sessions import agentnudge_hook as nudge
from claude_sessions import agents

HOOK = nudge.__file__


@pytest.fixture(autouse=True)
def _no_real_home(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))


def _project(tmp_path, agent_rows):
    d = tmp_path / '.claude'
    d.mkdir(exist_ok=True)
    (d / nudge.INDEX_NAME).write_text(json.dumps({'agents': agent_rows}), encoding='utf-8')
    return str(tmp_path)


def _stdin(monkeypatch, text):
    monkeypatch.setattr(sys, 'stdin', io.StringIO(text))


def test_single_shared_word_is_silent():
    index = [{'name': 'security-auditor', 'keywords': ['security', 'audit']}]
    assert nudge.suggest('review security please', index) == []


def test_at_most_two_agents_named():
    index = [{'name': 'one', 'keywords': ['audit', 'auth']},
             {'name': 'two', 'keywords': ['audit', 'token']},
             {'name': 'three', 'keywords': ['auth', 'token']}]
    hits = nudge.suggest('audit auth token', index)
    assert [n for n, _s, _r in hits] == ['one', 'two']


def test_ties_keep_index_order():
    index = [{'name': 'bravo-agent', 'keywords': ['audit', 'auth']},
             {'name': 'alpha-agent', 'keywords': ['audit', 'auth']}]
    hits = nudge.suggest('audit auth', index)
    assert [n for n, _s, _r in hits] == ['bravo-agent', 'alpha-agent']


def test_index_with_non_list_agents_is_silent_through_main(tmp_path, monkeypatch, capsys):
    cwd = _project(tmp_path, 'security audit')
    _stdin(monkeypatch, json.dumps({'prompt': 'security audit review', 'cwd': cwd}))
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(HOOK, run_name='__main__')
    assert exc.value.code == 0
    assert capsys.readouterr().out == ''


def test_non_object_stdin_is_silent(tmp_path, monkeypatch, capsys):
    _stdin(monkeypatch, json.dumps(['security audit']))
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(HOOK, run_name='__main__')
    assert exc.value.code == 0
    assert capsys.readouterr().out == ''


def test_unparseable_stdin_returns_zero(monkeypatch, capsys):
    _stdin(monkeypatch, 'not json')
    assert nudge.main() == 0
    assert capsys.readouterr().out == ''


def test_main_emits_one_json_line(tmp_path, monkeypatch, capsys):
    index = [{'name': 'security-auditor',
              'keywords': ['alpha', 'bravo', 'charlie', 'delta', 'echo']}]
    cwd = _project(tmp_path, index)
    _stdin(monkeypatch, json.dumps({'prompt': 'echo delta charlie bravo alpha', 'cwd': cwd}))
    assert nudge.main() == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 1
    out = json.loads(lines[0])['hookSpecificOutput']
    assert out['hookEventName'] == 'UserPromptSubmit'
    assert 'security-auditor (matches: alpha, bravo, charlie, delta)' in out['additionalContext']


def test_prompt_key_fallback(tmp_path, monkeypatch, capsys):
    cwd = _project(tmp_path, [{'name': 'a', 'keywords': ['alpha', 'bravo']}])
    _stdin(monkeypatch, json.dumps({'prompt': '', 'user_prompt': 'alpha bravo', 'cwd': cwd}))
    assert nudge.main() == 0
    assert 'matches: alpha, bravo' in json.loads(capsys.readouterr().out)['hookSpecificOutput']['additionalContext']


def test_cwd_defaults_to_process_cwd(tmp_path, monkeypatch, capsys):
    _project(tmp_path, [{'name': 'a', 'keywords': ['alpha', 'bravo']}])
    monkeypatch.chdir(tmp_path)
    _stdin(monkeypatch, json.dumps({'prompt': 'alpha bravo'}))
    assert nudge.main() == 0
    assert 'matches: alpha, bravo' in capsys.readouterr().out


def test_symbol_keywords_match_prompt():
    index = [{'name': 'polyglot',
              'keywords': agents.keywords_for('polyglot', 'Writes c++ and node.js services')}]
    hits = nudge.suggest('write c++ with node.js', index)
    assert [n for n, _s, _r in hits] == ['polyglot']
    assert hits[0][2] == ['c++', 'node.js']


def test_words_handles_none():
    assert nudge._words(None) == set()
    assert nudge._words('') == set()


def test_hook_stop_words_are_a_subset_of_the_writers():
    assert nudge._STOP <= agents._KW_STOP
    assert not set(agents.keywords_for('invoke-helper', 'Invoke proactively when you use the agent')) & agents._KW_STOP


def test_index_name_matches_writer():
    assert nudge.INDEX_NAME == agents.AGENT_INDEX
