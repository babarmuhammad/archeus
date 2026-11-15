"""T-2127: the untrusted-stream and tool-mapping edges of the Claude Code harness
(`archeus/harnesses/claude_code/tools.py` and `adapter.py`, which parses its output).

Probes, each with its source line and status (xfail = open defect, pass = pinned edge):
  X1 adapter.py:301  an error result whose subtype is a list raises TypeError out of collect_result   xfail
  X2 tools.py:86     a bare str of action classes grants tools by substring ('execute' -> Bash)       xfail
  X3 adapter.py:179  a bare str hook command is split per character, no SpawnFailed                  xfail
  X4 adapter.py:180  a non-str hook part raises TypeError, not the clean SpawnFailed refusal        xfail
  X5 adapter.py:64   a bool estimate reads as 1 and gets 20 turns, not the default 60               xfail
  P1 adapter.py:105  normalise keeps tool name, id and input exactly (lookalikes not renamed)       pass
  P2 tools.py:86     class names match exactly: case, spacing and near-misses grant nothing         pass
  P3 base.py:818     a secret in tool input, text or summary is masked before any event carries it  pass
  P4 adapter.py:183  a Windows hook path with spaces and backslashes is quoted, not refused          pass
  P5 adapter.py:66   a numeric string or a whole float estimate picks its turn bucket                pass

Everything runs on tmp_path and monkeypatched exec paths: no process, no network.
The secret is assembled from fragments so no key-shaped literal sits on disk.
"""

import json
from types import SimpleNamespace

import pytest

from archeus.harnesses import base
from archeus.harnesses.claude_code import adapter as cc
from archeus.harnesses.claude_code import tools as T


def _flag(argv, name):
    assert argv.count(name) <= 1, argv
    return argv[argv.index(name) + 1] if name in argv else None


def _granted(classes):
    try:
        return T.allowed(classes)
    except TypeError:
        return []


def _paths(monkeypatch, tmp_path):
    monkeypatch.setattr(base, 'ExecPaths', lambda eid: SimpleNamespace(
        res=str(tmp_path / 'res'), config=str(tmp_path / 'cfg')))


def _spec(tmp_path, **kw):
    spec = dict(execution_id='exe_1', task_contract={'estimate': 3, 'action_classes': ('read',)},
                inventory=None, workdir=str(tmp_path), account=None, isolation=None,
                resume_ref=None, model=None, effort=None, hook_settings=(), broker=None,
                env={}, opt_ins=(), opt_pins=None, prompt='p')
    spec.update(kw)
    return SimpleNamespace(**spec)


def _handle(tmp_path, lines):
    (tmp_path / 'stream.jsonl').write_text(
        '\n'.join(json.dumps(x) for x in lines) + '\n', encoding='utf-8')
    return base.ProcessHandle('exe_1', 2 ** 22 - 1, None, str(tmp_path))


def _tool_use(name, input_, tid='t1'):
    return {'type': 'assistant', 'message': {'content': [
        {'type': 'tool_use', 'name': name, 'id': tid, 'input': input_}]}}


@pytest.mark.xfail(strict=True, reason='adapter.py:301 - _ERR.get(subtype) hashes the child-supplied '
                   'subtype; a list raises TypeError out of collect_result instead of a failure')
def test_x1_an_error_result_with_an_unhashable_subtype_is_a_failure_not_a_crash(tmp_path):
    h = _handle(tmp_path, [{'type': 'result', 'is_error': True, 'subtype': ['error_max_turns'],
                            'result': 'stopped', 'session_id': 's1'}])
    res = cc.ClaudeCodeAdapter(exe='claude').collect_result(h)
    assert res.failure == 'task'


@pytest.mark.xfail(strict=True, reason='tools.py:86 - `c in action_classes` on a bare str is a '
                   'substring test: "execute" grants Bash and PowerShell, "readonly" grants Read')
def test_x2_a_bare_string_of_classes_grants_no_tool_by_substring():
    assert _granted('execute') == []
    assert _granted('readonly') == []
    assert _flag(T.tool_argv('execute', None), '--tools') == ''


@pytest.mark.xfail(strict=True, reason='adapter.py:179 - a bare str hook_settings is iterated per '
                   'character and written as a broken hook command; no SpawnFailed is raised')
def test_x3_a_bare_string_hook_command_is_refused_not_split_per_character(tmp_path, monkeypatch):
    _paths(monkeypatch, tmp_path)
    with pytest.raises(base.SpawnFailed):
        cc.ClaudeCodeAdapter(exe='claude')._settings(_spec(tmp_path, hook_settings='hookcmd'))


@pytest.mark.xfail(strict=True, reason='adapter.py:180 - re.search runs on a non-str hook part and '
                   'raises TypeError; the spawn is not refused cleanly with SpawnFailed')
def test_x4_a_non_text_hook_part_is_refused_with_spawn_failed(tmp_path, monkeypatch):
    _paths(monkeypatch, tmp_path)
    with pytest.raises(base.SpawnFailed):
        cc.ClaudeCodeAdapter(exe='claude')._settings(_spec(tmp_path, hook_settings=(None,)))


@pytest.mark.xfail(strict=True, reason='adapter.py:64-67 - _size(True) is int(True) == 1, so a bool '
                   'estimate gets the 20-turn bucket; a non-number should take the default 60')
def test_x5_a_bool_estimate_is_not_a_number_and_gets_the_default_turn_bound(tmp_path, monkeypatch):
    _paths(monkeypatch, tmp_path)
    spec = _spec(tmp_path, task_contract={'action_classes': [], 'estimate': True})
    a = cc.ClaudeCodeAdapter(exe='claude').argv(spec, 'sess')
    assert a[a.index('--max-turns') + 1] == '60'


@pytest.mark.parametrize('name', ['Bash', 'bash', 'BASH', 'Bash ', 'mcp__gh__x'])
def test_p1_normalise_keeps_a_tool_name_exactly_as_the_child_wrote_it(name):
    evs = [e for e in cc.normalise(_tool_use(name, {'command': 'ls'})) if e['type'] == 'tool']
    assert len(evs) == 1
    assert evs[0]['name'] == name and evs[0]['id'] == 't1'
    assert evs[0]['input'] == {'command': 'ls'}


@pytest.mark.parametrize('classes', [('Read',), ('read ',), ('READ',), ('reads',), ('',)])
def test_p2_a_class_name_that_is_not_exact_grants_no_tool(classes):
    assert T.allowed(classes) == []


def test_p2_the_exact_class_grants_its_offered_tools():
    assert T.allowed(('read',)) == ['Read', 'Glob', 'Grep']


def test_p3_a_secret_is_masked_in_tool_input_text_and_summary_before_any_event_carries_it(tmp_path):
    secret = 'sk-' + 'ant-' + 'x' * 20
    h = _handle(tmp_path, [
        {'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': 'key ' + secret}]}},
        _tool_use('Bash', {'command': 'echo ' + secret}),
        {'type': 'result', 'subtype': 'success', 'is_error': False,
         'result': 'done ' + secret, 'session_id': 's1'}])
    a = cc.ClaudeCodeAdapter(exe='claude')
    assert secret not in repr(a.inspect(h).events)
    assert secret not in a.collect_result(h).reported_summary


def test_p4_a_windows_hook_path_with_spaces_and_backslashes_is_quoted_not_refused(tmp_path,
                                                                                  monkeypatch):
    _paths(monkeypatch, tmp_path)
    path = 'C:\\Program Files\\hook\\hook.py'
    cc.ClaudeCodeAdapter(exe='claude')._settings(_spec(tmp_path, hook_settings=(path, 'run')))
    doc = json.loads((tmp_path / 'res' / 'settings.json').read_text(encoding='utf-8'))
    assert doc['hooks']['PreToolUse'][0]['hooks'][0]['command'] == '"%s" "run"' % path


@pytest.mark.parametrize('estimate, want', [('3', '60'), (5.0, '100'), ('1', '20')],
                         ids=['numeric-string', 'whole-float', 'string-one'])
def test_p5_a_numeric_estimate_picks_its_turn_bucket(tmp_path, monkeypatch, estimate, want):
    _paths(monkeypatch, tmp_path)
    spec = _spec(tmp_path, task_contract={'action_classes': [], 'estimate': estimate})
    a = cc.ClaudeCodeAdapter(exe='claude').argv(spec, 'sess')
    assert a[a.index('--max-turns') + 1] == want
