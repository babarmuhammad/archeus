"""T-1560: the uncovered branches of `archeus/cli/tui/screens.py` lines 1413-1512
inclusive (`trace`, `execution_insp`) at tip caa4071b, re-located at a872d1f7. No
source file is edited.

Ten candidates, the stop and hand-off gates first, then the output tab, then the
trace lanes:

1. 1477-1481 execution_insp: Stop only for STARTING, RUNNING, PAUSING, HANDING_OFF,
   with its confirm text. Closest: test_gaps_cli_tui_screens.py execution inspector
   commands (real Doc, real machine). Proposed: test_execution_insp_stop_gate.
2. 1482-1484 execution_insp: Hand off only in RUNNING. Proposed:
   test_execution_insp_handoff_gate.
3. 1485-1492 execution_insp: output not available gives the 'No output yet' line and
   returns before any event row. Closest: test_execution_output_not_available_says_so.
   Proposed: test_execution_insp_output_unavailable.
4. 1493-1497 execution_insp: the tail hint and the last TAIL events; a non-str text is
   json.dumps(ev). Closest: test_execution_output_tails_a_huge_stream_and_jsons_an_odd_event
   (TAIL not monkeypatched there). Proposed: test_execution_insp_output_tail_and_text.
5. 1498-1503 execution_insp: no checkpoint gives the derived-at-end line. Proposed:
   test_execution_insp_checkpoints_empty.
6. 1504-1509 execution_insp: next_action None, empty files and problems, missing
   as_of_seq each give '—'. Proposed: test_execution_insp_checkpoint_fallbacks.
7. 1419-1423 trace: a None trace returns after the load; no events gives 'No events
   yet.'; truncated gives the most-recent hint. Proposed: test_trace_empty_and_truncated.
8. 1427-1430 trace: cause_chain adds 'caused by N earlier event(s)'; the row targets
   open_(subject kind, subject id). Proposed: test_trace_cause_chain_text.
9. 1438-1443 trace: unavailable attempt gives 'No output was read for this attempt.'
   and the three lane labels. Proposed: test_trace_lane_labels_and_unavailable.
10. 1446-1454 trace: assistant text cut to 200; tool 'no result yet' vs '→ step N';
    'failed' vs 'returned'. Proposed: test_trace_step_rendering.

Fakes: a tagged app.st (paint tags its text, t is plain), a recording doc, and the
endpoints, _header, resources, relations, ago, ref_label and P.inventory_lines
replaced by sentinels or recorders. No terminal, no subprocess, no network, no
config dir.
"""

import json

import pytest

from archeus.cli.tui import present as P
from archeus.cli.tui import screens as SC


class St:
    def paint(self, text, role=None):
        return '<%s>%s</%s>' % (role, text, role)

    def t(self, s, role=None, bold=False):
        return s


class App:
    st = St()


class Doc:
    def __init__(self, answers=None):
        self.answers = answers or {}
        self.rows, self.targets, self.acts = [], [], []
        self.title = ''

    def load(self, path, what):
        return self.answers.get(path)

    def add(self, text='', target=None, acts=None):
        self.rows.append(text)
        self.targets.append(target)

    def h(self, title):
        self.rows.append('## ' + title)

    def hint(self, text, indent=2):
        self.rows.append('hint: ' + text)

    def empty(self, text):
        self.rows.append('empty: ' + text)

    def para(self, text, indent=2, role=None):
        self.rows.append('para: ' + text)

    def kv(self, rows, indent=2):
        self.rows.extend('kv: %s = %s' % (k, v) for k, v in rows)

    def act(self, *a, **k):
        self.acts.append((a[0], a[1], k))


@pytest.fixture
def seams(monkeypatch):
    monkeypatch.setattr(SC.endpoints, 'mission_trace', lambda m: 'trace:' + m)
    monkeypatch.setattr(SC.endpoints, 'get_execution', lambda e: 'get:' + e)
    monkeypatch.setattr(SC.endpoints, 'execution_stream', lambda e: 'stream:' + e)
    monkeypatch.setattr(SC.endpoints, 'list_checkpoints', lambda e: 'ckpt:' + e)
    monkeypatch.setattr(SC.endpoints, 'stop_execution', lambda e: 'stop:' + e)
    monkeypatch.setattr(SC.endpoints, 'handoff_execution', lambda e: 'handoff:' + e)
    monkeypatch.setattr(SC, 'ago', lambda app, iso: 'AGO')
    monkeypatch.setattr(SC, 'ref_label', lambda app, kind, id_: 'REF')
    monkeypatch.setattr(SC, 'resources', lambda app, r: 'RES')
    monkeypatch.setattr(SC, 'relations', lambda app, doc, kind, id_: doc.rows.append('RELATIONS'))
    monkeypatch.setattr(SC, '_header', lambda *a, **k: None)
    monkeypatch.setattr(P, 'inventory_lines', lambda inv: [])


def execution(state='RUNNING', **over):
    return dict({'id': 'x1', 'attempt': 1, 'state': state, 'mission_id': 'm1'}, **over)


def run_execution(x, tab=None, answers=None):
    doc = Doc({'get:x1': x, **(answers or {})})
    SC.execution_insp(App(), doc, 'execution', 'x1', tab)
    return doc


@pytest.mark.parametrize('state,stop', [
    ('STARTING', True), ('RUNNING', True), ('PAUSING', True), ('HANDING_OFF', True),
    ('PAUSED', False), ('COMPLETED', False), ('FAILED', False)])
def test_execution_insp_stop_gate(seams, state, stop):
    doc = run_execution(execution(state))
    stops = [(k, kw) for k, label, kw in doc.acts if label == 'Stop']
    assert bool(stops) is stop
    if stop:
        assert stops[0][0] == 'S'
        assert stops[0][1]['confirm'] == ('Stop this execution now: its process is killed. '
                                          'The task and mission then wait or move on, as Archeus decides.')
        assert stops[0][1]['ident'] == 'stopx:x1'


@pytest.mark.parametrize('state,hand', [
    ('RUNNING', True), ('STARTING', False), ('PAUSING', False),
    ('HANDING_OFF', False), ('COMPLETED', False)])
def test_execution_insp_handoff_gate(seams, state, hand):
    doc = run_execution(execution(state))
    assert (('H', 'Hand off') in [(k, label) for k, label, _ in doc.acts]) is hand


def test_execution_insp_output_unavailable(seams):
    doc = run_execution(execution(), tab='output', answers={
        'stream:x1': {'available': False, 'events': [{'type': 'tool', 'text': 'hi'}]}})
    assert doc.rows[-1] == ('empty: No output yet: the process has not started, or its '
                            'harness is not available here.')


def test_execution_insp_output_tail_and_text(seams, monkeypatch):
    monkeypatch.setattr(SC, 'TAIL', 3)
    events = [{'type': 'text', 'text': 'e0'}, {'type': 'text', 'text': 'e1'},
              {'type': 'text', 'text': 'e2'}, {'type': 'tool', 'text': 'e3'},
              {'type': 'result', 'text': {'k': 1}}]
    doc = run_execution(execution(), tab='output', answers={
        'stream:x1': {'available': True, 'truncated': False, 'events': events}})
    body = doc.rows[doc.rows.index('hint: Showing the last 3 events.') + 1:]
    assert body == ['  text  e2', '  tool  e3', '  result  ' + json.dumps(events[4])]


def test_execution_insp_output_truncated_flag_hints_its_count(seams):
    events = [{'type': 'text', 'text': 'a'}, {'type': 'text', 'text': 'b'}]
    doc = run_execution(execution(), tab='output', answers={
        'stream:x1': {'available': True, 'truncated': True, 'events': events}})
    assert 'hint: Showing the last 2 events.' in doc.rows
    assert doc.rows[-2:] == ['  text  a', '  text  b']


def test_execution_insp_checkpoints_empty(seams):
    doc = run_execution(execution(), tab='checkpoints',
                        answers={'ckpt:x1': {'checkpoints': []}})
    assert doc.rows[-1] == ('empty: No checkpoint: one is derived when an execution that ran '
                            'ends.')


def test_execution_insp_checkpoint_fallbacks(seams):
    cps = [{'trigger': 'run_end', 'next_action': None, 'files_changed': [],
            'open_problems': []},
           {'trigger': 'run_end', 'next_action': 'merge', 'files_changed': ['a.py', 'b.py'],
            'open_problems': ['x', 'y'], 'as_of_seq': 0}]
    doc = run_execution(execution(), tab='checkpoints',
                        answers={'ckpt:x1': {'checkpoints': cps}})
    assert doc.rows[-12:] == [
        'kv: Trigger = run_end', 'kv: Next action = —', 'kv: Files changed = —',
        'kv: Open problems = —', 'kv: As of event = —', '',
        'kv: Trigger = run_end', 'kv: Next action = merge',
        'kv: Files changed = a.py, b.py', 'kv: Open problems = x; y', 'kv: As of event = 0',
        '']


def trace_data(**over):
    base = {'events': [], 'truncated': False, 'executions': [], 'executions_truncated': False,
            'lessons': [], 'lessons_more': False, 'policy_decisions': [],
            'route_decisions': []}
    return dict(base, **over)


def run_trace(t):
    doc = Doc({'trace:m1': t})
    SC.trace(App(), doc, {'id': 'm1'}, None)
    return doc


def test_trace_empty_and_truncated(seams):
    doc = run_trace(trace_data(truncated=True))
    assert doc.rows[:2] == ['empty: No events yet.',
                            'hint: Only the most recent events are shown.']
    assert doc.rows[2] == '## Lessons learned'
    assert doc.rows[-1] == 'hint: 0 policy and 0 route decisions: the Why tab explains them.'


def test_trace_none_returns_after_the_load(seams):
    doc = Doc({})
    SC.trace(App(), doc, {'id': 'm1'}, None)
    assert doc.rows == []


def test_trace_cause_chain_text(seams):
    ev = {'type': 'approval.requested', 'subject': {'kind': 'approval', 'id': 'ap1'},
          'at': '2026-11-01T00:00:00Z', 'cause_chain': ['e1', 'e2']}
    plain = dict(ev, cause_chain=[])
    doc = run_trace(trace_data(events=[ev, plain]))
    assert doc.rows[0] == ('  approval.requested approval <text-2>AGO</text-2> '
                           '<text-2>caused by 2 earlier event(s)</text-2>')
    assert doc.targets[0] == ('open', 'approval', 'ap1', None)
    assert doc.rows[1] == '  approval.requested approval <text-2>AGO</text-2>'


def test_trace_lane_labels_and_unavailable(seams):
    label = P.badge('execution', 'COMPLETED')['label']
    attempt = {'attempt': 1, 'state': 'COMPLETED', 'id': 'x1', 'available': False,
               'lanes': [{'lane': 'main', 'from': None, 'steps': []},
                         {'lane': 'sub', 'from': None, 'steps': []},
                         {'lane': 'sub', 'from': 2, 'steps': []}]}
    doc = run_trace(trace_data(executions=[attempt]))
    i = doc.rows.index('## Attempt 1 · ' + label)
    assert doc.rows[i + 1] == '  <text>open the execution</text>'
    assert doc.rows[i + 2] == 'empty: No output was read for this attempt.'
    assert doc.rows[i + 3:i + 6] == ['  Main conversation', '  A subagent',
                                     '  Subagent of step 3']


def test_trace_step_rendering(seams):
    steps = [{'i': 0, 'type': 'assistant', 'text': 'a' * 250},
             {'i': 1, 'type': 'tool', 'name': None},
             {'i': 2, 'type': 'tool', 'name': 'Bash', 'result': 0},
             {'i': 3, 'type': 'other', 'is_error': True},
             {'i': 4, 'type': 'other', 'is_error': False}]
    attempt = {'attempt': 2, 'state': 'FAILED', 'id': 'x2', 'available': True,
               'lanes': [{'lane': 'main', 'from': None, 'steps': steps}]}
    doc = run_trace(trace_data(executions=[attempt]))
    i = doc.rows.index('  Main conversation')
    assert doc.rows[i + 1:i + 6] == [
        '    1 ' + 'a' * 200,
        '    2 ? <text-2>no result yet</text-2>',
        '    3 Bash <text-2>→ step 1</text-2>',
        '    4 <state.blocked>failed</state.blocked>',
        '    5 <text-2>returned</text-2>',
    ]
