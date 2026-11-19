"""R52 hunt T probes: memory side of claude_sessions (graph load, model answers,
frontmatter parsing, cost charging).

Each probe states the correct behaviour and is strict xfail. Under --runxfail
each must fail for the reason named in its reason string. Everything lives in
Sandbox's tmp tree; no account home, settings file or network is touched.
"""
import json
import threading
import time

import pytest

from harness import Sandbox
from claude_sessions import conventions, harnesses, lessons, memory, recall


ENT = {'id': 'entity:r:m:Foo', 'name': 'Foo', 'type': 'module',
       'summary': 'does foo bar', 'repo': 'r', 'module': 'm',
       'source_files': ['a.py'], 'valid': True, 'hits': 0,
       'created_at': '2026-01-01T00:00:00+00:00',
       'confirmed_at': '2026-01-01T00:00:00+00:00'}


def _graph(**over):
    g = dict(memory._empty(), entities=[dict(ENT)])
    g.update(over)
    return g


# ── graph load: a hand-edited graph must degrade, not crash a read path ──

@pytest.mark.xfail(strict=True, reason="_migrate keeps a relation that is a string, so recall.build_index raises AttributeError on relation.get")
def test_r52_hunt_t_a_string_relation_in_graph_does_not_break_recall(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, _ = sb.add_project('alpha')
    memory.save_memory(actual, folder, _graph(relations=['Foo -uses-> Bar']))
    result = recall.retrieve(actual, folder, 'foo bar', log=False)
    assert isinstance(result, dict)


@pytest.mark.xfail(strict=True, reason="_migrate keeps summaries as null, so build_digest_micro raises AttributeError on summaries.get")
def test_r52_hunt_t_b_null_summaries_in_graph_does_not_break_the_digest(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, _ = sb.add_project('alpha')
    memory.save_memory(actual, folder, _graph(summaries=None))
    digest = memory.build_digest_micro(memory.load_memory(actual, folder))
    assert isinstance(digest, str)


# ── model answers on the prose fallback path ─────────────────────────────

@pytest.mark.xfail(strict=True, reason="_extract accepts a dict with no entities list as a successful empty answer, so the loop invalidates the unit's facts and records its hashes as current")
def test_r52_hunt_t_c_extract_treats_an_answer_without_entities_as_a_failure(monkeypatch):
    for answer in ({'summary': 'Looks fine'}, {'summary': 's', 'entities': 'none'}):
        monkeypatch.setattr(memory, '_claude_json', lambda *a, _x=answer, **k: _x)
        assert memory._extract('corpus', '.', unit='r/m') is None, answer


@pytest.mark.xfail(strict=True, reason="_extract passes a non-string entity name and a null summary into the graph; the checkpoint saves them and _consolidate then raises AttributeError on name.strip() on every later refresh")
def test_r52_hunt_t_d_extract_keeps_only_string_names_and_summaries(monkeypatch):
    monkeypatch.setattr(memory, '_claude_json', lambda *a, **k: {
        'summary': 's',
        'entities': [{'name': 42, 'type': 'module', 'summary': None},
                     {'name': 'Real', 'type': 'module', 'summary': 'x'}],
        'relations': []})
    ex = memory._extract('corpus', '.', unit='r/m')
    assert all(isinstance(e['name'], str) and isinstance(e['summary'], str)
               for e in ex['entities'])


# ── recall frontmatter of a rule file in the repo ────────────────────────

@pytest.mark.xfail(strict=True, reason="_rule_frontmatter's '\\s*$' backtracks quadratically over a long run of spaces inside one frontmatter line: 30000 spaces take about 3.5 s")
def test_r52_hunt_t_e_rule_frontmatter_stays_fast_on_a_long_value():
    line = '- a' + ' ' * 30000 + 'b'
    text = '---\ndescription: "archeus memory: u"\npaths:\n' + line + '\n---\n'
    t0 = time.perf_counter()
    recall._rule_frontmatter(text)
    assert time.perf_counter() - t0 < 1.0


# ── cost accounting ──────────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason="a session with an empty transcript tail makes no Claude call, but scan_sessions still charges memory.last_call_cost, which still holds the previous call's cost: 0.5 paid once is booked twice")
def test_r52_hunt_t_f_session_without_a_call_is_not_charged_the_previous_cost(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, _ = sb.add_project('alpha')
    monkeypatch.setattr(memory, 'headless_harness', lambda: harnesses.DEFAULT)
    monkeypatch.setattr(memory, '_claude_stdin', lambda prompt, cwd, **kw: json.dumps(
        {'total_cost_usd': 0.5, 'structured_output': {'lessons': []}}))
    tails = {'s1': 'USER: hello there', 's2': ''}
    monkeypatch.setattr(lessons, '_transcript_tail', lambda pf, sid: tails[sid])
    monkeypatch.setattr(conventions, 'sync_to_global', lambda *a, **k: False)
    lessons.scan_sessions(actual, folder, ['s1', 's2'])
    assert memory.load_memory(actual, folder).get('cost_usd_total') == 0.5


@pytest.mark.xfail(strict=True, reason="memory.last_call_cost is one module global, so charge() on thread A books the 0.7 that thread B's call wrote after A's own 0.1 call")
def test_r52_hunt_t_g_each_thread_charges_its_own_call(monkeypatch):
    monkeypatch.setattr(memory, 'headless_harness', lambda: harnesses.DEFAULT)

    def fake_stdin(prompt, cwd, **kw):
        cost = 0.1 if 'thread-a' in prompt else 0.7
        return json.dumps({'total_cost_usd': cost, 'structured_output': {'entities': []}})
    monkeypatch.setattr(memory, '_claude_stdin', fake_stdin)

    a_returned, b_done = threading.Event(), threading.Event()
    charged = {}

    def thread_a():
        memory._claude_json('thread-a prompt', '.', {'type': 'object'})
        a_returned.set()
        b_done.wait(5)
        charged['a'] = memory.charge({})

    t = threading.Thread(target=thread_a)
    t.start()
    assert a_returned.wait(5)
    memory._claude_json('thread-b prompt', '.', {'type': 'object'})
    b_done.set()
    t.join(5)
    assert charged['a'] == 0.1
