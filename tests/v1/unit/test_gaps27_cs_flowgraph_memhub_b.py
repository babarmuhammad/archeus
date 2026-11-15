"""T-2082 · round-27 gap probes for claude_sessions/flowgraph.py, lexical.py, memhub.py and memrules.py.

Existing pins not repeated here: tests/test_flowgraph.py, test_gaps8_flowgraph_a/b,
test_gaps21_flowgraph_a, test_gaps27_flowgraph_a (flowgraph); test_gaps13_lexical_a and
test_gaps_infra_search_bm25 (lexical); test_gaps8_memhub, test_gaps21_memhub_a,
test_gaps27_memhub_a, test_gaps11/15 gui (memhub); test_gaps6, test_gaps12, test_gaps21,
test_gaps27_memrules_a, test_memrules.py (memrules).

Seams: config.load_settings, config.save_settings, memhub._state, render.render_frame
and ui.wait_event are replaced; every write lands under tmp_path. The hostile-input
probes below were strict xfails until the round-27 fixes in flowgraph, memrules and memhub.

Passing pins: flowgraph partial trailing line during a live write; lexical tokens are
lowercase ASCII words for hostile text; empty and absent text yields no tokens; a very long
word stays one token.
"""

import json
import math

import pytest

from claude_sessions import config, flowgraph, lexical, memhub, memrules, render, ui


def _ts(sec):
    return '2026-11-15T10:00:%02d.000Z' % sec


def _write(path, objs):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        for o in objs:
            f.write(json.dumps(o) + '\n')
    return str(path)


def _user(sec, content):
    return {'type': 'user', 'timestamp': _ts(sec), 'message': {'role': 'user', 'content': content}}


def _assistant(sec, content, usage=None, **extra):
    msg = {'role': 'assistant', 'content': content, 'usage': usage or {'output_tokens': 3}}
    msg.update(extra)
    return {'type': 'assistant', 'uuid': 'a%d' % sec, 'timestamp': _ts(sec), 'message': msg}


def _prompts(evs):
    return [e['text'] for e in evs if e['type'] == 'prompt']


# ── flowgraph ────────────────────────────────────────────────────────────────

def test_a_partial_trailing_line_is_held_back_until_it_is_complete(tmp_path):
    p = tmp_path / 's.jsonl'
    whole_two = json.dumps(_user(2, 'two'))
    p.write_text(json.dumps(_user(1, 'one')) + '\n' + whole_two[:30], encoding='utf-8')
    first, off = flowgraph.tail_events(str(p), 0)
    assert _prompts(first) == ['one']
    p.write_text(json.dumps(_user(1, 'one')) + '\n' + whole_two + '\n', encoding='utf-8')
    second, off2 = flowgraph.tail_events(str(p), off)
    assert _prompts(second) == ['two'] and off2 > off


def test_a_number_as_message_content_is_skipped_and_the_stream_continues(tmp_path):
    p = _write(tmp_path / 's.jsonl', [_user(1, 7), _user(2, [{'type': 'text', 'text': 'after'}])])
    assert _prompts(list(flowgraph.build_events(p))) == ['after']


def test_a_numeric_assistant_text_block_is_skipped_and_the_stream_continues(tmp_path):
    p = _write(tmp_path / 's.jsonl', [
        _assistant(1, [{'type': 'text', 'text': 5}]),
        _user(2, [{'type': 'text', 'text': 'after'}]),
    ])
    assert _prompts(list(flowgraph.build_events(p))) == ['after']


def test_a_non_string_model_name_is_ignored_by_session_meta(tmp_path):
    p = _write(tmp_path / 's.jsonl', [_assistant(1, [{'type': 'text', 'text': 'hi'}], model=7)])
    evs = list(flowgraph.build_events(p))
    assert flowgraph.session_meta(p, evs)['models'] == []


def test_an_unhashable_tool_use_id_does_not_end_the_stream(tmp_path):
    tool = {'type': 'tool_use', 'id': ['z'], 'name': 'Bash', 'input': {'command': 'ls'}}
    p = _write(tmp_path / 's.jsonl', [_assistant(1, [tool]), _user(2, 'after')])
    evs = list(flowgraph.build_events(p))
    assert [e['name'] for e in evs if e['type'] == 'tool'] == ['Bash']
    assert _prompts(evs) == ['after']


def test_an_unhashable_parent_uuid_on_a_sidechain_line_still_yields_its_turn(tmp_path):
    line = _assistant(1, 'hi')
    line['isSidechain'] = True
    line['parentUuid'] = ['q']
    p = _write(tmp_path / 's.jsonl', [line])
    evs = list(flowgraph.build_events(p))
    assert [(e['type'], e.get('text')) for e in evs] == [('assistant', 'hi')]


def test_a_codex_token_total_that_falls_never_reports_a_negative_delta(tmp_path):
    def count(sec, i, o):
        return {'timestamp': _ts(sec), 'type': 'event_msg', 'payload': {
            'type': 'token_count',
            'info': {'total_token_usage': {'input_tokens': i, 'output_tokens': o}}}}
    p = _write(tmp_path / 'r.jsonl', [count(1, 500, 50), count(2, 100, 10)])
    evs = list(flowgraph.build_events(p, harness='codex'))
    assert all(e.get('tok_in', 0) >= 0 and e.get('tok_out', 0) >= 0 for e in evs)


def test_non_finite_token_counts_are_never_reported(tmp_path):
    p = tmp_path / 's.jsonl'
    p.write_text('{"type":"assistant","timestamp":"%s","message":{"role":"assistant",'
                 '"usage":{"input_tokens":NaN,"output_tokens":Infinity},'
                 '"content":[{"type":"text","text":"hi"}]}}\n' % _ts(1), encoding='utf-8')
    evs = list(flowgraph.build_events(str(p)))
    assert evs and all(math.isfinite(e.get(k, 0)) for e in evs for k in ('tok_in', 'tok_out'))


def test_a_placeholder_name_in_transcript_text_reaches_the_page_verbatim(tmp_path):
    text = 'please read __COLORS_JSON__ carefully'
    p = _write(tmp_path / 's.jsonl', [_user(1, [{'type': 'text', 'text': text}])])
    evs = list(flowgraph.build_events(p))
    html = flowgraph.render_flow_html(evs, flowgraph.session_meta(p, evs))
    assert text in html


# ── lexical (passing pins) ───────────────────────────────────────────────────

def test_tokens_are_lowercase_ascii_words_for_hostile_text():
    hostile = 'ok\x00\x1b[31m red\x1b[0m ‮abc é a‍b \U0001F680deploy  line'
    toks = lexical.tokenize(hostile)
    assert 'red' in toks and 'deploy' in toks and 'line' in toks
    assert all(set(t) <= set('abcdefghijklmnopqrstuvwxyz0123456789') for t in toks)


def test_empty_and_absent_text_yields_no_tokens():
    assert lexical.tokenize('') == set()
    assert lexical.tokenize(None) == set()
    assert lexical.tokenize('  \n\t ') == set()
    assert lexical.query_tokens('') == set()
    assert lexical.query_tokens('!!! ???') == set()


def test_a_megabyte_word_is_one_token_and_an_empty_query_scores_nothing():
    word = 'a' * 1_000_000
    assert lexical.tokenize(word) == {word}
    assert lexical.bm25(set(), {'a'}, {'a': 1.0}, 0.0, 1, 1) == 0.0


# ── memrules ─────────────────────────────────────────────────────────────────

@pytest.fixture
def rules_on(monkeypatch):
    monkeypatch.setattr(config, 'load_settings', lambda *a, **k: {'memory_rules': True})


def _ent(name, module='m', **kw):
    e = {'name': name, 'type': 'component', 'repo': 'p', 'module': module,
         'summary': 's', 'source_files': [module + '/a.py'], 'valid': True}
    e.update(kw)
    return e


def test_units_differing_only_in_case_get_distinct_rule_files(tmp_path, rules_on):
    mem = {'entities': [_ent('a', 'UI'), _ent('b', 'UI'), _ent('c', 'ui'), _ent('d', 'ui')],
           'relations': [], 'summaries': {}}
    written = memrules.sync_rules(str(tmp_path), None, mem)
    assert len({n.casefold() for n in written}) == len(written)


def test_a_newline_in_the_unit_summary_cannot_open_a_heading():
    body = memrules.render_rule('repo', 'mod', 'fine\n## injected heading',
                                [_ent('a', 'mod'), _ent('b', 'mod')], [])
    assert [ln for ln in body.splitlines() if ln.startswith('## ')] == []


def test_a_newline_in_an_entity_summary_cannot_open_a_heading():
    body = memrules.render_rule('repo', 'mod', '',
                                [_ent('a', 'mod', summary='one\n## injected'), _ent('b', 'mod')], [])
    assert [ln for ln in body.splitlines() if ln.startswith('## ')] == []


def test_a_long_unit_summary_keeps_the_rule_within_its_token_budget():
    body = memrules.render_rule('repo', 'mod', 'x' * 50_000,
                                [_ent('a', 'mod'), _ent('b', 'mod')], [])
    assert memrules.tokens_estimate(body) <= memrules.RULE_MAX_TOKENS


def test_an_unhashable_entity_name_is_skipped_and_its_unit_still_writes(tmp_path, rules_on):
    mem = {'entities': [_ent(['x'], 'm'), _ent('a', 'm'), _ent('b', 'm')],
           'relations': [], 'summaries': {}}
    assert memrules.sync_rules(str(tmp_path), None, mem) == ['archeus-mem-p-m.md']


# ── memhub ───────────────────────────────────────────────────────────────────

def _hub_frames(monkeypatch, mem, auto_on=False):
    frames = []
    est = {'digest_tokens': 10, 'rules': []}
    monkeypatch.setattr(memhub, '_state', lambda pp, pf: {
        'mem': mem, 'entities': [{'name': 'a'}], 'lessons': [], 'pending': [],
        'hook_on': False, 'rules_on': True, 'auto_on': auto_on, 'est': est,
        'settings': {}, 'enc': 'x'})
    monkeypatch.setattr(render, 'render_frame', lambda f: frames.append(list(f)))
    monkeypatch.setattr(ui, 'wait_event', lambda: ('esc', None))
    memhub.hub_screen('/proj', None, 'proj')
    return frames[0]


def _line(frame, needle):
    return next(ln for ln in frame if needle in ln)


def test_a_null_relations_value_still_renders_the_hub(monkeypatch):
    frame = _hub_frames(monkeypatch, {'entities': [{'name': 'a'}], 'relations': None, 'module_edges': []})
    assert _line(frame, 'entities')


def test_a_non_string_auto_updated_still_renders_the_hub(monkeypatch):
    frame = _hub_frames(monkeypatch, {'entities': [{'name': 'a'}], 'relations': [],
                                      'module_edges': [], 'auto_updated': 12345}, auto_on=True)
    assert _line(frame, 'Keep updated')


@pytest.mark.parametrize('cost', [float('inf'), float('nan')])
def test_a_non_finite_last_cycle_cost_is_shown_as_unknown(monkeypatch, cost):
    frame = _hub_frames(monkeypatch, {'entities': [{'name': 'a'}], 'relations': [],
                                      'module_edges': [], 'last_cost_usd': cost})
    line = _line(frame, 'last cycle')
    assert 'inf' not in line and 'nan' not in line


def test_a_non_dict_project_entry_is_replaced_not_crashed_on(monkeypatch):
    saved = {}
    monkeypatch.setattr(config, 'load_settings', lambda *a, **k: {'project_defaults': {'enc1': 'garbage'}})
    monkeypatch.setattr(config, 'save_settings', lambda s, *a, **k: saved.update(s=s) or True)
    assert memhub.set_auto_memory('enc1', True) is True
    assert saved['s']['project_defaults']['enc1']['auto_memory'] is True


def test_a_non_dict_project_defaults_is_replaced_not_crashed_on(monkeypatch):
    monkeypatch.setattr(config, 'load_settings', lambda *a, **k: {'project_defaults': 'nope'})
    monkeypatch.setattr(config, 'save_settings', lambda s, *a, **k: True)
    assert memhub.set_prompt_hook('enc1', False) is False
