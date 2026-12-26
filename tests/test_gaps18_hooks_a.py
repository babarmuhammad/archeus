"""Gap tests for hooks.py broken-hook detection, the legacy purge and the
AI-generated hook add (_is_broken, _purge_legacy, _ai_hook).

Every settings write goes to tmp_path through cfgdir. confirm, flash,
text_input, the Claude call and the preview gate are replaced, so no prompt,
no subprocess and no real Claude call runs.

Unguarded ruff and pytest hooks are flagged as broken even when the tool is
installed. That is the same rule the suite pins for prettier in
test_tui_hooks.py, so it is asserted here, not treated as a defect.
"""
import json

import pytest

from claude_sessions import claude_md, hooks, memory


@pytest.fixture
def flashes(monkeypatch):
    out = []
    monkeypatch.setattr(hooks, 'flash', lambda msg, **kw: out.append(msg))
    return out


@pytest.fixture
def asked(monkeypatch):
    calls = []

    def decide(answer):
        def fake(*a, **k):
            calls.append((a, k))
            return answer
        monkeypatch.setattr(hooks, 'confirm', fake)
        return calls
    return decide


def _seed(tmp_path, data):
    (tmp_path / 'settings.json').write_text(json.dumps(data), encoding='utf-8')
    return str(tmp_path)


def _read(tmp_path):
    return json.loads((tmp_path / 'settings.json').read_text(encoding='utf-8'))


def _cmd(command):
    return {'hooks': [{'type': 'command', 'command': command}]}


def test_is_broken_powershell_and_empty():
    assert hooks._is_broken('powershell -c "$j=$input|ConvertFrom-Json"')
    assert not hooks._is_broken(None)
    assert not hooks._is_broken('')


@pytest.mark.parametrize('cmd', ['ruff check .', 'pytest -q', 'gofmt -w .',
                                 'eslint src', 'prettier --write .'])
def test_is_broken_formatters_and_guard(cmd):
    assert hooks._is_broken(cmd)
    assert not hooks._is_broken(hooks._fmt(cmd.split()[0], cmd))
    assert not hooks._is_broken('git status -sb')


def test_purge_nothing_to_do(tmp_path, flashes, asked):
    cfg = _seed(tmp_path, {'hooks': {'Stop': [_cmd('git status -sb')]}})
    before = (tmp_path / 'settings.json').read_bytes()
    calls = asked(True)
    hooks._purge_legacy(cfg)
    assert flashes == ['No broken hooks found']
    assert calls == []
    assert (tmp_path / 'settings.json').read_bytes() == before


def test_purge_declined_leaves_file(tmp_path, flashes, asked):
    cfg = _seed(tmp_path, {'hooks': {'PreToolUse': [
        {'matcher': 'Bash', **_cmd('powershell -c "$j=$input|ConvertFrom-Json"')}]}})
    before = (tmp_path / 'settings.json').read_bytes()
    calls = asked(False)
    hooks._purge_legacy(cfg)
    assert len(calls) == 1
    assert flashes == []
    assert (tmp_path / 'settings.json').read_bytes() == before


def test_purge_confirmed_removes_broken_entry(tmp_path, flashes, asked):
    cfg = _seed(tmp_path, {'hooks': {'PreToolUse': [
        {'matcher': 'Bash', **_cmd('powershell -c "$j=$input|ConvertFrom-Json"')}],
        'Stop': [_cmd('git status -sb')]}})
    asked(True)
    hooks._purge_legacy(cfg)
    assert _read(tmp_path)['hooks'] == {'Stop': [_cmd('git status -sb')]}
    assert flashes[-1].startswith('Removed 1 broken hook(s)')


def test_purge_partial_entry_keeps_healthy_hook(tmp_path, flashes, asked):
    entry = {'matcher': 'Edit', 'hooks': [
        {'type': 'command', 'command': 'prettier --write .'},
        {'type': 'command', 'command': 'git status -sb'}]}
    cfg = _seed(tmp_path, {'hooks': {'PostToolUse': [entry]}})
    asked(True)
    hooks._purge_legacy(cfg)
    assert _read(tmp_path)['hooks']['PostToolUse'] == [
        {'matcher': 'Edit', 'hooks': [{'type': 'command', 'command': 'git status -sb'}]}]
    assert flashes[-1].startswith('Removed 1 broken hook(s)')


@pytest.mark.xfail(strict=True, reason=(
    'hooks.py:1071-1075 removes an entry with no commands and counts it as a '
    'broken removal; the _purge_legacy docstring limits removal to commands '
    'that error, and an empty entry has none'))
def test_purge_empty_hooks_entry_probe(tmp_path, flashes, asked):
    empty = {'matcher': 'Bash', 'hooks': []}
    cfg = _seed(tmp_path, {'hooks': {'PreToolUse': [empty],
                                     'Stop': [_cmd('git status -sb')]}})
    asked(True)
    hooks._purge_legacy(cfg)
    assert _read(tmp_path)['hooks']['PreToolUse'] == [empty]


def test_purge_pops_empty_event(tmp_path, flashes, asked):
    cfg = _seed(tmp_path, {'hooks': {
        'PreToolUse': [{'matcher': 'Bash', **_cmd('prettier --write .')}],
        'Stop': [_cmd('git status -sb')]}})
    asked(True)
    hooks._purge_legacy(cfg)
    hooked = _read(tmp_path)['hooks']
    assert 'PreToolUse' not in hooked
    assert hooked['Stop'] == [_cmd('git status -sb')]


@pytest.fixture
def ai(monkeypatch, tmp_path):
    """Drive _ai_hook: description, Claude answer and the preview gate."""
    state = {'desc': 'run ruff before stop', 'answer': None, 'approve': True,
             'prompts': [], 'previews': []}
    monkeypatch.setattr(hooks, 'text_input', lambda *a, **k: state['desc'])

    def claude_json(prompt, cwd, schema, **kw):
        state['prompts'].append(prompt)
        return state['answer']
    monkeypatch.setattr(memory, '_claude_json', claude_json)

    def gate(title, preview):
        state['previews'].append(preview)
        return state['approve']
    monkeypatch.setattr(claude_md, '_pager_confirm', gate)
    (tmp_path / 'settings.json').write_text('{}', encoding='utf-8')
    return state


def test_ai_hook_empty_description_noop(tmp_path, ai):
    (tmp_path / 'settings.json').unlink()
    ai['desc'] = ''
    hooks._ai_hook(str(tmp_path))
    assert ai['prompts'] == []
    assert not (tmp_path / 'settings.json').exists()


@pytest.mark.parametrize('answer, message', [
    (None, 'Claude returned no valid hook'),
    (['Stop'], 'Claude returned no valid hook'),
    ({'event': 'Bogus', 'command': 'ruff check .'}, 'Invalid hook (event=Bogus)'),
    ({'event': 'Stop', 'command': '   '}, 'Invalid hook (event=Stop)'),
    ({'command': 'ruff check .'}, 'Invalid hook (event=?)'),
])
def test_ai_hook_invalid_spec_rejected(tmp_path, ai, flashes, answer, message):
    ai['answer'] = answer
    hooks._ai_hook(str(tmp_path))
    assert flashes == [message]
    assert ai['previews'] == []
    assert _read(tmp_path) == {}


def test_ai_hook_reject_leaves_file(tmp_path, ai, flashes):
    ai['answer'] = {'event': 'Stop', 'command': 'ruff check .', 'matcher': ''}
    ai['approve'] = False
    hooks._ai_hook(str(tmp_path))
    assert flashes == ['Rejected — not added']
    assert _read(tmp_path) == {}


def test_ai_hook_approve_with_matcher_shape(tmp_path, ai, flashes):
    ai['answer'] = {'event': 'PostToolUse', 'command': 'ruff format .',
                    'matcher': 'Edit|Write', 'desc': 'format on save'}
    hooks._ai_hook(str(tmp_path))
    assert flashes == ['Hook added']
    assert _read(tmp_path)['hooks'] == {'PostToolUse': [
        {'hooks': [{'type': 'command', 'command': 'ruff format .'}],
         'matcher': 'Edit|Write'}]}
    assert 'Matcher : Edit|Write' in ai['previews'][0]


def test_ai_hook_approve_without_matcher_has_no_matcher_key(tmp_path, ai, flashes):
    ai['answer'] = {'event': 'Stop', 'command': 'git status -sb', 'matcher': '  '}
    hooks._ai_hook(str(tmp_path))
    assert _read(tmp_path)['hooks'] == {'Stop': [_cmd('git status -sb')]}
    assert 'Matcher : (any)' in ai['previews'][0]
    assert flashes == ['Hook added']
