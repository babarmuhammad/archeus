"""T-1871 · round-41 follow-ups for claude_sessions (phase P20, branch pv20-fxx6).

Each test is a regression for one defect, written to fail on the source before the fix:
 1. gui_api.py:1101-1109       api_tags_set reports ok:true when save_tags returns False
 2. session_menu.py:668-680    the tag editor splits a bare-string tag letter by letter
                               and raises on non-str tags
 3. memory.py:1438-1460,       _consolidate sums and sorts rank/hits without the _number
    memory.py:1497-1500,       guard, and build_digest_micro sorts lessons by confidence
    memory.py:1782-1783        and hits without it, so a str in a loaded graph raises
 4. health.py:254              frequent_bash_commands assumes a Bash tool_use input is a dict

Every path is under tmp_path. No process is started and no socket is opened.
"""

import json
import os

import pytest

from claude_sessions import gui_api, health, memory, session_menu, sessions
from harness import Sandbox, run_flow, typed, DOWN, ESC


def _tags_path(folder):
    return os.path.join(folder, 'tags.json')


# ── 1. api_tags_set reports failure when tags.json cannot be written ──

def test_api_tags_set_reports_failure_when_tags_file_is_unreadable(monkeypatch, tmp_path):
    """gui_api.py:1108 ignored save_tags' return value. An unreadable tags.json (a JSON
    value that is not an object) makes save_tags return False, and the API must say so
    with the {'ok': False, 'error': ...} shape other failed saves use."""
    folder = tmp_path / 'proj'
    folder.mkdir()
    with open(_tags_path(folder), 'w', encoding='utf-8') as f:
        json.dump(['not', 'an', 'object'], f)
    monkeypatch.setattr(gui_api, '_folder', lambda cfgdir, enc: str(folder))

    res = gui_api.api_tags_set({}, {'enc': 'x', 'sid': 's1', 'tags': ['keep']})

    assert res.get('ok') is False
    assert res.get('error')
    with open(_tags_path(folder), encoding='utf-8') as f:
        assert json.load(f) == ['not', 'an', 'object']


def test_api_tags_set_still_reports_ok_on_a_clean_write(monkeypatch, tmp_path):
    folder = tmp_path / 'proj'
    folder.mkdir()
    monkeypatch.setattr(gui_api, '_folder', lambda cfgdir, enc: str(folder))

    res = gui_api.api_tags_set({}, {'enc': 'x', 'sid': 's1', 'tags': ['keep']})

    assert res == {'ok': True}
    assert sessions.load_tags(str(folder)) == {'s1': ['keep']}


# ── 2. the tag editor shows and writes back a normalised list ──

def _capture_editor_default(monkeypatch):
    """Fake text_input echoes its default and records it, so the editor saves what it
    opened with."""
    seen = {}

    def fake_text_input(prompt, default=''):
        seen['default'] = default
        return default

    monkeypatch.setattr(session_menu, 'text_input', fake_text_input)
    monkeypatch.setattr(session_menu, 'flash', lambda *a, **k: None)
    return seen


@pytest.mark.parametrize('stored, shown', [
    ('keep', 'keep'),
    (['keep', 3], 'keep, 3'),
], ids=['bare-string', 'non-str-items'])
def test_tag_editor_opens_with_the_normalised_tag_list(monkeypatch, tmp_path, stored, shown):
    """session_menu.py:668-669 joined the raw value: 'keep' showed as 'k, e, e, p' and
    a non-str item raised in join. The editor must show the same list the row shows."""
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, sids = sb.add_project(n_sessions=1)
    sessions.save_tags(folder, {sids[0]: stored})
    seen = _capture_editor_default(monkeypatch)

    run_flow(monkeypatch, DOWN + DOWN + typed('t') + ESC,
             session_menu.sessions_menu, sessions.scan_sessions(folder), folder,
             'alpha', actual, [])

    assert seen['default'] == shown


def test_tag_editor_writes_back_a_bare_string_as_one_tag(monkeypatch, tmp_path):
    """Unchanged input on a bare-string tag must keep it as one tag, not split it into
    single letters on save."""
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, sids = sb.add_project(n_sessions=1)
    sessions.save_tags(folder, {sids[0]: 'keep'})
    _capture_editor_default(monkeypatch)

    run_flow(monkeypatch, DOWN + DOWN + typed('t') + ESC,
             session_menu.sessions_menu, sessions.scan_sessions(folder), folder,
             'alpha', actual, [])

    assert sessions.load_tags(folder) == {sids[0]: ['keep']}


# ── 3. memory graph numbers are guarded before sum, sort and cap ──

def _entity(name, module, **kw):
    e = {'name': name, 'repo': 'r', 'module': module, 'type': 'concept', 'valid': True}
    e.update(kw)
    return e


def test_consolidate_merges_duplicates_with_a_string_rank(monkeypatch):
    """memory.py:1450 summed cur['rank'] + e['rank'] raw, so a str rank in the graph
    raised TypeError. A non-number counts as 0, as _number does everywhere else."""
    from claude_sessions import config
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    mem = {'entities': [_entity('Foo', 'a', rank='high'), _entity('Foo', 'b', rank=2)]}

    out = memory._consolidate(mem)

    merged = [e for e in out['entities'] if e['name'] == 'Foo']
    assert len(merged) == 1
    assert merged[0]['rank'] == 2


def test_consolidate_cap_sort_survives_string_hits_and_rank(monkeypatch):
    """memory.py:1497-1500 sorted on rank + hits * 2. A str hits repeats to a str, and
    int + str raises once the cap forces a sort."""
    from claude_sessions import config
    monkeypatch.setattr(config, 'load_settings', lambda: {'memory_max_entities': 1})
    mem = {'entities': [_entity('Alpha', 'a', rank=1, hits='many'),
                        _entity('Beta', 'a', rank='x', hits=3)]}

    out = memory._consolidate(mem)

    assert out['evicted_entities'] == 1
    assert [e['name'] for e in out['entities']] == ['Beta']


def test_digest_lesson_order_survives_string_confidence_and_hits(monkeypatch):
    """memory.py:1782-1783 sorted lessons on -(confidence) and -(hits) raw. A str value
    in a loaded graph raised TypeError and took the whole digest down."""
    lessons = [{'name': 'L1', 'type': 'lesson', 'status': 'approved',
                'confidence': 'high', 'hits': 1, 'summary': 'one'},
               {'name': 'L2', 'type': 'lesson', 'status': 'approved',
                'confidence': 0.9, 'hits': 'many', 'summary': 'two'}]
    mem = {'entities': lessons}

    digest = memory.build_digest_micro(mem)

    assert 'lessons: 2 learned' in digest
    assert 'L1' in digest and 'L2' in digest


# ── 4. frequent_bash_commands skips a non-dict Bash input ──

def test_frequent_bash_commands_skips_non_dict_inputs(monkeypatch, tmp_path):
    """health.py:254 called .get on the Bash tool_use input. A string or list input
    raised AttributeError and dropped every command in the project. Such a block is
    skipped, and the valid commands are still counted."""
    proj = tmp_path / 'proj'
    proj.mkdir()
    lines = [{'message': {'role': 'assistant', 'content': [
        {'type': 'tool_use', 'name': 'Bash', 'input': 'git status'}]}},
        {'message': {'role': 'assistant', 'content': [
            {'type': 'tool_use', 'name': 'Bash', 'input': ['git', 'log']}]}}]
    lines += [{'message': {'role': 'assistant', 'content': [
        {'type': 'tool_use', 'name': 'Bash', 'input': {'command': f'git status {i}'}}]}}
        for i in range(3)]
    with open(os.path.join(proj, 'aaa.jsonl'), 'w', encoding='utf-8') as f:
        for o in lines:
            f.write(json.dumps(o) + '\n')

    assert health.frequent_bash_commands(str(proj), min_count=3) == [('git', 3)]


def test_loaded_graph_with_bad_counter_types_is_normalised():
    from claude_sessions import memory
    m = memory._migrate({'session_counter': '7', 'lessons_scanned': ['x']})
    assert m['session_counter'] == 0 and m['lessons_scanned'] == {}
